# AI assistance record

## Status and limitation

- Assistant used: **Instinct AI assistant**.
- Exact underlying model/version: **not available to the candidate in this interaction**.
- Development utilities: Python, FastAPI, Uvicorn, PostgreSQL, Node.js, npm, Vite, pytest, WebSockets and Playwright with Chrome. Dependency versions are in requirements files and the npm lockfile.
- No additional code assistant or application-time language-model service was used in this implementation.
- Automated participants in the application are scripted rules, not language-model calls.


## Prompts
1. Structure
I need to build a web platform for a group experiment: 3 anonymous participants (A, B, C) chat to discuss who should be the "Decision Maker", then vote privately. There are 2 rounds of discussion + vote. Stack: React, FastAPI (Python), PostgreSQL, all in Docker. Create the project folder structure and tell me which file goes in each folder.
2. Backend
Write the FastAPI backend (a single main.py): POST /api/join that assigns a seat and token, WebSocket /api/ws authenticated by token, a state machine waiting -> discussion -> voting (2 rounds) -> finished, server-side timers, server-side validation of messages and votes, and the full state saved to PostgreSQL (JSONB) after every change. "ai" participants send pre-written messages at fixed times and vote for whoever spoke the most.
3. Configuration
Add a config.yml that controls: number of rounds (2), discussion and voting durations, and the participant mix: 3 humans, 2 humans + 1 AI, or 1 human + 2 AI. The server must reject invalid configurations at startup.
4. Frontend
Write the React frontend (a single App component with Vite): welcome screen with a Join button, waiting room, discussion screen with live WebSocket chat and a timer, voting panel with A/B/C buttons, and a final results screen with the winner and votes per round. Keep the identity in sessionStorage so it reconnects on reload.
5. Docker
Create a multi-stage Dockerfile (build the frontend with Node, then Python with uvicorn) and a compose.yml with two services, app and PostgreSQL, so that "docker compose up --build" starts everything at http://localhost:8000. The app must wait until the database is ready.
6. Privacy
Review the code: the server must never send the browser which participants are human, or other players' tokens. Use a function that explicitly filters which data is public.
7. Tests
Write pytest integration tests that start the real server and a test PostgreSQL and verify: the three participant mixes, the waiting room, chat, votes, ties, reconnection, and that state survives a server restart.
8. README
Write a README explaining what the app does, how to run it with docker compose up --build, the design decisions and why, how the AI part works (pre-written messages, no language model), and the limitations.


## Development record, November 28, 2026

The following entries summarize work, not verbatim hidden or reconstructed prompts:

1. Read the supplied assessment. Separate the participant-facing protocol from server-only assignment data. Choose a minimal state machine and a single-process persistence design.
2. Implement FastAPI endpoints and WebSockets. Allocate human seats, wait for the required group, apply discussion/vote deadlines on the server, validate actions, save PostgreSQL snapshots and restore sessions on restart.
3. Implement deterministic scripted participants to avoid external API keys and make all configurations reproducible. Document that scripted behavior can be inferred and is not validated blinding.
4. Implement a React participant flow with waiting, chat, voting, interim feedback, final counts and reconnect. Keep participant types out of browser responses. Use neutral A/B/C labels and a local responsive design.
5. Write Docker/Compose files and native run instructions. Set up a real local PostgreSQL database because Docker execution was unavailable.
6. Write and run integration checks for all three conditions, malformed/unauthorized actions, duplicate votes, timeouts, ties, new sessions and recovery. Fix reconnect vote restoration so a participant sees their own recorded vote without exposing anyone else's vote.
7. Run a three-context Chrome UI smoke test, including mobile layout and page refresh. Inspect discussion, voting and results screenshots. Fix final-result label wrapping, then rerun the build and browser test.
8. Check npm dependencies. The initial development dependency set had known advisories; update Vite to 6.4.6, regenerate the lockfile, rerun the audit, build, integration suite and browser smoke. Final npm audit reports zero known vulnerabilities, not a guarantee of safety.
9. Prepare README, candidate review checklist and this disclosure. Leave Docker verification, candidate code review, full AI disclosure acceptance, GitHub publication, submission and interview slides explicitly outstanding.
