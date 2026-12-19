# ACC Reality Check (DS2002 Fall 2026 Capstone)

**Which ACC men's basketball teams are as good as their records, and which ones built their records on easy opponents?**

We combine Bart Torvik's team ratings with ESPN game results and box scores, keep everything in a SQLite database
(`acc.db`), answer six questions with SQL, and publish the results as a FastAPI web API.

## Team

| Member | Main responsibility |
|---|---|
| Sid Luthra | Torvik ratings pulls, the name crosswalk, the API and its PythonAnywhere deployment |
| Ishan Alla | ESPN scoreboard (47 dates) and summary pulls (215 finished games), UTC-to-Eastern date fixes, box scores, and player rows (4,665 rows) |
| Nishith Yalamanchi | SQLite schema, the load, the six SQL questions, and the charts (including chart 4 from the API) |

## Links

- **Live API:** https://sidluthra1.pythonanywhere.com (interactive docs: https://sidluthra1.pythonanywhere.com/docs)
- **Presentation video:** TODO: https://drive.google.com/file/d/1enLZOirN4jCCZjpmeb3F3jp0lgcLe86X/view?usp=sharing
- **Final notebook:** [`ACC_Reality_Check.ipynb`](ACC_Reality_Check.ipynb). The reflection is section 7 at the end of the notebook.

## Data sources and pull dates

| Source | URL | Pulled |
|---|---|---|
| Torvik team ratings, live CSV | https://barttorvik.com/2027_team_results.csv | December 15, 2026, 11:22 pm ET (saved by Ishan) and December 18, 2026; two snapshots our team saved ourselves |
| Torvik time-machine archive (Torvik's own daily copies of the same file) | https://barttorvik.com/timemachine/bundles/2027_team_results_daily.zip | December 18, 2026; holds 47 daily snapshots, November 1 to December 17, 2026 |
| ESPN scoreboard JSON (`groups=2` = ACC) | https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/scoreboard?groups=2&dates=YYYYMMDD&limit=200 | December 18, 2026, for every date from November 1 to December 17, 2026 (47 dates) |
| ESPN game summary JSON | https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/summary?event=GAME_ID | December 18, 2026, for all 215 finished games |

Neither source needs a key. **About the snapshots:** our team saved two Torvik snapshots ourselves (December 15 and December 18) but did not keep up the twice-a-week habit from November 18 that the brief planned. For every other date, Question 6 uses Torvik's published time-machine archive, which holds the ratings file as Torvik published it on each date. Our own December 15 file replaces the archive's copy for that date, and it matches the archive on 355 of 365 records. The notebook says this wherever it matters.

## How to run the notebook

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install pandas numpy matplotlib requests jupyter
jupyter notebook ACC_Reality_Check.ipynb      # then Kernel → Restart & Run All
```

- Raw responses are saved in `raw/`. Every request checks for a saved copy first, so a rerun makes no network calls.
  `raw/torvik/` and `raw/scoreboard/` are in the repository. `raw/summary/` (88 MB) is not, and the notebook
  downloads the 215 summaries again on its first run, which takes about two minutes.
- `PIPELINE_END` in the setup cell pins the run to games through December 17, 2026, so Restart & Run All reproduces
  the submitted numbers. To refresh later, set it to yesterday, save that morning's Torvik CSV, and rerun. The load uses
  `INSERT OR REPLACE`, so new games and snapshots are added without duplicates.
- Section 6 calls the live API. To point it somewhere else, set `ACC_API_URL`, for example
  `ACC_API_URL=http://127.0.0.1:8000`.
- `build/` holds the source the notebook is assembled from (`build/part*.py`, with the written answers in
  `build/answers/`). `python build/make_notebook.py` regenerates the notebook.

## Database (`acc.db`)

| Table | One row per | Primary key | Rows |
|---|---|---|---|
| `teams` | team that appears in our games | `team_id` (ESPN id) | 171 |
| `team_crosswalk` | spelling (ESPN short, ESPN display, ESPN abbreviation, Torvik) | `(source, source_name)` | 683 |
| `ratings` | Torvik team per snapshot date (all 365 D-I teams) | `(snapshot_date, torvik_team)` | 17,520 (48 snapshots) |
| `games` | finished game with an ACC team, Eastern `game_date` | `game_id` | 215 |
| `team_games` | team per game: points, margin, box score totals, possessions | `(game_id, team_id)` | 430 |
| `player_games` | player per game: minutes, points, rebounds, assists, steals, blocks, turnovers, shooting | `(game_id, athlete_id)` | 4,665 |

## API routes

Code: [`api/main.py`](api/main.py) with [`api/requirements.txt`](api/requirements.txt). Deployment steps are in
[`api/DEPLOY.md`](api/DEPLOY.md). The API reads only `acc.db` (opened read-only), and every request value
reaches SQL through a `?` placeholder.

| Route | Returns | Errors |
|---|---|---|
| `GET /teams` | all 18 ACC teams with record, efficiency margin, average opponent Barthag, and our label | |
| `GET /teams/{team}` | one team's summary and its last five games, with opponent and margin (`Virginia`, `UVA`, `N.C. State`, or an ESPN id all work) | 404 unknown or non-ACC team |
| `GET /games?date=YYYY-MM-DD` | every game on that Eastern date, with both teams and both scores | 400 malformed date |
| `GET /matchup?a=...&b=...` | both teams' current ratings, the favorite (higher Barthag), the efficiency-margin gap, and a log5 neutral-court win chance | 404 unknown team, 400 same team |
| `GET /leaders?stat=...` | ACC players ranked per game by `points`, `rebounds`, `assists`, `steals`, or `blocks` (`limit`, `min_games` optional) | 400 any other stat |

## Headline findings (games through December 17, 2026)

1. **Record vs rating:** Pittsburgh (11-1) has the record that most overstates its play. It ranks 13th of 18 by efficiency margin (+14.0). Louisville (8-4, 4th at +23.1) is the most underrated by its record.
2. **Schedule:** Louisville faced the toughest opponents (average Barthag 0.688) and Syracuse the softest (0.396). Our ranking matches Torvik's `sos` with a rank correlation of 0.98.
3. **Close games and form:** SMU has the most close wins (3 of 10). Syracuse is trending up most (+10.4 over its season average), North Carolina down most (-9.8).
4. **Raw vs adjusted efficiency:** the gap correlates -0.83 with schedule strength. Syracuse's raw margin is +27.5 against +14.5 adjusted.
5. **One-player teams:** NC State's Paul McNeil Jr. scores 24.4% of its points.
6. **Does the rating predict the winner?** The pre-game Barthag favorite won 177 of 213 games (83.1%), and 94.8% when the gap was at least 0.10.

## Reflection

The answers to the five reflection questions are in **section 7 of the notebook**.

## Presentation

Video: TODO: paste the video link. Slides: `presentation/ACC_Reality_Check_slides.pdf` (an export of our deck). The outline and script are in [`presentation/script.md`](presentation/script.md).
