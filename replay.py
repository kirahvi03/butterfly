"""Recompute saved results only when the current model fingerprint matches."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

from butterfly.model import Config, experiment
from butterfly.store import ROOT, Store


def main():
    parser = argparse.ArgumentParser(description="Recompute a saved BUTTERFLY run")
    parser.add_argument("run_id", nargs="?")
    parser.add_argument("--json", dest="json_path", type=Path, help="Replay an exported experiment JSON")
    parser.add_argument("--database", type=Path, default=ROOT / "runtime/butterfly.sqlite3")
    args = parser.parse_args()
    if bool(args.run_id) == bool(args.json_path):
        parser.error("Provide either run_id or --json, exclusively")
    if args.json_path:
        saved = json.loads(args.json_path.read_text(encoding="utf-8-sig"))
        code = b"".join((ROOT / "butterfly" / name).read_bytes() for name in ("model.py", "seed.py"))
        current_hash = hashlib.sha256(code).hexdigest()
    else:
        if not args.database.is_file():
            parser.error("Database does not exist")
        store = Store(args.database)
        saved = store.get_run(args.run_id)
        current_hash = store.code_hash
    if saved["code_hash"] != current_hash:
        parser.error("Model changed. Restore the original model.py and seed.py from the exported model snapshot before replay.")
    saved_python = saved.get("runtime", {}).get("python")
    if saved_python and saved_python != sys.version.split()[0]:
        parser.error("Use the Python version recorded in the run: " + saved_python)
    result = experiment(Config.parse(saved["config"]))
    keys = ("summary", "groups", "replicates", "baseline", "scenario")
    if any(result[key] != saved[key] for key in keys):
        raise SystemExit("REPLAY FAILED: a result differs from the saved run")
    print("REPLAY OK:", saved["id"], "all metrics, timelines, sampled paths and replicates match")


if __name__ == "__main__":
    main()
