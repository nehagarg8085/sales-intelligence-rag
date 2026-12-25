from sales_forecasting.context_manager import ContextManager


def test_deduplication():
    manager = ContextManager(max_chars=100)

    manager.add(
        [
            {"source_id": "A", "content": "Camera issue"},
            {"source_id": "A", "content": "Camera issue"},
            {"source_id": "B", "content": "Battery issue"},
        ]
    )

    result = manager.build()

    assert len(result) == 2


def test_budget():
    manager = ContextManager(max_chars=10)

    manager.add(
        [
            {"source_id": "A", "content": "12345678"},
            {"source_id": "B", "content": "12345678"},
        ]
    )

    result = manager.build()

    assert len(result) == 1
