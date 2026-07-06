from __future__ import annotations

from pathlib import Path

from cg.api import Observation, Option, OptionType, to_observation_class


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
    path = Path(__file__).with_name("deck.csv")
    try:
        deck = [int(line.strip()) for line in path.read_text().splitlines() if line.strip()]
    except OSError:
        deck = DEFAULT_DECK
    return deck if len(deck) == 60 else DEFAULT_DECK


DECK = _load_deck()


def _option_score(option: Option) -> tuple[int, int]:
    option_type = int(option.type)
    priority = {
        OptionType.ABILITY: 700,
        OptionType.EVOLVE: 650,
        OptionType.ATTACH: 620,
        OptionType.PLAY: 590,
        OptionType.ATTACK: 560,
        OptionType.YES: 120,
        OptionType.RETREAT: 40,
        OptionType.NO: -50,
        OptionType.END: -100,
    }.get(option_type, 0)

    if option.cardId is not None:
        priority += option.cardId % 17

    index = option.index if option.index is not None else 0
    return priority, -index


def choose_action(obs: Observation) -> list[int]:
    if obs.select is None:
        return DECK

    select = obs.select
    count = max(select.maxCount, select.minCount)
    if count <= 0 or not select.option:
        return []

    ranked = sorted(range(len(select.option)), key=lambda i: _option_score(select.option[i]), reverse=True)
    return ranked[: min(count, len(ranked))]


def agent(obs: dict) -> list[int]:
    return choose_action(to_observation_class(obs))

