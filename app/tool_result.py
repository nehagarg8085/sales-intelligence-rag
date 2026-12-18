from dataclasses import dataclass, field, asdict
from typing import Any, Literal


@dataclass
class ToolResult:

    tool_name: str
    status: Literal["success", "error"]

    data: Any = None

    source_ids: list[str] = field(
        default_factory=list
    )

    error: str | None = None
    latency_ms: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)