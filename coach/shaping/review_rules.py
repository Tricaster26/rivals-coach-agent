from coach.shaping.display_numbers import STAT_WORDS, per_min_text, percent_text

AMOUNT_STATS = {"damage", "damageTaken", "healing"}
TRIVIAL_AMOUNT_PER_MIN = 100
ROLE_NEUTRAL_STATS = ["deaths", "kills", "finalHits"]
SECONDARY_STATS_BY_ROLE = {
    "vanguard": {"assists", "healing"},
    "duelist": {"assists", "healing"},
    "support": set(),
}
SECONDARY_WEIGHT = 0.5

HIGH_PERCENTILE = 75
LOW_PERCENTILE = 20
DEATHS_CONCERNING_PERCENTILE = 80
DEATHS_GOOD_PERCENTILE = 25
AVERAGE_BAND_LOW = 35
AVERAGE_BAND_HIGH = 60

DECIDES_RESULTS_REASON = "decides your results; outside your usual"
DECIDES_RESULTS_MIN_PRIORITY = 0.75

EXCEPTIONAL_TAIL_PERCENT = 15
VERY_TAIL_PERCENT = 35
EVEN_TEAM_SHARE = 0.17
SHARE_EXCEPTIONAL_DEVIATION = 0.75
SHARE_VERY_DEVIATION = 0.3


def strength_from_percentile(percentile: int | None) -> str | None:
    if percentile is None:
        return None
    tail_percent = min(percentile, 100 - percentile)
    if tail_percent <= EXCEPTIONAL_TAIL_PERCENT:
        return "exceptional"
    if tail_percent <= VERY_TAIL_PERCENT:
        return "very"
    return "mild"


def strength_from_share(share: float) -> str:
    deviation = abs(share - EVEN_TEAM_SHARE) / EVEN_TEAM_SHARE
    if deviation >= SHARE_EXCEPTIONAL_DEVIATION:
        return "exceptional"
    if deviation >= SHARE_VERY_DEVIATION:
        return "very"
    return "mild"


STRENGTH_ADVERBS = {"exceptional": "exceptionally", "very": "very", "mild": "mildly"}


def share_strength_text(share: float) -> str:
    if share == EVEN_TEAM_SHARE:
        return "about even"
    direction = "high" if share > EVEN_TEAM_SHARE else "low"
    return f"{STRENGTH_ADVERBS[strength_from_share(share)]} {direction}"


def is_trivial(stat_name: str, stat: dict) -> bool:
    if stat_name not in AMOUNT_STATS:
        return False
    recent_median = stat.get("recentMedianPerMin")
    return recent_median is not None and recent_median < TRIVIAL_AMOUNT_PER_MIN


def percentile_reason(stat_name: str, percentile: int | None) -> str | None:
    if percentile is None:
        return None
    if stat_name == "deaths":
        if percentile >= DEATHS_CONCERNING_PERCENTILE:
            return "concerning: many deaths for this hero"
        if percentile <= DEATHS_GOOD_PERCENTILE:
            return "good: few deaths for this hero"
        return None
    if percentile >= HIGH_PERCENTILE:
        return "high for this hero"
    if percentile <= LOW_PERCENTILE:
        return "low for this hero"
    return None


def decides_results_and_outside_usual(stat: dict) -> bool:
    separates = stat.get("separatesRecentWinsAndLosses") is True
    outside_usual = stat.get("vsRecentGames") in ("higher", "lower")
    return separates and outside_usual


def reasons_stat_is_notable(stat_name: str, stat: dict) -> list[str]:
    reasons = []
    reason_from_percentile = percentile_reason(stat_name, stat.get("higherThanPercentOfRankGames"))
    if reason_from_percentile is not None:
        reasons.append(reason_from_percentile)
    if decides_results_and_outside_usual(stat):
        reasons.append(DECIDES_RESULTS_REASON)
    return reasons


def compared_games_text(rank_tier: str | None) -> str:
    if rank_tier is None:
        return "games on this hero by players at your rank"
    return f"games on this hero by {rank_tier.capitalize()} players"


def rank_standing(stat_name: str, percentile: int | None, rank_tier: str | None) -> str | None:
    if percentile is None:
        return None
    compared_games = compared_games_text(rank_tier)
    if AVERAGE_BAND_LOW <= percentile <= AVERAGE_BAND_HIGH:
        return f"around average for {compared_games}"
    stat_words = STAT_WORDS.get(stat_name, stat_name)
    if percentile > 50:
        more_than = f"more {stat_words} than {percentile}%"
        if stat_name == "deaths":
            return f"{more_than} of {compared_games}"
        return f"top {max(100 - percentile, 1)}% of {compared_games} ({more_than})"
    less_word = "less" if stat_name in AMOUNT_STATS else "fewer"
    less_than = f"{less_word} {stat_words} than {100 - percentile}%"
    if stat_name == "deaths":
        return f"{less_than} of {compared_games}"
    return f"bottom {max(percentile, 1)}% of {compared_games} ({less_than})"


VS_YOUR_RECENT_GAMES_WORDS = {
    "higher": "higher than your usual on this hero",
    "lower": "lower than your usual on this hero",
    "inRange": "within your usual range on this hero",
}


def vs_your_recent_games(stat: dict) -> str | None:
    recent_median = stat.get("recentMedianPerMin")
    comparison_words = VS_YOUR_RECENT_GAMES_WORDS.get(stat.get("vsRecentGames"))
    if recent_median is None or comparison_words is None:
        return None
    return f"{comparison_words} (your median {per_min_text(recent_median)})"


def wins_vs_losses(stat: dict) -> str | None:
    wins_median = stat.get("recentWinsMedianPerMin")
    losses_median = stat.get("recentLossesMedianPerMin")
    differs = stat.get("separatesRecentWinsAndLosses")
    if wins_median is None or losses_median is None or differs is None:
        return None

    wins_text = per_min_text(wins_median)
    losses_text = per_min_text(losses_median)
    if not differs:
        return f"no clear difference between your wins ({wins_text}) and losses ({losses_text})"

    direction = "higher" if wins_median > losses_median else "lower"
    sentence = f"{direction} in your wins ({wins_text}) than your losses ({losses_text})"
    resembles = stat.get("thisMatchResembles")
    if resembles == "recentWins":
        sentence += f"; this match ({per_min_text(stat['thisMatchPerMin'])}) looked like your wins"
    elif resembles == "recentLosses":
        sentence += f"; this match ({per_min_text(stat['thisMatchPerMin'])}) looked like your losses"
    return sentence


def priority_score(percentile: int | None, reasons: list[str], is_secondary: bool) -> float:
    score = 0.0
    if percentile is not None:
        score = abs(percentile - 50) / 50
    if DECIDES_RESULTS_REASON in reasons:
        score = max(score, DECIDES_RESULTS_MIN_PRIORITY)
    if is_secondary:
        score = score * SECONDARY_WEIGHT
    return round(score, 2)


def review_stat(stat_name: str, stat: dict, role: str, rank_tier: str | None) -> dict:
    percentile = stat.get("higherThanPercentOfRankGames")
    is_secondary = stat_name in SECONDARY_STATS_BY_ROLE.get(role, set())
    reasons = reasons_stat_is_notable(stat_name, stat)

    reviewed = {"priorityScore": priority_score(percentile, reasons, is_secondary)}
    if is_secondary:
        reviewed["secondary"] = True
    if reasons:
        reviewed["reasons"] = reasons
    reviewed["thisMatchTotal"] = stat["thisMatchTotal"]
    reviewed["thisMatchPerMin"] = stat["thisMatchPerMin"]
    reviewed["recentMedianPerMin"] = stat.get("recentMedianPerMin")
    vs_your_recent_games_sentence = vs_your_recent_games(stat)
    if vs_your_recent_games_sentence is not None:
        reviewed["vsYourRecentGames"] = vs_your_recent_games_sentence
    reviewed["recentWinsMedianPerMin"] = stat.get("recentWinsMedianPerMin")
    reviewed["recentLossesMedianPerMin"] = stat.get("recentLossesMedianPerMin")
    reviewed["rankStanding"] = rank_standing(stat_name, percentile, rank_tier)
    reviewed["strength"] = strength_from_percentile(percentile)
    reviewed["differsInYourWinsAndLosses"] = stat.get("separatesRecentWinsAndLosses")
    reviewed["thisMatchResembles"] = stat.get("thisMatchResembles")
    wins_vs_losses_sentence = wins_vs_losses(stat)
    if wins_vs_losses_sentence is not None:
        reviewed["winsVsLosses"] = wins_vs_losses_sentence
    return reviewed


def priority_of(stat_entry: tuple[str, dict]) -> float:
    return stat_entry[1]["priorityScore"]


def review_hero(hero: dict, role: str) -> dict:
    reviewed_hero = {}
    for field_name, value in hero.items():
        if field_name != "stats":
            reviewed_hero[field_name] = value

    if hero.get("shortSample"):
        totals_only = {}
        for stat_name, stat in hero["stats"].items():
            totals_only[stat_name] = stat["thisMatchTotal"]
        reviewed_hero["totalsOnly"] = totals_only
        return reviewed_hero

    compared_with_rank = hero.get("comparedWithRank") or {}
    rank_tier = compared_with_rank.get("rankTier")
    reviewed_stats = {}
    for stat_name, stat in hero["stats"].items():
        if is_trivial(stat_name, stat):
            continue
        reviewed_stats[stat_name] = review_stat(stat_name, stat, role, rank_tier)

    stats_by_priority = sorted(reviewed_stats.items(), key=priority_of, reverse=True)
    reviewed_hero["stats"] = dict(stats_by_priority)
    return reviewed_hero


def review_team(team: dict, changed_role: bool) -> dict:
    reviewed_team = {}
    for stat_name, team_stat in team.items():
        kept_fields = dict(team_stat)
        if "gap" in kept_fields:
            kept_fields["teamGapAgainstEnemyTeam"] = kept_fields.pop("gap")
        if changed_role and stat_name not in ROLE_NEUTRAL_STATS:
            kept_fields.pop("targetPlayerShare", None)
        share = kept_fields.get("targetPlayerShare")
        if share is not None and stat_name in ROLE_NEUTRAL_STATS:
            kept_fields["targetPlayerShareStrength"] = share_strength_text(share)
        reviewed_team[stat_name] = kept_fields
    return reviewed_team


VANGUARD_BIG_DAMAGE_TAKEN_SHARE = 0.25
BIG_DAMAGE_SHARE = 0.25
MAX_DEATHS_SHARE = 0.20
LOW_FINAL_HITS_SHARE = 0.15
MOST_PLAYERS_PERCENTILE = 50


def deaths_percentiles(match_performance: dict) -> list[int]:
    percentiles = []
    for hero in match_performance["heroes"]:
        if hero.get("shortSample"):
            continue
        percentile = hero["stats"].get("deaths", {}).get("higherThanPercentOfRankGames")
        if percentile is not None:
            percentiles.append(percentile)
    return percentiles


def deaths_are_high(match_performance: dict, deaths_share: float) -> bool:
    if deaths_share > MAX_DEATHS_SHARE:
        return True
    for percentile in deaths_percentiles(match_performance):
        if percentile >= DEATHS_CONCERNING_PERCENTILE:
            return True
    return False


def team_share(team: dict, stat_name: str) -> float | None:
    return team.get(stat_name, {}).get("targetPlayerShare")


def damage_concern(team: dict) -> dict | None:
    final_hits_share = team_share(team, "finalHits")
    if final_hits_share is None:
        return None
    final_hits_text = f"{percent_text(final_hits_share)} of your team's final hits"
    if final_hits_share < LOW_FINAL_HITS_SHARE:
        return {
            "isConcern": True,
            "read": f"high damage is a concern here: you had only {final_hits_text}, so the damage didn't turn into kills",
        }
    return {
        "isConcern": False,
        "read": f"high damage is not a concern here: you had {final_hits_text}, so your damage turned into kills",
    }


def damage_taken_concern(match_performance: dict, team: dict) -> dict | None:
    deaths_share = team_share(team, "deaths")
    if deaths_share is None:
        return None
    deaths_text = f"{percent_text(deaths_share)} of your team's deaths"
    if deaths_are_high(match_performance, deaths_share):
        return {
            "isConcern": True,
            "read": f"high damage taken is a concern here: you also died a lot ({deaths_text})",
        }
    return {
        "isConcern": False,
        "read": f"high damage taken is not a concern here: you didn't die much ({deaths_text})",
    }


def damage_share_read(team: dict) -> str | None:
    damage_share = team_share(team, "damage")
    final_hits_share = team_share(team, "finalHits")
    if damage_share is None or final_hits_share is None:
        return None
    if damage_share < BIG_DAMAGE_SHARE:
        return None
    damage_text = f"you did {percent_text(damage_share)} of your team's damage"
    if final_hits_share < LOW_FINAL_HITS_SHARE:
        return f"{damage_text} but only {percent_text(final_hits_share)} of its final hits: a lot of damage that didn't turn into kills"
    return f"{damage_text} and {percent_text(final_hits_share)} of its final hits: your damage turned into kills"


def concern_rules(match_performance: dict) -> dict:
    team = match_performance["team"]
    rules = {}
    damage_rule = damage_concern(team)
    if damage_rule is not None:
        rules["damage"] = damage_rule
    damage_taken_rule = damage_taken_concern(match_performance, team)
    if damage_taken_rule is not None:
        rules["damageTaken"] = damage_taken_rule
    return rules


def vanguard_damage_taken(match_performance: dict, swap_summary: dict, changed_role: bool) -> str | None:
    starting_role = swap_summary["heroesInFirstSwapOrder"][0]["role"]
    if starting_role != "vanguard" or changed_role:
        return None
    team = match_performance["team"]
    damage_taken_share = team.get("damageTaken", {}).get("targetPlayerShare")
    deaths_share = team.get("deaths", {}).get("targetPlayerShare")
    if damage_taken_share is None or deaths_share is None:
        return None
    if damage_taken_share < VANGUARD_BIG_DAMAGE_TAKEN_SHARE:
        return None

    percentiles = deaths_percentiles(match_performance)
    damage_taken_text = f"as a vanguard you took {percent_text(damage_taken_share)} of your team's damage taken"
    deaths_text = f"{percent_text(deaths_share)} of your team's deaths"
    if deaths_are_high(match_performance, deaths_share):
        return f"{damage_taken_text} but also died a lot ({deaths_text}): taking a lot of damage and dying a lot"

    dying_text = "without dying much"
    if percentiles and max(percentiles) < MOST_PLAYERS_PERCENTILE:
        dying_text = "while dying less than most players"
    return f"{damage_taken_text} {dying_text} ({deaths_text}): soaking damage for the team"


def apply_review_rules(match_performance: dict, swap_summary: dict) -> dict:
    role_by_hero = {}
    changed_role = False
    for swap_row in swap_summary["heroesInFirstSwapOrder"]:
        role_by_hero[swap_row["heroId"]] = swap_row["role"]
        if swap_row["changedRoleFromStart"]:
            changed_role = True

    reviewed_heroes = []
    for hero in match_performance["heroes"]:
        role = role_by_hero.get(hero["heroId"], "unknown")
        reviewed_heroes.append(review_hero(hero, role))

    reviewed_performance = dict(match_performance)
    reviewed_performance["heroes"] = reviewed_heroes
    reviewed_performance["team"] = review_team(match_performance["team"], changed_role)
    vanguard_sentence = vanguard_damage_taken(match_performance, swap_summary, changed_role)
    if vanguard_sentence is not None:
        reviewed_performance["team"]["damageTaken"]["vanguardDamageTaken"] = vanguard_sentence
    damage_sentence = damage_share_read(reviewed_performance["team"])
    if damage_sentence is not None:
        reviewed_performance["team"]["damage"]["damageRead"] = damage_sentence
    reviewed_performance["concernRules"] = concern_rules(match_performance)
    return reviewed_performance
