"""Skill Registry — 动态工具注册中心：扫描 skills/ 目录，加载有效 Skill，支持热重载."""

import importlib.util
import json
from pathlib import Path

from skills.skill_base import Skill, SkillManifest


class SkillRegistry:
    def __init__(self, skills_dir: str = "skills"):
        self.skills_dir = Path(skills_dir)
        self.skills: dict[str, Skill] = {}

    def scan_skills(self) -> list[str]:
        self.skills.clear()
        loaded = []

        for item in self.skills_dir.iterdir():
            if not item.is_dir():
                continue

            manifest_path = item / "manifest.json"
            index_path = item / "index.py"

            if not manifest_path.exists() or not index_path.exists():
                continue

            try:
                manifest_data = json.loads(manifest_path.read_text(encoding="utf-8"))
                manifest = SkillManifest(
                    name=manifest_data["name"],
                    version=manifest_data.get("version", "0.1.0"),
                    description=manifest_data.get("description", ""),
                    permissions=manifest_data.get("permissions", []),
                    input_schema=manifest_data.get("inputSchema", {}),
                )

                spec = importlib.util.spec_from_file_location(
                    f"skills.{item.name}", str(index_path)
                )
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)

                skill_cls = getattr(module, "Skill", None)
                if skill_cls is None:
                    continue

                skill_instance = skill_cls(manifest)
                self.skills[manifest.name] = skill_instance
                loaded.append(manifest.name)

            except Exception as e:
                print(f"[SkillRegistry] 加载 {item.name} 失败: {e}")

        return loaded

    def hot_reload(self, skill_name: str) -> bool:
        skill_dir = self.skills_dir / skill_name
        if not skill_dir.is_dir():
            return False
        try:
            self.skills.pop(skill_name, None)
            manifest_path = skill_dir / "manifest.json"
            index_path = skill_dir / "index.py"
            manifest_data = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest = SkillManifest(
                name=manifest_data["name"],
                version=manifest_data.get("version", "0.1.0"),
                description=manifest_data.get("description", ""),
                permissions=manifest_data.get("permissions", []),
                input_schema=manifest_data.get("inputSchema", {}),
            )
            spec = importlib.util.spec_from_file_location(
                f"skills.{skill_name}", str(index_path)
            )
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            skill_cls = getattr(module, "Skill", None)
            if skill_cls is None:
                return False
            self.skills[manifest.name] = skill_cls(manifest)
            return True
        except Exception:
            return False

    def get(self, name: str) -> Skill | None:
        return self.skills.get(name)

    def get_openai_tools(self) -> list[dict]:
        tools = []
        for skill in self.skills.values():
            m = skill.manifest
            tool = {
                "type": "function",
                "function": {
                    "name": m.name,
                    "description": m.description,
                    "parameters": m.input_schema,
                },
            }
            tools.append(tool)
        return tools

    def get_tools_prompt(self) -> str:
        lines = []
        for skill in self.skills.values():
            m = skill.manifest
            lines.append(f"- **{m.name}**: {m.description}")
        return "\n".join(lines)
