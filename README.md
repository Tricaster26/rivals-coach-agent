# Rivals Coach Agent (In Progress)

An LLM coaching agent for Marvel Rivals. Given one ranked match and a player, it writes a short report on what went well and what didn't, then answers the player's questions about the match using tools.

It runs on a local `qwen3.5:9b` served through [Ollama](https://ollama.com) (set `OLLAMA_MODEL` in `.env`; `OLLAMA_URL` defaults to `http://localhost:11434`). Match data comes from a separate stats backend's `/analysis/*` endpoints.

## How it works

**Report: code judges, the LLM writes.** Code compares each of the player's stats with other players' games on the same hero, at the same rank tier, with the same result (wins with wins, losses with losses). It weights the findings, picks the top strengths and weaknesses, and turns each into a finished sentence. The LLM only writes those sentences up as a short note. A number check then flags any number that isn't in the facts.

```
match data → findings (code) → fact sentences (code) → writer (LLM) → number check + grader
```

**Chat: the LLM calls tools.** After the report, the player can ask questions. The model answers with tools that return short, finished sentences, each naming its comparison group:

| Tool | Answers |
| --- | --- |
| `hero_benchmark` | Typical and best-10% stats per minute for a hero at a rank tier, wins vs losses, or where a given value falls |
| `vs_my_usual` | This match against the player's own last 20 ranked games on each hero they played |

Every answer goes through the number check against the tool replies.

## Layout

| Folder | What's in it |
| --- | --- |
| `coach/findings/` | Findings, weights, fact sentences, and the report pipeline |
| `coach/llm/` | The model, the call helper, and the writer prompt |
| `coach/tools/` | The chat tools |
| `coach/agent/` | The chat loop (model ⇄ tools) |
| `coach/evaluation/` | Number check, grader, and the brief for the Claude judge |
| `coach/sources/` | Analysis API client and game data names |
| `docs/` | Tool catalogue |

## Usage

Write a report for one match:

```
python run.py --match <matchId> --player <playerId> [--no-thinking]
```

The report is printed and saved, with the facts, prompt and output, to `runs/<timestamp>-<matchId>/`.

Ask the chat tools a set of test questions:

```
python try_tools.py [--match <matchId> --player <playerId>] [--question "..."]
```

Regrade every saved report:

```
python grade_runs.py
```

Run the server for the website (port 8000):

```
python server.py
```

It serves `GET /coach/eligibility`, `POST /coach` (the report, streamed) and `POST /coach/chat` (an answer, streamed; 3 questions per review).
