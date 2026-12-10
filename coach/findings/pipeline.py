import json
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from coach.config import RUNS_DIR, Settings
from coach.evaluation.grader import grade_report
from coach.evaluation.number_check import numbers_not_in_data
from coach.findings.fact_sentences import match_frame_text, with_fact_sentences
from coach.findings.hero_stat_findings import hero_stat_findings, pick_strengths_and_weaknesses
from coach.llm.ask import ask
from coach.llm.writer_prompt import WRITER_SYSTEM_PROMPT, fact_lines, writer_user_message
from coach.output.run_log import RunLog
from coach.llm.model import create_llm
from coach.sources.api_client import AnalysisApiClient
from coach.sources.game_data import NameResolver

FINDINGS_REPORT_FILE = "findings-report.json"

FindingsStep = Literal["find_facts", "write_report"]


@dataclass(frozen=True)
class FindingsStepDone:
    step: FindingsStep
    text: str


def role_by_hero_for(match_performance: dict, hero_roles: dict[str, str]) -> dict[str, str]:
    role_by_hero = {}
    for hero in match_performance["heroes"]:
        hero_id = hero["heroId"]
        role_by_hero[hero_id] = hero_roles.get(str(hero_id), "unknown")
    return role_by_hero


def fact_sentences(picks: dict[str, list[dict]]) -> list[str]:
    sentences = []
    for findings in picks.values():
        for finding in findings:
            sentences.append(finding["fact"])
    return sentences


def facts_markdown(picks: dict[str, list[dict]]) -> str:
    strengths_text = fact_lines(picks["strengths"])
    weaknesses_text = fact_lines(picks["weaknesses"])
    return f"**Strengths**\n\n{strengths_text}\n\n**Weaknesses**\n\n{weaknesses_text}"


def find_saved_findings_report(runs_dir: Path, match_id: str, player_id: str) -> dict | None:
    run_folders = sorted(runs_dir.glob(f"*-{match_id}"), reverse=True)
    for run_folder in run_folders:
        report_path = run_folder / FINDINGS_REPORT_FILE
        if not report_path.is_file():
            continue
        report = json.loads(report_path.read_text(encoding="utf-8"))
        if report.get("playerId") == player_id:
            return report
    return None


class FindingsRunner:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.api_client = AnalysisApiClient(settings.analysis_api_url, settings.analysis_api_key)
        self.name_resolver = NameResolver(settings.game_data_dir)
        self.last_run_log: RunLog | None = None

    def headline(self, match_context: dict) -> dict:
        result = match_context["result"]
        map_id = str(match_context["mapId"])
        return {
            "map": self.name_resolver.map_names.get(map_id, map_id),
            "result": result["result"],
            "score": result["score"],
            "eloChange": result["eloChange"],
        }

    def run(self, match_id: str, player_id: str, thinking: bool) -> Iterator[FindingsStep | FindingsStepDone | dict]:
        run_log = RunLog(RUNS_DIR, match_id)
        self.last_run_log = run_log

        yield "find_facts"
        match_context = self.api_client.get("match-context", match_id, player_id, "post")
        match_performance = self.api_client.get("match-performance", match_id, player_id)
        role_by_hero = role_by_hero_for(match_performance, self.name_resolver.hero_roles)
        findings = hero_stat_findings(match_performance, role_by_hero)
        picks = with_fact_sentences(pick_strengths_and_weaknesses(findings), self.name_resolver.hero_names)
        headline = self.headline(match_context)
        match_frame = match_frame_text(headline, match_performance, self.name_resolver.hero_names)
        run_log.save_json("1-picks.json", picks)
        run_log.save_text("1-match-frame.txt", match_frame)
        yield FindingsStepDone("find_facts", facts_markdown(picks))

        yield "write_report"
        llm = create_llm(self.settings, thinking)
        user_message = writer_user_message(match_frame, picks)
        report_text = ask(llm, run_log, "2-write-report", WRITER_SYSTEM_PROMPT, user_message)
        allowed_texts = [match_frame] + fact_sentences(picks)
        numbers_not_in_facts = numbers_not_in_data(report_text, allowed_texts)
        run_log.save_json("3-number-check.json", {"numbersNotInFacts": numbers_not_in_facts})
        run_log.save_json("3-grade.json", grade_report(report_text, picks, allowed_texts))

        report = {
            "matchId": match_id,
            "playerId": player_id,
            "headline": headline,
            "facts": picks,
            "report": report_text,
        }
        run_log.save_json(FINDINGS_REPORT_FILE, report)
        run_log.save_text("report.md", report_text)
        yield report
