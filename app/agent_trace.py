
from dataclasses import dataclass, field
from time import perf_counter
from typing import Any

from app.tool_result import ToolResult


@dataclass
class AgentTrace:

    tool_calls: list[str] = field(
        default_factory=list
    )

    tool_results: list[dict[str, Any]] = field(
        default_factory=list
    )

    started_at: float = field(
        default_factory=perf_counter
    )

    def record_tool(self, name: str):
        self.tool_calls.append(name)

    def record_result(self, result: ToolResult):
        self.tool_results.append({
            "tool_name": result.tool_name,
            "status": result.status,
            "latency_ms": result.latency_ms,
            "source_count": len(result.source_ids),
            "error": result.error,
        })

    def summary(self):

        return {
            "tool_calls": self.tool_calls,

            "tool_call_count": len(
                self.tool_calls
            ),

            "tool_results": self.tool_results,

            "successful_tool_calls": sum(
                result["status"] == "success"
                for result in self.tool_results
            ),

            "failed_tool_calls": sum(
                result["status"] == "error"
                for result in self.tool_results
            ),

            "latency_ms": round(
                (perf_counter() - self.started_at)
                * 1000,
                2,
            ),
        }
