"""Keep Wadobakens HQ fresh.

Outside game windows: one update, then exit.
During game windows (ET): update every 10 minutes for up to ~5h45m, publishing each time
to the gh-pages branch, which GitHub Pages serves.
"""
import os, shutil, subprocess, sys, time, datetime as dt
from zoneinfo import ZoneInfo

ET = ZoneInfo('America/New_York')
START = time.time()
MAX_SECONDS = 5 * 3600 + 45 * 60
EVERY = 600


def in_window(now):
    wd, h, m = now.weekday(), now.hour, now.minute  # Mon=0 ... Sun=6
    t = h + m / 60
    if wd == 6 and t >= 12.75: return True           # Sunday 12:45 PM onward
    if wd == 0 and (t < 1 or t >= 19.75): return True  # Sunday night spill, Monday night
    if wd == 1 and t < 1: return True                 # Monday night spill
    if wd == 3 and t >= 19.75: return True            # Thursday night
    if wd == 4 and t < 1: return True                 # Thursday night spill
    if wd == 5 and now.month in (12, 1) and t >= 12.75: return True  # December Saturday games
    if wd == 6 and t < 1: return True                 # Saturday night spill
    return False


def sh(cmd, **kw):
    print('+', cmd if isinstance(cmd, str) else ' '.join(cmd), flush=True)
    return subprocess.run(cmd, shell=isinstance(cmd, str), check=True, **kw)


def update_once():
    stamp = dt.datetime.now(ET).strftime('%a %b %-d, %-I:%M %p ET')
    sh([sys.executable, 'fetch.py'])
    sh([sys.executable, 'engine.py', 'data/raw.json', stamp])
    for f in ('site.json', 'players.json', 'activity.json'):
        shutil.copy(f'data/{f}', f"site/{'data.json' if f == 'site.json' else f}")
    publish(stamp)


def publish(stamp):
    repo = os.environ['GITHUB_REPOSITORY']; token = os.environ['GITHUB_TOKEN']
    out = '/tmp/pages'
    shutil.rmtree(out, ignore_errors=True)
    shutil.copytree('site', out)
    open(f'{out}/.nojekyll', 'w').close()
    g = lambda *a: sh(['git', '-C', out, *a])
    g('init', '-q', '-b', 'gh-pages')
    g('config', 'user.name', 'wadobakens-bot'); g('config', 'user.email', 'wadobakens-bot@users.noreply.github.com')
    g('add', '-A'); g('commit', '-qm', f'Site update {stamp}')
    g('push', '-q', '--force', f'https://x-access-token:{token}@github.com/{repo}.git', 'gh-pages')


def main():
    while True:
        try:
            update_once()
        except subprocess.CalledProcessError as e:
            print('update failed:', e, flush=True)
        now = dt.datetime.now(ET)
        if not in_window(now) or time.time() - START + EVERY > MAX_SECONDS:
            print('done for now', now, flush=True)
            return
        time.sleep(EVERY)


if __name__ == '__main__':
    main()
