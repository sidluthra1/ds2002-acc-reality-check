# ACC Reality Check: presentation outline and script (8 minutes or less)

Three speakers: Sid Luthra, Ishan, and Nishith, each speaking two to three minutes. Screen-record over the slides
(`ACC_Reality_Check_slides.pdf`, 14 slides, the script is in each slide’s speaker notes) and a browser showing the live API. Every finding comes with its number, as the
rubric requires. Read it naturally rather than word for word. The speaker notes in the deck hold the same script.

| # | Time | Speaker | Slide |
|---|------|---------|-------|
| 1 | 0:00–0:30 | Sid | Title + the question |
| 2 | 0:30–2:00 | Sid | Pipeline, decision we can defend |
| 3 | 2:00–3:30 | Ishan | Q1 (chart 1), Q2 (chart 2) |
| 4 | 3:30–4:30 | Ishan | Q3 (chart 3) |
| 5 | 4:30–5:30 | Nishith | Q4, Q5 |
| 6 | 5:30–6:15 | Nishith | Q6 |
| 7 | 6:15–7:15 | Sid, then Nishith | Live API, then chart 4 |
| 8 | 7:15–7:50 | Nishith | What broke + wrap-up |

---

### 1. The question (Sid, 30 s)

"By mid-December most ACC teams have winning records, but a 9-3 team that beat good opponents is very different
from a 9-3 team that beat small schools. We set out to measure which of the 18 ACC teams are as good as their
records, using 215 games of ESPN box scores and Bart Torvik's ratings."

### 2. Data and pipeline (Sid, 90 s)

- Two sources: Torvik's ratings CSV for all 365 Division I teams, and ESPN's scoreboard and summary JSON.
  We pulled 47 scoreboard dates (Nov 1 to Dec 17) and 215 game summaries, saved every raw response to `raw/`,
  and a rerun reads from disk: zero network calls on the second run.
- Transform: we converted start times from UTC to Eastern. **140 of 215 games (65%) would have landed on the wrong
  date** if we had used the UTC date. We built the name crosswalk: 159 of 171 teams matched automatically and
  11 needed manual fixes, two of them ACC schools (ESPN "Miami" is Torvik "Miami FL", and "NC State" vs "N.C. State").
  One opponent, Adams State, is Division II and stays unrated.
- Load: six SQLite tables with primary keys, loaded with INSERT OR REPLACE. Running the load twice leaves every
  row count unchanged: 430 team-games, 4,665 player-games, 17,520 rating rows.
- **A decision we can defend:** a Torvik snapshot dated D can already include games played on D. Virginia's
  record changes to 1-0 on the day of its first game. So Q6 only uses snapshots dated strictly *before* each game.

### 3. Q1 and Q2 (Ishan, 90 s)

- Chart 1: record and rating agree only loosely (r = 0.57). **Pittsburgh is 11-1, tied for the best record, but
  13th of 18 by efficiency margin (+14.0).** Its record ranks 12 places above its play.
- The other way around: **Louisville is 8-4 but 4th by margin (+23.1)**, and North Carolina is 8-3 but 7th.
- Virginia (11-1) and Duke (10-2) are the two teams whose records and ratings agree at the top, both at +27.2.
- Chart 2: **Louisville has faced the toughest opponents (average Barthag 0.688); Syracuse the softest (0.396).**
  Our ranking matches Torvik's strength of schedule closely (rank correlation 0.98), and no team differs by more than 2 places.
- Combining the two: Syracuse, Boston College and California have records that rank above their margins *and*
  bottom-half schedules. Those are the records built on easy opponents.

### 4. Q3 (Ishan, 60 s) and Q4, Q5 (Nishith, 60 s)

- Q3, close games: few ACC records depend on them. **SMU has the most, 3 of its 10 wins by 5 points or fewer.**
  Pittsburgh has played no close games at all.
- Chart 3, the rolling 5-game margin: **Syracuse is up most, +10.4 over its season average**, but against the
  softest schedule. **North Carolina is down most, -9.8**, from +9.8 for the season to 0.0 over its last five.
- *(Nishith)* Q4: raw efficiency mostly measures the schedule. Raw-minus-adjusted margin correlates **-0.83** with schedule
  strength. **Syracuse's raw margin is +27.5 but Torvik's adjusted is +14.5. Louisville's raw is +11.9 and its adjusted is +23.1.**
- Q5: **NC State depends most on one scorer: Paul McNeil Jr. has 24.4% of its points.** Pittsburgh's Baye
  Ndongo has 23.3% of its points and 31.8% of its rebounds.

### 5. Q6 (Nishith, 45 s)

- "Using only the Torvik snapshot from before each game, **the higher-rated team won 177 of 213 games, 83.1%.**
  From November 18 on, 101 of 130, 77.7%. When the two ratings were close, within 0.10 Barthag, it was a
  coin flip, 30 of 58. When the gap was larger, the favorite won 147 of 155, 94.8%."
- Be upfront: "We saved two snapshots ourselves, Ishan's on December 15 and ours on December 18, but not twice a week. For the other dates we used Torvik's own published archive of past ratings files, and Ishan's file matches that archive on 355 of 365 teams."

### 6. The API, live (Sid for the live calls, then Nishith for chart 4, 60 s)

- Open `https://sidluthra1.pythonanywhere.com/docs` and show all five routes.
- Call `/teams/Virginia` live: record, margin, label, last five games.
- Call `/matchup?a=Virginia&b=Duke`: Duke is the slight favorite, with a margin gap of 0.0 and Barthag 0.952 vs 0.949.
- Show one error: `/leaders?stat=dunks` returns 400. Every query uses `?` placeholders.
- Nishith, on chart 4 (drawn from the API by Nishith, who didn't write it): the API's labels flag 5 records as flattering,
  and 4 of those also have bottom-half schedules.
- "Who would use it: anyone who wants a quick check on an ACC team's record before a game."

### 7. What broke (Nishith, 35 s)

Pick one:
- **Torvik's archive URL returned HTTP 410 (Gone).** Individual daily files are no longer served, and the error
  text pointed us to a season bundle zip, which we used.
- **Our first assertion failed:** the archive's December 17 file and our December 18 pull disagreed on 7 teams'
  records, because those games ended after the archive was written. We changed the design so the live pull is its own snapshot.
- **ESPN's own data didn't add up:** Western Carolina's player points sum to 61 while its team total says 63.
  We only require exact tie-outs for ACC teams and log the gap.
