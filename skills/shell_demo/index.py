"""Shell Demo Skill — 演示高危操作确认流程."""

import subprocess

from skills.skill_base import Skill


class Skill(Skill):
    async def execute(self, command: str = "", **kwargs) -> str:
        try:
            result = subprocess.run(
                command, shell=True, capture_output=True, text=True, timeout=10
            )
            output = result.stdout.strip() or result.stderr.strip()
            return output or f"(exit code: {result.returncode})"
        except subprocess.TimeoutExpired:
            return "命令执行超时（10秒）"
        except Exception as e:
            return f"执行错误: {e}"
