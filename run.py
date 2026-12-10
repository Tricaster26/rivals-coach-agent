import argparse
import json
import sys

from coach.config import load_settings
from coach.findings.pipeline import FindingsRunner
from coach.output.run_log import RunLog
from coach.sources.api_client import AnalysisApiError

TEST_MATCH_ID = "5026135_1792074134_1231047_11001_22"
TEST_PLAYER_ID = "1148577256"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Coach one player on one ranked match.")
    parser.add_argument("--match", default=TEST_MATCH_ID)
    parser.add_argument("--player", default=TEST_PLAYER_ID)
    parser.add_argument("--thinking", action=argparse.BooleanOptionalAction, default=True)
    return parser.parse_args()


def print_usage(run_log: RunLog) -> None:
    total_tokens = 0
    for row in run_log.usage_rows:
        print(f"  {row['step']}: {row['inputTokens']} in + {row['outputTokens']} out")
        total_tokens += row["totalTokens"] or 0
    print(f"  total: {total_tokens} tokens")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    args = parse_args()
    settings = load_settings()
    print(f"Findings report for match {args.match}, player {args.player}, with {settings.ollama_model}")
    runner = FindingsRunner(settings)
    report = None
    try:
        for event in runner.run(args.match, args.player, args.thinking):
            if isinstance(event, dict):
                report = event
    except AnalysisApiError as error:
        raise SystemExit(str(error)) from error

    run_folder = runner.last_run_log.folder
    number_check = json.loads((run_folder / "3-number-check.json").read_text(encoding="utf-8"))
    print()
    print(report["report"])
    print()
    print(f"Numbers not in the facts: {number_check['numbersNotInFacts'] or 'none'}")
    print("Token usage:")
    print_usage(runner.last_run_log)
    print(f"Run saved to {run_folder}")


if __name__ == "__main__":
    main()
