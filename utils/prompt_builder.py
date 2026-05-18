"""动态 System Prompt 组装器.

将 [SOUL] + [IDENTITY] + [AGENTS] + [USER] + [Tools] + [Memories] 拼接为最终的 System Prompt.
"""

from pathlib import Path


class PromptBuilder:
    def __init__(self, workspace_dir: str = "workspace"):
        self.workspace_dir = Path(workspace_dir)

    def build_system_prompt(
        self,
        tools_description: str = "",
        memories: str = "",
    ) -> str:
        """组装最终的 System Prompt. 每次都从磁盘实时读取 workspace/*.md."""
        parts = []

        # 1. 灵魂配置（实时从磁盘读取）
        soul = self._read_md("SOUL.md")
        if soul:
            parts.append(soul)

        identity = self._read_md("IDENTITY.md")
        if identity:
            parts.append(identity)

        agents = self._read_md("AGENTS.md")
        if agents:
            parts.append(agents)

        user = self._read_md("USER.md")
        if user:
            parts.append(user)

        # 2. 可用工具
        if tools_description:
            parts.append(f"## 可用工具\n\n{tools_description}")

        # 3. 相关记忆
        if memories:
            parts.append(f"## 相关记忆\n\n{memories}")

        return "\n\n---\n\n".join(parts)

    def _read_md(self, filename: str) -> str:
        filepath = self.workspace_dir / filename
        if filepath.exists():
            return filepath.read_text(encoding="utf-8").strip()
        return ""
