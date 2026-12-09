from dataclasses import dataclass

from coach.config import RUNS_DIR, Settings
from coach.evaluation.number_check import numbers_not_in_data
from coach.findings.fact_sentences import with_fact_sentences
from coach.findings.hero_stat_findings import hero_stat_findings, pick_strengths_and_weaknesses
from coach.llm.ask import ask
from coach.llm.writer_prompt import WRITER_SYSTEM_PROMPT, writer_user_message
from coach.output.run_log import RunLog
from coach.runner import create_llm
from coach.sources.api_client import AnalysisApiClient
from coach.sources.game_data import NameResolver


@dataclass(frozen=True)
class FindingsReport:
    report: str
    numbers_not_in_facts: list[str]
    run_log: RunLog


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


def run_findings_report(settings: Settings, match_id: str, player_id: str, thinking: bool) -> FindingsReport:
    api_client = AnalysisApiClient(settings.analysis_api_url, settings.analysis_api_key)
    name_resolver = NameResolver(settings.game_data_dir)
    run_log = RunLog(RUNS_DIR, match_id)

    match_context = api_client.get("match-context", match_id, player_id, "post")
    match_performance = api_client.get("match-performance", match_id, player_id)
    role_by_hero = role_by_hero_for(match_performance, name_resolver.hero_roles)
    findings = hero_stat_findings(match_performance, role_by_hero)
    picks = with_fact_sentences(pick_strengths_and_weaknesses(findings), name_resolver.hero_names)
    run_log.save_json("1-picks.json", picks)

    result = match_context["result"]["result"]
    llm = create_llm(settings, thinking)
    user_message = writer_user_message(result, picks)
    report = ask(llm, run_log, "2-write-report", WRITER_SYSTEM_PROMPT, user_message)
    run_log.save_text("report.md", report)

    numbers_not_in_facts = numbers_not_in_data(report, fact_sentences(picks))
    run_log.save_json("3-number-check.json", {"numbersNotInFacts": numbers_not_in_facts})
    return FindingsReport(report, numbers_not_in_facts, run_log)
