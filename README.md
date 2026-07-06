# Pokemon TCG AI Battle Challenge Simulation

Local development workspace for Kaggle competition `pokemon-tcg-ai-battle`.

## Quick Start

```bash
uv sync
uv run python tools/smoke_test.py --opponent random --games 5
uv run python tools/package_submission.py
```

The submission archive is written to `submission.tar.gz`.

## What Is Included

- `main.py`: Kaggle agent entry point.
- `deck.csv`: 60-card deck. The current baseline is copied from the official sample submission.
- `cg/`: official competition SDK and native `libcg` binaries copied from the downloaded `sample_submission`.
- `tools/smoke_test.py`: runs local cabt episodes through `kaggle_environments`.
- `tools/package_submission.py`: packages `main.py`, `deck.csv`, and `cg/`.
- `tools/inspect_cards.py`: summarizes card and attack metadata from the engine.
- `docs/data_overview.md`: summary of the downloaded Kaggle data.

## Download Competition Data

The downloaded data is intentionally ignored by git because it contains large PDFs and a 302 MiB zip.

```bash
mkdir -p data/raw data/extracted
kaggle competitions download -c pokemon-tcg-ai-battle -p data/raw
unzip -q data/raw/pokemon-tcg-ai-battle.zip -d data/extracted
```

Important paths after extraction:

- `data/extracted/EN_Card_Data.csv`
- `data/extracted/JP_Card_Data.csv`
- `data/extracted/ptcg_engine/ptcgProgram 22/`
- `data/extracted/sample_submission/sample_submission/`

## Local Debug

Run a few games against the built-in random agent:

```bash
uv run python tools/smoke_test.py --opponent random --games 20 --json debug_results.json
```

The final replay is written to `result.html`.

Inspect card metadata:

```bash
uv run python tools/inspect_cards.py
```

## Submission

```bash
uv run python tools/package_submission.py
tar -tzf submission.tar.gz
```

Expected archive root:

```text
main.py
deck.csv
cg/...
```

The generated archive is small enough for Kaggle's submission limit.

