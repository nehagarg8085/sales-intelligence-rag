
# app/investigation_state.py

from dataclasses import dataclass, field


@dataclass
class InvestigationState:
    question: str
    searches: list[str] = field(default_factory=list)
    source_ids: set[str] = field(default_factory=set)
    tool_calls: int = 0
    status: str = "investigating"

    def record_search(self, query: str, chunks: list[dict]):
        self.searches.append(query)
        self.tool_calls += 1

        for chunk in chunks:
            self.source_ids.add(chunk["source_id"])

    def has_searched(self, query: str) -> bool:
        return query.strip().lower() in {
            item.strip().lower()
            for item in self.searches
        }
