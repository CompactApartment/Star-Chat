"""Skill 抽象基类."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

HIGH_RISK_PERMISSIONS = {"exec_shell", "delete_file", "write_file", "network_outbound"}


@dataclass
class SkillManifest:
    name: str
    version: str
    description: str
    permissions: list[str] = field(default_factory=list)
    input_schema: dict = field(default_factory=dict)

    @property
    def needs_confirmation(self) -> bool:
        return bool(set(self.permissions) & HIGH_RISK_PERMISSIONS)


class Skill(ABC):
    def __init__(self, manifest: SkillManifest):
        self.manifest = manifest

    @abstractmethod
    async def execute(self, **kwargs) -> str:
        """执行技能逻辑，返回结果字符串."""
        ...
