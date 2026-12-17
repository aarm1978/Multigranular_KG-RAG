"""Offline build entry point. No network or indexing options."""
import argparse
import json

from . import build, InvalidInput


def main() -> int:
    """Expose aggregate status without disclosing paths or source errors."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, help="Fresh local run name")
    try:
        summary = build(parser.parse_args().run)
    except FileExistsError:
        summary = dict(status="failed", category="run_exists")
    except (OSError, InvalidInput):
        summary = dict(status="failed", category="invalid_output")
    print(json.dumps(summary, sort_keys=True))
    return 0 if summary["status"] == "ready" else 1


if __name__ == "__main__":
    raise SystemExit(main())
