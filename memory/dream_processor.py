"""Dream Processor — 后台任务：读取每日日志，调用 LLM 提炼关键信息，沉淀到 MEMORY.md."""

from datetime import datetime, date

from llm_client import LLMClient
from memory.manager import MemoryManager


DREAM_SYSTEM_PROMPT = """你是记忆提炼器。从对话日志中提取值得长期记住的关键信息。
只提取以下内容：
- 用户明确表达的偏好、习惯、喜好
- 重要的项目决策、约定、规范
- 值得跨会话记住的事实信息

忽略：
- 闲聊内容
- 一次性的简单问答
- 计算、查询等无长期价值的内容

如果没有值得记住的信息，回复"无"。

请以简洁的要点形式输出，每条一行。"""


class DreamProcessor:
    def __init__(self, memory_manager: MemoryManager, llm_client: LLMClient):
        self.memory = memory_manager
        self.llm = llm_client

    async def dream(self, target_date: date | None = None) -> str:
        """执行梦境提炼：读取指定日期的日志，LLM 提取关键信息，写入 MEMORY.md + ChromaDB."""
        if target_date is None:
            target_date = datetime.now().date()

        date_str = target_date.strftime("%Y-%m-%d")
        logs = self.memory.read_logs(date_str)

        if not logs:
            return f"📭 {date_str} 没有对话日志，梦境跳过。"

        if len(logs) < 50:
            return f"📭 {date_str} 日志内容太少，梦境跳过。"

        messages = [
            {"role": "system", "content": DREAM_SYSTEM_PROMPT},
            {"role": "user", "content": f"请从以下 {date_str} 的对话日志中提取关键信息：\n\n{logs}"},
        ]

        try:
            response = await self.llm.chat_with_tools(messages, [])
            extracted = response.content.strip() if response.content else ""
        except Exception as e:
            return f"❌ 梦境提炼失败（LLM 调用出错）: {e}"

        if not extracted or extracted == "无":
            return f"💤 {date_str} 梦境完成：没有需要长期记住的新信息。"

        # 追加到 MEMORY.md
        dream_date = datetime.now()
        with open(self.memory.memory_md, "a", encoding="utf-8") as f:
            f.write(f"\n\n## {date_str} (提炼于 {dream_date.strftime('%Y-%m-%d %H:%M')})\n")
            f.write(extracted)

        # 每条要点分别 embed 为常青记忆
        lines = [l.strip("- ").strip() for l in extracted.split("\n") if l.strip().startswith("-")]
        if not lines:
            lines = [extracted]

        for line in lines:
            if len(line) > 10:
                self.memory.add_evergreen(line, date=dream_date)

        return f"🌙 {date_str} 梦境完成：从对话中提炼了 {len(lines)} 条记忆，已存入 MEMORY.md。"
