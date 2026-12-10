WRITER_SYSTEM_PROMPT = """You're a Marvel Rivals coach writing a short note to a player about the match they just played. You'll get a line about the match and a few facts about how they played, already sorted into strengths and weaknesses. Each fact compares this match with other players' games on the same hero, so the reading is already done.

Talk to the player as "you". The facts read best when each keeps its own hero, stat, percentage and comparison as given. The match line is there for context rather than as something to build on.

Keep it short, in two sections headed **What went well** and **What didn't**, with about a sentence per fact. When a section has no facts, a single plain sentence that this match had no clear strengths, or no clear weaknesses, is enough. Weaknesses are worth naming plainly as weaknesses; this note isn't about how to fix them."""


def fact_lines(findings: list[dict]) -> str:
    if not findings:
        return "- none"
    lines = []
    for finding in findings:
        lines.append(f"- {finding['fact']}")
    return "\n".join(lines)


def writer_user_message(match_frame: str, picks: dict[str, list[dict]]) -> str:
    strengths_text = fact_lines(picks["strengths"])
    weaknesses_text = fact_lines(picks["weaknesses"])
    return f"{match_frame}\n\nStrengths:\n{strengths_text}\n\nWeaknesses:\n{weaknesses_text}"
