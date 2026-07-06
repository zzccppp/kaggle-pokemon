from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from cg.api import CardType, EnergyType, all_attack, all_card_data


def main() -> None:
    cards = all_card_data()
    attacks = all_attack()

    print(f"cards={len(cards)} attacks={len(attacks)}")
    print("card_types")
    for name, count in Counter(CardType(card.cardType).name for card in cards).most_common():
        print(f"  {name}: {count}")

    print("energy_types")
    for name, count in Counter(EnergyType(card.energyType).name for card in cards).most_common():
        print(f"  {name}: {count}")

    print("sample_cards")
    for card in cards[:12]:
        print(f"  {card.cardId}: {card.name}")


if __name__ == "__main__":
    main()
