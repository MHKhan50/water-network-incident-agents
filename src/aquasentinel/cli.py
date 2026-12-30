import argparse
import json
from pathlib import Path

from .engine import run_pipeline


def main(argv=None):
    parser = argparse.ArgumentParser(description="AquaSentinel synthetic water incident response simulator")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("demo", help="run the built-in synthetic incident scenario")
    bench = sub.add_parser("benchmark", help="write a JSON benchmark report")
    bench.add_argument("--output", default="reports/benchmark.json")
    comp = sub.add_parser("compliance", help="triage EPA ECHO SDWA compliance records into case files")
    comp.add_argument("--systems", type=Path, required=True, help="SDWA_PUB_WATER_SYSTEMS.csv")
    comp.add_argument("--violations", type=Path, required=True, help="SDWA_VIOLATIONS_ENFORCEMENT.csv")
    comp.add_argument("--pwsid", action="append", default=[], help="system to write a case file for; repeat")
    comp.add_argument("--slow-days", type=int, default=180)
    comp.add_argument("--out", type=Path, default=Path("reports/compliance"))
    args = parser.parse_args(argv)
    if args.command == "compliance":
        from . import compliance as c

        sysmap, vs = c.load(args.systems, args.violations)
        c.triage(sysmap, vs, args.slow_days)
        args.out.mkdir(parents=True, exist_ok=True)
        for pid in args.pwsid or sorted({v.pwsid for v in vs if v.gaps}):
            (args.out / f"{pid}.md").write_text(c.casefile(sysmap, vs, pid), encoding="utf-8")
        print(json.dumps(c.summary(vs), indent=2))
        return 0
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
