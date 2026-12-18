# %% [markdown]
# ### 3. Load into SQLite
#
# Every table has a primary key, two columns where one is not enough. The load uses `INSERT OR REPLACE` with `?` placeholders and `executemany`, so a second run replaces rows that already exist instead of adding copies. We never drop tables or delete `acc.db`, so ratings snapshots from earlier runs stay in the database.

# %%
SCHEMA = '''
CREATE TABLE IF NOT EXISTS teams (
    team_id            INTEGER PRIMARY KEY,      -- ESPN team id
    espn_name          TEXT NOT NULL,            -- ESPN short name ("location")
    espn_display_name  TEXT,
    espn_abbrev        TEXT,
    torvik_team        TEXT UNIQUE,              -- NULL for schools Torvik does not rate
    is_acc             INTEGER NOT NULL,
    espn_conference_id INTEGER,
    match_method       TEXT
);
CREATE TABLE IF NOT EXISTS team_crosswalk (
    source      TEXT NOT NULL,                   -- espn, espn_display, espn_abbrev, torvik
    source_name TEXT NOT NULL,
    team_id     INTEGER NOT NULL REFERENCES teams(team_id),
    PRIMARY KEY (source, source_name)
);
CREATE TABLE IF NOT EXISTS ratings (
    snapshot_date TEXT NOT NULL,                 -- Torvik's file as of this date
    torvik_team   TEXT NOT NULL,
    conf TEXT, record TEXT, wins INTEGER, losses INTEGER,
    adjoe REAL, adjde REAL, adj_em REAL, barthag REAL, barthag_rank INTEGER,
    adjt REAL, sos REAL, ncsos REAL, wab REAL, con_rec TEXT,
    source    TEXT,                              -- live_csv or torvik_time_machine
    pulled_on TEXT,
    PRIMARY KEY (snapshot_date, torvik_team)
);
CREATE TABLE IF NOT EXISTS games (
    game_id    INTEGER PRIMARY KEY,
    game_date  TEXT NOT NULL,                    -- Eastern date
    start_utc  TEXT NOT NULL,
    start_et   TEXT,
    home_id    INTEGER NOT NULL REFERENCES teams(team_id),
    away_id    INTEGER NOT NULL REFERENCES teams(team_id),
    home_pts   INTEGER, away_pts INTEGER,
    neutral_site INTEGER, conference_game INTEGER, both_division_one INTEGER
);
CREATE TABLE IF NOT EXISTS team_games (
    game_id INTEGER NOT NULL REFERENCES games(game_id),
    team_id INTEGER NOT NULL REFERENCES teams(team_id),
    opponent_id INTEGER NOT NULL, game_date TEXT, site TEXT,
    pts_for INTEGER, pts_against INTEGER, margin INTEGER, win INTEGER,
    fgm INTEGER, fga INTEGER, tpm INTEGER, tpa INTEGER, ftm INTEGER, fta INTEGER,
    oreb INTEGER, dreb INTEGER, reb INTEGER, ast INTEGER, stl INTEGER, blk INTEGER, tov INTEGER, pf INTEGER,
    poss_own REAL,                               -- this team's own possession estimate
    poss REAL,                                   -- average of both teams' estimates
    PRIMARY KEY (game_id, team_id)
);
CREATE TABLE IF NOT EXISTS player_games (
    game_id INTEGER NOT NULL REFERENCES games(game_id),
    athlete_id INTEGER NOT NULL,
    team_id INTEGER NOT NULL REFERENCES teams(team_id),
    player_name TEXT, starter INTEGER, minutes INTEGER,
    pts INTEGER, reb INTEGER, oreb INTEGER, dreb INTEGER, ast INTEGER, stl INTEGER, blk INTEGER,
    tov INTEGER, pf INTEGER, fgm INTEGER, fga INTEGER, tpm INTEGER, tpa INTEGER, ftm INTEGER, fta INTEGER,
    PRIMARY KEY (game_id, athlete_id)
);
CREATE INDEX IF NOT EXISTS idx_tg_team ON team_games(team_id, game_date);
CREATE INDEX IF NOT EXISTS idx_pg_team ON player_games(team_id);
CREATE INDEX IF NOT EXISTS idx_games_date ON games(game_date);
'''

TABLES = {'teams': teams, 'team_crosswalk': team_crosswalk, 'ratings': ratings,
          'games': games, 'team_games': team_games, 'player_games': player_games}

def load(conn, name, df):
    cols = [r[1] for r in conn.execute(f'PRAGMA table_info({name})')]   # table names are our own constants
    sql = f'INSERT OR REPLACE INTO {name} ({", ".join(cols)}) VALUES ({", ".join("?" * len(cols))})'
    values = df[cols].astype(object).where(df[cols].notna(), None).values.tolist()
    conn.executemany(sql, values)

def row_counts(conn):
    return {t: conn.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0] for t in TABLES}

def run_load():
    with sqlite3.connect(DB_PATH) as conn:
        conn.executescript(SCHEMA)
        for name, df in TABLES.items():
            load(conn, name, df)
        conn.commit()
        return row_counts(conn)

print(pd.read_sql_query("SELECT name, sql FROM sqlite_master WHERE type = 'table'", sqlite3.connect(DB_PATH)) if os.path.exists(DB_PATH) else 'acc.db does not exist yet')

# %%
first = run_load()
second = run_load()
check = pd.DataFrame({'after first load': first, 'after second load': second})
check['unchanged'] = check['after first load'] == check['after second load']
print(check)
assert check['unchanged'].all(), 'the load is not safe to rerun'
assert first['team_games'] == 2 * first['games']
print(f'\nacc.db is {os.path.getsize(DB_PATH) / 1e6:.1f} MB')

conn = sqlite3.connect(DB_PATH)
def q(sql, params=()):
    return pd.read_sql_query(sql, conn, params=params)

q("SELECT name, sql FROM sqlite_master WHERE type = 'table'")
