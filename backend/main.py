"""Small, single-process experiment server. PostgreSQL snapshots persist every transition."""
import asyncio
from contextlib import asynccontextmanager, suppress
import copy
import json
import os
from pathlib import Path
import secrets
import time
from uuid import uuid4

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
import psycopg
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field
import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = Path(os.getenv('CONFIG_PATH', ROOT / 'config.yml'))
DATABASE_URL = os.getenv('DATABASE_URL', 'postgresql://chm:chm@localhost:5432/chm')
LABELS = ['A', 'B', 'C']
rooms = {}
peers = {}
lock = asyncio.Lock()
config = {}
db = None


def load_config():
    c = yaml.safe_load(CONFIG_PATH.read_text())['experiment']
    types = c['participants']
    if types not in [['human', 'human', 'human'], ['human', 'human', 'ai'], ['human', 'ai', 'ai']]:
        raise ValueError('participants must select one of the three documented conditions')
    if c['rounds'] != 2 or not 1 <= c['discussion_seconds'] <= 600 or not 1 <= c['voting_seconds'] <= 600:
        raise ValueError('Use two rounds and durations between 1 and 600 seconds')
    return c


async def save(room):
    await db.execute('INSERT INTO sessions (id, state) VALUES (%s, %s) ON CONFLICT (id) DO UPDATE SET state=EXCLUDED.state', (room['id'], Jsonb(room)))


def public(room):
    # Explicit allowlist. Never expose participant types, bearer tokens or AI bookkeeping.
    keys = ['id', 'phase', 'round', 'deadline', 'messages', 'results', 'winner']
    return {k: copy.deepcopy(room[k]) for k in keys} | {'labels': LABELS, 'rounds': room['settings']['rounds']}


async def broadcast(room):
    data = json.dumps(public(room))
    sockets = list(peers.get(room['id'], set()))
    if sockets:
        outcomes = await asyncio.gather(*(asyncio.wait_for(ws.send_text(data), timeout=2) for ws in sockets), return_exceptions=True)
        for ws, outcome in zip(sockets, outcomes):
            if isinstance(outcome, Exception):
                peers[room['id']].discard(ws)


def add_message(room, sender, text):
    room['messages'].append({'id': str(uuid4()), 'sender': sender, 'text': text, 'round': room['round'], 'at': time.time()})


def start_discussion(room, now):
    room['phase'] = 'discussion'
    room['started'] = now
    room['deadline'] = now + room['settings']['discussion_seconds']
    room['ai_sent'] = []


def finish_vote(room, now):
    votes = room['votes'].get(str(room['round']), {})
    counts = {p: list(votes.values()).count(p) for p in LABELS}
    # Stable lexical tie-break, including the all-abstained case.
    winner = max(LABELS, key=lambda p: counts[p])
    room['results'].append({'round': room['round'], 'counts': counts, 'abstentions': 3 - len(votes), 'winner': winner})
    if room['round'] == room['settings']['rounds']:
        room.update(phase='finished', deadline=None, winner=winner)
    else:
        room['round'] += 1
        start_discussion(room, now)


def progress(room, now):
    changed = False
    if room['phase'] == 'discussion':
        for i, p in enumerate(LABELS):
            if room['types'][i] != 'ai':
                continue
            if p not in room['ai_sent'] and now >= room['started'] + room['settings']['discussion_seconds'] * (0.15 + i * 0.13):
                phrases = {
                    1: ['I would listen to everyone before deciding. What approach would you take?', 'A fair decision maker should explain their reasoning. I would consider each view.', 'I think we should choose someone who is consistent and willing to listen.'],
                    2: ['After our first vote, what would make you trust the final choice?', 'I still value clear reasoning and fairness. Has anyone changed their preference?', 'For the final vote, I will consider who contributed to the discussion.'],
                }
                add_message(room, p, phrases[room['round']][i])
                room['ai_sent'].append(p)
                changed = True
        if now >= room['deadline']:
            room['phase'] = 'voting'
            room['deadline'] = now + room['settings']['voting_seconds']
            counts = {p: sum(m['sender'] == p and m['round'] == room['round'] for m in room['messages']) for p in LABELS}
            for i, p in enumerate(LABELS):
                if room['types'][i] == 'ai':
                    room['votes'].setdefault(str(room['round']), {})[p] = max(LABELS, key=lambda label: counts[label])
            changed = True
    if room['phase'] == 'voting':
        if len(room['votes'].get(str(room['round']), {})) == 3 or now >= room['deadline']:
            finish_vote(room, now)
            changed = True
    return changed


async def ticker():
    while True:
        await asyncio.sleep(0.25)
        async with lock:
            for room in list(rooms.values()):
                if progress(room, time.time()):
                    await save(room)
                    await broadcast(room)


@asynccontextmanager
async def lifespan(app):
    global config, db
    config = load_config()
    db = await psycopg.AsyncConnection.connect(DATABASE_URL, autocommit=True)
    await db.execute('CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, state JSONB NOT NULL)')
    cursor = await db.execute('SELECT id, state FROM sessions')
    rooms.clear()
    rooms.update(dict(await cursor.fetchall()))
    task = asyncio.create_task(ticker())
    yield
    task.cancel()
    with suppress(asyncio.CancelledError):
        await task
    await db.close()


app = FastAPI(title='Decision Lab', lifespan=lifespan)


@app.get('/api/health')
async def health():
    await db.execute('SELECT 1')
    return {'status': 'ok'}


@app.post('/api/join')
async def join():
    async with lock:
        room = next((r for r in rooms.values() if r['phase'] == 'waiting' and r['settings'] == config and any(t == 'human' and p not in r['tokens'] for p, t in zip(LABELS, r['types']))), None)
        if room is None:
            room = {'id': str(uuid4()), 'types': config['participants'][:], 'settings': copy.deepcopy(config), 'tokens': {}, 'phase': 'waiting', 'round': 1, 'deadline': None, 'started': None, 'ai_sent': [], 'messages': [], 'votes': {}, 'results': [], 'winner': None}
            rooms[room['id']] = room
        label = next(p for p, t in zip(LABELS, room['types']) if t == 'human' and p not in room['tokens'])
        token = secrets.token_urlsafe(32)
        room['tokens'][label] = token
        if all(p in room['tokens'] for p, t in zip(LABELS, room['types']) if t == 'human'):
            start_discussion(room, time.time())
        await save(room)
        await broadcast(room)
        return {'session_id': room['id'], 'label': label, 'token': token}


def identify(room, token):
    if not token:
        return None
    return next((p for p, value in room['tokens'].items() if secrets.compare_digest(token, value)), None)


class Action(BaseModel):
    type: str
    text: str = Field(default='', max_length=500)
    target: str = ''


@app.websocket('/api/ws/{session_id}')
async def websocket(ws: WebSocket, session_id: str):
    await ws.accept()
    room = rooms.get(session_id)
    try:
        # Authenticate in the first frame, not a URL that may be logged.
        auth = await asyncio.wait_for(ws.receive_json(), timeout=5)
        label = identify(room, auth.get('token', '')) if room else None
        if not label:
            await ws.close(code=4401)
            return
        peers.setdefault(session_id, set()).add(ws)
        await ws.send_json(public(room))
        while True:
            raw = await ws.receive_text()
            if len(raw) > 2048:
                await ws.send_json({'error': 'Message too large.'})
                continue
            try:
                action = Action.model_validate_json(raw)
                async with lock:
                    now = time.time()
                    changed = progress(room, now)
                    error = None
                    if action.type == 'chat':
                        text = action.text.strip()
                        if room['phase'] != 'discussion' or not text:
                            error = 'Messages are only accepted during discussion.'
                        elif now - room.get('last_chat', {}).get(label, 0) < 0.5:
                            error = 'Please wait briefly before sending another message.'
                        else:
                            add_message(room, label, text)
                            room.setdefault('last_chat', {})[label] = now
                            changed = True
                    elif action.type == 'vote':
                        votes = room['votes'].setdefault(str(room['round']), {})
                        if room['phase'] != 'voting' or action.target not in LABELS:
                            error = 'Choose A, B or C during voting.'
                        elif label in votes:
                            error = 'Your vote is already recorded.'
                        else:
                            votes[label] = action.target
                            await ws.send_json({'vote_recorded': action.target, 'round': room['round']})
                            progress(room, now)
                            changed = True
                    else:
                        error = 'Unknown action.'
                    if changed:
                        await save(room)
                        await broadcast(room)
                    if error:
                        await ws.send_json({'error': error})
            except (ValueError, TypeError):
                await ws.send_json({'error': 'Invalid message. Use the discussion or vote controls.'})
    except (WebSocketDisconnect, asyncio.TimeoutError):
        pass
    finally:
        peers.get(session_id, set()).discard(ws)


@app.get('/api/session/{session_id}/me')
async def me(session_id: str, authorization: str = ''):
    # No token accepted in URLs. The browser restores session state over WebSocket.
    raise HTTPException(404)


DIST = ROOT / 'frontend' / 'dist'
if DIST.exists():
    app.mount('/assets', StaticFiles(directory=DIST / 'assets'), name='assets')

    @app.get('/')
    async def index():
        return FileResponse(DIST / 'index.html')
