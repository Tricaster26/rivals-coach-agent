from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from coach.sources.api_client import AnalysisApiClient
from coach.sources.game_data import NameResolver
from coach.tools.hero_benchmark import name_key, number_text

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
MIN_RECENT_GAMES = 5

TOOL_DESCRIPTION = (
    "Compares the player's stats in the current match with their own recent ranked games on the same hero "
    "(their usual range is the middle half of their last games). Also says which stats differ between their "
    "recent wins and losses. Leave hero empty for every hero they played this match."
)


class VsMyUsualArgs(BaseModel):
    hero: str | None = Field(default=None, description="Only this hero from the match, e.g. 'Luna Snow'")


def stat_value_text(stat_name: str, stat: dict) -> str:
    low, high = stat["recentRangePerMin"]
    return f"{STAT_WORDS[stat_name]} {number_text(stat['thisMatchPerMin'])} (your usual {number_text(low)} to {number_text(high)})"


def is_rarely_earned_by_player(stat: dict) -> bool:
    usual_range = stat.get("recentRangePerMin")
    return usual_range is None or usual_range[1] == 0


def comparison_lines(stats: dict) -> list[str]:
    higher = []
    lower = []
    in_range = []
    has_lower_is_better = False
    for stat_name in STAT_WORDS:
        stat = stats.get(stat_name)
        if stat is None or stat.get("vsRecentGames") is None or is_rarely_earned_by_player(stat):
            continue
        if stat["vsRecentGames"] == "inRange":
            in_range.append(STAT_WORDS[stat_name])
            continue
        if stat_name in LOWER_IS_BETTER:
            has_lower_is_better = True
        if stat["vsRecentGames"] == "higher":
            higher.append(stat_value_text(stat_name, stat))
        else:
            lower.append(stat_value_text(stat_name, stat))

    lines = []
    if higher:
        lines.append("- above your usual: " + ", ".join(higher))
    if lower:
        lines.append("- below your usual: " + ", ".join(lower))
    if in_range:
        lines.append("- within your usual: " + ", ".join(in_range))
    if has_lower_is_better:
        lines.append("  (for deaths, lower is better)")
    return lines


def wins_and_losses_line(stats: dict) -> str | None:
    like_wins = []
    like_losses = []
    for stat_name in STAT_WORDS:
        stat = stats.get(stat_name)
        if stat is None or not stat.get("separatesRecentWinsAndLosses"):
            continue
        if stat.get("thisMatchResembles") == "recentWins":
            like_wins.append(STAT_WORDS[stat_name])
        elif stat.get("thisMatchResembles") == "recentLosses":
            like_losses.append(STAT_WORDS[stat_name])
    if not like_wins and not like_losses:
        return None

    parts = []
    if like_wins:
        parts.append("looked like your recent wins on " + ", ".join(like_wins))
    if like_losses:
        parts.append("like your recent losses on " + ", ".join(like_losses))
    return (
        "- this match "
        + " and ".join(parts)
        + " (these stats differ between your wins and losses partly because of the result itself, "
        "so they show what your wins look like rather than what caused them)"
    )


def hero_text(hero: dict, hero_name: str) -> str:
    share = round(hero["shareOfMatch"] * 100)
    if hero.get("shortSample"):
        return f"{hero_name} ({share}% of the match) was played too briefly to compare."
    recent_games = hero["recentGames"]
    stored_games = recent_games.get("matches", 0)
    if stored_games < MIN_RECENT_GAMES:
        return f"Only {stored_games} earlier {hero_name} games are stored, too few to say what your usual is."

    record = recent_games["record"]
    header = (
        f"{hero_name} ({share}% of the match) vs your last {stored_games} ranked {hero_name} games "
        f"({record['wins']} wins, {record['losses']} losses), per min:"
    )
    lines = [header] + comparison_lines(hero["stats"])
    wins_and_losses = wins_and_losses_line(hero["stats"])
    if wins_and_losses:
        lines.append(wins_and_losses)
    return "\n".join(lines)


class VsMyUsualTool:
    def __init__(self, api_client: AnalysisApiClient, name_resolver: NameResolver, match_id: str, player_id: str):
        self.api_client = api_client
        self.hero_names = name_resolver.hero_names
        self.match_id = match_id
        self.player_id = player_id
        self.match_performance: dict | None = None

    def performance(self) -> dict:
        if self.match_performance is None:
            self.match_performance = self.api_client.get("match-performance", self.match_id, self.player_id)
        return self.match_performance

    def run(self, hero: str | None = None) -> str:
        if hero is not None and not hero.strip():
            hero = None
        heroes = self.performance()["heroes"]
        hero_texts = []
        for match_hero in heroes:
            hero_name = self.hero_names.get(str(match_hero["heroId"]), str(match_hero["heroId"]))
            if hero is not None and name_key(hero) != name_key(hero_name):
                continue
            hero_texts.append(hero_text(match_hero, hero_name))
        if not hero_texts:
            return f"You didn't play {hero} in this match."
        return "\n\n".join(hero_texts)

    def as_langchain_tool(self) -> StructuredTool:
        return StructuredTool.from_function(
            func=self.run,
            name="vs_my_usual",
            description=TOOL_DESCRIPTION,
            args_schema=VsMyUsualArgs,
        )
