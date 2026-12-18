"""Run: python -m app.call_me [--dry-run]   (reads .env in the project folder)"""
import json
import os
import sys
from pathlib import Path

from app.tools.outbound import call_me


def load_env(path: Path = Path(__file__).resolve().parent.parent / ".env"):
    if path.exists():
        for line in path.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


if __name__ == "__main__":
    load_env()
    print(json.dumps(call_me(dry_run="--dry-run" in sys.argv), ensure_ascii=False, indent=2))
