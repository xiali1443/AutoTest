"""CLI only accepts allow-listed registered test IDs and virtual fault names."""
from __future__ import annotations

import argparse
import json
import sys

from . import TestEngine, list_cases
from .report import export_allure


def json_out(value):
    print(json.dumps(value, ensure_ascii=False, indent=2))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="AutoTest 完全虚拟汽车测试引擎")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="List registered test cases in JSON")
    sub.add_parser("faults", help="List virtual fault scenarios")
    run = sub.add_parser("run", help="Execute only registered test IDs")
    run.add_argument("ids", nargs="*")
    run.add_argument("--all", action="store_true")
    run.add_argument("--seed", type=int, default=42)
    run.add_argument("--run-id")
    run.add_argument("--fault", action="append", default=[])
    run.add_argument("--fault-config", help="JSON object: fault name to validated config")
    run.add_argument("--output", help="Export JSON report")
    run.add_argument("--alluredir", help="Export Allure result JSON and evidence attachments")
    run.add_argument("--timeout", type=float)
    telemetry = sub.add_parser("telemetry", help="Sample deterministic virtual signals")
    telemetry.add_argument("--ticks", type=int, default=4)
    telemetry.add_argument("--seed", type=int, default=42)
    telemetry.add_argument("--fault", action="append", default=[])
    try:
        args = parser.parse_args(argv)
        if args.command == "list":
            json_out(list_cases())
        elif args.command == "faults":
            json_out(TestEngine.list_faults())
        elif args.command == "telemetry":
            if not 1 <= args.ticks <= 300:
                parser.error("--ticks must be between 1 and 300")
            with TestEngine(seed=args.seed) as engine:
                engine.set_faults(args.fault)
                json_out([engine.get_vehicle_state() for _ in range(args.ticks)])
        elif args.command == "run":
            if args.all and args.ids:
                parser.error("choose either --all or explicit registered IDs")
            ids = [case["id"] for case in list_cases()] if args.all else args.ids
            if not ids:
                parser.error("provide registered IDs or --all")
            fault_config = {fault: {} for fault in args.fault}
            if args.fault_config:
                configured = json.loads(args.fault_config)
                if not isinstance(configured, dict):
                    parser.error("--fault-config must contain a JSON object")
                fault_config.update(configured)
            with TestEngine(seed=args.seed) as engine:
                engine.set_faults(fault_config)
                summary = engine.run(ids, run_id=args.run_id, timeout_s=args.timeout)
                if args.output:
                    engine.export_report(args.output, summary)
                if args.alluredir:
                    export_allure(summary, args.alluredir)
                json_out(summary)
                return 0 if summary["status"] == "passed" else 1
    except (ValueError, TypeError, RuntimeError) as exc:
        print(f"AutoTest: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
