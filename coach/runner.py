from collections.abc import Iterator
from dataclasses import dataclass
from typing import Literal

from langchain_ollama import ChatOllama

from coach.sources.api_client import AnalysisApiClient
from coach.config import RUNS_DIR, Settings
from coach.sources.game_data import NameResolver
from coach.pipeline.graph import build_graph
from coach.pipeline.nodes import CoachNodes
from coach.output.report import REPORT_FILE, build_report, report_markdown
from coach.output.run_log import RunLog

LlmStep = Literal["analyze_pre", "analyze_post", "write_takeaways"]

CONTEXT_TOKENS = 16384
MAX_OUTPUT_TOKENS = 8000
REVIEWER_MAX_OUTPUT_TOKENS = 4000

NEXT_LLM_STEP: dict[str, LlmStep] = {
    "fetch_pre": "analyze_pre",
    "fetch_post": "analyze_post",
    "analyze_post": "write_takeaways",
}

STEP_TEXT_FIELD: dict[LlmStep, str] = {
    "analyze_pre": "pre_analysis",
    "analyze_post": "post_analysis",
    "write_takeaways": "takeaways",
}


@dataclass(frozen=True)
class StepDone:
    step: LlmStep
    text: str


def create_llm(settings: Settings, thinking: bool) -> ChatOllama:
    return ChatOllama(
        model=settings.ollama_model,
        base_url=settings.ollama_url,
        reasoning=thinking,
        num_ctx=CONTEXT_TOKENS,
        num_predict=MAX_OUTPUT_TOKENS,
    )


def create_reviewer_llm(settings: Settings, thinking: bool) -> ChatOllama:
    return ChatOllama(
        model=settings.reviewer_model,
        base_url=settings.ollama_url,
        reasoning=thinking,
        num_ctx=CONTEXT_TOKENS,
        num_predict=REVIEWER_MAX_OUTPUT_TOKENS,
    )


class CoachRunner:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.api_client = AnalysisApiClient(settings.analysis_api_url, settings.analysis_api_key)
        self.name_resolver = NameResolver(settings.game_data_dir)
        self.last_run_log: RunLog | None = None

    def run(self, match_id: str, player_id: str, thinking: bool) -> Iterator[LlmStep | StepDone | dict]:
        llm = create_llm(self.settings, thinking)
        run_log = RunLog(RUNS_DIR, match_id)
        self.last_run_log = run_log
        nodes = CoachNodes(
            api_client=self.api_client,
            llm=llm,
            name_resolver=self.name_resolver,
            run_log=run_log,
        )
        graph = build_graph(nodes)

        final_state = {"match_id": match_id, "player_id": player_id}
        for update in graph.stream(final_state, stream_mode="updates"):
            for node_name, node_output in update.items():
                final_state.update(node_output)
                text_field = STEP_TEXT_FIELD.get(node_name)
                if text_field is not None:
                    yield StepDone(node_name, node_output[text_field])
                next_step = NEXT_LLM_STEP.get(node_name)
                if next_step is not None:
                    yield next_step

        report = build_report(final_state)
        run_log.save_json(REPORT_FILE, report)
        run_log.save_text("report.md", report_markdown(report))
        yield report
