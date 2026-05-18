"""Star Medical AI — WebSocket-powered web server with FastAPI."""

import asyncio
import json
import logging
import time
import traceback
import uuid
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from gateway import Gateway
from memory.dream_processor import DreamProcessor
from memory.manager import MemoryManager

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("star_web")

STATIC_DIR = Path(__file__).parent / "static"
STATIC_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="Star Medical AI")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# ── Backend wiring ──────────────────────────────────────────

with open("config.json", "r", encoding="utf-8") as f:
    _cfg = json.load(f)

mem_cfg = _cfg.get("memory", {})
memory_manager = MemoryManager(
    half_life_days=mem_cfg.get("half_life_days", 30),
    retrieval_top_k=mem_cfg.get("retrieval_top_k", 5),
)

log.info("Memory manager initialized, %d memories loaded", memory_manager.count())


class ConfirmHandler:
    """Bridges Gateway confirm_callback to WebSocket client via async events."""

    def __init__(self):
        self._pending: dict[str, asyncio.Event] = {}
        self._results: dict[str, bool] = {}

    async def request(self, ws: WebSocket, skill_name: str, permissions: list[str]) -> bool:
        cid = str(uuid.uuid4())[:8]
        event = asyncio.Event()
        self._pending[cid] = event
        log.info("CONFIRM → client: skill=%s perms=%s cid=%s", skill_name, permissions, cid)
        await ws.send_json({
            "type": "confirm_required",
            "confirm_id": cid,
            "skill": skill_name,
            "permissions": permissions,
        })
        await event.wait()
        result = self._results.pop(cid, False)
        log.info("CONFIRM ← client: cid=%s approved=%s", cid, result)
        return result

    def resolve(self, confirm_id: str, approved: bool):
        self._results[confirm_id] = approved
        event = self._pending.pop(confirm_id, None)
        if event:
            event.set()


# Per-connection gateway + confirm handler store
class SessionState:
    def __init__(self):
        self.session_id = str(uuid.uuid4())[:8]
        self._gen = 0
        self.confirm = ConfirmHandler()
        self.gateway = Gateway(
            memory_manager=memory_manager,
            confirm_callback=self._confirm_cb,
        )
        self.messages: list[dict] = []

    @property
    def graph_tid(self) -> str:
        return f"{self.session_id}_{self._gen}"

    async def _confirm_cb(self, skill_name: str, permissions: list[str]) -> bool:
        return await self.confirm.request(self._ws, skill_name, permissions)

    def reset_gen(self):
        self._gen += 1
        self.messages.clear()


# ── REST endpoints ──────────────────────────────────────────


@app.get("/")
@app.head("/")
async def root():
    html_path = STATIC_DIR / "index.html"
    return HTMLResponse(html_path.read_text(encoding="utf-8"))


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "memories": memory_manager.count(),
        "model": _cfg["providers"][_cfg["active_provider"]]["model"],
    }


@app.post("/shutdown")
async def shutdown():
    """Gracefully shut down the web server."""
    import os
    import signal

    log.info("Shutdown requested via API")
    os.kill(os.getpid(), signal.SIGTERM)
    return {"status": "shutting down"}


# ── WebSocket endpoint ──────────────────────────────────────


@app.websocket("/ws")
async def websocket_chat(ws: WebSocket):
    await ws.accept()
    client_ip = ws.client.host if ws.client else "?"
    log.info("WS OPEN  client=%s", client_ip)

    state = SessionState()
    state._ws = ws
    log.info("SESSION %s  model=%s  skills=%s", state.session_id,
             state.gateway.llm_client.model, state.gateway.loaded_skills)

    await _send_status(ws, state)

    try:
        while True:
            raw = await ws.receive_text()
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                log.warning("WS bad JSON from %s: %.80s", client_ip, raw)
                continue

            msg_type = data.get("type", "")
            log.info("WS RECV  type=%s  payload=%.120s", msg_type,
                     json.dumps({k: v for k, v in data.items() if k != "type"}, ensure_ascii=False))

            try:
                if msg_type == "chat":
                    await _handle_chat(ws, state, data.get("message", ""))
                elif msg_type == "confirm_response":
                    state.confirm.resolve(
                        data.get("confirm_id", ""),
                        data.get("approved", False),
                    )
                elif msg_type == "command":
                    await _handle_command(ws, state, data.get("command", ""))
                elif msg_type == "ping":
                    await ws.send_json({"type": "pong"})
                else:
                    log.warning("WS unknown type: %s", msg_type)
            except Exception as handler_err:
                log.error("Handler error for type=%s: %s\n%s",
                          msg_type, handler_err, traceback.format_exc())
                try:
                    await ws.send_json({"type": "error", "content": str(handler_err)})
                    await ws.send_json({"type": "done"})
                except Exception:
                    pass

    except WebSocketDisconnect:
        log.info("WS CLOSE client=%s session=%s", client_ip, state.session_id)


# ── Message handlers ────────────────────────────────────────


async def _handle_chat(ws: WebSocket, state: SessionState, user_input: str):
    if not user_input.strip():
        log.info("CHAT empty input, ignoring")
        return

    user_msg = {"role": "user", "content": user_input}
    state.messages.append(user_msg)

    log.info("CHAT user=%.100s  tid=%s", user_input, state.graph_tid)
    await ws.send_json({"type": "user_message", "content": user_input})

    t0 = time.time()
    response_parts: list[str] = []
    try:
        async for token in state.gateway.chat([user_msg], state.graph_tid):
            if token.startswith("\n🔧"):
                log.info("CHAT tool_call: %.80s", token.strip())
                await ws.send_json({"type": "tool_call", "content": token.strip()})
            else:
                response_parts.append(token)
                await ws.send_json({"type": "token", "content": token})

    except Exception as e:
        log.error("CHAT error: %s\n%s", e, traceback.format_exc())
        await ws.send_json({"type": "error", "content": str(e)})

    elapsed = time.time() - t0
    full = "".join(response_parts)
    log.info("CHAT done  tokens=%d  chars=%d  time=%.2fs",
             len(response_parts), len(full), elapsed)

    if full:
        state.messages.append({"role": "assistant", "content": full})
        state.gateway.log_conversation(state.session_id, user_input, full)

    await ws.send_json({"type": "done"})
    await _send_status(ws, state)


async def _handle_command(ws: WebSocket, state: SessionState, cmd: str):
    log.info("CMD  %s", cmd)

    if cmd == "/clear":
        await ws.send_json({"type": "command_result", "command": cmd, "result": "聊天显示已清除"})
        return

    if cmd == "/reset":
        state.reset_gen()
        await ws.send_json({"type": "command_result", "command": cmd, "result": "对话已重置"})
        await _send_status(ws, state)
        return

    if cmd == "/new":
        state.session_id = str(uuid.uuid4())[:8]
        state.reset_gen()
        await ws.send_json({
            "type": "command_result",
            "command": cmd,
            "result": f"新会话已创建: {state.session_id}",
        })
        await _send_status(ws, state)
        return

    if cmd == "/skills":
        skills = state.gateway.loaded_skills
        lines = []
        for name in skills:
            sk = state.gateway.skill_registry.get(name)
            if sk:
                risk = " ⚠️高危" if sk.manifest.needs_confirmation else ""
                perms = ", ".join(sk.manifest.permissions) or "无"
                lines.append(f"• {name}{risk} — {sk.manifest.description} (权限: {perms})")
        result = "\n".join(lines) or "没有已加载的技能"
        await ws.send_json({"type": "command_result", "command": cmd, "result": result})
        return

    if cmd == "/dream":
        provider_config = state.gateway.config["providers"][state.gateway.provider_type]
        llm_client = type(state.gateway.llm_client)(provider_config, state.gateway.provider_type)
        dreamer = DreamProcessor(memory_manager, llm_client)
        result = await dreamer.dream()
        await ws.send_json({"type": "command_result", "command": cmd, "result": result})
        return

    if cmd.startswith("/reload"):
        skill_name = cmd.removeprefix("/reload").strip()
        if skill_name:
            ok = state.gateway.skill_registry.hot_reload(skill_name)
            msg = f"✓ 技能 '{skill_name}' 已热重载" if ok else f"✗ 技能 '{skill_name}' 重载失败"
        else:
            msg = "用法: /reload <skill名称>"
        await ws.send_json({"type": "command_result", "command": cmd, "result": msg})
        await _send_status(ws, state)
        return

    if cmd == "/help":
        await ws.send_json({
            "type": "command_result",
            "command": cmd,
            "result": (
                "/new              - 创建新会话\n"
                "/clear            - 清除聊天显示\n"
                "/reset            - 重置对话上下文\n"
                "/skills           - 列出已加载的技能\n"
                "/reload <skill>   - 热重载指定技能\n"
                "/dream            - 触发梦境提炼\n"
                "/memory <关键词>   - 搜索相关记忆"
            ),
        })
        return

    await ws.send_json({
        "type": "command_result",
        "command": cmd,
        "result": f"未知命令: {cmd}（输入 /help 查看可用命令）",
    })


async def _send_status(ws: WebSocket, state: SessionState):
    skills = state.gateway.loaded_skills
    model = state.gateway.llm_client.model
    provider = state.gateway.provider_type
    mem_count = memory_manager.count()
    await ws.send_json({
        "type": "status",
        "session_id": state.session_id,
        "model": model,
        "provider": provider,
        "skills": skills,
        "memory_count": mem_count,
    })
