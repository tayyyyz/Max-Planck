# Decision Lab

A small three-participant decision experiment. React UI, FastAPI + WebSockets, PostgreSQL snapshots. Participants discuss and vote twice, then see the selected Decision Maker.

## Run with Docker

Prerequisite: Docker Desktop or Docker Engine with the Compose plugin.

```sh
docker compose up --build
```

Open **http://localhost:8000**. The default condition is **1 human + 2 scripted agents**. Join once and the experiment starts. Each discussion lasts 60 seconds, followed by a vote lasting at most 30 seconds. The next round starts when all votes arrive or the vote timer expires.

To stop: `docker compose down`. Data survives in the named PostgreSQL volume. To erase all local experiment data: `docker compose down -v` (destructive).

**Verification note:** the native equivalent below was exercised with a real PostgreSQL database and a production frontend build. Docker itself was not available in the development environment, so the Compose build/start still needs a local smoke test before submission.

## Switch conditions

Edit `config.yml` and restart the app with `docker compose restart app`:

```yaml
experiment:
  rounds: 2
  discussion_seconds: 60
  voting_seconds: 30
  participants: [human, human, human]
```

Supported participant lists:

- `[human, human, human]`
- `[human, human, ai]`
- `[human, ai, ai]`

For multiple human participants, use separate browser profiles or separate private browser windows. Open each page independently rather than duplicating a joined tab, because browsers may copy tab session storage. Each participant clicks **Join the experiment**. The waiting room starts only once every required human seat has been claimed. Extra joins create another session. Each session keeps the settings with which it was created; a config change only affects new sessions. Existing participants can refresh and resume their seat.

For fast manual tests, set both durations to 5 seconds and restart. Restore 60/30 before demonstrating normal timing.

## Native development equivalent

Prerequisites: Python 3.10+, Node 20+, and a running PostgreSQL 14+ database. Create a local `chm` user and `chm` database with a password of your choice, then supply its connection URL:

```sh
python -m venv .venv
. .venv/bin/activate
pip install -r backend/requirements.txt
cd frontend
npm ci
npm run build
cd ..
export DATABASE_URL='postgresql://YOUR_USER:YOUR_PASSWORD@localhost:5432/chm'
uvicorn backend.main:app --host 127.0.0.1 --port 8000 --workers 1
```

The backend serves the built UI and WebSockets on one origin. For hot frontend development, run `npm run dev` inside `frontend/` in a second terminal and open its printed address. Vite proxies `/api` and WebSockets to port 8000. Restart the backend after editing YAML. No API key or paid service is needed.

## Design choices

- **Server-owned state machine:** waiting → discussion → voting → discussion → voting → finished. A 250 ms background tick controls deadlines. The browser countdown is only a display. The server validates chat phase, message length, votes and identity. Each participant gets one immutable vote per round; self-votes are allowed.
- **Private participant types:** the server sends only A/B/C labels, discussion messages, aggregate round results and the participant's own vote. It never sends human/agent assignments, other votes or seat tokens to participants. A random seat token is stored per tab and sent in the first WebSocket frame, not in a URL. Reconnect restores the current state and own vote. No names, emails or external analytics are collected.
- **Agent behavior:** deterministic scripted agents, not an LLM. Each sends one prewritten contribution per round at staggered times and votes for the participant with most contributions in that round. Equal contribution counts use A/B/C order. This is a minimal, reproducible simulation without API keys, latency or cost. Agents do not meaningfully reason about conversation; their stereotyped behavior may reveal the condition. This is not validated experimental blinding.
- **Voting:** missing votes become abstentions after 30 seconds. Counts and the provisional leader from round 1 are visible before round 2. Only round 2 elects the final Decision Maker. All ties, including all-abstained outcomes, use A then B then C. This introduces label bias but is easy to test and explain; randomized counterbalanced tie-breaking would be preferable for a real study.
- **Persistence:** PostgreSQL stores one JSONB snapshot per session, including discussion, assignments, tokens and both rounds' votes. Every accepted state change is saved. After restart, sessions reload; expired deadlines advance when the server resumes. This deliberately avoids an ORM and a larger event schema for the small exercise.
- **Scope:** one application process, one shared async DB connection, one in-process lock. Run **one worker only**. Sessions do not scale across replicas. No production authentication, study consent/debrief workflow, retention policy, administrator interface or recruitment system. The demo binds to localhost. Do not deploy it as a real research service without those additions.
- **Disconnects:** a disconnected participant keeps their seat and may reconnect. Once a session starts, missing votes time out as abstentions. An abandoned seat in the waiting room is not reclaimed; start a new session or clear the demo data if needed.

## Tests

Tests require a dedicated PostgreSQL database whose name ends in `_test`. They clear its `sessions` table. **Never point tests at valuable data.** Run sequentially, not in parallel, because the suite resets shared state.

```sh
pip install -r tests/requirements.txt
export TEST_DATABASE_URL='postgresql://YOUR_USER:YOUR_PASSWORD@localhost:5432/chm_test'
pytest -q
# Requires installed Chrome/Chromium, or first run: playwright install chromium
python tests/browser_smoke.py
```

Integration coverage: all three mixes, waiting room, real-time messages, two voting rounds, aggregate results, unauthorized connections, malformed actions, invalid/duplicate votes, vote recovery on reconnect, timeout/abstention behavior, tie-breaking, additional-session allocation, and state recovery after stopping and restarting the backend.

Browser smoke: three isolated browser contexts; shared discussion; both votes; final result; refresh recovery; mobile overflow check; no JavaScript page errors. Screenshots are written to ignored `test-results/`.

**Observed locally:** 6 integration tests passed; browser smoke passed; Vite production build passed. The final npm audit (including development dependencies) reported zero known vulnerabilities at the time of the check. This is not a full security audit. Docker execution remains unverified.

## Repository map

```
backend/main.py          FastAPI, session state machine, WebSockets, persistence
frontend/src/main.jsx    React participant flow
frontend/src/style.css   Responsive interface
config.yml               Experiment condition and timers
Dockerfile / compose.yml One-command application + PostgreSQL
ai_logs/assistance.md     Assistance record and disclosure limitation
REVIEW_BEFORE_SUBMISSION.md Remaining candidate checks
```

## Before submission

This is an AI-assisted implementation prepared for candidate review, not a claim that the candidate independently authored or understands it. Read the code, run Docker locally, verify every condition, and make your own decisions before sharing a repository. See `REVIEW_BEFORE_SUBMISSION.md` and `ai_logs/assistance.md`, especially the incomplete exact-model/prompt-export requirement. No repository has been published and no submission email has been sent.
