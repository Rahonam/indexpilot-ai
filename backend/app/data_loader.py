"""Offline JSON dataset loader for IndexPilot AI."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from app.models import CorporateActionEvent, IndexBasket, ReturnPoint

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


@lru_cache(maxsize=1)
def load_indices() -> dict[str, IndexBasket]:
    path = DATA_DIR / "indices.json"
    with path.open("r", encoding="utf-8") as f:
        raw = json.load(f)
    return {item["id"]: IndexBasket.model_validate(item) for item in raw["indices"]}


def get_index(index_id: str) -> IndexBasket:
    indices = load_indices()
    if index_id not in indices:
        raise KeyError(f"Unknown index_id: {index_id}")
    return indices[index_id].model_copy(deep=True)


@lru_cache(maxsize=1)
def load_corporate_actions() -> dict[str, CorporateActionEvent]:
    path = DATA_DIR / "corporate_actions.json"
    with path.open("r", encoding="utf-8") as f:
        raw = json.load(f)
    return {
        item["id"]: CorporateActionEvent.model_validate(item)
        for item in raw["corporate_actions"]
    }


def get_corporate_action(action_id: str) -> CorporateActionEvent:
    actions = load_corporate_actions()
    if action_id not in actions:
        raise KeyError(f"Unknown corporate_action_id: {action_id}")
    return actions[action_id].model_copy(deep=True)


@lru_cache(maxsize=1)
def load_returns_dataset() -> tuple[int, dict[str, list[ReturnPoint]]]:
    path = DATA_DIR / "returns_sample.json"
    with path.open("r", encoding="utf-8") as f:
        raw = json.load(f)
    periods_per_year = int(raw["periods_per_year"])
    series = {
        key: [ReturnPoint.model_validate(pt) for pt in points]
        for key, points in raw["series"].items()
    }
    return periods_per_year, series
