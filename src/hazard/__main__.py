import argparse
import sys
from pathlib import Path

from . import config, pipeline


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="hazard", description="Innlandet hazard digest harness")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="fetch -> normalize -> draft -> validate (stops at the human gate)")
    r.add_argument("--backend", choices=["template", "claude"], default="template")
    r.add_argument("--source-dir", type=Path, help="use saved raw payloads instead of the live API")
    a = sub.add_parser("approve", help="human gate: publish a validated run")
    a.add_argument("run_dir", type=Path)
    a.add_argument("--allow-flagged", action="store_true", help="publish although official text was withheld/flagged")
    dm = sub.add_parser("demo", help="build out/demo.html (all stages, all fixtures) and open it")
    dm.add_argument("--backend", choices=["template", "claude"], default="template")
    dm.add_argument("--no-open", action="store_true")
    ev = sub.add_parser("eval", help="run the evaluation cases and write eval/results/<run>/summary.md")
    ev.add_argument("--backend", choices=["template", "claude"], default="template")
    ev.add_argument("--split", choices=["dev", "heldout", "all"], default="dev")
    ev.add_argument("--case", action="append", help="run only these case ids")
    ev.add_argument("--max-total-usd", type=float, default=3.0, help="stop starting new cases above this total cost")
    sub.add_parser("status", help="show kill-switch state and failure streak")
    args = p.parse_args(argv)
    try:
        if args.cmd == "run":
            d = pipeline.run(args.backend, args.source_dir)
            print(f"OK  {d}\n    review {d / 'digest.md'} then: python -m hazard approve {d}")
        elif args.cmd == "demo":
            from . import demo
            path = demo.build(args.backend)
            print(f"BUILT {path}")
            if not args.no_open:
                demo.open_in_browser(path)
        elif args.cmd == "eval":
            from . import evaluate
            out = evaluate.evaluate(args.backend, args.split, args.case, args.max_total_usd)
            print((out / "summary.md").read_text(encoding="utf-8").split("## Cases")[0])
            print(f"WROTE {out}")
        elif args.cmd == "approve":
            print(f"PUBLISHED {pipeline.approve(args.run_dir, args.allow_flagged)}")
        else:
            state = "ENGAGED" if config.KILL_FILE.exists() else "off"
            print("kill switch:", state, "| failure streak:", pipeline._streak())
    except pipeline.Halted as e:
        print(f"HALTED: {e}", file=sys.stderr)
        return 2
    except Exception as e:
        print(f"FAILED: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
