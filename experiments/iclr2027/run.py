#!/usr/bin/env python3
"""Reproduce Belief Maintenance under Retraction in Large Language Models."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

from symret.data import DATASETS, METHODS, MODELS, OUTPUT, TRAIN_SEEDS, parents
from symret.grid import LEARNING, SUITES, jobs, plan


def parser():
    main = argparse.ArgumentParser(description=__doc__)
    commands = main.add_subparsers(dest="command", required=True)
    commands.add_parser("plan", help="Show full paper run sizes")
    verify = commands.add_parser("verify", help="Check frozen data and split integrity")
    verify.add_argument(
        "--full", action="store_true", help="Recompute all symbolic references and table counts"
    )
    example = commands.add_parser(
        "example", help="Print a validation prompt and its separate answer key"
    )
    example.add_argument("dataset", choices=DATASETS)
    example.add_argument("--method", choices=METHODS, default="edit")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--output", type=Path, default=OUTPUT, help="Artifact root, default runs/iclr2027"
    )
    commands.add_parser(
        "smoke", parents=[common], help="Check prompts, generation, rewards and tables on CPU"
    )
    select = argparse.ArgumentParser(add_help=False, parents=[common])
    select.add_argument(
        "--model", choices=MODELS, help="Default runs all paper models for this experiment"
    )
    train = commands.add_parser(
        "train", parents=[select], help="Train Qwen3 adapters and export epoch 2"
    )
    train.add_argument("suite", choices=LEARNING)
    infer = commands.add_parser(
        "infer", parents=[select], help="Generate and score test predictions with vLLM"
    )
    infer.add_argument("suite", choices=SUITES)
    infer.add_argument("--batch-size", type=int, default=64)
    for sub in (train, infer):
        sub.add_argument("--method", choices=METHODS, help="Select one SFT or GRPO procedure")
        sub.add_argument("--seed", type=int, choices=TRAIN_SEEDS, help="Select one training seed")
    tables = commands.add_parser(
        "report", parents=[select], help="Build tables from a complete set of predictions"
    )
    tables.add_argument("suite", choices=("sampled", "greedy", "history", "learning"))
    for sub in (infer, tables):
        sub.add_argument(
            "--limit", type=int, help="Pilot only, cap parents per source in a separate output tree"
        )
    return main


def smoke(root):
    from symret.artifacts import fingerprint
    from symret.inference import execute
    from symret.report import report
    from symret.reward import reward
    from symret.training import examples
    from symret.verify import verify

    verify()
    root = root / "smoke" / fingerprint()[:12]
    for suite in SUITES:
        for job in jobs(suite, "qwen4"):
            if suite in LEARNING and job.seed == 42:
                for row in examples(job, limit=1):
                    if suite == "sft":
                        if not json.loads(row["completion"])["nodes"]:
                            raise ValueError("Empty Direct JSON label")
                    else:
                        gold = json.dumps(
                            {"stages": [{**s, "reason": "Oracle fixture"} for s in row["expected"]]}
                        )
                        if reward(gold, row["expected"]) != 1:
                            raise ValueError("Invalid GRPO reward for correct output")
            execute(root, job, limit=1, mock=True)
    for suite in ("sampled", "greedy", "history", "learning"):
        report(root, suite, "qwen4", limit=1, mock=True)
    print("CPU check passed using mock responses. No model was loaded or trained.")


def dispatch(args, root, group):
    if len(group) > 1:
        # Each child owns a single CUDA runtime. Training and evaluation use
        # different interpreters, explicitly chosen by the caller.
        for job in group:
            command = [
                sys.executable,
                str(Path(__file__).resolve()),
                args.command,
                job.suite,
                "--output",
                str(args.output),
                "--model",
                job.model,
            ]
            if job.method:
                command.extend(["--method", job.method, "--seed", str(job.seed)])
            if args.command == "infer":
                command.extend(["--batch-size", str(args.batch_size)])
                if args.limit:
                    command.extend(["--limit", str(args.limit)])
            subprocess.run(command, check=True)
    elif args.command == "train":
        from symret.training import train

        train(root, group[0])
    else:
        from symret.inference import execute

        execute(
            root,
            group[0],
            limit=args.limit,
            batch_size=args.batch_size,
            weights_root=args.output.resolve(),
        )


def main():
    cli = parser()
    args = cli.parse_args()
    if args.command == "plan":
        return plan()
    if args.command == "verify":
        from symret.verify import verify

        return verify(args.full)
    if args.command == "example":
        from symret.tasks import record

        parent = next(parents(args.dataset, "validation"))
        r = record(parent, "plus0", args.dataset, args.method, 0.5, "complete", "structured_cot")
        print(json.dumps({"messages": r["chat"], "reference": r["expected"]}, indent=2))
        return
    root = args.output.resolve()
    if args.command == "smoke":
        return smoke(root)
    limit = getattr(args, "limit", None)
    if limit is not None:
        if limit < 1:
            cli.error("--limit must be a positive integer")
        root = root / "pilots" / str(limit)
    if args.command == "report":
        from symret.report import report

        try:
            report(root, args.suite, args.model, limit=limit)
        except ValueError as error:
            cli.error(str(error))
        except FileNotFoundError as error:
            cli.error(f"Incomplete experiment, missing {error.filename}")
        return
    if args.suite not in LEARNING and (args.method or args.seed):
        cli.error("--method and --seed apply only to trained models")
    try:
        group = list(jobs(args.suite, args.model, args.method, args.seed))
    except ValueError as error:
        cli.error(str(error))
    dispatch(args, root, group)


if __name__ == "__main__":
    main()
