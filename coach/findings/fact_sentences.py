from coach.findings.hero_stat_findings import is_average

STAT_WORDS = {
    "damage": "damage",
    "damageTaken": "damage taken",
    "healing": "healing",
    "deaths": "deaths",
    "kills": "kills",
    "finalHits": "final hits",
    "assists": "assists",
}
AMOUNT_STATS = {"damage", "damageTaken", "healing"}
BIG_NUMBER = 100


def per_min_text(value: float) -> str:
    if value >= BIG_NUMBER:
        return f"{round(value):,} per min"
    return f"{round(value, 2)} per min"


def games_text(hero_name: str, rank_tier: str | None) -> str:
    if rank_tier is None:
        return f"games on {hero_name} at your rank"
    return f"{rank_tier.capitalize()} games on {hero_name}"


def comparison_text(stat_name: str, percentile: int) -> str:
    if stat_name == "damageTaken":
        if percentile > 50:
            return f"took more damage than in {percentile}%"
        return f"took less damage than in {100 - percentile}%"

    stat_words = STAT_WORDS.get(stat_name, stat_name)
    if percentile > 50:
        return f"more {stat_words} than in {percentile}%"
    less_word = "less" if stat_name in AMOUNT_STATS else "fewer"
    return f"{less_word} {stat_words} than in {100 - percentile}%"


def deaths_alongside_text(deaths_percentile: int) -> str:
    if is_average(deaths_percentile):
        return "while your deaths stayed around average"
    return f"while having fewer deaths than in {100 - deaths_percentile}% of them"


def offence_text(offset_by: list[dict]) -> str:
    parts = []
    for offsetting_stat in offset_by:
        parts.append(comparison_text(offsetting_stat["stat"], offsetting_stat["percentile"]))
    return " and ".join(parts)


def fact_sentence(finding: dict, hero_name: str) -> str:
    stat_name = finding["stat"]
    games = games_text(hero_name, finding["rankTier"])
    comparison = comparison_text(stat_name, finding["percentile"])
    per_min = per_min_text(finding["thisMatchPerMin"])
    sentence = f"{hero_name}: {comparison} of {games} ({per_min})"

    if "deathsPercentile" in finding:
        deaths_alongside = deaths_alongside_text(finding["deathsPercentile"])
        sentence += f" {deaths_alongside}, so you played around your health well"
    elif stat_name == "damageTaken" and finding["role"] == "vanguard":
        sentence += ", so as a vanguard you weren't soaking damage for the team"
    if "offsetBy" in finding:
        sentence += f", but that came with exceptional offence: {offence_text(finding['offsetBy'])} of them"
    return sentence + "."


def with_fact_sentences(picks: dict[str, list[dict]], hero_names: dict[str, str]) -> dict[str, list[dict]]:
    picks_with_facts = {}
    for tone_group, findings in picks.items():
        findings_with_facts = []
        for finding in findings:
            hero_id = str(finding["hero"])
            hero_name = hero_names.get(hero_id, hero_id)
            finding_with_fact = dict(finding)
            finding_with_fact["hero"] = hero_name
            finding_with_fact["fact"] = fact_sentence(finding, hero_name)
            findings_with_facts.append(finding_with_fact)
        picks_with_facts[tone_group] = findings_with_facts
    return picks_with_facts
