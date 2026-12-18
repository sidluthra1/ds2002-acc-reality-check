# Deploying the API to PythonAnywhere

The API reads only `acc.db`, which sits next to `main.py`. It never contacts ESPN or Torvik, so the free account's
list of allowed sites does not matter. Replace `USERNAME` with the team's PythonAnywhere username everywhere below.

## One-time setup (Bash console on PythonAnywhere)

```bash
pip install --upgrade pythonanywhere
mkdir -p ~/my_fastapi ~/.virtualenvs
python3.10 -m venv ~/.virtualenvs/my_venv
~/.virtualenvs/my_venv/bin/pip install fastapi "uvicorn[standard]"
```

Create an API token (Account → API Token) so the `pa` command can log in.

## Upload the files

In the **Files** tab, open `/home/USERNAME/my_fastapi/` and upload `api/main.py` and `api/acc.db` from this repository.
Then check that the database arrived whole (it should be about 3.7 MB, not 0 bytes):

```bash
ls -lh ~/my_fastapi/
```

## Create the site (first time only)

Leave `${DOMAIN_SOCKET}` exactly as written.

```bash
pa website create --domain USERNAME.pythonanywhere.com --command '/home/USERNAME/.virtualenvs/my_venv/bin/uvicorn --app-dir /home/USERNAME/my_fastapi --uds ${DOMAIN_SOCKET} main:app'
```

## After every new acc.db or main.py

Upload the new file, then:

```bash
pa website reload --domain USERNAME.pythonanywhere.com
```

## Check it

- `https://USERNAME.pythonanywhere.com/` describes the API and lists the routes
- `https://USERNAME.pythonanywhere.com/docs` lists all five routes, each with a "Try it out" button
- `/teams`, `/teams/Virginia`, `/games?date=2026-12-02`, `/matchup?a=Virginia&b=Duke`, `/leaders?stat=points`
- Error cases: `/teams/Hogwarts` → 404, `/games?date=12-02-2026` → 400, `/leaders?stat=dunks` → 400

If a route fails, read the last lines of `/var/log/USERNAME.pythonanywhere.com.error.log`. If `acc.db` is missing
or empty, the API answers 503 with a message saying so. It opens the database read-only, so it can never create
an empty file in its place.
