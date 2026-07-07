from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Iterable

from cg.api import (
    AreaType,
    Attack,
    Card,
    CardData,
    CardType,
    EnergyType,
    Observation,
    Option,
    OptionType,
    PlayerState,
    Pokemon,
    SelectContext,
    SelectData,
    all_attack,
    all_card_data,
)


WATER_ENERGY = 3
KYOGRE = 721
SNOVER = 722
MEGA_ABOMASNOW = 723
MEGA_SIGNAL = 1145
MAXIMUM_BELT = 1158
CYRANO = 1205
LILLIE = 1227
WAITRESS = 1235

HAMMER_LANCHE = 1046
FROST_BARRIER = 1047
RIPTIDE = 1042
SWIRLING_WAVES = 1043

CARD_BY_ID: dict[int, CardData] = {card.cardId: card for card in all_card_data()}
ATTACK_BY_ID: dict[int, Attack] = {attack.attackId: attack for attack in all_attack()}


@dataclass(frozen=True)
class Choice:
    index: int
    score: float


def choose_action(obs: Observation, deck: list[int]) -> list[int]:
    if obs.select is None:
        return deck

    select = obs.select
    if not select.option or select.maxCount <= 0:
        return []

    context = _context(select)
    if context == SelectContext.SETUP_ACTIVE_POKEMON:
        return _choose_ranked(obs, _score_setup_active, prefer_max=False)
    if context == SelectContext.SETUP_BENCH_POKEMON:
        return _choose_ranked(obs, _score_setup_bench, positive_only=True)
    if context in {SelectContext.TO_ACTIVE, SelectContext.SWITCH}:
        return _choose_ranked(obs, _score_to_active, prefer_max=False)
    if context == SelectContext.TO_BENCH:
        return _choose_ranked(obs, _score_setup_bench, positive_only=True)
    if context in {SelectContext.TO_HAND, SelectContext.LOOK}:
        return _choose_ranked(obs, _score_to_hand, positive_only=select.minCount == 0)
    if context in {
        SelectContext.DISCARD,
        SelectContext.DISCARD_CARD_OR_ATTACHED_CARD,
        SelectContext.DISCARD_TOOL_CARD,
    }:
        return _choose_lowest(obs, _score_keep_card)
    if context in {SelectContext.DISCARD_ENERGY, SelectContext.DISCARD_ENERGY_CARD}:
        return _choose_lowest(obs, lambda _obs, _option: 0.0)
    if context in {SelectContext.ATTACH_TO, SelectContext.ATTACH_FROM}:
        return _choose_ranked(obs, _score_attach_detail, positive_only=select.minCount == 0)
    if context in {SelectContext.ATTACK, SelectContext.MAIN}:
        return _choose_ranked(obs, _score_main_or_attack, prefer_max=False)
    if context == SelectContext.IS_FIRST:
        return _choose_yes_no(obs, yes=True)
    if context in {SelectContext.MULLIGAN, SelectContext.ACTIVATE, SelectContext.FIRST_EFFECT}:
        return _choose_yes_no(obs, yes=True)
    if context == SelectContext.COIN_HEAD:
        return _choose_yes_no(obs, yes=True)
    if context in {
        SelectContext.DRAW_COUNT,
        SelectContext.DAMAGE_COUNTER_COUNT,
        SelectContext.REMOVE_DAMAGE_COUNTER_COUNT,
    }:
        return _choose_number(obs, highest=True)

    return _choose_ranked(obs, _score_default, positive_only=select.minCount == 0)


def _choose_ranked(
    obs: Observation,
    scorer,
    *,
    prefer_max: bool = True,
    positive_only: bool = False,
) -> list[int]:
    select = obs.select
    assert select is not None

    choices = [Choice(i, scorer(obs, option)) for i, option in enumerate(select.option)]
    choices.sort(key=lambda choice: (choice.score, -choice.index), reverse=True)

    if positive_only:
        chosen = [choice.index for choice in choices if choice.score > 0][: select.maxCount]
        if len(chosen) >= select.minCount:
            return chosen

    count = select.maxCount if prefer_max else max(select.minCount, 1)
    count = min(max(count, select.minCount), select.maxCount, len(choices))
    return [choice.index for choice in choices[:count]]


def _choose_lowest(obs: Observation, scorer) -> list[int]:
    select = obs.select
    assert select is not None
    choices = [Choice(i, scorer(obs, option)) for i, option in enumerate(select.option)]
    choices.sort(key=lambda choice: (choice.score, choice.index))
    count = min(max(select.minCount, 1), select.maxCount, len(choices))
    return [choice.index for choice in choices[:count]]


def _choose_yes_no(obs: Observation, *, yes: bool) -> list[int]:
    select = obs.select
    assert select is not None
    wanted = OptionType.YES if yes else OptionType.NO
    for i, option in enumerate(select.option):
        if _option_type(option) == wanted:
            return [i]
    return _choose_ranked(obs, _score_default, prefer_max=False)


def _choose_number(obs: Observation, *, highest: bool) -> list[int]:
    select = obs.select
    assert select is not None
    best_i = 0
    best_number = None
    for i, option in enumerate(select.option):
        number = option.number if option.number is not None else 0
        if best_number is None or (number > best_number if highest else number < best_number):
            best_i = i
            best_number = number
    return [best_i]


def _score_main_or_attack(obs: Observation, option: Option) -> float:
    option_type = _option_type(option)
    if option_type == OptionType.ATTACK:
        return 520 + _score_attack(obs, option)
    if option_type == OptionType.EVOLVE:
        target = _target_pokemon(obs, option)
        return 760 + _pokemon_board_value(target) * 0.1
    if option_type == OptionType.ATTACH:
        return _score_attach(obs, option)
    if option_type == OptionType.PLAY:
        return _score_play(obs, option)
    if option_type == OptionType.ABILITY:
        return 690 + _source_card_value(obs, option) * 0.05
    if option_type == OptionType.RETREAT:
        return _score_retreat(obs)
    if option_type == OptionType.END:
        return -100
    return _score_default(obs, option)


def _score_play(obs: Observation, option: Option) -> float:
    card_id = _source_card_id(obs, option)
    state = obs.current
    me = _me(obs)
    hand_count = me.handCount if me else 0
    prizes_left = len(me.prize) if me else 6
    bench_space = (me.benchMax - len(me.bench)) if me else 0

    if card_id == WAITRESS:
        return 740 if not (state and state.energyAttached) else 570
    if card_id in {MEGA_SIGNAL, CYRANO}:
        return 735 if _needs_mega(obs) else 520
    if card_id == LILLIE:
        if hand_count <= 4 or prizes_left == 6:
            return 710
        return 430
    if card_id == SNOVER:
        return 665 if bench_space > 0 else 50
    if card_id == KYOGRE:
        return 610 if bench_space > 0 else 40
    if card_id == MAXIMUM_BELT:
        return 500

    card = CARD_BY_ID.get(card_id or -1)
    if card is None:
        return 300
    if _card_type(card) == CardType.ITEM:
        return 610
    if _card_type(card) == CardType.SUPPORTER:
        return 560
    if _card_type(card) == CardType.POKEMON:
        return 580 if bench_space > 0 else 40
    return 400


def _score_attach(obs: Observation, option: Option) -> float:
    source_id = _source_card_id(obs, option)
    target = _target_pokemon(obs, option)
    if target is None:
        return 300

    if source_id == WATER_ENERGY:
        need = _water_energy_need(target)
        active_bonus = 80 if _is_active_target(option) else 0
        return 650 + _pokemon_board_value(target) * 0.2 + need * 90 + active_bonus
    if source_id == MAXIMUM_BELT:
        return 670 if target.id in {MEGA_ABOMASNOW, KYOGRE} else 350

    return 520 + _pokemon_board_value(target) * 0.1


def _score_attach_detail(obs: Observation, option: Option) -> float:
    card_id = _source_card_id(obs, option)
    target = _target_pokemon(obs, option)
    if target is not None:
        if card_id == WATER_ENERGY:
            return 100 + _pokemon_board_value(target) + _water_energy_need(target) * 80
        return _pokemon_board_value(target)
    if card_id == WATER_ENERGY:
        return 500
    return _card_plan_value(obs, card_id)


def _score_attack(obs: Observation, option: Option) -> float:
    attack_id = option.attackId
    attack = ATTACK_BY_ID.get(attack_id or -1)
    if attack is None:
        return 0

    damage = float(attack.damage)
    if attack_id == RIPTIDE:
        damage = 20.0 * _discard_water_count(obs)
    elif attack_id == HAMMER_LANCHE:
        damage = _expected_hammer_lanche_damage(obs)
    elif attack_id == FROST_BARRIER:
        damage = 220.0
    elif attack_id == SWIRLING_WAVES:
        damage = 120.0

    opp_active = _opponent_active(obs)
    if opp_active is not None:
        if _active_has_maximum_belt(obs) and _is_ex(opp_active.id):
            damage += 50
        if damage >= opp_active.hp:
            damage += 900 + 200 * _prize_value(opp_active.id)

    return damage


def _score_retreat(obs: Observation) -> float:
    me = _me(obs)
    if me is None or not me.active or not me.bench:
        return -50
    active = me.active[0]
    if active is None:
        return -50
    best_bench = max(_pokemon_board_value(pokemon) for pokemon in me.bench)
    active_value = _pokemon_board_value(active)
    if best_bench > active_value + 180:
        return 650
    if active.hp <= max(30, active.maxHp * 0.25) and best_bench > active_value:
        return 620
    return 30


def _score_setup_active(obs: Observation, option: Option) -> float:
    card_id = _source_card_id(obs, option)
    if card_id == KYOGRE:
        return 1000
    if card_id == SNOVER:
        return 820
    return _card_plan_value(obs, card_id)


def _score_setup_bench(obs: Observation, option: Option) -> float:
    card_id = _source_card_id(obs, option)
    if card_id == SNOVER:
        return 950
    if card_id == KYOGRE:
        return 780
    card = CARD_BY_ID.get(card_id or -1)
    if card is not None and _card_type(card) == CardType.POKEMON and card.basic:
        return 500 + card.hp
    return -100


def _score_to_active(obs: Observation, option: Option) -> float:
    pokemon = _target_pokemon(obs, option)
    if pokemon is None:
        card_id = _source_card_id(obs, option)
        return _card_plan_value(obs, card_id)
    return _pokemon_board_value(pokemon) + _ready_attack_bonus(pokemon)


def _score_to_hand(obs: Observation, option: Option) -> float:
    card_id = _source_card_id(obs, option)
    return _card_plan_value(obs, card_id)


def _score_keep_card(obs: Observation, option: Option) -> float:
    card_id = _source_card_id(obs, option)
    if card_id == WATER_ENERGY:
        return 10
    if card_id == LILLIE and _hand_has(obs, LILLIE, at_least=2):
        return 25
    if card_id == WAITRESS and _hand_has(obs, WAITRESS, at_least=2):
        return 35
    return _card_plan_value(obs, card_id)


def _score_default(obs: Observation, option: Option) -> float:
    option_type = _option_type(option)
    if option_type == OptionType.YES:
        return 100
    if option_type == OptionType.NO:
        return 10
    if option_type == OptionType.NUMBER:
        return float(option.number or 0)
    if option_type == OptionType.ATTACK:
        return _score_attack(obs, option)
    if option_type in {OptionType.CARD, OptionType.PLAY, OptionType.ATTACH, OptionType.EVOLVE}:
        return _card_plan_value(obs, _source_card_id(obs, option))
    if option_type == OptionType.END:
        return -100
    return 0


def _card_plan_value(obs: Observation, card_id: int | None) -> float:
    if card_id is None:
        return 0
    if card_id == MEGA_ABOMASNOW:
        return 1000 if _has_snover_in_play(obs) else 760
    if card_id == SNOVER:
        return 900 if not _has_snover_in_play(obs) else 620
    if card_id == WATER_ENERGY:
        return 720 if _needs_energy(obs) else 260
    if card_id == WAITRESS:
        return 690
    if card_id == LILLIE:
        me = _me(obs)
        return 680 if me and me.handCount <= 4 else 500
    if card_id in {MEGA_SIGNAL, CYRANO}:
        return 650 if _needs_mega(obs) else 420
    if card_id == KYOGRE:
        return 610
    if card_id == MAXIMUM_BELT:
        return 560

    card = CARD_BY_ID.get(card_id)
    if card is None:
        return 0
    card_type = _card_type(card)
    if card_type == CardType.POKEMON:
        return 400 + card.hp
    if card_type == CardType.ITEM:
        return 450
    if card_type == CardType.SUPPORTER:
        return 420
    if card_type == CardType.TOOL:
        return 350
    if card_type in {CardType.BASIC_ENERGY, CardType.SPECIAL_ENERGY}:
        return 250
    return 200


def _pokemon_board_value(pokemon: Pokemon | None) -> float:
    if pokemon is None:
        return 0
    card = CARD_BY_ID.get(pokemon.id)
    base = pokemon.hp + 45 * len(pokemon.energies)
    if pokemon.id == MEGA_ABOMASNOW:
        base += 420
    elif pokemon.id == KYOGRE:
        base += 260
    elif pokemon.id == SNOVER:
        base += 160
    elif card is not None:
        if card.megaEx:
            base += 360
        elif card.ex:
            base += 240
        elif card.basic:
            base += 80
    return base


def _ready_attack_bonus(pokemon: Pokemon) -> float:
    if pokemon.id == MEGA_ABOMASNOW and _water_energy_count(pokemon) >= 2:
        return 500
    if pokemon.id == KYOGRE and _water_energy_count(pokemon) >= 1:
        return 260
    if pokemon.id == SNOVER and _water_energy_count(pokemon) >= 1:
        return 120
    return 0


def _water_energy_need(pokemon: Pokemon) -> int:
    water = _water_energy_count(pokemon)
    if pokemon.id == MEGA_ABOMASNOW:
        return max(0, 3 - water)
    if pokemon.id == KYOGRE:
        return max(0, 3 - water)
    if pokemon.id == SNOVER:
        return max(0, 2 - water)
    return 1 if water == 0 else 0


def _water_energy_count(pokemon: Pokemon) -> int:
    return sum(1 for energy in pokemon.energies if int(energy) in {int(EnergyType.WATER), int(EnergyType.RAINBOW)})


def _discard_water_count(obs: Observation) -> int:
    me = _me(obs)
    if me is None:
        return 0
    return sum(1 for card in me.discard if card.id == WATER_ENERGY)


def _expected_hammer_lanche_damage(obs: Observation) -> float:
    me = _me(obs)
    if me is None or me.deckCount <= 0:
        return 0
    remaining_water = max(0, _deck_card_count(WATER_ENERGY) - _known_card_count(obs, WATER_ENERGY))
    cards_to_discard = min(6, me.deckCount)
    expected_water = cards_to_discard * remaining_water / max(1, me.deckCount)
    return 100.0 * expected_water


def _known_card_count(obs: Observation, card_id: int) -> int:
    me = _me(obs)
    if me is None:
        return 0
    count = 0
    count += _count_cards(me.hand or [], card_id)
    count += _count_cards(me.discard, card_id)
    count += _count_cards((card for card in me.prize if card is not None), card_id)
    count += _count_cards(_cards_on_board(me), card_id)
    return count


def _cards_on_board(player: PlayerState) -> Iterable[Card]:
    for pokemon in [*(p for p in player.active if p is not None), *player.bench]:
        yield Card(pokemon.id, pokemon.serial, 0)
        yield from pokemon.energyCards
        yield from pokemon.tools
        yield from pokemon.preEvolution


def _count_cards(cards: Iterable[Card], card_id: int) -> int:
    return sum(1 for card in cards if card.id == card_id)


def _deck_card_count(card_id: int) -> int:
    # The submitted sample deck is fixed in main.py/deck.csv. This fallback keeps
    # policy.py self-contained if imported before main.DECK is available.
    sample_counts = {
        WATER_ENERGY: 35,
        KYOGRE: 2,
        SNOVER: 4,
        MEGA_ABOMASNOW: 4,
        MEGA_SIGNAL: 4,
        MAXIMUM_BELT: 1,
        CYRANO: 2,
        LILLIE: 4,
        WAITRESS: 4,
    }
    return sample_counts.get(card_id, 0)


def _needs_mega(obs: Observation) -> bool:
    me = _me(obs)
    if me is None:
        return True
    has_mega_in_hand = _hand_has(obs, MEGA_ABOMASNOW)
    has_mega_in_play = any(pokemon.id == MEGA_ABOMASNOW for pokemon in _all_my_pokemon(me))
    return _has_snover_in_play(obs) and not (has_mega_in_hand or has_mega_in_play)


def _needs_energy(obs: Observation) -> bool:
    me = _me(obs)
    if me is None:
        return True
    return any(_water_energy_need(pokemon) > 0 for pokemon in _all_my_pokemon(me))


def _has_snover_in_play(obs: Observation) -> bool:
    me = _me(obs)
    if me is None:
        return False
    return any(pokemon.id == SNOVER for pokemon in _all_my_pokemon(me))


def _hand_has(obs: Observation, card_id: int, *, at_least: int = 1) -> bool:
    me = _me(obs)
    if me is None or me.hand is None:
        return False
    return Counter(card.id for card in me.hand)[card_id] >= at_least


def _all_my_pokemon(player: PlayerState) -> list[Pokemon]:
    return [*(p for p in player.active if p is not None), *player.bench]


def _active_has_maximum_belt(obs: Observation) -> bool:
    me = _me(obs)
    if me is None or not me.active or me.active[0] is None:
        return False
    return any(tool.id == MAXIMUM_BELT for tool in me.active[0].tools)


def _opponent_active(obs: Observation) -> Pokemon | None:
    state = obs.current
    if state is None:
        return None
    opponent = state.players[1 - state.yourIndex]
    if not opponent.active:
        return None
    return opponent.active[0]


def _is_ex(card_id: int) -> bool:
    card = CARD_BY_ID.get(card_id)
    return bool(card and (card.ex or card.megaEx))


def _prize_value(card_id: int) -> int:
    card = CARD_BY_ID.get(card_id)
    if card is None:
        return 1
    if card.megaEx:
        return 3
    if card.ex:
        return 2
    return 1


def _me(obs: Observation) -> PlayerState | None:
    state = obs.current
    if state is None:
        return None
    return state.players[state.yourIndex]


def _source_card_value(obs: Observation, option: Option) -> float:
    return _card_plan_value(obs, _source_card_id(obs, option))


def _source_card_id(obs: Observation, option: Option) -> int | None:
    if option.cardId is not None:
        return option.cardId

    option_type = _option_type(option)
    state = obs.current
    select = obs.select
    if state is None:
        return None

    if option_type == OptionType.PLAY and option.index is not None:
        me = state.players[state.yourIndex]
        if me.hand is not None and 0 <= option.index < len(me.hand):
            return me.hand[option.index].id

    area = option.area
    index = option.index
    player_index = option.playerIndex
    if area is None:
        return None
    if player_index is None:
        player_index = state.yourIndex
    return _card_id_at(obs, area, index, player_index, select)


def _target_pokemon(obs: Observation, option: Option) -> Pokemon | None:
    state = obs.current
    if state is None:
        return None

    area = option.inPlayArea if option.inPlayArea is not None else option.area
    index = option.inPlayIndex if option.inPlayIndex is not None else option.index
    player_index = option.playerIndex if option.playerIndex is not None else state.yourIndex
    if area is None or index is None:
        return None

    try:
        area_type = AreaType(area)
    except ValueError:
        return None

    player = state.players[player_index]
    if area_type == AreaType.ACTIVE:
        if player.active and player.active[0] is not None:
            return player.active[0]
    elif area_type == AreaType.BENCH and 0 <= index < len(player.bench):
        return player.bench[index]
    return None


def _card_id_at(
    obs: Observation,
    area: int,
    index: int | None,
    player_index: int,
    select: SelectData | None,
) -> int | None:
    if index is None:
        return None

    state = obs.current
    if state is None:
        return None

    try:
        area_type = AreaType(area)
    except ValueError:
        return None

    player = state.players[player_index]
    if area_type == AreaType.HAND and player.hand is not None and 0 <= index < len(player.hand):
        return player.hand[index].id
    if area_type == AreaType.DECK and select is not None and select.deck is not None and 0 <= index < len(select.deck):
        return select.deck[index].id
    if area_type == AreaType.DISCARD and 0 <= index < len(player.discard):
        return player.discard[index].id
    if area_type == AreaType.PRIZE and 0 <= index < len(player.prize) and player.prize[index] is not None:
        return player.prize[index].id
    if area_type == AreaType.ACTIVE and player.active and player.active[0] is not None:
        return player.active[0].id
    if area_type == AreaType.BENCH and 0 <= index < len(player.bench):
        return player.bench[index].id
    if area_type == AreaType.STADIUM and state.stadium and 0 <= index < len(state.stadium):
        return state.stadium[index].id
    if area_type == AreaType.LOOKING and state.looking is not None and 0 <= index < len(state.looking):
        card = state.looking[index]
        return card.id if card is not None else None
    return None


def _is_active_target(option: Option) -> bool:
    area = option.inPlayArea if option.inPlayArea is not None else option.area
    if area is None:
        return False
    try:
        return AreaType(area) == AreaType.ACTIVE
    except ValueError:
        return False


def _option_type(option: Option) -> OptionType:
    return OptionType(int(option.type))


def _context(select: SelectData) -> SelectContext:
    return SelectContext(int(select.context))


def _card_type(card: CardData) -> CardType:
    return CardType(int(card.cardType))
