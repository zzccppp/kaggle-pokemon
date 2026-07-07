# PTCG Simulation Environment API Guide

这份文档说明本项目里 Kaggle `cabt` 环境、官方 `cg` SDK、agent 的 `obs/action` 协议分别代表什么，以及开发策略时应该怎么读状态、选动作、调试和搜索。

对应代码位置：

- `main.py`: Kaggle 提交入口，必须提供 `agent(obs: dict) -> list[int]`
- `cg/api.py`: 官方 Python dataclass 和搜索 API
- `cg/game.py`: 单局 battle 的低层封装
- `cg/sim.py`: `ctypes` 绑定 native engine
- `tools/smoke_test.py`: 本地通过 `kaggle_environments.make("cabt")` 跑完整 episode

## 1. 三层概念

这个项目里容易混淆的东西有三层。

### Kaggle Environment

`kaggle_environments.make("cabt")` 创建的是 Kaggle 包装层。它负责：

- 调用两个 agent。
- 维护 episode step。
- 把每一步的 observation 传给当前需要行动的 agent。
- 校验 agent 返回的 action 是否符合环境接口。
- 给出最终 reward/status。
- 生成 HTML replay。

典型本地运行方式：

```python
from kaggle_environments import make
import main

env = make("cabt")
env.run([main.agent, "random"])

print(env.done)
print([(state.status, state.reward) for state in env.state])
html = env.render(mode="html")
```

`env.steps` 是所有 step 的历史。每个 step 里有两个 player state。常用字段：

- `state.observation`: 该 player 在该 step 收到的 observation dict。
- `state.action`: 该 player 在该 step 返回的 action。
- `state.status`: `ACTIVE`, `INACTIVE`, `DONE`, `ERROR`, `INVALID`, `TIMEOUT` 等。
- `state.reward`: 结束后通常是 `1`, `0`, `-1`。

### cabt Engine

`cg/` 目录里的 native library 是真正执行宝可梦 TCG 规则的引擎。Python 层通过 `ctypes` 调它：

- `cg/game.py::battle_start(deck0, deck1)`: 开始一局。
- `cg/game.py::battle_select(select_list)`: 对当前 selection 提交选择。
- `cg/game.py::battle_finish()`: 释放内存。
- `cg/game.py::visualize_data()`: 取 replay 可视化数据。

Kaggle wrapper 内部也是按这个逻辑跑 battle。一般开发 agent 时不用直接调用 `cg/game.py`，除非你在写低层调试工具。

### Agent

Kaggle 只关心一个函数：

```python
def agent(obs: dict) -> list[int]:
    ...
```

每次轮到你的 agent 决策时，环境给你一个 `obs`。你必须返回 `list[int]`。

有两种特殊情况：

1. 初始 deck selection: `obs["select"] is None`
   - 此时 action 必须是 60 个 card ID。
   - 也就是你提交的 deck。
2. 正常 game selection: `obs["select"]` 不为 `None`
   - 此时 action 必须是 option index 列表。
   - 每个 index 都必须满足 `0 <= index < len(obs["select"]["option"])`。
   - 长度必须满足 `minCount <= len(action) <= maxCount`。
   - 不能有重复 index。

非常重要：正常选择时你返回的是 `option` 的下标，不是 card ID，不是 hand index，也不是 attack ID。

示例：

```python
def agent(obs: dict) -> list[int]:
    if obs["select"] is None:
        return [1158, 721, 721, ...]  # exactly 60 card IDs

    select = obs["select"]
    return [0]  # choose select["option"][0]
```

## 2. Observation 总览

原始 `obs` 是 dict。官方 SDK 提供了 dataclass 转换：

```python
from cg.api import Observation, to_observation_class

obs_obj: Observation = to_observation_class(obs)
```

Kaggle wrapper 传入的 dict 可能带额外字段，例如：

- `remainingOverageTime`
- `step`

`to_observation_class()` 会忽略 dataclass 里没有定义的额外字段。

`Observation` 结构：

```python
@dataclass
class Observation:
    select: SelectData | None
    logs: list[Log]
    current: State | None
    search_begin_input: str | None = None
```

含义：

- `select`: 当前要你做的选择。初始提交 deck 时为 `None`。
- `logs`: 从你上次行动到现在发生的事件。
- `current`: 当前可见局面。初始提交 deck 时为 `None`。
- `search_begin_input`: 给 `search_begin()` 使用的引擎序列化状态。普通策略可以先不管。

真实 observation 顶层大致长这样：

```text
{
  "select": {...} or null,
  "logs": [...],
  "current": {...} or null,
  "search_begin_input": "...",
  "remainingOverageTime": 600,
  "step": 12
}
```

## 3. Action 规则

### 初始 action: deck

当 `obs["select"] is None`：

```python
return DECK
```

要求：

- `DECK` 是 `list[int]`
- 长度必须是 60
- 每个 int 是 card ID
- deck 必须符合比赛规则和引擎校验

如果 deck 长度不是 60，Kaggle wrapper 会把 submission 判 invalid。

### 正常 action: option indices

当 `obs["select"]` 不为 `None`：

```python
select = obs["select"]
options = select["option"]
action = [some_option_index]
```

要求：

- `action` 是 `list[int]`
- `len(action)` 在 `[minCount, maxCount]` 内
- 每个元素是 `option` 数组下标
- 不能重复

合法例子：

```python
[]        # 当 minCount == 0 时合法
[0]       # 选第 0 个 option
[2, 4]    # 多选两个 option，前提是 maxCount >= 2
```

非法例子：

```python
[card_id]       # 错：不是 card ID
[hand_index]    # 错：除非它刚好也是 option index
[0, 0]          # 错：重复
[-1]            # 错：越界
[999]           # 错：越界
```

## 4. State: 当前局面

`Observation.current` 是 `State`：

```python
@dataclass
class State:
    turn: int
    turnActionCount: int
    yourIndex: int
    firstPlayer: int
    supporterPlayed: bool
    stadiumPlayed: bool
    energyAttached: bool
    retreated: bool
    result: int
    stadium: list[Card]
    looking: list[Card | None] | None
    players: list[PlayerState]
```

字段解释：

- `turn`: 回合数。`1` 是先手玩家第一个回合，`2` 是后手玩家第一个回合，`3` 是先手玩家第二个回合。`0` 表示先手还没开始行动。
- `turnActionCount`: 当前回合已经执行过的 action 数。
- `yourIndex`: 当前正在决策的玩家 index，`0` 或 `1`。
- `firstPlayer`: 先手玩家 index。还没决定时是 `-1`。
- `supporterPlayed`: 本回合是否已经使用 Supporter。
- `stadiumPlayed`: 本回合是否已经使用 Stadium。
- `energyAttached`: 本回合是否已经手贴过能量。
- `retreated`: 本回合是否已经 retreat。
- `result`: 胜者 index；未结束时为 `-1`；平局通常由日志或最终 reward 判断。
- `stadium`: 场上 Stadium，长度 0 或 1。
- `looking`: 当前正在查看的牌。没有查看动作时为 `None`。未知牌可能是 `None`。
- `players`: 两个玩家的可见状态，`players[0]`, `players[1]`。

常用写法：

```python
state = obs.current
me = state.players[state.yourIndex]
opp = state.players[1 - state.yourIndex]
```

## 5. PlayerState: 玩家状态

```python
@dataclass
class PlayerState:
    active: list[Pokemon | None]
    bench: list[Pokemon]
    benchMax: int
    deckCount: int
    discard: list[Card]
    prize: list[Card | None]
    handCount: int
    hand: list[Card] | None
    poisoned: bool
    burned: bool
    asleep: bool
    paralyzed: bool
    confused: bool
```

字段解释：

- `active`: Active Spot。长度是 0 或 1。对手有 face-down active 时元素可能是 `None`。
- `bench`: Bench Pokemon 列表。
- `benchMax`: Bench 最大数量。
- `deckCount`: 剩余 deck 张数。不是 deck 内容。
- `discard`: discard pile 里可见的牌。
- `prize`: prize cards。自己的已知 prize 可能是 `Card`，未知/背面是 `None`。第一个元素是 bottom，最后一个是 top。
- `handCount`: 手牌数量。
- `hand`: 自己手牌是 `list[Card]`；对手手牌通常是 `None`。
- `poisoned/burned/asleep/paralyzed/confused`: Active Pokemon 的特殊状态。

隐藏信息：

- 对手手牌内容不可见，所以 `opp.hand is None`。
- 对手 face-down card 可能表示为 `None`。
- deck 内容一般不可见，只给 `deckCount`。
- 搜索时可以通过 `search_begin()` 填入你对隐藏信息的预测。

## 6. Card 和 Pokemon

### Card

```python
@dataclass
class Card:
    id: int
    serial: int
    playerIndex: int
```

字段解释：

- `id`: card ID，对应 `CardData.cardId`。
- `serial`: 本局内唯一序列号。两张相同 card ID 的牌会有不同 serial。
- `playerIndex`: 这张牌属于哪个玩家。

Card ID 和 serial 不要混用：

- card ID 表示卡的种类，例如 Basic Water Energy 是 `3`。
- serial 表示这局里某一张实体牌。

### Pokemon

```python
@dataclass
class Pokemon:
    id: int
    serial: int
    hp: int
    maxHp: int
    appearThisTurn: bool
    energies: list[EnergyType]
    energyCards: list[Card]
    tools: list[Card]
    preEvolution: list[Card]
```

字段解释：

- `id`: Pokemon 当前卡的 card ID。
- `serial`: 当前 Pokemon 实体序列号。
- `hp`: 当前 HP。
- `maxHp`: 最大 HP。
- `appearThisTurn`: 是否本回合刚出场。进化规则会用到。
- `energies`: 该 Pokemon 身上的能量类型展开列表。
- `energyCards`: 作为卡附着的能量。
- `tools`: 附着的 Pokemon Tool。
- `preEvolution`: 进化前卡。

## 7. SelectData: 当前选择

`Observation.select` 是策略最常用的部分：

```python
@dataclass
class SelectData:
    type: SelectType
    context: SelectContext
    minCount: int
    maxCount: int
    remainDamageCounter: int
    remainEnergyCost: int
    option: list[Option]
    deck: list[Card] | None
    contextCard: Card | None
    effect: Card | None
```

字段解释：

- `type`: 选择形式，例如 MAIN、CARD、YES_NO、ENERGY、COUNT。
- `context`: 为什么要做这个选择，例如 MAIN、TO_HAND、DISCARD、ATTACK。
- `minCount/maxCount`: 必须返回多少个 option index。
- `remainDamageCounter`: 分配伤害指示物时剩余数量。
- `remainEnergyCost`: 选择能量支付费用时剩余费用。
- `option`: 可选项列表。引擎只给合法选项。
- `deck`: 当你正在从 deck 里选牌时，这里是可见 deck 列表；否则通常为 `None`。
- `contextCard`: 当前选择关联的卡，比如某个效果的对象。
- `effect`: 当前正在处理效果的来源卡。

选择策略通常先看 `context`，再看 `option.type`。

示例：

```python
select = obs.select

if select.context == SelectContext.MAIN:
    # 主阶段选择：play/attach/evolve/attack/end...
    ...
elif select.context == SelectContext.TO_HAND:
    # 从牌库或搜索结果选牌加入手牌
    ...
elif select.context == SelectContext.DISCARD:
    # 选择丢弃哪张牌
    ...
```

## 8. Option: 可选动作

`SelectData.option` 里的每个元素是 `Option`：

```python
@dataclass
class Option:
    type: OptionType
    number: int | None = None
    area: AreaType | None = None
    index: int | None = None
    playerIndex: int | None = None
    toolIndex: int | None = None
    energyIndex: int | None = None
    count: int | None = None
    inPlayArea: AreaType | None = None
    inPlayIndex: int | None = None
    attackId: int | None = None
    cardId: int | None = None
    serial: int | None = None
    specialConditionType: SpecialConditionType | None = None
```

核心原则：

- 你返回的是 option 的数组下标。
- `Option` 内部字段只是帮你理解这个 option 在干什么。
- `Option.type` 决定这个 option 的语义。

常见字段组合：

- `PLAY`: `index` 通常表示手牌下标。
- `ATTACH`: `area/index` 表示要 attach 的卡，`inPlayArea/inPlayIndex` 表示 attach 到哪个 Pokemon。
- `EVOLVE`: `area/index` 表示进化卡，`inPlayArea/inPlayIndex` 表示进化源。
- `ABILITY`: `area/index` 表示使用哪个场上 Pokemon/卡的 ability。
- `ATTACK`: `attackId` 表示使用哪个 attack。
- `CARD`: `area/index/playerIndex/cardId/serial` 描述某张被选择的卡。
- `ENERGY`: `energyIndex/count` 描述支付或移动的能量。
- `NUMBER`: `number` 是可选数字。
- `YES/NO`: 没有额外字段，代表是/否。
- `END`: 结束当前回合。

示例：选择最大伤害 attack。

```python
from cg.api import OptionType, all_attack

ATTACK_BY_ID = {attack.attackId: attack for attack in all_attack()}

def choose_attack(select):
    best_i = 0
    best_damage = -1
    for i, option in enumerate(select.option):
        if option.type != OptionType.ATTACK:
            continue
        attack = ATTACK_BY_ID.get(option.attackId)
        damage = attack.damage if attack else 0
        if damage > best_damage:
            best_i = i
            best_damage = damage
    return [best_i]
```

## 9. Enum 速查

### AreaType

| Value | Name | Meaning |
|---:|---|---|
| 1 | DECK | 牌库 |
| 2 | HAND | 手牌 |
| 3 | DISCARD | 弃牌区 |
| 4 | ACTIVE | Active Spot |
| 5 | BENCH | Bench |
| 6 | PRIZE | 奖品牌 |
| 7 | STADIUM | Stadium |
| 8 | ENERGY | 能量附着区 |
| 9 | TOOL | Tool 附着区 |
| 10 | PRE_EVOLUTION | 进化前卡 |
| 11 | PLAYER | 玩家对象 |
| 12 | LOOKING | 当前正在查看的牌 |

### EnergyType

| Value | Name |
|---:|---|
| 0 | COLORLESS |
| 1 | GRASS |
| 2 | FIRE |
| 3 | WATER |
| 4 | LIGHTNING |
| 5 | PSYCHIC |
| 6 | FIGHTING |
| 7 | DARKNESS |
| 8 | METAL |
| 9 | DRAGON |
| 10 | RAINBOW |
| 11 | TEAM_ROCKET |

### CardType

| Value | Name |
|---:|---|
| 0 | POKEMON |
| 1 | ITEM |
| 2 | TOOL |
| 3 | SUPPORTER |
| 4 | STADIUM |
| 5 | BASIC_ENERGY |
| 6 | SPECIAL_ENERGY |

### SelectType

`SelectType` 说明当前选择的形式。

| Value | Name | Typical option types |
|---:|---|---|
| 0 | MAIN | PLAY, ATTACH, EVOLVE, ABILITY, DISCARD, RETREAT, ATTACK, END |
| 1 | CARD | CARD |
| 2 | ATTACHED_CARD | TOOL_CARD, ENERGY_CARD |
| 3 | CARD_OR_ATTACHED_CARD | CARD, TOOL_CARD, ENERGY_CARD |
| 4 | ENERGY | ENERGY |
| 5 | SKILL | SKILL |
| 6 | ATTACK | ATTACK |
| 7 | EVOLVE | EVOLVE |
| 8 | COUNT | NUMBER |
| 9 | YES_NO | YES, NO |
| 10 | SPECIAL_CONDITION | SPECIAL_CONDITION |

### SelectContext

`SelectContext` 说明当前选择发生的原因。策略分发时最应该先看它。

| Value | Name | Meaning |
|---:|---|---|
| 0 | MAIN | 主阶段选择 |
| 1 | SETUP_ACTIVE_POKEMON | setup 时选择 Active Pokemon |
| 2 | SETUP_BENCH_POKEMON | setup 时选择 Bench Pokemon |
| 3 | SWITCH | 选择交换 Active/Bench |
| 4 | TO_ACTIVE | 选择放到 Active |
| 5 | TO_BENCH | 选择放到 Bench |
| 6 | TO_FIELD | 选择放入场上 |
| 7 | TO_HAND | 选择加入手牌 |
| 8 | DISCARD | 选择丢弃 |
| 9 | TO_DECK | 选择回到 deck |
| 10 | TO_DECK_BOTTOM | 选择回到 deck bottom |
| 11 | TO_PRIZE | 选择加入 prize |
| 12 | NOT_MOVE | 选择不移动 |
| 13 | DAMAGE_COUNTER | 选择放置伤害指示物 |
| 14 | DAMAGE_COUNTER_ANY | 自由分配伤害指示物 |
| 15 | DAMAGE | 选择伤害目标 |
| 16 | REMOVE_DAMAGE_COUNTER | 选择移除伤害指示物 |
| 17 | HEAL | 选择治疗目标 |
| 18 | EVOLVES_FROM | 选择进化源 |
| 19 | EVOLVES_TO | 选择进化目标 |
| 20 | DEVOLVE | 选择退化目标 |
| 21 | ATTACH_FROM | 选择 attach 来源 |
| 22 | ATTACH_TO | 选择 attach 目标 |
| 23 | DETACH_FROM | 选择 detach 来源 |
| 24 | LOOK | 选择查看 |
| 25 | EFFECT_TARGET | 选择效果目标 |
| 26 | DISCARD_ENERGY_CARD | 选择丢弃能量卡 |
| 27 | DISCARD_TOOL_CARD | 选择丢弃 Tool |
| 28 | SWITCH_ENERGY_CARD | 选择切换能量卡 |
| 29 | DISCARD_CARD_OR_ATTACHED_CARD | 选择丢弃卡或附着卡 |
| 30 | DISCARD_ENERGY | 选择丢弃能量单位 |
| 31 | TO_HAND_ENERGY | 选择能量回手 |
| 32 | TO_DECK_ENERGY | 选择能量回 deck |
| 33 | SWITCH_ENERGY | 选择切换能量单位 |
| 34 | SKILL_ORDER | 选择技能处理顺序 |
| 35 | ATTACK | 选择 attack |
| 36 | DISABLE_ATTACK | 选择禁用 attack |
| 37 | EVOLVE | 选择进化 pair |
| 38 | DRAW_COUNT | 选择抽牌数量 |
| 39 | DAMAGE_COUNTER_COUNT | 选择伤害指示物数量 |
| 40 | REMOVE_DAMAGE_COUNTER_COUNT | 选择移除伤害指示物数量 |
| 41 | IS_FIRST | 选择是否先手 |
| 42 | MULLIGAN | 选择是否重抽 |
| 43 | ACTIVATE | 选择是否发动效果 |
| 44 | FIRST_EFFECT | 选择第一个效果 |
| 45 | MORE_DEVOLVE | 选择是否继续退化 |
| 46 | COIN_HEAD | 选择正面/反面 |
| 47 | AFFECT_SPECIAL_CONDITION | 选择影响的特殊状态 |
| 48 | RECOVER_SPECIAL_CONDITION | 选择恢复的特殊状态 |

### OptionType

| Value | Name | Meaning |
|---:|---|---|
| 0 | NUMBER | 数字选择 |
| 1 | YES | 是 |
| 2 | NO | 否 |
| 3 | CARD | 选择普通卡 |
| 4 | TOOL_CARD | 选择附着的 Tool |
| 5 | ENERGY_CARD | 选择附着的能量卡 |
| 6 | ENERGY | 选择能量单位 |
| 7 | PLAY | 从手牌打出一张卡 |
| 8 | ATTACH | attach 一张卡到 Pokemon |
| 9 | EVOLVE | 进化 |
| 10 | ABILITY | 使用 ability |
| 11 | DISCARD | 丢弃场上的卡 |
| 12 | RETREAT | 撤退 |
| 13 | ATTACK | 攻击 |
| 14 | END | 结束回合 |
| 15 | SKILL | 选择技能顺序 |
| 16 | SPECIAL_CONDITION | 选择特殊状态 |

### SpecialConditionType

| Value | Name |
|---:|---|
| 0 | POISON |
| 1 | BURN |
| 2 | SLEEP |
| 3 | PARALYZE |
| 4 | CONFUSE |

### LogType

`logs` 用来告诉你上次决策后发生了什么。常用来更新对手信息、推断牌序、做调试。

| Value | Name | Meaning |
|---:|---|---|
| 0 | SHUFFLE | 洗牌 |
| 1 | HAS_BASIC_POKEMON | 是否有 Basic Pokemon |
| 2 | TURN_START | 回合开始 |
| 3 | TURN_END | 回合结束 |
| 4 | DRAW | 抽牌，当前玩家可见 cardId |
| 5 | DRAW_REVERSE | 对手抽牌，内容隐藏 |
| 6 | MOVE_CARD | 明牌移动 |
| 7 | MOVE_CARD_REVERSE | 暗牌移动 |
| 8 | SWITCH | Pokemon 交换 |
| 9 | CHANGE | Pokemon 变化 |
| 10 | PLAY | 从手牌打出 |
| 11 | ATTACH | attach 卡 |
| 12 | EVOLVE | 进化 |
| 13 | DEVOLVE | 退化 |
| 14 | MOVE_ATTACHED | 移动附着卡 |
| 15 | ATTACK | 攻击 |
| 16 | HP_CHANGE | HP 变化 |
| 17 | POISONED | 中毒或恢复 |
| 18 | BURNED | 灼伤或恢复 |
| 19 | ASLEEP | 睡眠或恢复 |
| 20 | PARALYZED | 麻痹或恢复 |
| 21 | CONFUSED | 混乱或恢复 |
| 22 | COIN | 抛硬币结果 |
| 23 | RESULT | 对局结果 |

## 10. CardData 和 Attack 元数据

`all_card_data()` 和 `all_attack()` 从引擎返回完整卡池元数据。

```python
from cg.api import all_card_data, all_attack

cards = all_card_data()
attacks = all_attack()
```

`CardData`：

```python
@dataclass
class CardData:
    cardId: int
    name: str
    cardType: CardType
    retreatCost: int
    hp: int
    weakness: EnergyType | None
    resistance: EnergyType | None
    energyType: EnergyType
    basic: bool
    stage1: bool
    stage2: bool
    ex: bool
    megaEx: bool
    tera: bool
    aceSpec: bool
    evolvesFrom: str | None
    skills: list[Skill]
    attacks: list[int]
```

`Attack`：

```python
@dataclass
class Attack:
    attackId: int
    name: str
    text: str
    damage: int
    energies: list[EnergyType]
```

建议在策略里预先建索引：

```python
CARD_BY_ID = {card.cardId: card for card in all_card_data()}
ATTACK_BY_ID = {attack.attackId: attack for attack in all_attack()}
```

这样你可以：

- 根据 `Pokemon.id` 查 HP、类型、attack 列表。
- 根据 `Option.attackId` 查 attack 伤害和费用。
- 根据 `Option.cardId` 判断搜索/丢弃/打出的卡价值。

## 11. 搜索 API

官方 SDK 提供低层搜索能力：

```python
from cg.api import search_begin, search_step, search_end, search_release
```

用途：从当前 observation 克隆一个搜索状态，然后尝试不同 action，得到后续 observation。

`search_begin()` 需要填入隐藏信息预测：

```python
search_state = search_begin(
    agent_observation=obs_obj,
    your_deck=predicted_your_deck,
    your_prize=predicted_your_prize,
    opponent_deck=predicted_opp_deck,
    opponent_prize=predicted_opp_prize,
    opponent_hand=predicted_opp_hand,
    opponent_active=predicted_opp_active,
    manual_coin=False,
)
```

关键点：

- `agent_observation` 必须是当前 agent 收到的 observation 转成的 `Observation`。
- `search_begin_input` 必须存在，否则会报 `ValueError("Not agent observation.")`。
- 如果 `obs.select.deck is not None`，`your_deck` 参数会被忽略。
- 你给的隐藏牌预测长度必须匹配当前状态里的 deck/prize/hand 数量。
- 如果对手 Active 是 face-down，需要提供 `opponent_active`。
- `manual_coin=True` 时，搜索中可以选择硬币结果。

推进搜索：

```python
next_state = search_step(search_state.searchId, [0])
next_obs = next_state.observation
```

释放：

```python
search_release(search_state.searchId)
search_end()
```

开发建议：

- 先用规则策略，不要一开始就深搜。
- 搜索只用于关键 `SelectContext.MAIN`、`ATTACK`、`TO_HAND` 等节点。
- 搜索 state 也必须返回合法 option index。
- 搜索会消耗 native engine 内存，长时间批量搜索要调用 `search_release()` 或 `search_end()`。

## 12. 本项目里的 agent 流程

当前 `main.py` 的结构：

```python
def agent(obs: dict) -> list[int]:
    return choose_action(to_observation_class(obs))
```

`choose_action()`：

1. 如果 `obs.select is None`，返回 `DECK`。
2. 否则读取 `select.option`。
3. 对每个 option 打分。
4. 返回分数最高的 option index 列表。

这是一个合法 starter，但策略还很粗。下一步应该把它拆成：

```python
def choose_action(obs: Observation) -> list[int]:
    if obs.select is None:
        return DECK

    if obs.select.context == SelectContext.SETUP_ACTIVE_POKEMON:
        return choose_setup_active(obs)
    if obs.select.context == SelectContext.SETUP_BENCH_POKEMON:
        return choose_setup_bench(obs)
    if obs.select.context == SelectContext.MAIN:
        return choose_main(obs)
    if obs.select.context == SelectContext.TO_HAND:
        return choose_to_hand(obs)
    if obs.select.context == SelectContext.DISCARD:
        return choose_discard(obs)

    return choose_default(obs)
```

## 13. 常见开发陷阱

### 把 option index 和 card index 混了

错误：

```python
return [option.cardId]
```

正确：

```python
return [i]  # i is index in select.option
```

### 忽略 minCount

如果 `minCount == 1`，返回 `[]` 会 invalid。

### 多选时返回重复 index

`[0, 0]` invalid。需要去重。

### 假设对手手牌可见

对手 `hand` 通常是 `None`。只能用 `handCount`、logs、discard、场面来推断。

### 假设 deck 内容可见

通常只有 `deckCount`。只有某些搜索/查看效果会在 `select.deck` 或 `looking` 里给可见牌。

### 用 card ID 当作实体牌

同名同 ID 的多张卡在一局里有不同 `serial`。追踪具体实体时要用 `serial`。

### 永远优先 ATTACK

攻击经常会结束本回合。主阶段应先考虑能否 play trainer、attach energy、evolve、use ability，再 attack。

## 14. 调试命令

本地跑 5 局：

```bash
uv run python tools/smoke_test.py --opponent random --games 5
```

保存结果 JSON：

```bash
uv run python tools/smoke_test.py --opponent random --games 20 --json debug_results.json
```

生成 replay：

```bash
uv run python tools/smoke_test.py --opponent random --games 1 --html result.html
```

查看卡池元数据：

```bash
uv run python tools/inspect_cards.py
```

打包提交：

```bash
uv run python tools/package_submission.py
tar -tzf submission.tar.gz
```

## 15. 推荐策略开发顺序

1. 先写 `SelectContext` 分发，不要只靠一个全局 option score。
2. 建 `CARD_BY_ID` 和 `ATTACK_BY_ID`。
3. 写 board evaluator：奖品牌、active HP、bench 数量、能量、可 KO、手牌资源。
4. 先优化 setup、attach、attack、discard、to_hand。
5. 再做浅搜索或 rollout。
6. 最后再考虑训练 value/action ranker。

