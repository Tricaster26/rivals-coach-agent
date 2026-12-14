from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from coach.sources.api_client import AnalysisApiClient, AnalysisApiError
from coach.sources.game_data import NameResolver


STAT_WORDS = {
    "damage": "damage",
    "healing": "healing",
    "damageTaken": "damage absorbed",
    "kills": "kills",
    "deaths": "deaths",
    "finalHits": "final hits",
    "assists": "assists",
}
LOWER_IS_BETTER = {"deaths"}
BIG_NUMBER = 100

TOOL_DESCRIPTION = (
    "Benchmarks for one hero from other players' ranked games at a rank tier, split into wins and losses. "
    "Give a stat and a per-minute value to see where that value sits, give only a stat for that stat's "
    "typical and top-10% numbers, or give only the hero for all its stats."
)


class HeroBenchmarkArgs(BaseModel):
    hero: str = Field(description="Hero name, e.g. 'Luna Snow'")
    stat: str | None = Field(
        default=None,
        description="One of: damage, healing, damageTaken (damage absorbed), kills, deaths, finalHits, assists",
    )
    value_per_min: float | None = Field(default=None, description="A per-minute value of the stat to place among other games")
    rank_tier: str | None = Field(
        default=None,
        description="One of: all, platinum+, diamond+, grandmaster+, celestial+. Defaults to the player's",
    )


STAT_BY_KEY = {
    "damage": "damage",
    "damagedealt": "damage",
    "healing": "healing",
    "heals": "healing",
    "damagetaken": "damageTaken",
    "damageabsorbed": "damageTaken",
    "absorbed": "damageTaken",
    "kills": "kills",
    "eliminations": "kills",
    "deaths": "deaths",
    "finalhits": "finalHits",
    "assists": "assists",
}
RANK_TIERS = {"all", "platinum+", "diamond+", "grandmaster+", "celestial+"}
RESULT_GAP_CAVEAT = (
    "Gaps between wins and losses partly come from winning itself (winning teams get more kills and die less), "
    "so a gap shows what wins look like rather than what caused them."
)


def number_text(value: float) -> str:
    if value >= BIG_NUMBER:
        return f"{round(value):,}"
    return f"{round(value, 2)}"


def group_text(result_benchmark: dict, hero_name: str) -> str:
    tier = result_benchmark["rankTier"]
    tier_text = "All-rank" if tier == "all" else tier.capitalize()
    games_word = {"win": "wins", "loss": "losses"}.get(result_benchmark["result"], "games")
    return f"{tier_text} {hero_name} {games_word}"


def has_both_results(benchmark: dict, stat: str) -> bool:
    for result in ("win", "loss"):
        if stat not in benchmark["results"][result]["stats"]:
            return False
    return True


def is_rarely_earned(benchmark: dict, stat: str) -> bool:
    for result in ("win", "loss"):
        stat_benchmark = benchmark["results"][result]["stats"].get(stat)
        if stat_benchmark is not None and stat_benchmark["typicalPerMin"] > 0:
            return False
    return True


def name_key(name: str) -> str:
    key_characters = []
    for character in name.lower():
        if character.isalnum():
            key_characters.append(character)
    return "".join(key_characters)


def best_tenth_key(stat: str) -> str:
    if stat in LOWER_IS_BETTER:
        return "bottom10PerMin"
    return "top10PerMin"


def stat_line(benchmark: dict, stat: str) -> str:
    best_key = best_tenth_key(stat)
    parts = []
    for result, label in (("win", "wins"), ("loss", "losses")):
        stat_benchmark = benchmark["results"][result]["stats"][stat]
        typical = number_text(stat_benchmark["typicalPerMin"])
        best = number_text(stat_benchmark[best_key])
        parts.append(f"{label} {typical} / {best}")
    stat_words = STAT_WORDS[stat]
    if stat in LOWER_IS_BETTER:
        stat_words += " (lower is better, so the best 10% is the lowest)"
    return f"- {stat_words}: " + ", ".join(parts)


def all_stats_text(benchmark: dict, hero_name: str, role: str, stats: list[str]) -> str:
    win_group = group_text(benchmark["results"]["win"], hero_name)
    loss_group = group_text(benchmark["results"]["loss"], hero_name)
    header = f"{hero_name} is a {role}. {win_group} vs {loss_group}, per min (typical / best 10%):"
    lines = [header]
    for stat in stats:
        lines.append(stat_line(benchmark, stat))
    lines.append(RESULT_GAP_CAVEAT)
    return "\n".join(lines)


def reference_text(benchmark: dict, result: str, stat: str) -> str:
    stat_benchmark = benchmark["results"][result]["stats"][stat]
    typical = number_text(stat_benchmark["typicalPerMin"])
    best = number_text(stat_benchmark[best_tenth_key(stat)])
    return f"typical {typical}, best 10% {best}"


def value_text(benchmark: dict, hero_name: str, role: str, stat: str, value_per_min: float) -> str:
    higher_than = benchmark["value"]["higherThanPercent"]
    win_group = group_text(benchmark["results"]["win"], hero_name)
    loss_group = group_text(benchmark["results"]["loss"], hero_name)
    sentence = (
        f"{number_text(value_per_min)} {STAT_WORDS[stat]} per min on {hero_name} ({role}) is higher than in "
        f"{higher_than['win']}% of {win_group} ({reference_text(benchmark, 'win', stat)}) and "
        f"{higher_than['loss']}% of {loss_group} ({reference_text(benchmark, 'loss', stat)})"
    )
    if stat in LOWER_IS_BETTER:
        sentence += " (for deaths, lower is better)"
    return sentence + "."


class HeroBenchmarkTool:
    def __init__(self, api_client: AnalysisApiClient, name_resolver: NameResolver, season: str, player_rank_tier: str):
        self.api_client = api_client
        self.season = season
        self.player_rank_tier = player_rank_tier
        self.hero_names = name_resolver.hero_names
        self.hero_roles = name_resolver.hero_roles
        self.hero_ids_by_name: dict[str, str] = {}
        for hero_id, hero_name in name_resolver.hero_names.items():
            self.hero_ids_by_name.setdefault(name_key(hero_name), hero_id)

    def run(
        self,
        hero: str,
        stat: str | None = None,
        value_per_min: float | None = None,
        rank_tier: str | None = None,
    ) -> str:
        if stat is not None and not stat.strip():
            stat = None
        if rank_tier is not None and not rank_tier.strip():
            rank_tier = None
        hero_id = self.hero_ids_by_name.get(name_key(hero))
        if hero_id is None:
            return f"There's no hero called '{hero}'."
        if stat is not None:
            stat = STAT_BY_KEY.get(name_key(stat))
            if stat is None:
                return "Unknown stat. Use one of: damage, healing, damageTaken, kills, deaths, finalHits, assists."
        if rank_tier is not None:
            rank_tier = rank_tier.strip().lower()
            if rank_tier not in RANK_TIERS:
                return "Unknown rank tier. Use one of: all, platinum+, diamond+, grandmaster+, celestial+."
        if value_per_min is not None and stat is None:
            return (
                "To place a value, call again with both stat and value_per_min, "
                f"for example hero='{hero}', stat='healing', value_per_min={value_per_min}."
            )

        params = {"season": self.season, "heroId": hero_id, "rankTier": rank_tier or self.player_rank_tier}
        if stat is not None and value_per_min is not None:
            params["stat"] = stat
            params["valuePerMin"] = value_per_min
        try:
            benchmark = self.api_client.get_path("/analysis/hero-benchmark", params)
        except AnalysisApiError:
            return f"No benchmark data for {hero} this season."

        hero_name = self.hero_names[hero_id]
        role = self.hero_roles.get(hero_id, "hero")
        if stat is not None and not has_both_results(benchmark, stat):
            return f"{STAT_WORDS[stat].capitalize()} isn't a useful measure for {hero_name}: most {hero_name} games have few or none."
        if stat is not None and value_per_min is not None:
            return value_text(benchmark, hero_name, role, stat, value_per_min)
        if stat is not None:
            return all_stats_text(benchmark, hero_name, role, [stat])

        stats = []
        for stat_name in benchmark["results"]["win"]["stats"]:
            if has_both_results(benchmark, stat_name) and not is_rarely_earned(benchmark, stat_name):
                stats.append(stat_name)
        return all_stats_text(benchmark, hero_name, role, stats)

    def as_langchain_tool(self) -> StructuredTool:
        return StructuredTool.from_function(
            func=self.run,
            name="hero_benchmark",
            description=TOOL_DESCRIPTION,
            args_schema=HeroBenchmarkArgs,
        )
