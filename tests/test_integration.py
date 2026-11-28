"""Integration tests using real HTTP, WebSockets and a dedicated PostgreSQL database.
TEST_DATABASE_URL must point to a disposable database whose name ends in _test.
"""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

import httpx
import psycopg
from psycopg.conninfo import conninfo_to_dict
import pytest
from websockets.sync.client import connect
from websockets.exceptions import ConnectionClosed
import yaml

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def server(tmp_path):
    url = os.environ.get('TEST_DATABASE_URL')
    if not url:
        pytest.skip('Set TEST_DATABASE_URL to a disposable PostgreSQL database ending in _test')
    if not conninfo_to_dict(url).get('dbname', '').endswith('_test'):
        pytest.fail('Refusing to clear a database whose name does not end in _test')
    def start(types, discussion=1, voting=3, clear=True):
        with psycopg.connect(url, autocommit=True) as db:
            db.execute('CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, state JSONB NOT NULL)')
            if clear:
                db.execute('TRUNCATE sessions')
        config = tmp_path / 'config.yml'
        config.write_text(yaml.safe_dump({'experiment': {'rounds': 2, 'discussion_seconds': discussion, 'voting_seconds': voting, 'participants': types}}))
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        process = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'backend.main:app', '--host', '127.0.0.1', '--port', str(port)], cwd=ROOT, env=os.environ | {'DATABASE_URL': url, 'CONFIG_PATH': str(config)}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        processes.append(process)
        base = f'http://127.0.0.1:{port}'
        for _ in range(100):
            if process.poll() is not None:
                pytest.fail(process.stdout.read().decode())
            try:
                if httpx.get(base + '/api/health').status_code == 200:
                    return base, f'ws://127.0.0.1:{port}'
            except httpx.ConnectError:
                pass
            time.sleep(.05)
        pytest.fail('Server did not start')
    processes = []
    start.processes = processes
    yield start
    for process in processes:
        process.terminate()
        process.communicate(timeout=5)


def join(base):
    r = httpx.post(base + '/api/join')
    r.raise_for_status()
    return r.json()


def attach(stack, wsbase, identity):
    ws = stack.enter_context(connect(wsbase + '/api/ws/' + identity['session_id']))
    ws.send(json.dumps({'token': identity['token']}))
    return ws


def until(ws, predicate):
    end = time.monotonic() + 8
    while time.monotonic() < end:
        data = json.loads(ws.recv(timeout=max(.1, end-time.monotonic())))
        if predicate(data):
            return data
    raise AssertionError('Expected state was not received')


def state(ws, phase, round_number=1):
    return until(ws, lambda d: d.get('phase') == phase and d.get('round') == round_number)


@pytest.mark.parametrize('human_count', [1, 2, 3])
def test_complete_flow_all_conditions(server, human_count):
    base, wsbase = server(['human'] * human_count + ['ai'] * (3-human_count), discussion=2)
    with ExitStack() as stack:
        identities, sockets = [], []
        for i in range(human_count):
            who = join(base)
            identities.append(who)
            sockets.append(attach(stack, wsbase, who))
            if i < human_count - 1:
                waiting = state(sockets[-1], 'waiting')
                assert 'types' not in waiting and 'tokens' not in waiting
        assert len({i['session_id'] for i in identities}) == 1
        for ws in sockets:
            initial = state(ws, 'discussion')
            assert set(initial) <= {'id','phase','round','deadline','messages','results','winner','labels','rounds','your_vote'}
        sockets[0].send(json.dumps({'type': 'chat', 'text': '<b>Hello group</b>'}))
        for ws in sockets:
            chat = until(ws, lambda d: any(m['text'] == '<b>Hello group</b>' for m in d.get('messages', [])))
            assert chat['messages'][0]['sender'] == 'A'
        for round_number in [1, 2]:
            for ws in sockets:
                state(ws, 'voting', round_number)
                ws.send(json.dumps({'type':'vote', 'target':'C'}))
                ack = until(ws, lambda d: d.get('vote_recorded') == 'C')
                assert ack['round'] == round_number
            if round_number == 1:
                for ws in sockets:
                    interim = state(ws, 'discussion', 2)
                    assert len(interim['results']) == 1
                    assert interim['winner'] is None
        finals = [state(ws, 'finished', 2) for ws in sockets]
        assert all(f['results'] == finals[0]['results'] for f in finals)
        assert finals[0]['winner'] in ['A','B','C']
        assert len(finals[0]['results']) == 2
        assert all(sum(r['counts'].values()) + r['abstentions'] == 3 for r in finals[0]['results'])
        if human_count >= 2:
            assert finals[0]['winner'] == 'C'


def test_auth_invalid_actions_and_reconnect(server):
    base, wsbase = server(['human','human','human'], discussion=2, voting=5)
    identities = [join(base) for _ in range(3)]
    with ExitStack() as stack:
        bad = stack.enter_context(connect(wsbase + '/api/ws/' + identities[0]['session_id']))
        bad.send(json.dumps({'token':'wrong'}))
        with pytest.raises(ConnectionClosed) as exc:
            bad.recv(timeout=2)
        assert exc.value.rcvd.code == 4401
        ws = attach(stack, wsbase, identities[0])
        state(ws, 'discussion')
        ws.send('not json')
        assert 'error' in until(ws, lambda d: 'error' in d)
        ws.send(json.dumps({'type':'vote','target':'A'}))
        assert 'error' in until(ws, lambda d: 'error' in d)
        state(ws, 'voting')
        ws.send(json.dumps({'type':'vote','target':'Z'}))
        assert 'error' in until(ws, lambda d: 'error' in d)
        ws.send(json.dumps({'type':'vote','target':'B'}))
        until(ws, lambda d: 'vote_recorded' in d)
        ws.send(json.dumps({'type':'vote','target':'C'}))
        assert 'already' in until(ws, lambda d: 'error' in d)['error']
        restored = attach(stack, wsbase, identities[0])
        assert state(restored, 'voting')['your_vote'] == 'B'


def test_timeout_tie_and_new_session(server):
    base, wsbase = server(['human','human','human'], discussion=1, voting=1)
    people = [join(base) for _ in range(3)]
    next_person = join(base)
    assert next_person['session_id'] != people[0]['session_id']
    with ExitStack() as stack:
        ws = attach(stack, wsbase, people[0])
        final = state(ws, 'finished', 2)
        assert final['winner'] == 'A'
        assert all(r['abstentions'] == 3 for r in final['results'])


def test_restart_restores_persisted_session(server):
    base, wsbase = server(['human','human','human'], discussion=30)
    who = join(base)
    with ExitStack() as stack:
        ws = attach(stack, wsbase, who)
        assert state(ws, 'waiting')['id'] == who['session_id']
    # Terminate the original process before restoring from the persisted snapshot.
    server.processes[-1].terminate()
    server.processes[-1].communicate(timeout=5)
    base2, wsbase2 = server(['human','human','human'], discussion=30, clear=False)
    with ExitStack() as stack:
        restored = attach(stack, wsbase2, who)
        assert state(restored, 'waiting')['id'] == who['session_id']
