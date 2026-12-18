# %% [markdown]
# ### 4. Questions
#
# Every answer comes from a SQL query against `acc.db`. Pandas only holds the query result and draws the charts. Questions 1 through 5 cover the 18 ACC teams, and each per-team result is checked to have 18 rows. "Newest snapshot" always means `MAX(snapshot_date)` in `ratings`, which is our live pull.

# %%
NEWEST = q('SELECT MAX(snapshot_date) AS d FROM ratings')['d'][0]
GAMES_THROUGH = q('SELECT MAX(game_date) AS d FROM games')['d'][0]
print('newest ratings snapshot:', NEWEST, '| games through:', GAMES_THROUGH)

# %% [markdown]
# #### Q1. Record versus rating
#
# Wins and games come from our own `team_games`. The efficiency margin is `adjoe - adjde` from the newest snapshot. To see which records flatter a team, the query ranks the 18 teams twice, once by winning percentage and once by efficiency margin, and subtracts: a positive `record_vs_rating` means the record ranks higher than the play.

# %%
Q1_SQL = '''
WITH rec AS (
    SELECT tg.team_id,
           COUNT(*)                              AS games,
           SUM(tg.win)                           AS wins,
           COUNT(*) - SUM(tg.win)                AS losses,
           SUM(g.both_division_one = 0)          AS non_d1_games,
           ROUND(AVG(tg.margin), 1)              AS avg_margin
    FROM team_games tg
    JOIN games g ON g.game_id = tg.game_id
    JOIN teams t ON t.team_id = tg.team_id
    WHERE t.is_acc = 1
    GROUP BY tg.team_id
),
newest AS (
    SELECT * FROM ratings WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM ratings)
)
SELECT t.espn_name AS team,
       rec.wins || '-' || rec.losses              AS our_record,
       r.record                                    AS torvik_record,
       rec.games, rec.non_d1_games,
       ROUND(1.0 * rec.wins / rec.games, 3)        AS win_pct,
       ROUND(r.adj_em, 1)                          AS adj_em,
       ROUND(r.barthag, 3)                         AS barthag,
       r.barthag_rank                              AS natl_rank,
       rec.avg_margin,
       RANK() OVER (ORDER BY 1.0 * rec.wins / rec.games DESC) AS win_pct_rank,
       RANK() OVER (ORDER BY r.adj_em DESC)                  AS adj_em_rank
FROM rec
JOIN teams t  ON t.team_id = rec.team_id
JOIN newest r ON r.torvik_team = t.torvik_team
'''
q1 = q(f'SELECT *, adj_em_rank - win_pct_rank AS record_vs_rating FROM ({Q1_SQL}) ORDER BY record_vs_rating DESC, adj_em DESC')
assert len(q1) == 18
q1

# %%
mismatch = q1[q1['our_record'] != q1['torvik_record']]
print('teams whose game count differs from Torvik:', len(mismatch))
print(mismatch[['team', 'our_record', 'torvik_record', 'non_d1_games']].to_string(index=False))
# Which game explains it
q('''
SELECT g.game_date, h.espn_name AS home, g.home_pts, a.espn_name AS away, g.away_pts,
       h.torvik_team AS home_torvik, a.torvik_team AS away_torvik
FROM games g JOIN teams h ON h.team_id = g.home_id JOIN teams a ON a.team_id = g.away_id
WHERE g.both_division_one = 0
''')

# %%
corr = q1['win_pct'].corr(q1['adj_em'])
fit = np.polyfit(q1['adj_em'], q1['win_pct'], 1)
q1['expected_win_pct'] = np.polyval(fit, q1['adj_em'])
q1['residual'] = q1['win_pct'] - q1['expected_win_pct']
flatter = q1.sort_values('residual', ascending=False).iloc[0]
under = q1.sort_values('residual').iloc[0]

fig, ax = plt.subplots(figsize=(10, 7))
ax.scatter(q1['adj_em'], q1['win_pct'] * 100, s=60, color='#1f4e79', zorder=3)
xs = np.linspace(q1['adj_em'].min() - 1, q1['adj_em'].max() + 1, 50)
ax.plot(xs, np.polyval(fit, xs) * 100, color='grey', linestyle='--', linewidth=1, label='fitted trend')
# Several teams share a winning percentage, so labels in the same row are stacked with a leader line
for _, grp in q1.sort_values('adj_em').groupby('win_pct'):
    for k, (_, r) in enumerate(grp.iterrows()):
        dy = 6 if len(grp) == 1 else (-14 - 13 * (k // 2) if k % 2 else 8 + 13 * (k // 2))
        ax.annotate(f"{r['team']} ({r['our_record']})", (r['adj_em'], r['win_pct'] * 100),
                    textcoords='offset points', xytext=(6 if len(grp) == 1 else -10, dy), fontsize=9,
                    arrowprops=None if len(grp) == 1 else dict(arrowstyle='-', color='grey', linewidth=0.6))
ax.set_title(f"{flatter['team']}'s {flatter['our_record']} record runs {flatter['residual'] * 100:+.0f} pts of win% above its "
             f"efficiency margin;\n{under['team']}'s {under['our_record']} runs {under['residual'] * 100:+.0f} below "
             f"(r = {corr:.2f}, 18 ACC teams, games through {GAMES_THROUGH})", loc='left', fontsize=11)
ax.set_xlabel(f'Torvik adjusted efficiency margin, adjoe - adjde (points per 100 possessions, snapshot {NEWEST})')
ax.set_ylabel('Winning percentage in our games table (%)')
ax.legend(loc='lower right')
ax.grid(alpha=0.3)
ax.spines[['top', 'right']].set_visible(False)
plt.tight_layout()
plt.show()

# %% [markdown]
# Q1_ANSWER

# %% [markdown]
# #### Q2. Strength of the opponents so far
#
# Each ACC team-game is joined through the crosswalk to the **opponent's** Barthag in the newest snapshot. The `LEFT JOIN` keeps unrated opponents, and `COUNT(r.barthag)` counts only rated ones because it skips NULL. This is a cross-source join: ESPN games, the name crosswalk, and Torvik ratings.

# %%
Q2_SQL = '''
WITH newest AS (
    SELECT * FROM ratings WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM ratings)
),
opp AS (
    SELECT tg.team_id, r.barthag AS opp_barthag
    FROM team_games tg
    JOIN teams o        ON o.team_id = tg.opponent_id
    LEFT JOIN newest r  ON r.torvik_team = o.torvik_team
),
agg AS (
    SELECT team_id,
           COUNT(*)                     AS games,
           COUNT(opp_barthag)           AS rated_opponents,
           COUNT(*) - COUNT(opp_barthag) AS unrated_opponents,
           AVG(opp_barthag)             AS avg_opp_barthag,
           SUM(opp_barthag >= 0.80)     AS opp_above_080,
           SUM(opp_barthag < 0.30)      AS opp_below_030
    FROM opp GROUP BY team_id
)
SELECT t.espn_name AS team, a.games, a.rated_opponents, a.unrated_opponents,
       ROUND(a.avg_opp_barthag, 3) AS avg_opp_barthag,
       a.opp_above_080, a.opp_below_030,
       ROUND(me.sos, 3) AS torvik_sos,
       RANK() OVER (ORDER BY a.avg_opp_barthag DESC) AS our_rank,
       RANK() OVER (ORDER BY me.sos DESC)            AS torvik_sos_rank
FROM agg a
JOIN teams t   ON t.team_id = a.team_id AND t.is_acc = 1
JOIN newest me ON me.torvik_team = t.torvik_team
'''
q2 = q(f'SELECT *, torvik_sos_rank - our_rank AS rank_gap FROM ({Q2_SQL}) ORDER BY our_rank')
assert len(q2) == 18
rho = q2['our_rank'].corr(q2['torvik_sos_rank'])
print(f'rank correlation between our ranking and Torvik sos: {rho:.2f}')
q2

# %%
s2 = q2.sort_values('avg_opp_barthag')
league_mean = s2['avg_opp_barthag'].mean()
hard, soft = s2.iloc[-1], s2.iloc[0]
fig, ax = plt.subplots(figsize=(10, 7))
colors = ['#c0504d' if v < league_mean else '#1f4e79' for v in s2['avg_opp_barthag']]
ax.barh(s2['team'], s2['avg_opp_barthag'], color=colors)
ax.axvline(league_mean, color='black', linewidth=1, linestyle='--')
ax.text(league_mean, len(s2) - 0.4, f' ACC average {league_mean:.3f}', fontsize=9, va='bottom')
for i, (v, n) in enumerate(zip(s2['avg_opp_barthag'], s2['rated_opponents'])):
    ax.text(v + 0.005, i, f'{v:.3f} ({n} opp.)', va='center', fontsize=8)
ax.set_title(f"{hard['team']} has faced the toughest opponents (avg Barthag {hard['avg_opp_barthag']:.3f}); "
             f"{soft['team']} the softest ({soft['avg_opp_barthag']:.3f})", loc='left', fontsize=11)
ax.set_xlabel(f'Average opponent Barthag, snapshot {NEWEST} (0-1, chance of beating an average D-I team)')
ax.set_ylabel('ACC team (red = below ACC average)')
ax.set_xlim(0, s2['avg_opp_barthag'].max() + 0.12)
ax.spines[['top', 'right']].set_visible(False)
plt.tight_layout()
plt.show()

# %% [markdown]
# Q2_ANSWER

# %% [markdown]
# #### Q3. Close games and recent form
#
# A close game is one decided by five points or fewer. `SUM(condition)` counts rows where the condition is true. The rolling margin is a window function, `AVG(margin) OVER (PARTITION BY team ORDER BY date ROWS BETWEEN 4 PRECEDING AND CURRENT ROW)`, which averages the current game and the four before it. The first four values of each team average fewer than five games; the chart starts at game 5, when the window is full.

# %%
Q3_ROLLING_SQL = '''
SELECT t.espn_name AS team, tg.game_date, o.espn_name AS opponent, tg.margin,
       ROW_NUMBER() OVER w AS game_no,
       ROUND(AVG(tg.margin) OVER (w ROWS BETWEEN 4 PRECEDING AND CURRENT ROW), 1) AS rolling5_margin
FROM team_games tg
JOIN teams t ON t.team_id = tg.team_id AND t.is_acc = 1
JOIN teams o ON o.team_id = tg.opponent_id
WINDOW w AS (PARTITION BY tg.team_id ORDER BY tg.game_date, tg.game_id)
ORDER BY team, tg.game_date
'''
rolling = q(Q3_ROLLING_SQL)

Q3_SQL = f'''
WITH roll AS ({Q3_ROLLING_SQL}),
last AS (
    SELECT team, rolling5_margin AS last5_margin FROM (
        SELECT team, rolling5_margin, ROW_NUMBER() OVER (PARTITION BY team ORDER BY game_no DESC) AS rn FROM roll
    ) WHERE rn = 1
),
first5 AS (
    SELECT team, rolling5_margin AS first5_margin FROM roll WHERE game_no = 5
)
SELECT r.team,
       COUNT(*)                                   AS games,
       SUM(r.margin > 0)                          AS wins,
       SUM(r.margin > 0 AND r.margin <= 5)        AS close_wins,
       SUM(r.margin < 0 AND r.margin >= -5)       AS close_losses,
       ROUND(1.0 * SUM(r.margin > 0 AND r.margin <= 5) / SUM(r.margin > 0), 2) AS close_share_of_wins,
       ROUND(AVG(r.margin), 1)                    AS season_avg_margin,
       f.first5_margin, l.last5_margin,
       ROUND(l.last5_margin - AVG(r.margin), 1)   AS trend_vs_season
FROM roll r JOIN last l USING (team) JOIN first5 f USING (team)
GROUP BY r.team
ORDER BY trend_vs_season DESC
'''
q3 = q(Q3_SQL)
assert len(q3) == 18
q3

# %%
up = q3.sort_values('trend_vs_season', ascending=False).head(2)['team'].tolist()
down = q3.sort_values('trend_vs_season').head(2)['team'].tolist()
clutch = q3.sort_values(['close_wins', 'close_share_of_wins'], ascending=False).iloc[0]['team']
chart3_teams = list(dict.fromkeys(up + down + [clutch]))
if len(chart3_teams) < 6:
    chart3_teams.append('Virginia' if 'Virginia' not in chart3_teams else 'Duke')

fig, axes = plt.subplots(2, 3, figsize=(13, 7), sharey=True)
for ax, team in zip(axes.flat, chart3_teams):
    d = rolling[rolling['team'] == team]
    full = d[d['game_no'] >= 5]
    info = q3.set_index('team').loc[team]
    color = '#2e7d32' if info['trend_vs_season'] > 0 else '#c0504d'
    ax.bar(d['game_no'], d['margin'], color='lightgrey', label='single-game margin')
    ax.plot(full['game_no'], full['rolling5_margin'], color=color, marker='o', linewidth=2, label='rolling 5-game margin')
    ax.axhline(0, color='black', linewidth=0.8)
    ax.set_title(f"{team}: last 5 {info['last5_margin']:+.1f} vs season {info['season_avg_margin']:+.1f} "
                 f"({int(info['close_wins'])} close W)", fontsize=10)
    ax.set_xlabel('Game number this season')
    ax.grid(alpha=0.3)
for ax in axes[:, 0]:
    ax.set_ylabel('Margin (points)')
axes.flat[0].legend(fontsize=8, loc='lower left')
best_up = q3.set_index('team').loc[up[0]]
worst = q3.set_index('team').loc[down[0]]
fig.suptitle(f"{up[0]} is trending up most ({best_up['trend_vs_season']:+.1f} pts vs its season average) and "
             f"{down[0]} down most ({worst['trend_vs_season']:+.1f}), games through {GAMES_THROUGH}",
             x=0.01, ha='left', fontsize=12)
plt.tight_layout()
plt.show()

# %% [markdown]
# Q3_ANSWER

# %% [markdown]
# #### Q4. Pace and points per possession
#
# `team_games` is joined to itself on `game_id` to reach the opponent's own possession estimate, and the game's possessions are the average of the two. Efficiency divides total points by total possessions, rather than averaging each game's rate. The one game against a non-Division I school is left out, because Torvik's adjusted numbers leave it out too, so both sides cover the same games.

# %%
Q4_SQL = '''
WITH tg2 AS (
    SELECT me.team_id, me.game_id, me.pts_for, me.pts_against,
           (me.poss_own + opp.poss_own) / 2.0 AS poss
    FROM team_games me
    JOIN team_games opp ON opp.game_id = me.game_id AND opp.team_id = me.opponent_id
    JOIN games g        ON g.game_id = me.game_id
    WHERE g.both_division_one = 1
),
raw AS (
    SELECT team_id, COUNT(*) AS games,
           ROUND(AVG(poss), 1)                                AS poss_per_game,
           100.0 * SUM(pts_for)     / SUM(poss)               AS raw_oe,
           100.0 * SUM(pts_against) / SUM(poss)               AS raw_de
    FROM tg2 GROUP BY team_id
),
newest AS (
    SELECT * FROM ratings WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM ratings)
)
SELECT t.espn_name AS team, raw.games, raw.poss_per_game, ROUND(r.adjt, 1) AS torvik_adjt,
       ROUND(raw.raw_oe, 1) AS raw_oe,  ROUND(r.adjoe, 1) AS adjoe,
       ROUND(raw.raw_de, 1) AS raw_de,  ROUND(r.adjde, 1) AS adjde,
       ROUND(raw.raw_oe - raw.raw_de, 1) AS raw_em, ROUND(r.adj_em, 1) AS adj_em,
       ROUND((raw.raw_oe - raw.raw_de) - r.adj_em, 1) AS raw_minus_adj_em,
       ROUND(r.sos, 3) AS torvik_sos
FROM raw
JOIN teams t  ON t.team_id = raw.team_id AND t.is_acc = 1
JOIN newest r ON r.torvik_team = t.torvik_team
ORDER BY raw_minus_adj_em DESC
'''
q4 = q(Q4_SQL)
assert len(q4) == 18
# Sanity check: the self-join gives the same possessions the pipeline stored
stored = q('SELECT AVG(poss) AS p FROM team_games')['p'][0]
joined = q('SELECT AVG((me.poss_own + opp.poss_own) / 2.0) AS p FROM team_games me JOIN team_games opp '
           'ON opp.game_id = me.game_id AND opp.team_id = me.opponent_id')['p'][0]
assert abs(stored - joined) < 1e-9
r_sos = q4['raw_minus_adj_em'].corr(q4['torvik_sos'])
print(f'correlation between (raw EM - adjusted EM) and Torvik sos: {r_sos:.2f}')
q4

# %% [markdown]
# Q4_ANSWER

# %% [markdown]
# #### Q5. Who carries each team
#
# Player totals come from `player_games`. A window `SUM` over each team gives the team's total points, so each player's share is one division, and `ROW_NUMBER()` keeps the top scorer. The same pattern runs for rebounds to show a second kind of dependence.

# %%
def leader_sql(stat):
    assert stat in {'pts', 'reb', 'ast', 'stl', 'blk'}   # a column name cannot be a ? placeholder
    return f'''
WITH tot AS (
    SELECT pg.team_id, pg.athlete_id, MAX(pg.player_name) AS player,
           COUNT(*) AS games_played, SUM(pg.{stat}) AS total
    FROM player_games pg
    JOIN teams t ON t.team_id = pg.team_id AND t.is_acc = 1
    GROUP BY pg.team_id, pg.athlete_id
),
ranked AS (
    SELECT tot.*,
           SUM(total) OVER (PARTITION BY team_id) AS team_total,
           ROW_NUMBER() OVER (PARTITION BY team_id ORDER BY total DESC) AS rn
    FROM tot
)
SELECT t.espn_name AS team, r.player, r.games_played,
       r.total AS {stat}, ROUND(1.0 * r.total / r.games_played, 1) AS {stat}_per_game,
       r.team_total AS team_{stat},
       ROUND(100.0 * r.total / r.team_total, 1) AS share_pct
FROM ranked r JOIN teams t ON t.team_id = r.team_id
WHERE r.rn = 1
ORDER BY share_pct DESC
'''

q5 = q(leader_sql('pts'))
assert len(q5) == 18
q5

# %%
q5_reb = q(leader_sql('reb'))
both = q5.merge(q5_reb[['team', 'player', 'share_pct']], on='team', suffixes=('_pts', '_reb'))
both['same_player'] = both['player_pts'] == both['player_reb']
both[['team', 'player_pts', 'share_pct_pts', 'player_reb', 'share_pct_reb', 'same_player']]

# %% [markdown]
# Q5_ANSWER

# %% [markdown]
# #### Q6. Does the rating predict the winner?
#
# For each game, a correlated subquery finds the newest snapshot dated **strictly before** the game's Eastern date, then both teams' ratings from that snapshot are joined through the crosswalk. The favorite is the team with the higher Barthag. Games on November 1 have no earlier snapshot, and the game against a non-Division I school has no rating for one side, so neither is tested. The query also reports the share for games from November 18 on, the window the brief planned for, and how often the home team won in non-neutral games as a baseline.

# %%
Q6_BASE = '''
WITH g AS (
    SELECT games.*,
           (SELECT MAX(snapshot_date) FROM ratings WHERE snapshot_date < games.game_date) AS snap
    FROM games
),
pred AS (
    SELECT g.game_id, g.game_date, g.snap, g.neutral_site,
           h.espn_name AS home, a.espn_name AS away,
           rh.barthag AS home_barthag, ra.barthag AS away_barthag,
           CASE WHEN rh.barthag > ra.barthag THEN h.espn_name ELSE a.espn_name END AS favorite,
           CASE WHEN g.home_pts > g.away_pts THEN h.espn_name ELSE a.espn_name END AS winner,
           ABS(rh.barthag - ra.barthag) AS barthag_gap,
           g.home_pts > g.away_pts AS home_won
    FROM g
    JOIN teams h    ON h.team_id = g.home_id
    JOIN teams a    ON a.team_id = g.away_id
    JOIN ratings rh ON rh.torvik_team = h.torvik_team AND rh.snapshot_date = g.snap
    JOIN ratings ra ON ra.torvik_team = a.torvik_team AND ra.snapshot_date = g.snap
    WHERE g.snap IS NOT NULL
)
'''
q6_games = q(Q6_BASE + 'SELECT *, favorite = winner AS favorite_won FROM pred ORDER BY game_date')
q6 = q(Q6_BASE + '''
SELECT 'all games after the first snapshot' AS games_tested_set, COUNT(*) AS n,
       SUM(favorite = winner) AS favorite_wins, ROUND(AVG(favorite = winner), 3) AS favorite_win_share,
       MIN(game_date) AS first_game, MAX(game_date) AS last_game
FROM pred
UNION ALL
SELECT 'games from Nov 18 on', COUNT(*), SUM(favorite = winner), ROUND(AVG(favorite = winner), 3), MIN(game_date), MAX(game_date)
FROM pred WHERE game_date >= '2026-11-18'
UNION ALL
SELECT 'Barthag gap under 0.10 (close matchups)', COUNT(*), SUM(favorite = winner), ROUND(AVG(favorite = winner), 3), MIN(game_date), MAX(game_date)
FROM pred WHERE barthag_gap < 0.10
UNION ALL
SELECT 'Barthag gap 0.10 or more', COUNT(*), SUM(favorite = winner), ROUND(AVG(favorite = winner), 3), MIN(game_date), MAX(game_date)
FROM pred WHERE barthag_gap >= 0.10
UNION ALL
SELECT 'baseline: home team won (non-neutral games)', COUNT(*), SUM(home_won), ROUND(AVG(home_won), 3), MIN(game_date), MAX(game_date)
FROM pred WHERE neutral_site = 0
''')
# Look-ahead check: no game used a snapshot dated on or after the game
assert (q6_games['snap'] < q6_games['game_date']).all()
not_tested = q('SELECT COUNT(*) AS n FROM games')['n'][0] - len(q6_games)
print(f'{len(q6_games)} games tested, {not_tested} not tested (no earlier snapshot or an unrated team)')
q6

# %%
upsets = q6_games[q6_games['favorite_won'] == 0].sort_values('barthag_gap', ascending=False)
upsets[['game_date', 'snap', 'home', 'away', 'home_barthag', 'away_barthag', 'favorite', 'winner', 'barthag_gap']].head(8)

# %% [markdown]
# Q6_ANSWER
