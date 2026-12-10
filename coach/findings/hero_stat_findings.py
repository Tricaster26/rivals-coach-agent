from typing import Literal

Tone = Literal["strength", "weakness"]

AVERAGE_BAND_LOW = 35
AVERAGE_BAND_HIGH = 60
PICKS_PER_TONE = 2
MIN_PICK_WEIGHT = 0.2

WEIGHT_WHEN_GOOD = {
    "damage": {"vanguard": 1, "duelist": 1, "support": 1},
    "kills": {"vanguard": 1, "duelist": 1, "support": 1},
    "finalHits": {"vanguard": 1, "duelist": 1, "support": 1},
    "deaths": {"vanguard": 1, "duelist": 1, "support": 1},
    "healing": {"vanguard": 0.5, "duelist": 0.5, "support": 1},
    "assists": {"vanguard": 0.5, "duelist": 0.5, "support": 0.5},
}
WEIGHT_WHEN_BAD = {
    "damage": {"duelist": 1},
    "kills": {"vanguard": 1, "duelist": 1},
    "finalHits": {"vanguard": 0.5, "duelist": 1},
    "deaths": {"vanguard": 1, "duelist": 1, "support": 1},
    "damageTaken": {"vanguard": 1},
    "healing": {"support": 1},
    "assists": {"support": 1},
}
DAMAGE_TAKEN_WITHOUT_DYING_WEIGHT = {"vanguard": 1, "duelist": 1, "support": 1}
OVERLAP_GROUP_BY_STAT = {"kills": "eliminations", "finalHits": "eliminations"}

OFFENSIVE_STATS = ["damage", "kills", "finalHits"]
EXCEPTIONAL_OFFENCE_PERCENTILE = 85
TRADE_OFF_WEIGHT = 0.5


def is_average(percentile: int) -> bool:
    return AVERAGE_BAND_LOW <= percentile <= AVERAGE_BAND_HIGH


def is_high(percentile: int) -> bool:
    return percentile > AVERAGE_BAND_HIGH


def distance_from_middle(percentile: int) -> float:
    return abs(percentile - 50) / 50


def damage_taken_tone(percentile: int, deaths_percentile: int | None, role: str) -> tuple[Tone, float] | None:
    if not is_high(percentile):
        weights_by_role = WEIGHT_WHEN_BAD["damageTaken"]
        return "weakness", weights_by_role.get(role, 0)
    if deaths_percentile is None or is_high(deaths_percentile):
        return None
    return "strength", DAMAGE_TAKEN_WITHOUT_DYING_WEIGHT.get(role, 0)


def tone_and_multiplier(
    stat_name: str, percentile: int, deaths_percentile: int | None, role: str
) -> tuple[Tone, float] | None:
    if stat_name == "damageTaken":
        return damage_taken_tone(percentile, deaths_percentile, role)

    high_is_good = stat_name != "deaths"
    if is_high(percentile) == high_is_good:
        weights_by_role = WEIGHT_WHEN_GOOD.get(stat_name, {})
        return "strength", weights_by_role.get(role, 0)
    weights_by_role = WEIGHT_WHEN_BAD.get(stat_name, {})
    return "weakness", weights_by_role.get(role, 0)


def percentile_of(stats: dict, stat_name: str) -> int | None:
    stat = stats.get(stat_name, {})
    return stat.get("higherThanPercentOfRankGames")


def exceptional_offence(stats: dict) -> list[dict]:
    best_by_group = {}
    for stat_name in OFFENSIVE_STATS:
        percentile = percentile_of(stats, stat_name)
        if percentile is None or percentile <= EXCEPTIONAL_OFFENCE_PERCENTILE:
            continue
        group = OVERLAP_GROUP_BY_STAT.get(stat_name, stat_name)
        best_so_far = best_by_group.get(group)
        if best_so_far is None or percentile > best_so_far["percentile"]:
            best_by_group[group] = {
                "stat": stat_name,
                "percentile": percentile,
                "thisMatchPerMin": stats[stat_name]["thisMatchPerMin"],
            }
    return list(best_by_group.values())


def is_healing_traded_for_offence(stat_name: str, tone: Tone, role: str) -> bool:
    return stat_name == "healing" and tone == "weakness" and role == "support"


def findings_for_hero(hero: dict, role: str) -> list[dict]:
    compared_with_rank = hero.get("comparedWithRank") or {}
    deaths_percentile = percentile_of(hero["stats"], "deaths")
    findings = []
    for stat_name, stat in hero["stats"].items():
        percentile = stat.get("higherThanPercentOfRankGames")
        if percentile is None or is_average(percentile):
            continue
        tone_result = tone_and_multiplier(stat_name, percentile, deaths_percentile, role)
        if tone_result is None:
            continue
        tone, role_multiplier = tone_result
        if role_multiplier == 0:
            continue
        weight = distance_from_middle(percentile) * role_multiplier * hero["shareOfMatch"]
        finding = {
            "hero": hero["heroId"],
            "role": role,
            "stat": stat_name,
            "tone": tone,
            "weight": round(weight, 2),
            "percentile": percentile,
            "rankTier": compared_with_rank.get("rankTier"),
            "rankResult": compared_with_rank.get("result", "any"),
            "thisMatchPerMin": stat["thisMatchPerMin"],
        }
        if stat_name == "damageTaken" and tone == "strength":
            finding["deathsPercentile"] = deaths_percentile
        if is_healing_traded_for_offence(stat_name, tone, role):
            offset_by = exceptional_offence(hero["stats"])
            if offset_by:
                finding["weight"] = round(weight * TRADE_OFF_WEIGHT, 2)
                finding["offsetBy"] = offset_by
        findings.append(finding)
    return findings


def hero_stat_findings(match_performance: dict, role_by_hero: dict[str, str]) -> list[dict]:
    findings = []
    for hero in match_performance["heroes"]:
        if hero.get("shortSample"):
            continue
        role = role_by_hero.get(hero["heroId"], "unknown")
        findings.extend(findings_for_hero(hero, role))
    return findings


def weight_of(finding: dict) -> float:
    return finding["weight"]


def overlap_key(finding: dict) -> tuple[str, str]:
    stat_group = OVERLAP_GROUP_BY_STAT.get(finding["stat"], finding["stat"])
    return finding["hero"], stat_group


def top_picks(findings: list[dict]) -> list[dict]:
    findings_by_weight = sorted(findings, key=weight_of, reverse=True)
    picks = []
    picked_keys = set()
    for finding in findings_by_weight:
        if finding["weight"] < MIN_PICK_WEIGHT:
            break
        key = overlap_key(finding)
        if key in picked_keys:
            continue
        picks.append(finding)
        picked_keys.add(key)
        if len(picks) == PICKS_PER_TONE:
            break
    return picks


def matching_strength(strengths: list[dict], hero_id: str, offsetting_stat: str) -> dict | None:
    wanted_group = OVERLAP_GROUP_BY_STAT.get(offsetting_stat, offsetting_stat)
    for strength in strengths:
        strength_group = OVERLAP_GROUP_BY_STAT.get(strength["stat"], strength["stat"])
        if strength["hero"] == hero_id and strength_group == wanted_group:
            return strength
    return None


def offset_as_strength(weakness: dict, offsetting_stat: dict) -> dict:
    return {
        "hero": weakness["hero"],
        "role": weakness["role"],
        "stat": offsetting_stat["stat"],
        "tone": "strength",
        "weight": weakness["weight"],
        "percentile": offsetting_stat["percentile"],
        "rankTier": weakness["rankTier"],
        "rankResult": weakness.get("rankResult", "any"),
        "thisMatchPerMin": offsetting_stat["thisMatchPerMin"],
    }


def with_offsets_as_strengths(strengths: list[dict], weaknesses: list[dict]) -> list[dict]:
    all_strengths = list(strengths)
    for weakness in weaknesses:
        pointed_offsets = []
        for offsetting_stat in weakness.get("offsetBy", []):
            strength = matching_strength(all_strengths, weakness["hero"], offsetting_stat["stat"])
            if strength is None:
                strength = offset_as_strength(weakness, offsetting_stat)
                all_strengths.append(strength)
            pointed_offsets.append({**offsetting_stat, "stat": strength["stat"]})
        if pointed_offsets:
            weakness["offsetBy"] = pointed_offsets
    return all_strengths


def pick_strengths_and_weaknesses(findings: list[dict]) -> dict[str, list[dict]]:
    strengths = []
    weaknesses = []
    for finding in findings:
        if finding["tone"] == "strength":
            strengths.append(finding)
        else:
            weaknesses.append(finding)
    picked_weaknesses = top_picks(weaknesses)
    picked_strengths = with_offsets_as_strengths(top_picks(strengths), picked_weaknesses)
    return {"strengths": picked_strengths, "weaknesses": picked_weaknesses}
