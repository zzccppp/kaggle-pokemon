from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

from kaggle_environments import make


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def load_agent(path: Path):
    spec = importlib.util.spec_from_file_location("submission_main", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load agent from {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.agent


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--games", type=int, default=1)
    parser.add_argument("--opponent", choices=["self", "random", "first"], default="self")
    parser.add_argument("--html", type=Path, default=ROOT / "result.html")
    parser.add_argument("--json", type=Path, default=None)
    args = parser.parse_args()

    agent = load_agent(ROOT / "main.py")
    opponent = agent if args.opponent == "self" else args.opponent
    results = []

    for game_index in range(args.games):
        env = make("cabt")
        env.run([agent, opponent])
        rewards = [state.reward for state in env.state]
        statuses = [state.status for state in env.state]
        results.append({"game": game_index, "steps": len(env.steps), "rewards": rewards, "statuses": statuses})

        if game_index == args.games - 1:
            args.html.write_text(env.render(mode="html") or "", encoding="utf-8")

    if args.json is not None:
        args.json.write_text(json.dumps(results, indent=2), encoding="utf-8")

    wins = sum(1 for result in results if result["rewards"][0] == 1)
    losses = sum(1 for result in results if result["rewards"][0] == -1)
    draws = len(results) - wins - losses
    print(f"games={len(results)} wins={wins} losses={losses} draws={draws}")
    print(f"last={results[-1]}")
    print(f"html={args.html}")


if __name__ == "__main__":
    main()
