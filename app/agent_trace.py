
# app/agent_trace.py

from dataclasses import dataclass, field
from time import perf_counter


@dataclass
class AgentTrace:
    tool_calls: list[str] = field(default_factory=list)
    started_at: float = field(default_factory=perf_counter)

    def record_tool(self, name: str):
        self.tool_calls.append(name)

    def summary(self):
        return {
            "tool_calls": self.tool_calls,
            "tool_call_count": len(self.tool_calls),
            "latency_ms": round(
                (perf_counter() - self.started_at) * 1000,
                2,
            ),
        }
