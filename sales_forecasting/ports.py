"""Small structural interfaces. In Kotlin these would be single-method interfaces."""

from datetime import date
from decimal import Decimal
from typing import Protocol

type Pair = tuple[str, str]
type DailySale = tuple[str, str, date, int | None, int, Decimal | float]
type Models = list[dict]


class SalesSource(Protocol):
    """Return the daily rows. The pipeline validates them before fitting."""

    def __call__(self, first_day: date, expected_pairs: set[Pair]) -> list[DailySale]: ...


class ModelReader(Protocol):
    """The API may read forecasts. It never needs publication rights."""

    def __call__(self) -> Models: ...


class ModelPublisher(Protocol):
    """An older refresh must never overwrite a concurrent publication."""

    def current_version(self) -> str | None: ...
    def promote(self, path: str, content: bytes, previous_version: str | None) -> None: ...


class Predictor(Protocol):
    """One forecast for an existing model and a seven-day promotion mask."""

    def __call__(self, model: dict, override: list[int] | None = None) -> dict: ...


class Trainer(Protocol):
    def __call__(
        self, rows: list[DailySale], first_day: date, expected_pairs: set[Pair]
    ) -> Models: ...
