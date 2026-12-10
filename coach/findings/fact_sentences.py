from coach.findings.hero_stat_findings import is_average

STAT_WORDS = {
    "damage": "damage",
    "damageTaken": "damage absorbed",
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


GAMES_WORD_BY_RESULT = {"win": "wins", "loss": "losses", "any": "games"}


def games_text(hero_name: str, rank_tier: str | None, rank_result: str) -> str:
    games_word = GAMES_WORD_BY_RESULT.get(rank_result, "games")
    if rank_tier is None:
        return f"{hero_name} {games_word} at your rank"
    return f"{rank_tier.capitalize()} {hero_name} {games_word}"


def comparison_text(stat_name: str, percentile: int) -> str:
    if stat_name == "damageTaken":
        if percentile > 50:
            return f"absorbed more than in {percentile}%"
        return f"absorbed less than in {100 - percentile}%"

    stat_words = STAT_WORDS.get(stat_name, stat_name)
    if percentile > 50:
        return f"more {stat_words} than in {percentile}%"
    less_word = "less" if stat_name in AMOUNT_STATS else "fewer"
    return f"{less_word} {stat_words} than in {100 - percentile}%"


def deaths_alongside_text(deaths_percentile: int) -> str:
    if is_average(deaths_percentile):
        return "without dying more than usual"
    return "while dying less than usual"


def offence_text(stat_name: str, offset_by: list[dict], strength_stats: set[str]) -> str:
    listed_parts = []
    stats_above = []
    for offsetting_stat in offset_by:
        offsetting_name = offsetting_stat["stat"]
        if offsetting_name in strength_stats:
            stats_above.append(STAT_WORDS.get(offsetting_name, offsetting_name))
            continue
        listed_parts.append(comparison_text(offsetting_name, offsetting_stat["percentile"]))
    listed_text = " and ".join(listed_parts)
    above_text = " and ".join(stats_above)
    given_up = f", as you gave up {STAT_WORDS.get(stat_name, stat_name)} for"

    if not listed_parts:
        return f"{given_up} the {above_text} above"
    if stats_above:
        return f"{given_up} the {above_text} above and {listed_text} of them"
    return f"{given_up} exceptional offence: {listed_text} of them"


KILLS_MEANING_BY_TONE = {
    "strength": ", so you were part of more eliminations",
    "weakness": ", so you were part of fewer eliminations",
}


def fact_sentence(finding: dict, hero_name: str, strength_stats: set[str]) -> str:
    stat_name = finding["stat"]
    games = games_text(hero_name, finding["rankTier"], finding.get("rankResult", "any"))
    comparison = comparison_text(stat_name, finding["percentile"])
    sentence = f"{hero_name}: {comparison} of {games}"
    if stat_name in AMOUNT_STATS and finding.get("thisMatchPerMin") is not None:
        sentence += f" ({per_min_text(finding['thisMatchPerMin'])})"

    if "deathsPercentile" in finding:
        deaths_alongside = deaths_alongside_text(finding["deathsPercentile"])
        sentence += f" {deaths_alongside}, so you played around your health well"
    elif stat_name == "damageTaken" and finding["role"] == "vanguard":
        sentence += ", so as a vanguard you weren't soaking up pressure for the team"
    elif stat_name == "kills":
        sentence += KILLS_MEANING_BY_TONE[finding["tone"]]
    if "offsetBy" in finding:
        sentence += offence_text(stat_name, finding["offsetBy"], strength_stats)
    return sentence + "."


def strength_stats_by_hero(strengths: list[dict]) -> dict[str, set[str]]:
    stats_by_hero: dict[str, set[str]] = {}
    for finding in strengths:
        hero_id = str(finding["hero"])
        stats_by_hero.setdefault(hero_id, set()).add(finding["stat"])
    return stats_by_hero


def play_order(hero: dict) -> int:
    return hero["order"]


def heroes_played_text(match_performance: dict, hero_names: dict[str, str]) -> str:
    heroes = []
    for hero in match_performance["heroes"]:
        if not hero.get("shortSample"):
            heroes.append(hero)
    heroes.sort(key=play_order)

    hero_parts = []
    for hero in heroes:
        hero_id = str(hero["heroId"])
        hero_name = hero_names.get(hero_id, hero_id)
        hero_parts.append(f"{hero_name} ({round(hero['shareOfMatch'] * 100)}% of the match)")
    if len(hero_parts) == 1:
        return f"You played {hero_parts[0]}."
    return f"You started on {hero_parts[0]}, then played " + ", then ".join(hero_parts[1:]) + "."


def match_frame_text(headline: dict, match_performance: dict, hero_names: dict[str, str]) -> str:
    heroes_text = heroes_played_text(match_performance, hero_names)
    return f"Match: {headline['result']}.\n{heroes_text}"


def with_fact_sentences(picks: dict[str, list[dict]], hero_names: dict[str, str]) -> dict[str, list[dict]]:
    stats_by_hero = strength_stats_by_hero(picks["strengths"])
    picks_with_facts = {}
    for tone_group, findings in picks.items():
        findings_with_facts = []
        for finding in findings:
            hero_id = str(finding["hero"])
            hero_name = hero_names.get(hero_id, hero_id)
            strength_stats = stats_by_hero.get(hero_id, set())
            finding_with_fact = dict(finding)
            finding_with_fact["hero"] = hero_name
            finding_with_fact["fact"] = fact_sentence(finding, hero_name, strength_stats)
            findings_with_facts.append(finding_with_fact)
        picks_with_facts[tone_group] = findings_with_facts
    return picks_with_facts
