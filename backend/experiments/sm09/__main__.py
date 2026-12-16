"""Run StudyMate SM-09 validation in a disposable database."""
import argparse
import json
from pathlib import Path
import sys

from .boundary import boundary
from .lab import read_json
from .load import load
from .quality import quality, review_template, score
from .retrieval import retrieval


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="Write JSON to this file")
    commands = parser.add_subparsers(dest="command", required=True)

    paid = commands.add_parser("bounded", help="Run one isolated Flash quality and ASGI batch")
    paid.add_argument("--confirm-paid", action="store_true", required=True)
    paid.add_argument("--directory", type=Path, required=True, help="New, private report directory")

    content = commands.add_parser("quality", help="Record 50 model results for manual review")
    content.add_argument("--provider", choices=("demo", "deepseek"), default="demo")

    review = commands.add_parser("review-template", help="Create a blank scoring sheet for one reviewer")
    review.add_argument("quality_report", type=Path)
    review.add_argument("--reviewer", required=True)

    scores = commands.add_parser("score", help="Compare independent reviews and score each quality dimension")
    scores.add_argument("quality_report", type=Path)
    scores.add_argument("reports", type=Path, nargs="+")
    scores.add_argument("--resolution", type=Path, help="Document final decisions for disputed cases")

    retrieval_command = commands.add_parser("retrieval", help="Measure Recall@6 for 20 Chinese queries")
    retrieval_command.add_argument("--tokenizer-json", type=Path)

    replay = commands.add_parser("boundary", help="Replay V01–V14 and link recorded evidence")
    replay.add_argument("--case", action="append", default=[])
    replay.add_argument("--offline", action="store_true", help="Skip tests requiring the ASGI client")
    replay.add_argument("--evidence", action="append", type=Path, default=[])

    performance = commands.add_parser("load", help="Measure 10 users, 1,000 attempts and Worker recovery")
    performance.add_argument("--provider", choices=("demo", "deepseek"), default="demo")
    performance.add_argument("--transport", choices=("service", "asgi"), default="service")
    performance.add_argument("--rounds", type=int, default=10)

    args = parser.parse_args()
    try:
        match args.command:
            case "bounded":
                from .bounded import run_batch
                result = run_batch(args.directory)
            case "quality":
                result = quality(args.provider)
            case "review-template":
                result = review_template(read_json(args.quality_report), args.reviewer)
            case "score":
                adjudication = read_json(args.resolution) if args.resolution else None
                result = score(read_json(args.quality_report), [read_json(path) for path in args.reports], adjudication)
            case "retrieval":
                result = retrieval(args.tokenizer_json)
            case "boundary":
                result = boundary(args.case, args.offline, args.evidence)
            case "load":
                result = load(args.provider, args.transport, args.rounds)
    except (KeyError, OSError, ValueError) as exc:
        parser.exit(2, f"SM-09: {exc}\n")
    output = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.out:
        args.out.write_text(output, encoding="utf-8")
        print(args.out)
    else:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
        print(output, end="")


if __name__ == "__main__":
    main()
