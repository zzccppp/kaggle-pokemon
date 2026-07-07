# Agent Instructions

This repository targets Kaggle competition `pokemon-tcg-ai-battle` / The Pokemon Company PTCG AI Battle Challenge Simulation.

## Project Layout

- `main.py`: Kaggle entry point. It must expose `agent(obs: dict) -> list[int]`.
- `deck.csv`: 60-card deck returned during the initial `obs["select"] is None` step.
- `cg/`: official competition Python SDK and native libraries copied from `sample_submission`.
- `tools/smoke_test.py`: local episode runner through `kaggle_environments.make("cabt")`.
- `tools/package_submission.py`: builds `submission.tar.gz`.
- `tools/inspect_cards.py`: prints engine card/attack metadata.
- `data/`: local Kaggle data only; do not commit raw downloads or extracted PDFs.

## Development Commands

Use `uv` for project commands:

```bash
uv sync
uv run python tools/smoke_test.py --opponent random --games 5
uv run python tools/package_submission.py
```

Before submitting or committing agent changes, run:

```bash
uv run python -m py_compile main.py tools/*.py cg/*.py
uv run python tools/smoke_test.py --opponent random --games 5
tar -tzf submission.tar.gz
```

## Submission Contract

Kaggle expects `main.py` and `deck.csv` at the root of the `.tar.gz`. This repo also packages `cg/` so `main.py` can rely on the official SDK in the submission environment.

Do not commit `.venv/`, `data/raw/`, `data/extracted/`, generated HTML replays, debug JSON, or `submission.tar.gz`.

