import argparse
import concurrent.futures
import json
import os
import sys

from .core import delegate, executable, workers


def main():
    parser = argparse.ArgumentParser(
        description="Delegate UTF-8 stdin to local AI CLIs"
    )
    parser.add_argument("target", help="oc, wb, both, list, or configured worker name")
    parser.add_argument("--config")
    parser.add_argument("--model")
    parser.add_argument("--oc")
    parser.add_argument("--wb")
    parser.add_argument("--log-dir", default=os.getenv("AGENTBRIDGE_LOG_DIR"))
    parser.add_argument("--timeout", type=int, default=150)
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    if args.target == "list":
        try:
            for name, spec in workers(args.config).items():
                try:
                    executable(spec["command"])
                    found = True
                except ValueError:
                    found = False
                print(
                    json.dumps(
                        {
                            "worker": name,
                            "kind": spec["kind"],
                            "model": spec.get("model"),
                            "found": found,
                        }
                    )
                )
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
        return 0
    if args.target == "both" and args.model:
        parser.error("use --oc and --wb for both")
    try:
        prompt = sys.stdin.buffer.read().decode("utf-8-sig").strip()
    except UnicodeDecodeError:
        parser.error("expected UTF-8 stdin")
    if not prompt:
        parser.error("provide a task on stdin")
    names = ["oc", "wb"] if args.target == "both" else [args.target]
    failed = False
    with concurrent.futures.ThreadPoolExecutor(len(names)) as pool:
        jobs = [
            pool.submit(
                delegate,
                name,
                prompt,
                args.model or {"oc": args.oc, "wb": args.wb}.get(name),
                args.timeout,
                config=args.config,
                log_dir=args.log_dir,
            )
            for name in names
        ]
        for job in concurrent.futures.as_completed(jobs):
            result = job.result()
            print(json.dumps(result, ensure_ascii=False), flush=True)
            failed |= "error" in result or "log_error" in result
    return int(failed)
