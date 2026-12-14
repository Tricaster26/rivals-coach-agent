from collections.abc import Iterator
from dataclasses import dataclass

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage

from coach.config import Settings
from coach.evaluation.number_check import numbers_not_in_data
from coach.findings.fact_sentences import match_frame_text
from coach.llm.model import create_llm
from coach.sources.api_client import AnalysisApiClient
from coach.sources.game_data import NameResolver
from coach.tools.hero_benchmark import HeroBenchmarkTool
from coach.tools.vs_my_usual import VsMyUsualTool

AGENT_SYSTEM_PROMPT = """You're a Marvel Rivals coach answering a player's question about the ranked match they just played, or about heroes in general. The player is ranked {rank_tier}. You can look things up with the tools you have, and numbers in your answer read best when they come from what the tools return, each labelled with what it is (typical, best 10%) and its comparison group (for example "Diamond+ Gambit wins"). The benchmark tool works for any hero in the game, not only the ones in this match. If you're not sure whether a name is a hero, look it up; the tool says when there's no such hero. Neither tool compares heroes with each other or says which hero to pick, and they don't say what to focus on or how to play, so answers work best staying with what they show. When a question is outside what the tools cover, or doesn't make sense, it's better to say so plainly and mention what you can look up than to answer from memory. Keep answers short."""

MATCH_CONTEXT = """

The match they just played:
{match_frame}"""

REPORT_CONTEXT = """

Earlier you sent the player this note about the match:

{report}"""

OUT_OF_LOOKUPS_CONTEXT = """

You've used all your lookups for this question, so answer now with what you found, and say plainly what the tools couldn't tell you."""

MAX_TOOL_ROUNDS = 3
MAX_PLAYER_QUESTIONS = 3
SEASON = "21"
DEFAULT_RANK_TIER = "all"
PLAYER_ROLE = "player"


@dataclass(frozen=True)
class ToolCallStarted:
    tool: str
    label: str


def player_rank_tier(match_performance: dict) -> str:
    for hero in match_performance["heroes"]:
        compared_with_rank = hero.get("comparedWithRank")
        if compared_with_rank:
            return compared_with_rank["rankTier"]
    return DEFAULT_RANK_TIER


def usage_of(message: AIMessage) -> dict:
    usage = message.usage_metadata or {}
    return {"inputTokens": usage.get("input_tokens"), "outputTokens": usage.get("output_tokens")}


def run_tool(tools_by_name: dict, tool_call: dict) -> str:
    tool = tools_by_name.get(tool_call["name"])
    if tool is None:
        return f"There's no tool called {tool_call['name']}."
    try:
        return tool.invoke(tool_call["args"])
    except Exception as error:
        return f"The tool couldn't run with those arguments: {error}"


def tool_replies_of(steps: list[dict]) -> list[str]:
    replies = []
    for step in steps:
        replies.extend(step.get("toolReplies", []))
    return replies


def tool_descriptions_of(tools_by_name: dict) -> list[str]:
    descriptions = []
    for tool in tools_by_name.values():
        descriptions.append(tool.description)
    return descriptions


def filled_argument(args: dict, name: str) -> str | None:
    value = args.get(name)
    if value is None or not str(value).strip():
        return None
    return str(value).strip()


def tool_call_label(tool_call: dict, rank_tier: str) -> str:
    args = tool_call.get("args", {})
    hero = filled_argument(args, "hero")
    if tool_call["name"] == "vs_my_usual":
        if hero:
            return f"Comparing your {hero} with your usual games"
        return "Comparing this match with your usual games"
    if tool_call["name"] == "hero_benchmark":
        tier = filled_argument(args, "rank_tier") or rank_tier
        stat = filled_argument(args, "stat")
        stat_text = f" {stat}" if stat else ""
        return f"Looking up {tier.capitalize()} {hero or 'hero'}{stat_text} benchmarks"
    return f"Using {tool_call['name']}"


def conversation_messages(conversation: list[dict]) -> list[BaseMessage]:
    messages: list[BaseMessage] = []
    for message in conversation:
        if message["role"] == PLAYER_ROLE:
            messages.append(HumanMessage(message["text"]))
        else:
            messages.append(AIMessage(message["text"]))
    return messages


def player_question_count(conversation: list[dict]) -> int:
    count = 0
    for message in conversation:
        if message["role"] == PLAYER_ROLE:
            count += 1
    return count


class ChatAgent:
    def __init__(self, settings: Settings, api_client: AnalysisApiClient, name_resolver: NameResolver, thinking: bool):
        self.api_client = api_client
        self.name_resolver = name_resolver
        self.llm = create_llm(settings, thinking)

    def tools_for(self, match_id: str, player_id: str, rank_tier: str) -> dict:
        benchmark_tool = HeroBenchmarkTool(self.api_client, self.name_resolver, SEASON, rank_tier).as_langchain_tool()
        usual_tool = VsMyUsualTool(self.api_client, self.name_resolver, match_id, player_id).as_langchain_tool()
        return {benchmark_tool.name: benchmark_tool, usual_tool.name: usual_tool}

    def answer(
        self, match_id: str, player_id: str, conversation: list[dict], report_text: str | None
    ) -> Iterator[ToolCallStarted | dict]:
        match_performance = self.api_client.get("match-performance", match_id, player_id)
        rank_tier = player_rank_tier(match_performance)
        match_frame = match_frame_text(
            {"result": match_performance["result"]}, match_performance, self.name_resolver.hero_names
        )
        tools_by_name = self.tools_for(match_id, player_id, rank_tier)
        llm_with_tools = self.llm.bind_tools(list(tools_by_name.values()))

        system_prompt = AGENT_SYSTEM_PROMPT.format(rank_tier=rank_tier.capitalize())
        system_prompt += MATCH_CONTEXT.format(match_frame=match_frame)
        if report_text:
            system_prompt += REPORT_CONTEXT.format(report=report_text)
        messages: list[BaseMessage] = [SystemMessage(system_prompt)] + conversation_messages(conversation)

        conversation_texts = [message["text"] for message in conversation]
        steps = []

        def finished_answer(response: AIMessage) -> dict:
            answer = str(response.content).strip() or None
            allowed_texts = (
                conversation_texts
                + [match_frame, report_text or ""]
                + tool_descriptions_of(tools_by_name)
                + tool_replies_of(steps)
            )
            numbers_not_in_tool_replies = numbers_not_in_data(answer, allowed_texts) if answer else []
            return {
                "answer": answer,
                "numbersNotInToolReplies": numbers_not_in_tool_replies,
                "rankTier": rank_tier,
                "steps": steps,
            }

        for _ in range(MAX_TOOL_ROUNDS):
            response: AIMessage = llm_with_tools.invoke(messages)
            messages.append(response)
            steps.append({"usage": usage_of(response), "toolCalls": response.tool_calls})
            if not response.tool_calls:
                yield finished_answer(response)
                return
            for tool_call in response.tool_calls:
                yield ToolCallStarted(tool_call["name"], tool_call_label(tool_call, rank_tier))
                tool_reply = run_tool(tools_by_name, tool_call)
                steps[-1].setdefault("toolReplies", []).append(tool_reply)
                messages.append(ToolMessage(content=tool_reply, tool_call_id=tool_call["id"]))

        messages[0] = SystemMessage(system_prompt + OUT_OF_LOOKUPS_CONTEXT)
        final_response: AIMessage = self.llm.invoke(messages)
        steps.append({"usage": usage_of(final_response), "toolCalls": [], "outOfLookups": True})
        yield finished_answer(final_response)
