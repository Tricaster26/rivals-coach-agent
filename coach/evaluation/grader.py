import re

from coach.evaluation.number_check import numbers_not_in_data

STRENGTHS_HEADING = re.compile(r"what went well", re.IGNORECASE)
WEAKNESSES_HEADING = re.compile(r"what didn['’]?t", re.IGNORECASE)
MAX_WORDS = 150
MIN_HERO_WORD_LENGTH = 4

DAMAGE_TAKEN_WORDS = re.compile(
    r"damage (you )?(taken|took)|\b(took|tak(e|es|en|ing))\b[^.]{0,25}\bdamage\b|\bsoak|\babsorb",
    re.IGNORECASE,
)

STAT_WORDS = {
    "damageTaken": DAMAGE_TAKEN_WORDS,
    "damage": re.compile(r"\bdamage\b", re.IGNORECASE),
    "healing": re.compile(r"\bheal(s|ed|ing|er|ers)?\b", re.IGNORECASE),
    "deaths": re.compile(r"\bdeaths?\b|\bdying\b|\bdied\b|\bdie\b", re.IGNORECASE),
    "kills": re.compile(r"\bkills?\b|\bkilling\b", re.IGNORECASE),
    "finalHits": re.compile(r"final (hits?|blows?)", re.IGNORECASE),
    "assists": re.compile(r"\bassist", re.IGNORECASE),
}

OTHER_STAT_WORDS = re.compile(r"\baccuracy\b|\bultimates?\b|\bults?\b|\bcrits?\b|\bheadshots?\b|\belims?\b|\beliminations?\b", re.IGNORECASE)

LEAK_PHRASES = [
    re.compile(r"in the data", re.IGNORECASE),
    re.compile(r"\bwe\b|\bour\b", re.IGNORECASE),
    re.compile(r"\bpeers?\b", re.IGNORECASE),
    re.compile(r"of average", re.IGNORECASE),
    re.compile(r"top tier", re.IGNORECASE),
    re.compile(r"\bbenchmarks?\b", re.IGNORECASE),
]

SENTENCE_END = re.compile(r"(?<=[.!?])\s+|\n+")


def shown_percentile(percentile: int) -> int:
    if percentile > 50:
        return percentile
    return 100 - percentile


def text_without_damage_taken(text: str) -> str:
    return DAMAGE_TAKEN_WORDS.sub(" ", text)


def mentions_stat(text: str, stat_name: str) -> bool:
    if stat_name == "damage":
        text = text_without_damage_taken(text)
    return bool(STAT_WORDS[stat_name].search(text))


def mentions_hero(report: str, hero_name: str) -> bool:
    report_lower = report.lower()
    for name_word in hero_name.lower().split():
        if len(name_word) >= MIN_HERO_WORD_LENGTH and name_word in report_lower:
            return True
    return hero_name.lower() in report_lower


def mentions_other_stat(text: str, stat_name: str) -> bool:
    for other_stat_name in STAT_WORDS:
        if other_stat_name != stat_name and mentions_stat(text, other_stat_name):
            return True
    return False


def mentions_percentile(text: str, percentile: int) -> bool:
    return bool(re.search(rf"\b{percentile}\s*(%|percent)", text))


def split_sections(report: str) -> dict[str, str]:
    strengths_match = STRENGTHS_HEADING.search(report)
    weaknesses_match = WEAKNESSES_HEADING.search(report)
    if strengths_match is None or weaknesses_match is None:
        return {}
    if strengths_match.start() < weaknesses_match.start():
        return {
            "strengths": report[strengths_match.end() : weaknesses_match.start()],
            "weaknesses": report[weaknesses_match.end() :],
        }
    return {
        "strengths": report[strengths_match.end() :],
        "weaknesses": report[weaknesses_match.end() : strengths_match.start()],
    }


def sentences_of(text: str) -> list[str]:
    sentences = []
    for sentence in SENTENCE_END.split(text):
        if sentence.strip():
            sentences.append(sentence)
    return sentences


def stats_in_facts(picks: dict[str, list[dict]]) -> set[str]:
    stats = set()
    for findings in picks.values():
        for finding in findings:
            stats.add(finding["stat"])
            if "deathsPercentile" in finding:
                stats.add("deaths")
            for offsetting_stat in finding.get("offsetBy", []):
                stats.add(offsetting_stat["stat"])
    return stats


def fact_problems(finding: dict, tone_group: str, report: str, sections: dict[str, str]) -> list[str]:
    problems = []
    hero_name = finding["hero"]
    stat_name = finding["stat"]
    percentile = shown_percentile(finding["percentile"])
    label = f"{hero_name} {stat_name}"

    if not mentions_hero(report, hero_name):
        problems.append(f"hero named: {hero_name} is missing")

    sentences = sentences_of(report)
    sentences_with_fact = []
    for index, sentence in enumerate(sentences):
        if not mentions_stat(sentence, stat_name):
            continue
        for nearby_sentence in sentences[max(index - 1, 0) : index + 2]:
            is_own_sentence = nearby_sentence is sentence
            if not is_own_sentence and mentions_other_stat(nearby_sentence, stat_name):
                continue
            if mentions_percentile(nearby_sentence, percentile):
                sentences_with_fact.append(sentence)
                break
    if not sentences_with_fact:
        problems.append(f"percentile kept: {label} lost its {percentile}%")

    expected_section = sections.get(tone_group)
    if expected_section is None:
        return problems
    if sentences_with_fact:
        in_right_section = any(sentence in expected_section for sentence in sentences_with_fact)
    else:
        in_right_section = mentions_stat(expected_section, stat_name)
    if not in_right_section:
        problems.append(f"right section: {label} is not under its {tone_group} heading")
    return problems


def report_problems(report: str, picks: dict[str, list[dict]], allowed_texts: list[str]) -> list[str]:
    problems = []
    fact_stats = stats_in_facts(picks)
    if "damageTaken" in fact_stats:
        fact_stats.add("damage")
    for stat_name in STAT_WORDS:
        if stat_name not in fact_stats and mentions_stat(report, stat_name):
            problems.append(f"invented stat: mentions {stat_name}, which no fact has")
    facts_text = " ".join(allowed_texts).lower()
    for other_match in OTHER_STAT_WORDS.finditer(report):
        if other_match.group().lower() in facts_text:
            continue
        problems.append(f"invented stat: mentions '{other_match.group()}'")

    for leak_phrase in LEAK_PHRASES:
        for leak_match in leak_phrase.finditer(report):
            problems.append(f"leak phrase: '{leak_match.group()}'")

    if not STRENGTHS_HEADING.search(report) or not WEAKNESSES_HEADING.search(report):
        problems.append("structure: a section heading is missing")
    word_count = len(report.split())
    if word_count > MAX_WORDS:
        problems.append(f"structure: {word_count} words, over {MAX_WORDS}")

    for number_text in numbers_not_in_data(report, allowed_texts):
        problems.append(f"numbers: {number_text} is not in the facts")
    return problems


def grade_report(report: str, picks: dict[str, list[dict]], allowed_texts: list[str]) -> dict:
    sections = split_sections(report)
    problems = []
    for tone_group, findings in picks.items():
        for finding in findings:
            problems.extend(fact_problems(finding, tone_group, report, sections))
    problems.extend(report_problems(report, picks, allowed_texts))
    return {"passed": not problems, "problemCount": len(problems), "problems": problems}
