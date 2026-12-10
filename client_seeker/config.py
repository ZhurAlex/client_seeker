"""User preferences: what a resume does not say (rates, stop words, weights).

Filled in by hand in `data/preferences.toml`. TOML is read by the standard
`tomllib`, so no extra dependency. Pydantic validates the file on load, so a
typo in a weight fails with a clear message instead of a wrong score.
"""

import tomllib
from pathlib import Path

from pydantic import BaseModel, Field

from client_seeker.models import PostingType, WorkFormat

PREFERENCES_PATH = Path("data/preferences.toml")


class MinRate(BaseModel):
    """Minimum acceptable rate in USD; `None` means "no minimum"."""

    hour: float | None = Field(default=None, ge=0)
    month: float | None = Field(default=None, ge=0)


class SeniorityWeights(BaseModel):
    """Points by how the posting's level relates to the profile's level."""

    match: int
    one_up: int
    unknown: int


class Weights(BaseModel):
    """Points per scoring criterion (see SPEC section 6)."""

    type: dict[PostingType, int]
    work_format: dict[WorkFormat, int]
    flexible_schedule: int
    frameworks: int
    rate: int
    seniority: SeniorityWeights


class Preferences(BaseModel):
    top_n: int = Field(default=10, ge=1)
    stop_words: list[str] = []
    min_rate: MinRate = MinRate()
    weights: Weights


def load_preferences(path: Path = PREFERENCES_PATH) -> Preferences:
    with path.open("rb") as file:
        return Preferences.model_validate(tomllib.load(file))
