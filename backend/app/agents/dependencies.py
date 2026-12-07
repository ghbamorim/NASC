from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession


@dataclass
class AgentDependencies:
    db: AsyncSession
    user_id: UUID
    tool_results: dict[str, Any] = field(default_factory=dict)

    def record_tool_result(self, name: str, result: Any) -> None:
        self.tool_results[name] = result

    def get_tool_result(self, name: str) -> Any:
        return self.tool_results.get(name)

    def was_tool_executed(self, name: str) -> bool:
        return name in self.tool_results
