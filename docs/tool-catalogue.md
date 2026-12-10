# Coach agent tool catalogue (draft, MVP)

Status: draft for review, nothing built. Scope: the individual player (team and pick questions parked).

## Rules every tool follows
- Replies are **code-written sentences plus a few numbers**, never raw JSON. Target 50–200 tokens per reply.
- Every number states its **comparison group** ("Diamond+ Gambit wins", "your last 12 Gambit games").
- When the data is too thin, the tool **says so in one sentence** instead of guessing (`coverage: poor`).
- Each call logs input/output tokens, like `usage.json` today.
- At most 4–5 tools in the first loop: a 9B model picks tools less reliably as the list grows.

## Data reality check (S21, measured 2026-12-10)
`match-complete` holds the matches we've collected, not every match a player plays. A random S21 player has a **median of 4 ranked matches stored** (p75 9, p90 19). Tracked/heavy players have more (e.g. 43 and 76 in the test set). So:
- Tools that compare against **other players** (benchmarks, findings) always work: 500k+ matches behind them.
- Tools that compare against **the player's own past** (vs_my_usual, hero_trend) only work for players with enough stored games, and must say so otherwise.

---

## 1. `match_findings`
**Answers:** "How did I play?", "What went well / badly in this match?"
**Input:** `matchId`, `playerId`
**Source:** existing findings pipeline (`coach/findings`), backend `match-context` + `match-performance`.
**New work:** none (wrap the pipeline's output).
**Reply (~120–180 tokens):**
```
Match: win.
You played Gambit (63% of the match) and Luna Snow (37% of the match).
Strengths:
- Gambit: more final hits than in 92% of Diamond+ Gambit wins.
- Gambit: fewer deaths than in 73% of Diamond+ Gambit wins.
Weaknesses:
- Luna Snow: less healing than in 86% of Diamond+ Luna Snow wins (1,502 per min).
- Luna Snow: fewer assists than in 87% of Diamond+ Luna Snow wins.
```

## 2. `hero_benchmark`
**Answers:** "Is 1,500 healing on Luna good?", "What does a good Diamond Gambit game look like?"
**Input:** `hero`, `rankTier` (default: the player's), optional `stat`, optional `value` (per min), optional `result` (win/loss; default both)
**Source:** `match-hero-distributions` (per-match slices, by rank tier and result).
**New work:** one backend endpoint, e.g. `GET /analysis/hero-benchmark?season&heroId&rankTier[&stat&value]`, reading the stored cut-points. No new collection.
**Reply with a value (~40 tokens, illustrative percentages):**
```
1,500 healing per min on Luna Snow is more than in 31% of Diamond+ Luna Snow wins and 48% of Diamond+ Luna Snow losses.
```
**Reply without a stat (~120 tokens), real S21 numbers for kills/deaths:**
```
Diamond+ Gambit, per min (typical / top 10%):
- kills: wins 1.48 / 2.30, losses 0.86 / 1.51
- deaths: wins 0.41 / 0.72 (lower is better), losses 0.68 / 1.05
- final hits, healing, damage, damage absorbed, assists: same format
```
Assists are left out for heroes where they're rarely earned (same 20% rule as the findings).

## 3. `vs_my_usual`
**Answers:** "Was this a normal game for me?", "Did I play worse than usual?"
**Input:** `matchId`, `playerId`
**Source:** `match-performance` already returns per stat `recentMedianPerMin`, `recentRangePerMin`, `vsRecentGames`, `recentWins/LossesMedianPerMin`, `thisMatchResembles`, plus `recentGames.coverage`.
**New work:** none on the backend; a code step that turns it into sentences and only mentions stats outside the usual range.
**Reply, enough games (~80 tokens, illustrative numbers):**
```
Compared with your last 12 Gambit games: final hits were above your usual range (0.68 vs a usual 0.31–0.52 per min); healing was below it (1,697 vs 1,850–2,400). Everything else was in your usual range.
```
**Reply, too few games (~20 tokens):**
```
Only 2 earlier Doctor Strange games are stored, too few to say what your usual is.
```

## 4. `hero_trend`
**Answers:** "Am I getting better on Gambit?", "How do my wins and losses differ?", "How often do I play X?"
**Input:** `playerId`, `hero`, optional `before` (match time)
**Source:** existing `hero-history` endpoint (`window`, `usage`, `history.record`, `winRate`, `weightedWinRate`, `per10` medians and ranges, `lastPlayedDaysAgo`, `matchesLast14Days`).
**New work:** a code step that writes sentences; maybe a recent-vs-older split if "getting better" is wanted (needs a backend tweak).
**Reply (~80 tokens, illustrative numbers):**
```
Your stored Gambit games: 12 (8 wins, 4 losses, Sept 11 – Oct 11), last played 3 days ago. Per min, your typical game: 0.45 final hits, 1,950 healing, 0.55 deaths. In wins your final hits are higher (0.52 vs 0.33 in losses); other stats look similar.
```
Same "too few games" sentence as `vs_my_usual` when coverage is poor.

## 5. `what_matters` (after step 2)
**Answers:** "What should I focus on as Magneto?", "Does damage matter on Rogue?"
**Input:** `hero`
**Source:** step 2's stat-importance table (per hero: which stats separate wins from losses among same-result, same-rank games).
**New work:** step 2 research + a small stored table.
**Reply (~50 tokens, based on the reviewer's Magneto finding):**
```
On Magneto at Diamond+, dying less than your teammates matters most for winning; damage absorbed and damage dealt barely change results.
```

---

## Not in the MVP
- `pick_alternatives` (exists: "what should I have played?") — parked, per MVP scope.
- `role-splits` endpoint — I first listed it as "which role am I best on?", but it's a season-level analysis of role splits across all players, not per player. Not a fit as-is.
- Team or enemy questions (`vsThisEnemyComp`, team gaps) — parked.

## Token budget sketch for one question
System prompt ~200 + question ~30 + 1–2 tool replies ~100–350 + answer ~150 → **about 500–750 tokens per turn**, well inside the 16k context, leaving room for a few turns of chat history.

## Open questions for review
1. Which 4–5 tools go into the first loop? (Suggested: 1, 2, 3, 4; add 5 after step 2.)
2. For `hero_trend`, is "getting better" (recent vs older games) wanted in the MVP?
3. Should tools 3 and 4 return nothing at all when coverage is poor, or the one-sentence "too few games" reply? (Suggested: the sentence, so the agent can tell the player why.)

## Parked for after MVP: team_check

Asked for on 2026-12-10 ("Is this my team's fault?"). Parked for after MVP by the user's decision: it's a team feature.

- What it would show: one line per player in the match (both teams). Each line compares that player with others on the same hero, rank tier and result, using the same same-result percentiles the report uses. Example: "Teammate (Magneto): below typical on damage, deaths, absorbed".
- Input size: about 150–250 tokens.
- Limits the reply must state: stats can't prove fault. Calls, positioning and ultimate timing need replay data we don't have.
- Data: already there (match-hero-distributions works for any player in the match).
