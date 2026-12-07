STAT_WORDS = {
    "damage": "damage",
    "damageTaken": "damage taken",
    "healing": "healing",
    "deaths": "deaths",
    "kills": "kills",
    "finalHits": "final hits",
    "assists": "assists",
    "soloKills": "solo kills",
}

SINGULAR_STAT_WORDS = {
    "deaths": "death",
    "kills": "kill",
    "finalHits": "final hit",
    "assists": "assist",
    "soloKills": "solo kill",
}


def number_text(value: float) -> str:
    if value == int(value):
        return f"{int(value):,}"
    return f"{value:,}"


def per_min_text(value: float) -> str:
    return f"{number_text(value)} per min"


def percent_text(fraction: float) -> str:
    return f"{round(fraction * 100)}%"


def stat_words_for(stat_name: str, total: float) -> str:
    if total == 1 and stat_name in SINGULAR_STAT_WORDS:
        return SINGULAR_STAT_WORDS[stat_name]
    return STAT_WORDS.get(stat_name, stat_name)


def total_text(stat_name: str, total: float, play_minutes: float) -> str:
    return f"{number_text(total)} {stat_words_for(stat_name, total)} in {number_text(play_minutes)} min"


def stat_for_model(stat_name: str, stat: dict, play_minutes: float) -> dict:
    shown_stat = {}
    for field_name, value in stat.items():
        if field_name == "thisMatchPerMin":
            continue
        if field_name == "thisMatchTotal":
            match_total = total_text(stat_name, value, play_minutes)
            shown_stat["thisMatch"] = f"{match_total} ({per_min_text(stat['thisMatchPerMin'])})"
        elif field_name.endswith("MedianPerMin") and value is not None:
            shown_stat[field_name] = per_min_text(value)
        else:
            shown_stat[field_name] = value
    return shown_stat


def totals_for_model(totals: dict, play_minutes: float) -> dict:
    shown_totals = {}
    for stat_name, total in totals.items():
        shown_totals[stat_name] = total_text(stat_name, total, play_minutes)
    return shown_totals


def hero_for_model(hero: dict) -> dict:
    shown_hero = dict(hero)
    if "stats" in hero:
        shown_stats = {}
        for stat_name, stat in hero["stats"].items():
            shown_stats[stat_name] = stat_for_model(stat_name, stat, hero["playMin"])
        shown_hero["stats"] = shown_stats
    if "totalsOnly" in hero:
        shown_hero["totalsOnly"] = totals_for_model(hero["totalsOnly"], hero["playMin"])
    return shown_hero


def team_stat_for_model(team_stat: dict) -> dict:
    shown_team_stat = dict(team_stat)
    shown_team_stat["myTeam"] = number_text(team_stat["myTeam"])
    shown_team_stat["enemyTeam"] = number_text(team_stat["enemyTeam"])
    if "targetPlayerShare" in team_stat:
        shown_team_stat["targetPlayerShare"] = percent_text(team_stat["targetPlayerShare"])
    return shown_team_stat


def post_data_for_model(post_data: dict) -> dict:
    match_performance = post_data["matchPerformance"]

    shown_heroes = []
    for hero in match_performance["heroes"]:
        shown_heroes.append(hero_for_model(hero))

    shown_team = {}
    for stat_name, team_stat in match_performance["team"].items():
        shown_team[stat_name] = team_stat_for_model(team_stat)

    shown_performance = dict(match_performance)
    shown_performance["heroes"] = shown_heroes
    shown_performance["team"] = shown_team

    shown_post_data = dict(post_data)
    shown_post_data["matchPerformance"] = shown_performance
    return shown_post_data


def candidate_hero_for_model(hero: dict) -> dict:
    shown_notable_stats = []
    for notable_stat in hero["notableStats"]:
        shown_notable_stats.append(stat_for_model(notable_stat["stat"], notable_stat, hero["playMin"]))

    shown_hero = dict(hero)
    shown_hero["notableStats"] = shown_notable_stats
    return shown_hero


def short_sample_hero_for_model(hero: dict) -> dict:
    shown_hero = dict(hero)
    shown_hero["totals"] = totals_for_model(hero["totals"], hero["playMin"])
    return shown_hero


def team_share_for_model(team_share: dict) -> dict:
    shown_share = dict(team_share)
    shown_share["yourShareOfTeamTotal"] = percent_text(team_share["yourShareOfTeamTotal"])
    shown_share["evenShare"] = percent_text(team_share["evenShare"])
    shown_share["teamTotal"] = number_text(team_share["teamTotal"])
    return shown_share


def candidates_for_model(highlight_candidates: dict) -> dict:
    shown_heroes = []
    for hero in highlight_candidates["heroesByPlayTime"]:
        shown_heroes.append(candidate_hero_for_model(hero))

    shown_short_sample_heroes = []
    for hero in highlight_candidates["shortSampleHeroes"]:
        shown_short_sample_heroes.append(short_sample_hero_for_model(hero))

    shown_team_shares = []
    for team_share in highlight_candidates["teamShares"]:
        shown_team_shares.append(team_share_for_model(team_share))

    shown_candidates = dict(highlight_candidates)
    shown_candidates["heroesByPlayTime"] = shown_heroes
    shown_candidates["shortSampleHeroes"] = shown_short_sample_heroes
    shown_candidates["teamShares"] = shown_team_shares
    return shown_candidates
