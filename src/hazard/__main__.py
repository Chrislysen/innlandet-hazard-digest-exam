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
    j = sub.add_parser("judge", help="advisory meaning judge: flags for the approver, written to <run>/judge.json (paid call)")
    j.add_argument("run_dir", type=Path)
    j.add_argument("--batch-size", type=int, default=5, help="(item, summary) pairs per model call")
    j.add_argument("--max-total-usd", type=float, default=config.MAX_BUDGET_USD, help="hard cap for all judge calls of this command")
    j.add_argument("--rerun", action="store_true", help="judge again although judge.json exists")
    dm = sub.add_parser("demo", help="build out/demo.html (all stages, all fixtures) and open it")
    dm.add_argument("--backend", choices=["template", "claude"], default="template")
    dm.add_argument("--no-open", action="store_true")
    ev = sub.add_parser("eval", help="run the evaluation cases and write eval/results/<run>/summary.md")
    ev.add_argument("--backend", choices=["template", "claude"], default="template")
    ev.add_argument("--split", choices=["dev", "heldout", "stress", "all"], default="dev")
    ev.add_argument("--case", action="append", help="run only these case ids")
    ev.add_argument("--max-total-usd", type=float, default=3.0, help="stop starting new cases above this total cost")
    vf = sub.add_parser("eval-verify", help="check a stored evaluation against its manifest.json")
    vf.add_argument("result_dir", type=Path)
    ap = sub.add_parser("app", help="phone/map view: run the scenarios, export approved runs, or serve app/")
    ap.add_argument("action", choices=["run", "export", "serve"])
    ap.add_argument("--backend", choices=["template", "claude"], default="template")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--lan", action="store_true", help="serve to other devices on this network (e.g. a phone)")
    sub.add_parser("status", help="show kill-switch state and failure streak")
    args = p.parse_args(argv)
    try:
        if args.cmd == "run":
            d = pipeline.run(args.backend, args.source_dir)
            print(f"OK  {d}\n    review {d / 'digest.md'} then: python -m hazard approve {d}")
        elif args.cmd == "judge":
            from . import judge
            doc = judge.judge_run(args.run_dir, args.batch_size, args.max_total_usd, rerun=args.rerun)
            print(judge.format_report(doc) + f"\nWROTE {args.run_dir / 'judge.json'}" if doc else
                  "nothing to judge: no model-written text in this run (template wording or all clear)")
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
        elif args.cmd == "eval-verify":
            from . import evaluate
            problems = evaluate.verify_manifest(args.result_dir)
            print("\n".join(problems) or f"OK  every file in {args.result_dir} matches manifest.json")
            converted = [] if problems else evaluate.line_end_differences(args.result_dir)
            if converted:
                print(f"     line ends differ from the run's in: {', '.join(converted)} "
                      "(git stores text files with LF; the content is the same)")
            return 1 if problems else 0
        elif args.cmd == "app":
            from . import app
            if args.action == "run":
                for slug, d, state in app.run_scenarios(args.backend):
                    print(f"{slug:18} {state}" + (f"\n{'':18} review {d / 'digest.md'}\n{'':18} then: "
                                                  f"python -m hazard approve {d}" if d else ""))
                print("after approving: python -m hazard app export")
            elif args.action == "export":
                print(f"EXPORTED {app.export()}")
            else:
                app.serve(args.port, args.lan)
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
