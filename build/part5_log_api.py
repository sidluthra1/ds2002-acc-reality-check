# %% [markdown]
# ### 5. Decision log
#
# Built from the `log_decision` calls in the pipeline above, so every entry and every row count comes from the run that produced `acc.db`.

# %%
decision_log = pd.DataFrame(DECISIONS)
decision_log.index = range(1, len(decision_log) + 1)
with pd.option_context('display.max_colwidth', 120):
    display(decision_log)
decision_log.to_csv('decision_log.csv', index_label='n')
print(f'{len(decision_log)} decisions logged; also saved to decision_log.csv')

# %% [markdown]
# ### 6. The published API
#
# **Live address:** API_URL_MD
#
# The code is in `api/main.py` with `api/requirements.txt`. It reads only `acc.db`, which is uploaded next to `main.py`, so it never contacts Torvik or ESPN. Every request value goes into SQL through a `?` placeholder. The `/leaders` stat is checked against a fixed list before it chooses a column, because a column name cannot be a placeholder.
#
# | Route | Returns | Errors |
# |---|---|---|
# | `/teams` | all 18 ACC teams with record, efficiency margin, average opponent Barthag, and our label | |
# | `/teams/{team}` | one team's summary and its last five games, with opponent and margin. Accepts `Virginia`, `UVA`, `NC State`, `N.C. State`, `Miami FL`, or an ESPN id | 404 for an unknown or non-ACC team |
# | `/games?date=YYYY-MM-DD` | every game on that Eastern date, with both teams and both scores | 400 for a malformed date |
# | `/matchup?a=...&b=...` | both teams' current ratings, the favorite by Barthag, the efficiency-margin gap, and a log5 neutral-court win chance | 404 for an unknown team, 400 if a and b are the same |
# | `/leaders?stat=...` | ACC players ranked per game by `points`, `rebounds`, `assists`, `steals`, or `blocks` (optional `limit`, `min_games`) | 400 for any other stat |
#
# **Our labels** (in `/teams`) compare each team's rank among the 18 ACC teams by winning percentage, by efficiency margin, and by average opponent Barthag: *record flatters it* when the record ranks at least 5 places above the efficiency margin (with *soft schedule* added for the bottom half of opponent Barthag), *better than its record* for the reverse, *contender, as advertised* for the top three by margin, *unbeaten, soft schedule* or *unbeaten, tested* for a team with no losses, and *about as good as its record* otherwise.
#
# Chart 4 below is drawn only from JSON that the live API returned, called with `requests`. It was made by Nishith, who did not write the API.

# %%
API_URL = os.environ.get('ACC_API_URL', 'API_URL_PY').rstrip('/')

def call(path, **params):
    r = requests.get(API_URL + path, params=params, timeout=30)
    return r.status_code, r.json()

# Every route once, plus the error cases
checks = [('/teams', {}), ('/teams/Virginia', {}), ('/teams/Hogwarts', {}),
          ('/games', {'date': '2026-12-02'}), ('/games', {'date': '12-02-2026'}),
          ('/matchup', {'a': 'Virginia', 'b': 'Duke'}), ('/matchup', {'a': 'Virginia', 'b': 'Hogwarts'}),
          ('/leaders', {'stat': 'points'}), ('/leaders', {'stat': 'dunks'})]
status = []
for path, params in checks:
    code, body = call(path, **params)
    status.append({'request': path + ('?' + '&'.join(f'{k}={v}' for k, v in params.items()) if params else ''),
                   'status': code, 'response starts with': json.dumps(body)[:90]})
print('API:', API_URL)
pd.DataFrame(status)

# %%
code, body = call('/teams')
assert code == 200 and body['count'] == 18, (code, body)
api_teams = pd.DataFrame(body['teams'])
code, uva = call('/teams/Virginia')
print('Virginia, last five games from /teams/Virginia:')
print(pd.DataFrame(uva['last_five_games']).to_string(index=False))
api_teams[['team', 'record', 'efficiency_margin', 'avg_opp_barthag', 'label']]

# %%
palette = {'contender, as advertised': '#1f4e79', 'better than its record, tough schedule': '#2e7d32',
           'better than its record': '#66bb6a', 'about as good as its record': '#9e9e9e',
           'record flatters it': '#ef8a62', 'record flatters it, soft schedule': '#c0504d',
           'unbeaten, soft schedule': '#7b1fa2', 'unbeaten, tested': '#283593'}
flattered = api_teams[api_teams['label'].str.startswith('record flatters')]
soft_flattered = api_teams[api_teams['label'] == 'record flatters it, soft schedule']

fig, ax = plt.subplots(figsize=(10, 7))
for lab, grp in api_teams.groupby('label'):
    ax.scatter(grp['avg_opp_barthag'], grp['efficiency_margin'], s=90, color=palette.get(lab, 'black'),
               label=f'{lab} ({len(grp)})', zorder=3, edgecolor='white')
nudge = {'Duke': (6, -13), 'Wake Forest': (-8, -13), 'Florida State': (6, 6)}   # labels that would overlap
for _, r in api_teams.iterrows():
    dx, dy = nudge.get(r['team'], (6, 4))
    ax.annotate(f"{r['team']} {r['record']}", (r['avg_opp_barthag'], r['efficiency_margin']),
                textcoords='offset points', xytext=(dx, dy), fontsize=8.5, ha='right' if dx < 0 else 'left')
ax.axvline(api_teams['avg_opp_barthag'].median(), color='grey', linestyle=':', linewidth=1)
ax.axhline(api_teams['efficiency_margin'].median(), color='grey', linestyle=':', linewidth=1)
ax.set_title(f"Our API flags {len(flattered)} ACC records as flattering; {len(soft_flattered)} of them "
             f"({', '.join(soft_flattered['team'])}) also come with a bottom-half schedule",
             loc='left', fontsize=10.5)
ax.set_xlabel('Average opponent Barthag (0-1), from /teams')
ax.set_ylabel('Torvik adjusted efficiency margin (points per 100 possessions), from /teams')
ax.legend(title='label from /teams', fontsize=8, title_fontsize=9, loc='lower right')
ax.grid(alpha=0.3)
ax.spines[['top', 'right']].set_visible(False)
plt.tight_layout()
plt.show()

# %% [markdown]
# CHART4_ANSWER
