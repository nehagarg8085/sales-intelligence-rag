import logging
from time import perf_counter
from typing import Any

from app.agent_tools import search_feedback
from app.sql_tools import get_complaint_counts
from app.tool_result import ToolResult


logger = logging.getLogger(__name__)


def execute_tool(
    tool_name: str,
    arguments: dict[str, Any],
) -> ToolResult:

    start = perf_counter()

    def elapsed_ms() -> float:
        return round(
            (perf_counter() - start) * 1000, 2
        )

    try:

        if tool_name == "search_feedback":

            query = arguments.get("query")

            # Validate arguments
            if (
                set(arguments) != {"query"}
                or not isinstance(query, str)
                or len(query.strip()) < 3
            ):
                return ToolResult(
                    tool_name=tool_name,
                    status="error",
                    error="Invalid search query",
                    latency_ms=elapsed_ms(),
                )

            # Execute tool
            data = search_feedback(query.strip())

            source_ids = [
                chunk["source_id"]
                for chunk in data
            ]

        elif tool_name == "get_complaint_counts":

            # Validate arguments
            if arguments:
                return ToolResult(
                    tool_name=tool_name,
                    status="error",
                    error="Unexpected SQL tool arguments",
                    latency_ms=elapsed_ms(),
                )

            # Execute tool
            data = get_complaint_counts()
            source_ids = []

        else:

            return ToolResult(
                tool_name=tool_name,
                status="error",
                error="Unknown tool",
                latency_ms=elapsed_ms(),
            )

        # Common success response
        return ToolResult(
            tool_name=tool_name,
            status="success",
            data=data,
            source_ids=source_ids,
            latency_ms=elapsed_ms(),
        )

    except Exception as error:

        logger.error(
            "Tool execution failed: tool=%s error_type=%s",
            tool_name,
            type(error).__name__,
        )

        # Common failure response
        return ToolResult(
            tool_name=tool_name,
            status="error",
            error=f"{tool_name} execution failed",
            latency_ms=elapsed_ms(),
        )