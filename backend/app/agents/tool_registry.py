from collections.abc import Awaitable, Callable
from enum import StrEnum
from inspect import getdoc

from app.agents.child_tools import list_children, resolve_child


class AgentTool(StrEnum):
    LIST_CHILDREN = "list_children"
    RESOLVE_CHILD = "resolve_child"


TOOLS: dict[AgentTool, Callable[..., Awaitable[object]]] = {
    AgentTool.LIST_CHILDREN: list_children,
    AgentTool.RESOLVE_CHILD: resolve_child,
}


def tool_catalog(tools: list[AgentTool] | None = None) -> str:
    selected = TOOLS if tools is None else tools
    return "\n\n".join(f"{name}:\n{getdoc(TOOLS[name])}" for name in selected)
