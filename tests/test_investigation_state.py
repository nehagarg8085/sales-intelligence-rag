from sales_forecasting.investigation_state import InvestigationState


def test_initial_state():
    state = InvestigationState(question="Camera complaints")

    assert state.tool_calls == 0
    assert state.searches == []
    assert state.status == "investigating"


def test_record_search():
    state = InvestigationState(question="Camera complaints")

    state.record_search(
        "Phone Pro camera",
        [
            {"source_id": "chunk-001"},
            {"source_id": "chunk-002"},
        ],
    )

    assert state.tool_calls == 1
    assert len(state.source_ids) == 2


def test_duplicate_search_detection():
    state = InvestigationState(question="Camera complaints")

    state.record_search("Phone Pro camera", [])

    assert state.has_searched("  phone pro CAMERA  ")
    assert not state.has_searched("Phone Pro battery")
