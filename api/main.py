"""ACC Reality Check API (DS2002 capstone).

Reads only acc.db, which sits next to this file. It never calls Torvik or ESPN.

Routes
  GET /                         what the API is and which routes it has
  GET /teams                    all 18 ACC teams: record, efficiency margin, avg opponent Barthag, label
  GET /teams/{team}             one ACC team's summary and its last five games (404 if unknown)
  GET /games?date=YYYY-MM-DD    every game in the database on that Eastern date (400 if the date is malformed)
  GET /matchup?a=...&b=...      both teams' current ratings, the favorite, and the efficiency-margin gap
  GET /leaders?stat=...         ACC players ranked by points, rebounds, assists, steals, or blocks per game
                                (400 for any other stat)

Every value that comes from a request reaches SQL through a ? placeholder. The only text ever placed
into SQL directly is a column name chosen from the fixed LEADER_STATS dictionary below.

Run locally:  uvicorn main:app --reload   then open http://127.0.0.1:8000/docs
"""
import os
import sqlite3
from datetime import datetime

from fastapi import FastAPI, HTTPException, Query

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'acc.db')

app = FastAPI(
    title='ACC Reality Check',
    description=('Which ACC men\'s basketball teams are as good as their records? Results from ESPN box scores '
                 'joined to Bart Torvik\'s ratings, served from our SQLite database (acc.db). DS2002 Fall 2026 capstone.'),
    version='1.0.0',
)


def query(sql, params=()):
    """Run one read-only query and return a list of dicts."""
    if not os.path.exists(DB_PATH) or os.path.getsize(DB_PATH) == 0:
        raise HTTPException(status_code=503, detail='acc.db is missing or empty on the server; upload it next to main.py')
    # mode=ro: never create an empty acc.db by accident, and never write to it
    conn = sqlite3.connect(f'file:{DB_PATH}?mode=ro', uri=True)
    try:
        conn.row_factory = sqlite3.Row
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


NEWEST = "(SELECT MAX(snapshot_date) FROM ratings)"

# One row per ACC team. Shared by /teams and /teams/{team}.
TEAM_SUMMARY_SQL = f'''
WITH rec AS (
    SELECT tg.team_id, COUNT(*) AS games, SUM(tg.win) AS wins, COUNT(*) - SUM(tg.win) AS losses,
           AVG(tg.margin) AS avg_margin,
           SUM(tg.margin BETWEEN 1 AND 5) AS close_wins, SUM(tg.margin BETWEEN -5 AND -1) AS close_losses,
           AVG(ro.barthag) AS avg_opp_barthag, COUNT(*) - COUNT(ro.barthag) AS unrated_opponents
    FROM team_games tg
    JOIN teams o ON o.team_id = tg.opponent_id
    LEFT JOIN ratings ro ON ro.torvik_team = o.torvik_team AND ro.snapshot_date = {NEWEST}
    GROUP BY tg.team_id
),
base AS (
    SELECT t.team_id, t.espn_name AS team, t.torvik_team, rec.games, rec.wins, rec.losses,
           ROUND(1.0 * rec.wins / rec.games, 3) AS win_pct,
           ROUND(rec.avg_margin, 1) AS avg_margin, rec.close_wins, rec.close_losses,
           ROUND(r.adjoe, 1) AS adjoe, ROUND(r.adjde, 1) AS adjde, ROUND(r.adj_em, 1) AS efficiency_margin,
           ROUND(r.barthag, 3) AS barthag, r.barthag_rank AS national_rank, ROUND(r.sos, 3) AS torvik_sos,
           ROUND(rec.avg_opp_barthag, 3) AS avg_opp_barthag, rec.unrated_opponents,
           r.snapshot_date AS ratings_as_of,
           RANK() OVER (ORDER BY 1.0 * rec.wins / rec.games DESC) AS win_pct_rank,
           RANK() OVER (ORDER BY r.adj_em DESC) AS efficiency_rank,
           RANK() OVER (ORDER BY rec.avg_opp_barthag DESC) AS schedule_rank
    FROM rec
    JOIN teams t ON t.team_id = rec.team_id AND t.is_acc = 1
    JOIN ratings r ON r.torvik_team = t.torvik_team AND r.snapshot_date = {NEWEST}
)
SELECT * FROM base
'''


def label(t):
    """Our short label for a team, from its ranks among the 18 ACC teams (1 = best)."""
    soft = t['schedule_rank'] > 9           # bottom half of the ACC in average opponent Barthag
    gap = t['efficiency_rank'] - t['win_pct_rank']
    if t['losses'] == 0:
        return 'unbeaten, soft schedule' if soft else 'unbeaten, tested'
    if gap >= 5:
        return 'record flatters it, soft schedule' if soft else 'record flatters it'
    if gap <= -5:
        return 'better than its record, tough schedule' if not soft else 'better than its record'
    if t['efficiency_rank'] <= 3:
        return 'contender, as advertised'
    return 'about as good as its record'


def team_summaries():
    rows = query(TEAM_SUMMARY_SQL)
    for r in rows:
        r['record'] = f"{r['wins']}-{r['losses']}"
        r['label'] = label(r)
    return rows


def resolve_team_id(name):
    """Accept an ESPN id, ESPN short or full name, ESPN abbreviation, or Torvik name (any case)."""
    name = name.strip()
    rows = query('SELECT team_id FROM teams WHERE CAST(team_id AS TEXT) = ? '
                 'UNION SELECT team_id FROM team_crosswalk WHERE lower(source_name) = lower(?)', (name, name))
    return rows[0]['team_id'] if len(rows) == 1 else None


def resolve_torvik(name):
    """For /matchup: any Division I team in the newest snapshot, by crosswalk spelling or Torvik name."""
    tid = resolve_team_id(name)
    if tid is not None:
        rows = query('SELECT torvik_team FROM teams WHERE team_id = ?', (tid,))
        if rows and rows[0]['torvik_team']:
            return rows[0]['torvik_team']
    rows = query(f'SELECT torvik_team FROM ratings WHERE snapshot_date = {NEWEST} AND lower(torvik_team) = lower(?)',
                 (name.strip(),))
    return rows[0]['torvik_team'] if rows else None


@app.get('/')
def root():
    meta = query('SELECT (SELECT MAX(snapshot_date) FROM ratings) AS ratings_as_of, '
                 '(SELECT MIN(game_date) FROM games) AS first_game, (SELECT MAX(game_date) FROM games) AS last_game, '
                 '(SELECT COUNT(*) FROM games) AS games')[0]
    return {
        'name': 'ACC Reality Check API',
        'sources': {'ratings': 'https://barttorvik.com/2027_team_results.csv',
                    'games': 'https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/'},
        'data': meta,
        'routes': ['/teams', '/teams/{team}', '/games?date=YYYY-MM-DD', '/matchup?a=TEAM&b=TEAM',
                   '/leaders?stat=points|rebounds|assists|steals|blocks', '/docs'],
    }


@app.get('/teams')
def list_teams():
    """All 18 ACC teams, best efficiency margin first."""
    rows = team_summaries()
    keep = ['team', 'record', 'games', 'win_pct', 'efficiency_margin', 'barthag', 'national_rank',
            'avg_opp_barthag', 'unrated_opponents', 'torvik_sos', 'close_wins', 'close_losses', 'avg_margin',
            'win_pct_rank', 'efficiency_rank', 'schedule_rank', 'label', 'ratings_as_of']
    rows.sort(key=lambda r: -r['efficiency_margin'])
    return {'count': len(rows), 'teams': [{k: r[k] for k in keep} for r in rows]}


@app.get('/teams/{team}')
def one_team(team: str):
    """One ACC team by name (e.g. Virginia, UVA, NC State, N.C. State, Miami FL) or ESPN id."""
    tid = resolve_team_id(team)
    match = [r for r in team_summaries() if r['team_id'] == tid] if tid is not None else []
    if not match:
        raise HTTPException(status_code=404, detail=f"no ACC team called '{team}'. Try /teams for the list.")
    summary = match[0]
    last_five = query('''
        SELECT tg.game_date AS date, o.espn_name AS opponent, tg.site,
               tg.pts_for, tg.pts_against, tg.margin,
               CASE WHEN tg.win = 1 THEN 'W' ELSE 'L' END AS result
        FROM team_games tg JOIN teams o ON o.team_id = tg.opponent_id
        WHERE tg.team_id = ?
        ORDER BY tg.game_date DESC, tg.game_id DESC
        LIMIT 5''', (tid,))
    summary.pop('team_id')
    return {'team': summary, 'last_five_games': last_five,
            'last_five_avg_margin': round(sum(g['margin'] for g in last_five) / len(last_five), 1)}


@app.get('/games')
def games_on(date: str = Query(..., description='Eastern date, YYYY-MM-DD', examples=['2026-12-02'])):
    """Every game in the database on that Eastern date."""
    try:
        datetime.strptime(date, '%Y-%m-%d')
    except ValueError:
        raise HTTPException(status_code=400, detail=f"date must look like YYYY-MM-DD, got '{date}'")
    rows = query('''
        SELECT g.game_id, g.game_date AS date, g.start_et AS start_eastern, g.start_utc,
               h.espn_name AS home, g.home_pts, a.espn_name AS away, g.away_pts,
               g.neutral_site,
               CASE WHEN g.home_pts > g.away_pts THEN h.espn_name ELSE a.espn_name END AS winner
        FROM games g JOIN teams h ON h.team_id = g.home_id JOIN teams a ON a.team_id = g.away_id
        WHERE g.game_date = ?
        ORDER BY g.start_utc''', (date,))
    for r in rows:
        r['neutral_site'] = bool(r['neutral_site'])
    return {'date': date, 'count': len(rows), 'games': rows}


@app.get('/matchup')
def matchup(a: str = Query(..., examples=['Virginia']), b: str = Query(..., examples=['Duke'])):
    """Current ratings for two Division I teams, the favorite (higher Barthag), and the efficiency-margin gap."""
    ta, tb = resolve_torvik(a), resolve_torvik(b)
    missing = [n for n, t in [(a, ta), (b, tb)] if t is None]
    if missing:
        raise HTTPException(status_code=404, detail=f'no rated Division I team called: {", ".join(missing)}')
    if ta == tb:
        raise HTTPException(status_code=400, detail='a and b are the same team')
    rows = {r['torvik_team']: r for r in query(f'''
        SELECT torvik_team, conf, record, ROUND(adjoe, 1) AS adjoe, ROUND(adjde, 1) AS adjde,
               ROUND(adj_em, 1) AS efficiency_margin, ROUND(barthag, 4) AS barthag,
               barthag_rank AS national_rank, ROUND(adjt, 1) AS adj_tempo, snapshot_date AS ratings_as_of
        FROM ratings WHERE snapshot_date = {NEWEST} AND torvik_team IN (?, ?)''', (ta, tb))}
    ra, rb = rows[ta], rows[tb]
    fav, dog = (ra, rb) if ra['barthag'] >= rb['barthag'] else (rb, ra)
    pa, pb = fav['barthag'], dog['barthag']
    neutral_p = (pa - pa * pb) / (pa + pb - 2 * pa * pb)   # log5 on Barthag: chance the favorite wins on a neutral court
    return {
        'a': ra, 'b': rb,
        'favorite': fav['torvik_team'],
        'efficiency_margin_gap': round(fav['efficiency_margin'] - dog['efficiency_margin'], 1),
        'barthag_gap': round(pa - pb, 4),
        'favorite_neutral_win_prob_log5': round(neutral_p, 3),
    }


LEADER_STATS = {'points': 'pts', 'rebounds': 'reb', 'assists': 'ast', 'steals': 'stl', 'blocks': 'blk'}


@app.get('/leaders')
def leaders(stat: str = Query(..., description='points, rebounds, assists, steals, or blocks', examples=['points']),
            limit: int = Query(10, ge=1, le=100),
            min_games: int = Query(5, ge=1, description='minimum games played to qualify')):
    """ACC players ranked by a per-game stat."""
    col = LEADER_STATS.get(stat.lower())
    if col is None:
        raise HTTPException(status_code=400, detail=f"stat must be one of {', '.join(LEADER_STATS)}; got '{stat}'")
    rows = query(f'''
        SELECT pg.player_name AS player, t.espn_name AS team, COUNT(*) AS games,
               SUM(pg.{col}) AS total, ROUND(1.0 * SUM(pg.{col}) / COUNT(*), 2) AS per_game,
               ROUND(1.0 * SUM(pg.minutes) / COUNT(*), 1) AS minutes_per_game
        FROM player_games pg JOIN teams t ON t.team_id = pg.team_id AND t.is_acc = 1
        GROUP BY pg.athlete_id, pg.team_id
        HAVING COUNT(*) >= ?
        ORDER BY per_game DESC, total DESC
        LIMIT ?''', (min_games, limit))
    for i, r in enumerate(rows, 1):
        r['rank'] = i
    return {'stat': stat.lower(), 'min_games': min_games, 'count': len(rows), 'leaders': rows}
