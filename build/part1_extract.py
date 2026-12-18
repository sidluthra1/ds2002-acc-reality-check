# %% [markdown]
# # DS2002 Capstone · ACC Reality Check
#
# **Question:** which ACC men's basketball teams are as good as their records, and which ones built their records on easy opponents?
#
# This notebook is the whole pipeline. It extracts the Torvik ratings CSV and ESPN's scoreboard and box score JSON, cleans and reshapes them, loads them into `acc.db`, answers the six questions with SQL, and calls our published API to draw chart 4. Every raw response is saved under `raw/`, and a rerun reads the saved copy instead of calling the source again.

# %% [markdown]
# ### 0. Team, sources, and setup
#
# **Team members:** Sid Luthra, Ishan, and Nishith. Sid owned the Torvik pulls, the crosswalk, and the API. Ishan owned the ESPN pulls, box scores, and player rows. Nishith owned the SQLite schema, the six queries, and the charts, including chart 4 from the API.
#
# | Source | Base URL | What we pulled | When |
# |---|---|---|---|
# | Bart Torvik team ratings (CSV) | `https://barttorvik.com/2027_team_results.csv` | today's live snapshot of all 365 D-I teams | the pull date printed below |
# | Bart Torvik time machine (daily archive, zip of CSV) | `https://barttorvik.com/timemachine/bundles/2027_team_results_daily.zip` | Torvik's own archived daily snapshot for every day from Nov 1 | the pull date printed below |
# | ESPN scoreboard (JSON) | `https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/scoreboard?groups=2&dates=YYYYMMDD&limit=200` | one request per date, Nov 1 through yesterday | dates printed below |
# | ESPN game summary (JSON) | `https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/summary?event=ID` | one request per finished game | same |
#
# Neither source needs a key. ESPN's interface is undocumented, so the parsing code below checks for every field it uses and stops with an error if one is missing.

# %%
import os, io, json, time, zipfile, re, sqlite3, glob
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import requests
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt

pd.set_option('display.width', 200)
pd.set_option('display.max_columns', 40)
pd.set_option('display.max_rows', 80)

TEAM = {
    'members': ['TEAM MEMBER 1', 'TEAM MEMBER 2', 'TEAM MEMBER 3'],
}

TORVIK_CSV_URL = 'https://barttorvik.com/2027_team_results.csv'
TORVIK_ARCHIVE_URL = 'https://barttorvik.com/timemachine/bundles/2027_team_results_daily.zip'
ESPN_BASE = 'https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball'
SCOREBOARD_URL = f'{ESPN_BASE}/scoreboard'
SUMMARY_URL = f'{ESPN_BASE}/summary'

DB_PATH = 'acc.db'
RAW = 'raw'
for sub in ['torvik', 'scoreboard', 'summary']:
    os.makedirs(os.path.join(RAW, sub), exist_ok=True)

EASTERN = ZoneInfo('America/New_York')
SEASON_START = date(2026, 11, 1)
PIPELINE_END = date(2026, 12, 17)
TODAY = PIPELINE_END + timedelta(days=1)
HEADERS = {'User-Agent': 'Mozilla/5.0 (DS2002 class project)'}

print('pipeline covers', SEASON_START, 'through', PIPELINE_END)

# %% [markdown]
# ### 1. Extract
#
# One helper does every download: it returns the saved copy if the file exists, and otherwise makes the request with a timeout, checks the status code, saves the bytes, and sleeps briefly so we are polite to the server.

# %%
DOWNLOADS = {'from_disk': 0, 'from_network': 0}

def fetch_cached(url, path, params=None, sleep=0.25):
    if os.path.exists(path) and os.path.getsize(path) > 0:
        DOWNLOADS['from_disk'] += 1
        with open(path, 'rb') as f:
            return f.read()
    r = requests.get(url, params=params, headers=HEADERS, timeout=30)
    r.raise_for_status()
    with open(path, 'wb') as f:
        f.write(r.content)
    DOWNLOADS['from_network'] += 1
    time.sleep(sleep)
    return r.content

# %% [markdown]
# #### 1a. Torvik ratings
#
# Three kinds of file, each saved with its date in the name:
#
# * **Snapshots our team saved.** Ishan downloaded the live CSV on the night of December 15 (saved to our shared Drive at 11:22 pm ET), and we pulled it again on December 18, the day of our final run. These are `raw/torvik/torvik_YYYY-MM-DD.csv`.
# * **Torvik's time-machine bundle**, his own archive of the same file as it looked on every day of the season. We did not keep up a twice-a-week habit from November 18 as the brief asked, so for the other dates Question 6 uses this archive instead of reconstructing anything ourselves: each archived row is the rating Torvik published on that date.
#
# Where we have our own snapshot for a date, it replaces the archive's row for that date.

# %%
live_path = os.path.join(RAW, 'torvik', f'torvik_{TODAY.isoformat()}.csv')
live_bytes = fetch_cached(TORVIK_CSV_URL, live_path)
torvik_live = pd.read_csv(io.BytesIO(live_bytes))

team_saved = {}
for path in sorted(glob.glob(os.path.join(RAW, 'torvik', 'torvik_????-??-??.csv'))):
    d = os.path.basename(path)[len('torvik_'):-len('.csv')]
    if d != TODAY.isoformat():
        team_saved[d] = pd.read_csv(path)
print('team-saved snapshots:', {d: df.shape for d, df in team_saved.items()})
print('live CSV:', live_path, torvik_live.shape)
print('columns:', list(torvik_live.columns))
print('the duplicated header: pandas renamed the second "rank" to', [c for c in torvik_live.columns if c.startswith('rank')])
print('ACC rows:', (torvik_live['conf'] == 'ACC').sum())
torvik_live[torvik_live['conf'] == 'ACC'][['team', 'conf', 'record', 'adjoe', 'adjde', 'barthag', 'rank.1', 'adjt', 'sos', 'WAB']].head()

# %%
arch_path = os.path.join(RAW, 'torvik', f'torvik_daily_archive_pulled_{TODAY.isoformat()}.zip')
arch_bytes = fetch_cached(TORVIK_ARCHIVE_URL, arch_path)
with zipfile.ZipFile(io.BytesIO(arch_bytes)) as z:
    print('files in the bundle:', z.namelist())
    with z.open(z.namelist()[0]) as f:
        torvik_arch = pd.read_csv(f)
torvik_arch['snapshot_date'] = pd.to_datetime(torvik_arch['date'].astype(str), format='%Y%m%d').dt.date.astype(str)
print('archive rows:', len(torvik_arch), '| snapshots:', torvik_arch['snapshot_date'].nunique(),
      '| first', torvik_arch['snapshot_date'].min(), '| last', torvik_arch['snapshot_date'].max())
print('teams per snapshot:', torvik_arch.groupby('snapshot_date').size().unique())

# %% [markdown]
# #### 1b. ESPN scoreboards, one request per date
#
# `groups=2` limits the scoreboard to games with an ACC team. Each date's JSON is saved as `raw/scoreboard/YYYYMMDD.json`.

# %%
def date_range(start, end):
    d = start
    while d <= end:
        yield d
        d += timedelta(days=1)

scoreboards = {}
for d in date_range(SEASON_START, PIPELINE_END):
    ds = d.strftime('%Y%m%d')
    raw = fetch_cached(SCOREBOARD_URL, os.path.join(RAW, 'scoreboard', f'{ds}.json'),
                       params={'groups': 2, 'dates': ds, 'limit': 200})
    data = json.loads(raw)
    if 'events' not in data:
        raise KeyError(f'scoreboard for {ds} has no "events" key; ESPN changed its format')
    scoreboards[ds] = data

n_events = sum(len(v['events']) for v in scoreboards.values())
print(f'{len(scoreboards)} scoreboard dates saved, {n_events} event entries in total')
print('downloads so far:', DOWNLOADS)

# %% [markdown]
# #### 1c. ESPN game summaries, one request per finished game
#
# The summary holds the box score. We only request games whose status says `completed`.

# %%
def need(obj, *keys):
    cur = obj
    for k in keys:
        try:
            cur = cur[k]
        except (KeyError, IndexError, TypeError):
            raise KeyError(f'expected field {keys} is missing at {k!r}; ESPN may have changed its JSON')
    return cur

finished_ids = sorted({e['id'] for sb in scoreboards.values() for e in sb['events']
                       if need(e, 'competitions', 0, 'status', 'type', 'completed')})
summaries = {}
for gid in finished_ids:
    raw = fetch_cached(SUMMARY_URL, os.path.join(RAW, 'summary', f'{gid}.json'), params={'event': gid})
    summaries[gid] = json.loads(raw)

print(f'{len(summaries)} game summaries available')
print('downloads:', DOWNLOADS, '(a rerun shows from_network = 0)')
