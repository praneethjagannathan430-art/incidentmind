"""Load the team's past post-mortems into Hindsight.

Usage:
    python scripts/seed_memory.py           # create bank + retain post-mortems
    python scripts/seed_memory.py --reset   # wipe the bank first
"""

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from incidentmind.memory import IncidentMemory  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true", help="delete the bank before seeding")
    args = parser.parse_args()

    mem = IncidentMemory()
    if args.reset:
        print(f"Deleting bank {mem.bank_id} ...")
        mem.reset()

    mem.ensure_bank()
    incidents = json.loads((ROOT / "data" / "past_incidents.json").read_text())
    print(f"Retaining {len(incidents)} post-mortems into bank '{mem.bank_id}' ...")
    start = time.time()
    # Small batches keep each request well inside the API timeout.
    for i in range(0, len(incidents), 5):
        chunk = incidents[i : i + 5]
        mem.retain_postmortems(chunk)
        print(f"  retained {', '.join(c['id'] for c in chunk)}")
    print(f"Done in {time.time() - start:.0f}s.")


if __name__ == "__main__":
    main()
