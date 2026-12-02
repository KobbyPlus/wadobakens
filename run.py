"""Keep Wadobakens HQ fresh.

Each run keeps updating for about 5h40m, then the workflow starts the next run, so the site
never depends on GitHub's unreliable cron timing. During game windows (ET) it updates every
10 minutes; the rest of the time every 20 minutes. Each update publishes to the gh-pages branch.
"""
import os, shutil, subprocess, sys, time, datetime as dt
from zoneinfo import ZoneInfo
import push

ET = ZoneInfo('America/New_York')
START = time.time()
MAX_SECONDS = int(float(os.environ.get('RUN_MINUTES') or 340) * 60)
EVERY = 600
EVERY_QUIET = 1200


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
    shutil.copytree('data/rosters', 'site/rosters', dirs_exist_ok=True)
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
        safe(push.from_site_data)
        now = dt.datetime.now(ET)
        wait = EVERY if in_window(now) else EVERY_QUIET
        if time.time() - START + wait > MAX_SECONDS:
            safe(push.tick)
            print('handing off to the next run', now, flush=True)
            return
        # Check for notifications to send about once a minute while waiting for the next update.
        until = time.time() + wait
        while time.time() < until:
            safe(push.tick)
            time.sleep(max(1, min(60, until - time.time())))


def safe(fn):
    try:
        fn()
    except Exception as e:
        print('push step failed:', e, flush=True)


if __name__ == '__main__':
    main()
