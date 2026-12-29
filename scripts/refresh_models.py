#!/usr/bin/env python3
"""Backwards-compatible CLI wrapper around agy_hub.discovery."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from agy_hub.discovery import refresh_models, sync_windows_only  # noqa: E402


def main() -> int:
    if "--sync-windows-only" in sys.argv[1:]:
        res = sync_windows_only()
    else:
        res = refresh_models()
    print(json.dumps(res, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
