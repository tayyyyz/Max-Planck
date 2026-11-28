"""Optional UI smoke test. Requires Chrome/Chromium or Playwright's installed Chromium.
Starts its own app; uses the same dedicated database as integration tests.
"""
from contextlib import ExitStack
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

import httpx
from playwright.sync_api import sync_playwright
import psycopg
from psycopg.conninfo import conninfo_to_dict
import yaml

ROOT = Path(__file__).resolve().parents[1]


def main():
    database = os.environ['TEST_DATABASE_URL']
    assert conninfo_to_dict(database)['dbname'].endswith('_test'), 'Use a disposable _test database'
    import tempfile
    with tempfile.TemporaryDirectory() as temp, ExitStack() as stack:
        with psycopg.connect(database, autocommit=True) as db:
            db.execute('TRUNCATE sessions')
        config = Path(temp) / 'config.yml'
        config.write_text(yaml.safe_dump({'experiment': {'rounds': 2, 'discussion_seconds': 4, 'voting_seconds': 10, 'participants': ['human','human','human']}}))
        process = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'backend.main:app', '--port', '8011'], cwd=ROOT, env=os.environ | {'DATABASE_URL':database, 'CONFIG_PATH':str(config)}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        stack.callback(lambda: (process.terminate(), process.communicate(timeout=5)))
        for _ in range(100):
            try:
                if httpx.get('http://127.0.0.1:8011/api/health').is_success: break
            except httpx.ConnectError:
                pass
            time.sleep(.05)
        out = ROOT / 'test-results'
        out.mkdir(exist_ok=True)
        pw = stack.enter_context(sync_playwright())
        chrome = os.environ.get('CHROME_PATH') or shutil.which('google-chrome') or shutil.which('chromium')
        browser = pw.chromium.launch(executable_path=chrome, headless=True, args=['--no-sandbox'])
        stack.callback(browser.close)
        contexts = [browser.new_context(viewport={'width':1280,'height':940}) for _ in range(3)]
        pages = [c.new_page() for c in contexts]
        errors = []
        for p in pages:
            p.on('pageerror', lambda exc: errors.append(str(exc)))
            p.goto('http://127.0.0.1:8011')
        pages[0].screenshot(path=str(out / '01-welcome.png'), full_page=True)
        pages[0].get_by_role('button', name='Join the experiment').click()
        pages[0].get_by_text('Your seat is ready.').wait_for()
        pages[0].screenshot(path=str(out / '02-waiting.png'), full_page=True)
        for p in pages[1:]:
            p.get_by_role('button', name='Join the experiment').click()
        pages[0].get_by_role('heading', name='Group discussion').wait_for()
        pages[0].get_by_label('Your message').fill('I would listen to all perspectives before deciding.')
        pages[0].get_by_role('button', name='Send message').click()
        pages[1].get_by_text('I would listen to all perspectives before deciding.').wait_for()
        pages[1].get_by_label('Your message').fill('Fairness matters to me. I would explain my reasoning.')
        pages[1].get_by_role('button', name='Send message').click()
        pages[0].get_by_text('Fairness matters to me. I would explain my reasoning.').wait_for()
        pages[0].screenshot(path=str(out / '03-discussion.png'), full_page=True)
        for round_number in [1,2]:
            for p in pages:
                p.get_by_role('heading', name='Cast your vote').wait_for()
            if round_number == 1:
                pages[0].screenshot(path=str(out / '04-voting.png'), full_page=True)
                pages[0].set_viewport_size({'width':390,'height':844})
                pages[0].screenshot(path=str(out / '05-mobile.png'), full_page=True)
                assert pages[0].evaluate('document.documentElement.scrollWidth <= innerWidth')
                pages[0].set_viewport_size({'width':1280,'height':940})
            for p in pages:
                p.get_by_role('button', name='Player B').click()
            if round_number == 1:
                for p in pages:
                    p.get_by_role('heading', name='Group discussion').wait_for()
        pages[0].get_by_text('YOUR DECISION MAKER', exact=True).wait_for()
        assert pages[0].get_by_role('heading', name='Player B', exact=True).count() == 1
        pages[0].screenshot(path=str(out / '06-results.png'), full_page=True)
        pages[0].reload()
        pages[0].get_by_role('heading', name='Player B', exact=True).wait_for()
        assert not errors, errors
        print('Browser smoke passed: three isolated participants, waiting, chat, both votes, results, reload and mobile overflow check. No browser JS errors.')


if __name__ == '__main__':
    main()
