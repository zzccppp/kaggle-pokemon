# Competition Data Overview

Downloaded from Kaggle competition `pokemon-tcg-ai-battle`.

Local paths:

- `data/raw/pokemon-tcg-ai-battle.zip`: original Kaggle archive, about 302 MiB.
- `data/extracted/`: extracted archive, about 313 MiB.
- `data/extracted/EN_Card_Data.csv`: English card data.
- `data/extracted/JP_Card_Data.csv`: Japanese card data.
- `data/extracted/Card_ID List_EN.pdf`: English card ID reference.
- `data/extracted/Card_ID List_JP.pdf`: Japanese card ID reference.
- `data/extracted/ptcg_engine/ptcgProgram 22/`: C++20 cabt engine source for competition use.
- `data/extracted/sample_submission/sample_submission/`: official sample submission.

Useful counts from the official `cg.api` metadata:

- Cards: 1267
- Attacks: 1556
- Card types: 1056 Pokemon, 77 Item, 61 Supporter, 27 Tool, 26 Stadium, 12 Special Energy, 8 Basic Energy.

The checked-in top-level `cg/` directory is copied from the official sample submission so local development and Kaggle submission use the same SDK surface.

