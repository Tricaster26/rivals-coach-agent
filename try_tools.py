import argparse
import json

from coach.agent.chat import PLAYER_ROLE, ChatAgent, ToolCallStarted
from coach.config import RUNS_DIR, load_settings
from coach.output.run_log import RunLog
from coach.sources.api_client import AnalysisApiClient
from coach.sources.game_data import NameResolver

DEFAULT_QUESTIONS = [
    "Is 1,500 healing per minute good on Luna Snow?",
    "What does a good Gambit game look like?",
    "How many deaths per minute is normal for Magneto when you win?",
    "Should I care about my assists on Psylocke?",
    "What's the best team comp against Hela?",
    "Is 5,000 healing per minute good on Psylocke?",
    "How good is Batman's damage?",
    "What's my win rate on Gambit?",
    "Was this a normal game for me?",
    "Did I die more than usual this match?",
    "How did my Gambit compare to my usual?",
    "What hero would be better here?",
]
TEST_MATCH_ID = "5026171_1791724279_1290008_11001_22"
TEST_PLAYER_ID = "1148577256"


def answer_question(agent: ChatAgent, match_id: str, player_id: str, question: str) -> dict:
    conversation = [{"role": PLAYER_ROLE, "text": question}]
    for event in agent.answer(match_id, player_id, conversation, None):
        if isinstance(event, ToolCallStarted):
            print(f"  {event.label}")
        else:
            return {"question": question, **event}
    return {"question": question, "answer": None}


def main() -> None:
    parser = argparse.ArgumentParser(description="Try the agent's tools on a few questions with the local LLM.")
    parser.add_argument("--question", action="append", help="Ask this instead of the default questions (repeatable).")
    parser.add_argument("--thinking", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--match", default=TEST_MATCH_ID)
    parser.add_argument("--player", default=TEST_PLAYER_ID)
    args = parser.parse_args()

    settings = load_settings()
    api_client = AnalysisApiClient(settings.analysis_api_url, settings.analysis_api_key)
    agent = ChatAgent(settings, api_client, NameResolver(settings.game_data_dir), args.thinking)

    run_log = RunLog(RUNS_DIR, "tools")
    results = []
    for question in args.question or DEFAULT_QUESTIONS:
        print(f"\nQ: {question}")
        result = answer_question(agent, args.match, args.player, question)
        results.append(result)
        for step in result.get("steps", []):
            for tool_call in step["toolCalls"]:
                print(f"  tool call: {tool_call['name']}({json.dumps(tool_call['args'])})")
            print(f"  tokens: {step['usage']}")
        print(f"A: {result['answer']}")
        print(f"  numbers not in tool replies: {result.get('numbersNotInToolReplies')}")
    run_log.save_json("tool-answers.json", results)
    print(f"\nSaved to {run_log.folder}")


if __name__ == "__main__":
    main()
