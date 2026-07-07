from __future__ import annotations

from pathlib import Path

from cg.api import to_observation_class
from policy import choose_action


DEFAULT_DECK = [
    1158,
    721,
    721,
    722,
    722,
    722,
    722,
    723,
    723,
    723,
    723,
    1145,
    1145,
    1145,
    1145,
    1205,
    1205,
    1227,
    1227,
    1227,
    1227,
    1235,
    1235,
    1235,
    1235,
    3,
    3,
    3,
    3,
    3,
    3,
    3,
    3,
    3,
    3,
    3,
    3,
    3,
    3,
    3,
    3,
    3,
    3,
    3,
    3,
    3,
    3,
    3,
    3,
    3,
    3,
    3,
    3,
    3,
    3,
    3,
    3,
    3,
    3,
]


def _load_deck() -> list[int]:
    for path in (Path("deck.csv"), Path("/kaggle_simulations/agent/deck.csv")):
        try:
            deck = [int(line.strip()) for line in path.read_text().splitlines() if line.strip()]
        except OSError:
            continue
        if len(deck) == 60:
            return deck
    return DEFAULT_DECK


DECK = _load_deck()


def agent(obs: dict) -> list[int]:
    return choose_action(to_observation_class(obs), DECK)
