"""Capture genuine streaming and concurrent client behavior."""

import json
import os
from pathlib import Path

from tickbook.exercise import exercise

if __name__ == "__main__":
    root = Path(
        os.environ.get("PROJECT100_EVIDENCE_DIR", Path(__file__).resolve().parents[1] / "evidence")
    )
    root.mkdir(exist_ok=True, parents=True)
    output = json.dumps(exercise(), indent=2)
    (root / "runtime.json").write_text(output + "\n")
    print(output)
