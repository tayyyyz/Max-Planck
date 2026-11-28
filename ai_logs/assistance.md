# AI assistance record

## Status and limitation

- Assistant used: **Instinct AI assistant**.
- Exact underlying model/version: **not available to the candidate in this interaction**.
- Development utilities: Python, FastAPI, Uvicorn, PostgreSQL, Node.js, npm, Vite, pytest, WebSockets and Playwright with Chrome. Dependency versions are in requirements files and the npm lockfile.
- No additional code assistant or application-time language-model service was used in this implementation.
- Automated participants in the application are scripted rules, not language-model calls.


## Development record, November 24, 2026 (Finished on November 28, 2026)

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
