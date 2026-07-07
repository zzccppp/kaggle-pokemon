from __future__ import annotations

import tarfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "submission.tar.gz"
INCLUDE_FILES = ["main.py", "policy.py", "deck.csv"]
INCLUDE_DIRS = ["cg"]


def _should_include(path: Path) -> bool:
    return path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc"


def main() -> None:
    with tarfile.open(OUT, "w:gz") as tar:
        for name in INCLUDE_FILES:
            tar.add(ROOT / name, arcname=name)
        for dirname in INCLUDE_DIRS:
            for path in sorted((ROOT / dirname).rglob("*")):
                if _should_include(path):
                    tar.add(path, arcname=path.relative_to(ROOT))
    print(OUT)


if __name__ == "__main__":
    main()
