
from dataclasses import dataclass, field


@dataclass
class InvestigationState:
    question: str

    searches: list[str] = field(
        default_factory=list
    )

    source_ids: set[str] = field(
        default_factory=set
    )

    tool_calls: int = 0
    max_tool_calls: int = 5

    status: str = "investigating"

    def can_call_tool(self) -> bool:
        return self.tool_calls < self.max_tool_calls

    def record_tool_call(self):
        if not self.can_call_tool():
            raise RuntimeError(
                "Tool-call budget exhausted"
            )

        self.tool_calls += 1

    def record_search(
        self,
        query: str,
        chunks: list[dict],
    ):
        self.searches.append(query)

        for chunk in chunks:
            self.source_ids.add(
                chunk["source_id"]
            )

    def has_searched(self, query: str) -> bool:
        return query.strip().lower() in {
            item.strip().lower()
            for item in self.searches
        }
