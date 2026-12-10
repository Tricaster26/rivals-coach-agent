import json
from collections import Counter
from pathlib import Path

from coach.config import RUNS_DIR
from coach.evaluation.grader import grade_report
from coach.findings.pipeline import fact_sentences

GRADE_FILE = "3-grade.json"
MATCH_FRAME_FILE = "1-match-frame.txt"


def is_findings_run(run_folder: Path) -> bool:
    return (run_folder / "1-picks.json").is_file() and (run_folder / "report.md").is_file()


def grade_run(run_folder: Path) -> dict:
    picks = json.loads((run_folder / "1-picks.json").read_text(encoding="utf-8"))
    report = (run_folder / "report.md").read_text(encoding="utf-8")
    allowed_texts = fact_sentences(picks)
    frame_path = run_folder / MATCH_FRAME_FILE
    if frame_path.is_file():
        allowed_texts.append(frame_path.read_text(encoding="utf-8"))
    grade = grade_report(report, picks, allowed_texts)
    (run_folder / GRADE_FILE).write_text(json.dumps(grade, indent=2, ensure_ascii=False), encoding="utf-8")
    return grade


def check_name(problem: str) -> str:
    return problem.split(":")[0]


def main() -> None:
    problems_by_check = Counter()
    passed_runs = 0
    graded_runs = 0
    for run_folder in sorted(RUNS_DIR.iterdir()):
        if not is_findings_run(run_folder):
            continue
        grade = grade_run(run_folder)
        graded_runs += 1
        if grade["passed"]:
            passed_runs += 1
        print(f"\n{run_folder.name}: {grade['problemCount']} problems")
        for problem in grade["problems"]:
            print(f"  - {problem}")
            problems_by_check[check_name(problem)] += 1

    print(f"\nPassed {passed_runs} of {graded_runs} runs")
    for name, count in problems_by_check.most_common():
        print(f"  {name}: {count}")


if __name__ == "__main__":
    main()
