"""Star TUI Agent — 程序入口."""

import json
import os
import subprocess
import uuid
from pathlib import Path

from textual import on
from textual.app import App, ComposeResult
from textual.containers import Center, Container
from textual.screen import ModalScreen
from textual.widgets import Button, Footer, Header, Input, Label, RichLog

from gateway import Gateway
from memory.dream_processor import DreamProcessor
from memory.manager import MemoryManager

WORKSPACE_FILES = {
    "soul": "workspace/SOUL.md",
    "user": "workspace/USER.md",
    "agents": "workspace/AGENTS.md",
    "identity": "workspace/IDENTITY.md",
}


class ConfirmScreen(ModalScreen[bool]):
    """高危操作确认弹窗."""

    def __init__(self, skill_name: str, permissions: list[str]):
        super().__init__()
        self.skill_name = skill_name
        self.permissions = permissions

    def compose(self) -> ComposeResult:
        with Container(id="confirm_dialog"):
            yield Label("⚠️ 高危操作确认", id="confirm_title")
            yield Label(f"技能: {self.skill_name}")
            yield Label(f"所需权限: {', '.join(self.permissions)}")
            with Center():
                yield Button("确认执行", id="btn_confirm", variant="error")
                yield Button("取消", id="btn_cancel", variant="primary")

    @on(Button.Pressed, "#btn_confirm")
    def handle_confirm(self) -> None:
        self.dismiss(True)

    @on(Button.Pressed, "#btn_cancel")
    def handle_cancel(self) -> None:
        self.dismiss(False)

    CSS = """
    #confirm_dialog {
        width: 50;
        height: auto;
        padding: 1 2;
        border: thick red;
        background: $surface;
        align: center middle;
    }
    #confirm_title {
        text-style: bold;
        color: red;
        padding-bottom: 1;
    }
    Center {
        padding-top: 1;
    }
    Button {
        margin: 0 1;
    }
    """


class StarApp(App):
    CSS = """
    #chat_log {
        height: 1fr;
    }
    #streaming_label {
        height: auto;
        padding: 0 2;
        color: $warning;
    }
    #input_container {
        height: auto;
        dock: bottom;
        padding: 0 1 1 1;
    }
    """

    def __init__(self):
        super().__init__()
        self.session_id = str(uuid.uuid4())[:8]
        self._gen = 0

        with open("config.json", "r", encoding="utf-8") as f:
            cfg = json.load(f)

        mem_cfg = cfg.get("memory", {})
        self.memory_manager = MemoryManager(
            half_life_days=mem_cfg.get("half_life_days", 30),
            retrieval_top_k=mem_cfg.get("retrieval_top_k", 5),
        )

        self.gateway = Gateway(
            memory_manager=self.memory_manager,
            confirm_callback=self.confirm_handler,
        )
        self.messages: list[dict] = []

    @property
    def _graph_tid(self) -> str:
        return f"{self.session_id}_{self._gen}"

    async def confirm_handler(self, skill_name: str, permissions: list[str]) -> bool:
        screen = ConfirmScreen(skill_name, permissions)
        return await self.push_screen(screen)

    def compose(self) -> ComposeResult:
        yield Header()
        yield RichLog(id="chat_log", highlight=True, markup=True, wrap=True)
        yield Label(id="streaming_label")
        yield Container(
            Input(id="user_input", placeholder="输入消息，回车发送..."),
            id="input_container",
        )
        yield Footer()

    def on_mount(self) -> None:
        self.title = "Star Agent"
        self._update_subtitle()
        log = self.query_one("#chat_log", RichLog)
        log.write("[bold green]Star Agent 就绪[/] (输入 /help 查看命令)")
        self.query_one("#user_input", Input).focus()

    def _update_subtitle(self) -> None:
        skills_str = ", ".join(self.gateway.loaded_skills) or "none"
        mem_count = self.memory_manager.count()
        self.sub_title = (
            f"session:{self.session_id}"
            f" | {self.gateway.provider_type}:{self.gateway.llm_client.model}"
            f" | skills: {skills_str}"
            f" | memories: {mem_count}"
        )

    # ── 命令处理 ─────────────────────────────────────────

    def _handle_command(self, cmd: str, log: RichLog) -> bool:
        if cmd == "/clear":
            log.clear()
            log.write("[bold green]✓ 聊天显示已清除[/]")
            return True

        if cmd == "/reset":
            self.messages.clear()
            self._gen += 1
            log.clear()
            log.write("[bold green]✓ 对话已重置（session 不变）[/]")
            return True

        if cmd == "/new":
            self.session_id = str(uuid.uuid4())[:8]
            self._gen = 0
            self.messages.clear()
            log.clear()
            self._update_subtitle()
            log.write(f"[bold green]✓ 新会话已创建: {self.session_id}[/]")
            return True

        if cmd == "/skills":
            skills = self.gateway.loaded_skills
            if skills:
                log.write("[bold]已加载的技能:[/]")
                for name in skills:
                    skill = self.gateway.skill_registry.get(name)
                    if skill:
                        perms = ", ".join(skill.manifest.permissions) or "无"
                        risk = " ⚠️高危" if skill.manifest.needs_confirmation else ""
                        log.write(f"  • [bold]{name}[/]{risk} — {skill.manifest.description}")
                        log.write(f"    [dim]权限: {perms}[/]")
            else:
                log.write("[dim]没有已加载的技能[/]")
            return True

        if cmd == "/help":
            log.write("[bold]可用命令:[/]")
            log.write("  /new              - 创建新会话")
            log.write("  /clear            - 清除聊天显示")
            log.write("  /reset            - 重置对话上下文")
            log.write("  /skills           - 列出已加载的技能")
            log.write("  /reload <skill>   - 热重载指定技能")
            log.write("  /edit <name>      - 编辑配置文件 (soul/user/agents/identity)")
            log.write("  /dream            - 触发梦境提炼")
            log.write("  /memory <关键词>   - 搜索相关记忆")
            return True

        if cmd == "/dream":
            return self._handle_dream(log)

        if cmd.startswith("/memory"):
            query = cmd.removeprefix("/memory").strip()
            self._handle_memory_query(query, log)
            return True

        if cmd.startswith("/reload"):
            skill_name = cmd.removeprefix("/reload").strip()
            self._handle_reload(skill_name, log)
            return True

        if cmd.startswith("/edit"):
            name = cmd.removeprefix("/edit").strip()
            self._handle_edit(name, log)
            return True

        return False

    def _handle_reload(self, skill_name: str, log: RichLog) -> None:
        if not skill_name:
            log.write("[bold]用法:[/] /reload <skill名称>")
            return

        ok = self.gateway.skill_registry.hot_reload(skill_name)
        if ok:
            self._update_subtitle()
            log.write(f"[bold green]✓ 技能 '{skill_name}' 已热重载[/]")
        else:
            log.write(f"[bold red]✗ 技能 '{skill_name}' 重载失败（检查 skills/{skill_name}/ 是否存在）[/]")

    def _handle_edit(self, name: str, log: RichLog) -> None:
        if name not in WORKSPACE_FILES:
            log.write("[bold]可编辑的文件:[/]")
            for key, path in WORKSPACE_FILES.items():
                log.write(f"  /edit {key} → {path}")
            return

        filepath = Path(WORKSPACE_FILES[name])
        if not filepath.exists():
            log.write(f"[bold red]✗ 文件不存在: {filepath}[/]")
            return

        editor = os.environ.get("EDITOR", "nano")
        log.write(f"[dim]正在用 {editor} 打开 {filepath}...（编辑完保存并关闭即可）[/]")
        subprocess.run([editor, str(filepath)])
        log.write(f"[bold green]✓ 已关闭编辑器，修改将在下次对话时生效[/]")

    def _handle_dream(self, log: RichLog) -> bool:
        provider_config = self.gateway.config["providers"][self.gateway.provider_type]
        llm_client = type(self.gateway.llm_client)(provider_config, self.gateway.provider_type)
        dreamer = DreamProcessor(self.memory_manager, llm_client)

        log.write("[bold]🌙 开始梦境提炼...[/]")

        async def run_dream():
            result = await dreamer.dream()
            self.call_from_thread(lambda: log.write(result))

        self.run_worker(run_dream)
        return True

    def _handle_memory_query(self, query: str, log: RichLog) -> None:
        if not query:
            log.write("[bold]用法:[/] /memory <关键词>")
            return

        file_count = self.memory_manager.count()
        log.write(f"[dim]搜索 {file_count} 个日志文件: '{query}'[/]")

        items = self.memory_manager.raw_retrieve(query, top_k=5)
        if not items:
            log.write("[dim]没有找到相关记忆[/]")
            return

        for item in items:
            date = item["date"]
            content = item["content"]
            log.write(f"  [{date}] {content}")

    # ── 对话处理 ─────────────────────────────────────────

    async def on_input_submitted(self, event: Input.Submitted) -> None:
        user_input = event.value.strip()
        if not user_input:
            return

        log = self.query_one("#chat_log", RichLog)
        inp = self.query_one("#user_input", Input)
        inp.value = ""

        if user_input.startswith("/"):
            if not self._handle_command(user_input, log):
                log.write(
                    f"[bold red]未知命令:[/] {user_input}（输入 /help 查看可用命令）"
                )
            inp.focus()
            return

        label = self.query_one("#streaming_label", Label)

        log.write(f"[bold cyan]You:[/] {user_input}")
        user_msg = {"role": "user", "content": user_input}
        self.messages.append(user_msg)

        response_parts: list[str] = []
        label.update("[bold yellow]Star:[/] ")

        try:
            async for token in self.gateway.chat([user_msg], self._graph_tid):
                response_parts.append(token)
                label.update(f"[bold yellow]Star:[/] {''.join(response_parts)}")
        except Exception as e:
            log.write(f"[bold red]Error:[/] {e}")

        full_response = "".join(response_parts)
        label.update("")
        if full_response:
            log.write(f"[bold yellow]Star:[/] {full_response}")
            self.messages.append({"role": "assistant", "content": full_response})

        if self.memory_manager:
            self.gateway.log_conversation(self.session_id, user_input, full_response)
            self._update_subtitle()

        inp.focus()


def main():
    StarApp().run()


if __name__ == "__main__":
    main()
