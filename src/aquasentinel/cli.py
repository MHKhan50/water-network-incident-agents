import argparse
import json
from pathlib import Path

from .engine import run_pipeline


def main():
    parser = argparse.ArgumentParser(description="AquaSentinel synthetic water incident response simulator")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("demo", help="run the built-in synthetic incident scenario")
    bench = sub.add_parser("benchmark", help="write a JSON benchmark report")
    bench.add_argument("--output", default="reports/benchmark.json")
    args = parser.parse_args()
    result = run_pipeline()
    if args.command == "demo":
        print(json.dumps(result, indent=2))
    else:
        path = Path(args.output)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote {result['incident_count']} incident plans to {path}")


if __name__ == "__main__":
    main()
