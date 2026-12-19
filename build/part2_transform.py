# %% [markdown]
# ### 2. Transform
#
# Each step is one function or one labeled cell, and each one prints the rows it produced or changed. Every decision that changed the data is appended to `DECISIONS` as it happens, so the decision log in section 5 is built from the code and cannot drift from it.

# %%
DECISIONS = []

def log_decision(step, decision, rows_affected, detail=''):
    DECISIONS.append({'step': step, 'decision': decision, 'rows_affected': int(rows_affected), 'detail': detail})
    print(f'[decision] {step}: {decision} -> {rows_affected} rows. {detail}')

# %% [markdown]
# #### 2a. Ratings: one tidy table for every snapshot
#
# The live CSV and the archive spell their headers differently (`rank.1` versus `barthag_rk`, `Con Rec.` versus `con_rec`), so both are mapped to the same column names. We also check what a snapshot's date means. The archive's row for Virginia changes from 0-0 to 1-0 on November 3, the same day Virginia played its first game, so **a snapshot dated D can already include the games played on D**. Question 6 therefore uses only snapshots dated strictly before the game.

# %%
RATING_COLS = ['snapshot_date', 'torvik_team', 'conf', 'record', 'adjoe', 'adjde', 'barthag',
               'barthag_rank', 'adjt', 'sos', 'ncsos', 'wab', 'con_rec']

def tidy_live(df, as_of, source='live_csv'):
    out = df.rename(columns={'team': 'torvik_team', 'rank.1': 'barthag_rank', 'Con Rec.': 'con_rec', 'WAB': 'wab'})
    out['snapshot_date'] = as_of
    return out[RATING_COLS].assign(source=source)

def tidy_archive(df):
    out = df.rename(columns={'team': 'torvik_team', 'barthag_rk': 'barthag_rank'})
    return out[RATING_COLS].assign(source='torvik_time_machine')

arch_last = torvik_arch['snapshot_date'].max()
live_tidy = tidy_live(torvik_live, TODAY.isoformat())
arch_tidy = tidy_archive(torvik_arch)
cmp = live_tidy.merge(arch_tidy[arch_tidy['snapshot_date'] == arch_last], on='torvik_team', suffixes=('_live', '_arch'))
changed = cmp[cmp['record_live'] != cmp['record_arch']]
print(f'live CSV ({TODAY}) vs archive ({arch_last}): {len(changed)} of {len(cmp)} teams have a different record, '
      f'because their {arch_last} game ended after the archive was written')
print(changed[['torvik_team', 'record_arch', 'record_live']].to_string(index=False))

saved_tidy = []
for d, df in team_saved.items():
    t = tidy_live(df, d, source='team_saved_csv')
    same_day = t.merge(arch_tidy[arch_tidy['snapshot_date'] == d], on='torvik_team', suffixes=('_ours', '_arch'))
    fewer = same_day[same_day['record_ours'] != same_day['record_arch']]
    print(f'\nour {d} snapshot vs the archive for {d}: {len(same_day) - len(fewer)} of {len(same_day)} records identical; '
          f'the other {len(fewer)} teams were still playing when we saved it')
    print(fewer[['torvik_team', 'record_ours', 'record_arch']].to_string(index=False))
    saved_tidy.append(t)

stacked = pd.concat([arch_tidy, *saved_tidy, live_tidy]).reset_index(drop=True)
ratings = stacked.drop_duplicates(['snapshot_date', 'torvik_team'], keep='last').reset_index(drop=True)
assert not ratings.duplicated(['snapshot_date', 'torvik_team']).any()
wl = ratings['record'].str.extract(r'^(\d+)-(\d+)$').astype(int)
ratings['wins'], ratings['losses'] = wl[0], wl[1]
ratings['adj_em'] = ratings['adjoe'] - ratings['adjde']
ratings['pulled_on'] = np.where(ratings['source'] == 'torvik_time_machine', TODAY.isoformat(), ratings['snapshot_date'])
own = ratings[ratings['source'] != 'torvik_time_machine']
log_decision('ratings', f'stored our own snapshots ({", ".join(sorted(own["snapshot_date"].unique()))}) and Torvik\'s archived '
             f'daily snapshots for every other date from {arch_tidy["snapshot_date"].min()}', len(ratings),
             f'{ratings["snapshot_date"].nunique()} snapshots x 365 teams; {len(own)} rows are our own pulls')
log_decision('ratings', 'where our team saved a snapshot for a date, it replaces the archive\'s rows for that date',
             len(stacked) - len(ratings), ', '.join(sorted(team_saved)))
print(ratings.groupby('source')['snapshot_date'].agg(['nunique', 'min', 'max']))
virginia = arch_tidy[arch_tidy['torvik_team'] == 'Virginia'].set_index('snapshot_date')['record']
log_decision('ratings', 'a snapshot dated D can already include games played on D, so Q6 uses only snapshots dated strictly before the game',
             ratings['snapshot_date'].nunique(),
             f"Virginia is {virginia['2026-11-02']} on Nov 2 and {virginia['2026-11-03']} on Nov 3, the day of its first game")
print('ratings rows:', len(ratings), '| snapshots:', ratings['snapshot_date'].nunique())

# %% [markdown]
# #### 2b. Games: finished games only, with the Eastern date
#
# ESPN writes start times in UTC. We convert each one to `America/New_York` and take the date from the Eastern time.

# %%
def parse_games(scoreboards):
    def parse_games(scoreboards):
    """Extract one row per ESPN scoreboard event, keeping UTC start times and scores."""
    
    rows = []
    for ds, sb in scoreboards.items():
        for e in need(sb, 'events'):
            c = need(e, 'competitions', 0)
            comps = need(c, 'competitors')
            if len(comps) != 2:
                raise ValueError(f'game {e["id"]} has {len(comps)} competitors')
            side = {need(t, 'homeAway'): t for t in comps}
            rows.append({
                'game_id': int(need(e, 'id')),
                'scoreboard_date': ds,
                'start_utc': need(c, 'date'),
                'completed': bool(need(c, 'status', 'type', 'completed')),
                'neutral_site': bool(need(c, 'neutralSite')),
                'conference_game': bool(c.get('conferenceCompetition', False)),
                'home_id': int(need(side['home'], 'team', 'id')),
                'away_id': int(need(side['away'], 'team', 'id')),
                'home_pts': int(need(side['home'], 'score')),
                'away_pts': int(need(side['away'], 'score')),
            })
    return pd.DataFrame(rows)

games_raw = parse_games(scoreboards)
print('event entries on the scoreboards:', len(games_raw))

dups = games_raw.duplicated('game_id').sum()
games = games_raw.drop_duplicates('game_id').copy()
log_decision('games', 'dropped duplicate game ids (a game listed on two scoreboard dates)', dups)

unfinished = (~games['completed']).sum()
games = games[games['completed']].copy()
log_decision('games', 'kept only games whose status is completed', unfinished, 'postponed, canceled, or in progress')

utc = pd.to_datetime(games['start_utc'], utc=True)
games['start_utc'] = utc.dt.strftime('%Y-%m-%dT%H:%MZ')
games['game_date'] = utc.dt.tz_convert(EASTERN).dt.date.astype(str)
games['start_et'] = utc.dt.tz_convert(EASTERN).dt.strftime('%Y-%m-%d %H:%M')
moved = (utc.dt.date.astype(str) != games['game_date']).sum()
log_decision('games', 'game_date taken from the Eastern start time instead of the UTC date', moved,
             f'{moved} of {len(games)} games ({moved/len(games):.0%}) would be on the wrong day with the UTC date')

games = games.drop(columns=['completed', 'scoreboard_date']).sort_values(['game_date', 'game_id']).reset_index(drop=True)
print('games:', len(games), '| first', games['game_date'].min(), '| last', games['game_date'].max())
games[['game_id', 'start_utc', 'start_et', 'game_date', 'home_id', 'away_id', 'home_pts', 'away_pts', 'neutral_site']].head()

# %% [markdown]
# #### 2c. Teams and the name crosswalk
#
# ESPN's short name (`location`) is matched to Torvik's `team` column. The automatic pass lowercases both names, spells out `&`, treats `St.` and `State` alike, and strips punctuation. We print every ESPN team that fails, fix the real mismatches by hand, and leave schools with no Torvik row (non-Division I opponents) unmatched on purpose.

# %%
def espn_teams(scoreboards):
    rows = {}
    for sb in scoreboards.values():
        for e in sb['events']:
            for t in need(e, 'competitions', 0, 'competitors'):
                tm = need(t, 'team')
                rows[int(tm['id'])] = {
                    'team_id': int(tm['id']),
                    'espn_name': need(tm, 'location'),
                    'espn_display_name': tm.get('displayName'),
                    'espn_abbrev': tm.get('abbreviation'),
                    'espn_conference_id': int(tm['conferenceId']) if tm.get('conferenceId') else None,
                }
    return pd.DataFrame(rows.values()).sort_values('team_id').reset_index(drop=True)

def norm(name):
    s = name.lower().replace('&', ' and ')
    s = re.sub(r'\bst\b\.?', 'state', s)
    s = re.sub(r'[^a-z0-9 ]', ' ', s)
    return re.sub(r'\s+', ' ', s).strip()

teams = espn_teams(scoreboards)
torvik_names = pd.DataFrame({'torvik_team': sorted(ratings['torvik_team'].unique())})
torvik_names['key'] = torvik_names['torvik_team'].map(norm)
assert torvik_names['key'].is_unique, 'two Torvik names normalize to the same key'

teams['key'] = teams['espn_name'].map(norm)
first_pass = teams.merge(torvik_names, on='key', how='left')
unmatched_first = first_pass[first_pass['torvik_team'].isna()][['team_id', 'espn_name', 'espn_display_name', 'espn_conference_id']]
print(f'ESPN teams: {len(teams)} | matched automatically: {first_pass["torvik_team"].notna().sum()} | unmatched: {len(unmatched_first)}')
unmatched_first

# %% [markdown]
# Reading that list one name at a time, some are real spelling differences and the rest are schools that are not in Division I, which Torvik does not rate. The dictionary below fixes the spelling differences, with the reason for each. Any name that is not fixed is checked against the Torvik list a second time, by searching for its words, so a missed Division I school would show up before we decide it is unrated.

# %%
MANUAL_FIXES = {
    'Miami': 'Miami FL',
    'NC State': 'N.C. State',
    'UConn': 'Connecticut',
    'Ole Miss': 'Mississippi',
    'UAlbany': 'Albany',
    'American University': 'American',
    'Long Island University': 'LIU',
    'Loyola Maryland': 'Loyola MD',
    'SE Louisiana': 'Southeastern Louisiana',
    'Grambling': 'Grambling St.',
    'Texas A&M-Corpus Christi': 'Texas A&M Corpus Chris',
}

def candidates(espn_name):
    words = [w for w in norm(espn_name).split() if w not in {'state', 'university', 'of', 'the', 'and'} and len(w) > 2]
    return [t for t in torvik_names['torvik_team'] if any(w in norm(t).split() for w in words)][:6]

still = unmatched_first[~unmatched_first['espn_name'].isin(MANUAL_FIXES)]
for _, r in still.iterrows():
    print(f"{r['espn_name']:30s} conf_id={r['espn_conference_id']}  possible Torvik names: {candidates(r['espn_name'])}")

# %% [markdown]
# Only names that are not Division I are left over after the fixes. We checked each one: none appears anywhere in Torvik's 365 rows, so they stay unmatched and their games are kept with no opponent rating (see the decision log).

# %%
for espn, tv in MANUAL_FIXES.items():
    assert tv in set(torvik_names['torvik_team']), f'{tv} is not a Torvik name'
    assert espn in set(teams['espn_name']), f'{espn} is not an ESPN name in our games'

teams['torvik_team'] = teams['espn_name'].map(MANUAL_FIXES)
auto = teams['key'].map(torvik_names.set_index('key')['torvik_team'])
teams['torvik_team'] = teams['torvik_team'].fillna(auto)
teams['match_method'] = np.where(teams['espn_name'].isin(MANUAL_FIXES), 'manual',
                         np.where(teams['torvik_team'].notna(), 'automatic', 'unmatched (not Division I)'))

unmatched_after = teams[teams['torvik_team'].isna()][['team_id', 'espn_name', 'espn_display_name']]
print('still unmatched after the fixes:')
print(unmatched_after.to_string(index=False))

teams['is_acc'] = (teams['espn_conference_id'] == 2).astype(int)
acc_torvik = set(torvik_live.loc[torvik_live['conf'] == 'ACC', 'team'])
assert teams['is_acc'].sum() == 18, f"{teams['is_acc'].sum()} ACC teams found"
assert set(teams.loc[teams['is_acc'] == 1, 'torvik_team']) == acc_torvik, 'an ACC school is unmatched or matched to the wrong row'
assert not teams['torvik_team'].dropna().duplicated().any(), 'two ESPN teams point to the same Torvik row'
print(f"\nPASS: all 18 ACC schools matched; {teams['torvik_team'].notna().sum()} ESPN teams map to "
      f"{teams['torvik_team'].nunique()} distinct Torvik rows (no duplicates)")

log_decision('crosswalk', 'automatic match on normalized names', (teams['match_method'] == 'automatic').sum())
log_decision('crosswalk', 'manual fixes for spelling differences', len(MANUAL_FIXES), ', '.join(f'{k} -> {v}' for k, v in MANUAL_FIXES.items()))
log_decision('crosswalk', 'left unmatched because the school is not in Division I', len(unmatched_after), ', '.join(unmatched_after['espn_name']))
teams = teams.drop(columns='key')
teams[teams['is_acc'] == 1][['team_id', 'espn_name', 'torvik_team', 'match_method']]

# %% [markdown]
# The `team_crosswalk` table has one row per spelling: the ESPN short name, the ESPN display name, the ESPN abbreviation, and the Torvik name, each pointing to ESPN's team id. The API uses it to accept any of those spellings.

# %%
cw = []
for _, t in teams.iterrows():
    for source, col in [('espn', 'espn_name'), ('espn_display', 'espn_display_name'), ('espn_abbrev', 'espn_abbrev'), ('torvik', 'torvik_team')]:
        if pd.notna(t[col]):
            cw.append({'source': source, 'source_name': t[col], 'team_id': t['team_id']})
team_crosswalk = pd.DataFrame(cw).drop_duplicates(['source', 'source_name'])
assert not team_crosswalk.duplicated(['source', 'source_name']).any()
print('team_crosswalk rows:', len(team_crosswalk))
team_crosswalk.groupby('source').size()

# %% [markdown]
# #### 2d. Unrated opponents and games outside the ACC
#
# Every game on the `groups=2` scoreboard should involve at least one ACC team. Games against a non-Division I school are kept, because they count in the team's record on ESPN, but the opponent has no Barthag, so those games drop out of averages of opponent quality and are counted separately in Q2. Torvik leaves these games out of its own record, which explains record differences in Q1.

# %%
acc_ids = set(teams.loc[teams['is_acc'] == 1, 'team_id'])
rated_ids = set(teams.loc[teams['torvik_team'].notna(), 'team_id'])
no_acc = (~games['home_id'].isin(acc_ids) & ~games['away_id'].isin(acc_ids)).sum()
assert no_acc == 0, f'{no_acc} games have no ACC team'
unrated_games = (~games['home_id'].isin(rated_ids) | ~games['away_id'].isin(rated_ids))
games['both_division_one'] = (~unrated_games).astype(int)
log_decision('games', 'kept games against non-Division I opponents but flagged them (both_division_one = 0); '
             'their opponent Barthag is NULL', unrated_games.sum())
acc_vs_acc = (games['home_id'].isin(acc_ids) & games['away_id'].isin(acc_ids)).sum()
print(f'{len(games)} games: {acc_vs_acc} between two ACC teams, {unrated_games.sum()} against a non-D-I school')

# %% [markdown]
# #### 2e. team_games: one row per team per game, with the box score and possessions
#
# The box score's shooting stats arrive as text like `29-63`, so each is split into made and attempted integers. Possessions use the formula from the brief, `FGA - OREB + TO + 0.475 * FTA`, with `totalTurnovers` (player plus team turnovers) as TO. Each team gets its own estimate, and `poss` is the average of the two teams' estimates, which is the one number per game we use for efficiency.

# %%
def split_made_att(text, what, gid):
    m = re.fullmatch(r'(\d+)-(\d+)', str(text))
    if not m:
        raise ValueError(f'game {gid}: cannot split {what} value {text!r}')
    return int(m.group(1)), int(m.group(2))

def team_box(summary, gid):
    def team_box(summary, gid):
    """Parse ESPN game summary team box scores and split 'FGM-FGA' shooting strings into ints."""
    out = {}
    for t in need(summary, 'boxscore', 'teams'):
        stats = {s['name']: s['displayValue'] for s in need(t, 'statistics')}
        for k in ['fieldGoalsMade-fieldGoalsAttempted', 'threePointFieldGoalsMade-threePointFieldGoalsAttempted',
                  'freeThrowsMade-freeThrowsAttempted', 'offensiveRebounds', 'defensiveRebounds', 'totalRebounds',
                  'assists', 'steals', 'blocks', 'totalTurnovers', 'fouls']:
            if k not in stats:
                raise KeyError(f'game {gid}: team box score has no {k}')
        fgm, fga = split_made_att(stats['fieldGoalsMade-fieldGoalsAttempted'], 'FG', gid)
        tpm, tpa = split_made_att(stats['threePointFieldGoalsMade-threePointFieldGoalsAttempted'], '3P', gid)
        ftm, fta = split_made_att(stats['freeThrowsMade-freeThrowsAttempted'], 'FT', gid)
        out[int(need(t, 'team', 'id'))] = dict(
            fgm=fgm, fga=fga, tpm=tpm, tpa=tpa, ftm=ftm, fta=fta,
            oreb=int(stats['offensiveRebounds']), dreb=int(stats['defensiveRebounds']), reb=int(stats['totalRebounds']),
            ast=int(stats['assists']), stl=int(stats['steals']), blk=int(stats['blocks']),
            tov=int(stats['totalTurnovers']), pf=int(stats['fouls']))
    return out

rows, missing_box = [], []
for g in games.itertuples():
    box = team_box(summaries[str(g.game_id)], g.game_id)
    if set(box) != {g.home_id, g.away_id}:
        missing_box.append(g.game_id)
        continue
    for team_id, opp_id, side, pf, pa in [(g.home_id, g.away_id, 'home', g.home_pts, g.away_pts),
                                          (g.away_id, g.home_id, 'away', g.away_pts, g.home_pts)]:
        rows.append({'game_id': g.game_id, 'team_id': team_id, 'opponent_id': opp_id, 'game_date': g.game_date,
                     'site': 'neutral' if g.neutral_site else side,
                     'pts_for': pf, 'pts_against': pa, 'margin': pf - pa, 'win': int(pf > pa), **box[team_id]})
assert not missing_box, f'games whose box score teams do not match the scoreboard: {missing_box}'
team_games = pd.DataFrame(rows)
team_games['poss_own'] = team_games['fga'] - team_games['oreb'] + team_games['tov'] + 0.475 * team_games['fta']
team_games['poss'] = team_games.groupby('game_id')['poss_own'].transform('mean')

assert len(team_games) == 2 * len(games), 'team_games should have exactly two rows per game'
assert (team_games.groupby('game_id')['margin'].sum() == 0).all()
log_decision('team_games', 'reshaped each game into two rows, one per team', len(team_games), f'= 2 x {len(games)} games')
neutral_rows = (team_games['site'] == 'neutral').sum()
log_decision('team_games', "site = 'neutral' when ESPN's neutralSite flag is true, ignoring its home/away label", neutral_rows)
log_decision('team_games', 'possessions = FGA - OREB + TO + 0.475*FTA per team, averaged over both teams for the game', len(team_games))
print(f"possessions per game: mean {team_games['poss'].mean():.1f}, min {team_games['poss'].min():.1f}, max {team_games['poss'].max():.1f}")
team_games.head(4)

# %% [markdown]
# A spot check on the game from the brief, Georgia Tech 75, UNC Asheville 74 on November 14 (event 401920307), against ESPN's box score: UNC Asheville shot 29-63, so its row should show 29 and 63.

# %%
team_games[team_games['game_id'] == 401920307][['team_id', 'site', 'pts_for', 'pts_against', 'margin', 'fgm', 'fga', 'ftm', 'fta', 'oreb', 'tov', 'poss_own', 'poss']]

# %% [markdown]
# #### 2f. player_games: one row per player per game
#
# Each team's player list has a `keys` list of stat names, and each athlete has a `stats` list in the same order, so `zip` pairs them. Players marked `didNotPlay`, or with an empty stats list, are skipped. The athlete id is kept because two players can share a name.

# %%
PLAYER_KEYS = ['minutes', 'points', 'rebounds', 'assists', 'turnovers', 'steals', 'blocks', 'offensiveRebounds',
               'defensiveRebounds', 'fouls', 'fieldGoalsMade-fieldGoalsAttempted',
               'threePointFieldGoalsMade-threePointFieldGoalsAttempted', 'freeThrowsMade-freeThrowsAttempted']

def to_int(v):
    return int(v) if str(v).lstrip('-').isdigit() else 0

prow, skipped_dnp, skipped_empty = [], 0, 0
for gid, summ in summaries.items():
    for side in need(summ, 'boxscore', 'players'):
        team_id = int(need(side, 'team', 'id'))
        block = need(side, 'statistics', 0)
        keys = need(block, 'keys')
        missing = set(PLAYER_KEYS) - set(keys)
        if missing:
            raise KeyError(f'game {gid}: player box score lacks {missing}')
        for a in need(block, 'athletes'):
            if a.get('didNotPlay'):
                skipped_dnp += 1
                continue
            if not a.get('stats'):
                skipped_empty += 1
                continue
            st = dict(zip(keys, a['stats']))
            fgm, fga = split_made_att(st['fieldGoalsMade-fieldGoalsAttempted'], 'FG', gid)
            tpm, tpa = split_made_att(st['threePointFieldGoalsMade-threePointFieldGoalsAttempted'], '3P', gid)
            ftm, fta = split_made_att(st['freeThrowsMade-freeThrowsAttempted'], 'FT', gid)
            prow.append({'game_id': int(gid), 'athlete_id': int(need(a, 'athlete', 'id')), 'team_id': team_id,
                         'player_name': need(a, 'athlete', 'displayName'), 'starter': int(bool(a.get('starter'))),
                         'minutes': to_int(st['minutes']), 'pts': to_int(st['points']), 'reb': to_int(st['rebounds']),
                         'oreb': to_int(st['offensiveRebounds']), 'dreb': to_int(st['defensiveRebounds']),
                         'ast': to_int(st['assists']), 'stl': to_int(st['steals']), 'blk': to_int(st['blocks']),
                         'tov': to_int(st['turnovers']), 'pf': to_int(st['fouls']),
                         'fgm': fgm, 'fga': fga, 'tpm': tpm, 'tpa': tpa, 'ftm': ftm, 'fta': fta})
player_games = pd.DataFrame(prow)
assert not player_games.duplicated(['game_id', 'athlete_id']).any()
log_decision('player_games', 'skipped players marked didNotPlay', skipped_dnp)
log_decision('player_games', 'skipped players with an empty stats list', skipped_empty)
print('player_games rows:', len(player_games))

pts_check = player_games.groupby(['game_id', 'team_id'])['pts'].sum().rename('player_pts').reset_index() \
    .merge(team_games[['game_id', 'team_id', 'pts_for']], on=['game_id', 'team_id'])
bad = pts_check[pts_check['player_pts'] != pts_check['pts_for']]
print(f'player points equal the team score in {len(pts_check) - len(bad)} of {len(pts_check)} team-games')
print(bad.merge(teams[['team_id', 'espn_name', 'is_acc']], on='team_id').to_string(index=False))
assert not bad['team_id'].isin(acc_ids).any(), 'an ACC team-game does not add up'
log_decision('player_games', "kept ESPN's player lines as published where an opponent's players do not add up to its score",
             len(bad), 'Western Carolina vs Wake Forest: player lines sum to 61, ESPN team total says 63; no ACC team affected')
player_games.sort_values('pts', ascending=False).head(5)
