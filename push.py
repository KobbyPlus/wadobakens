"""Send Wadobakens HQ push notifications.

The phones' subscriptions and the notification queue live in Supabase. Announcements, sportsbook
lines and FAAB moves are queued there by database triggers; trades and weekly finals are queued here
from the ESPN data. tick() sends whatever is waiting. Needs the VAPID_PRIVATE secret; without it
this does nothing.
"""
import json, os, re
import requests

KEY = os.environ.get('VAPID_PRIVATE', '').strip()
CFG = re.search(r'url:"([^"]+)",key:"([^"]+)"', open('site/config.js').read())
URL, ANON = (CFG.group(1), CFG.group(2)) if CFG else (None, None)
SITE = 'https://kobbyplus.github.io/wadobakens/'
H = {'apikey': ANON or '', 'Authorization': f'Bearer {ANON}', 'Content-Type': 'application/json'}


def enabled():
    return bool(KEY and URL)


def rpc(name, **args):
    r = requests.post(f'{URL}/rest/v1/rpc/{name}', headers=H, json=dict(k=KEY, **args), timeout=20)
    r.raise_for_status()
    return r.json() if r.text else None


def queue(topic, title, body, url, target=None, dedupe=None):
    rpc('push_add', p_topic=topic, p_title=title, p_body=body, p_url=url, p_target=target, p_dedupe=dedupe)


def from_site_data(path='data/site.json'):
    """Queue trades and weekly finals that haven't been announced yet."""
    if not enabled(): return
    d = json.load(open(path))
    nm = lambda m: d['managers'].get(m, {}).get('name', m)
    st = rpc('push_pull')['state']
    cur = d['current']['season']
    new_state = {}
    # Trades: only this season, only ones newer than the last one we announced.
    trades = [t for t in d['trades'] if t['y'] == cur and t.get('ts')]
    last_t = int(st.get('trade_ts') or 0)
    if not st.get('trade_ts'):
        last_t = max([t['ts'] for t in trades] or [0])  # first run: don't replay old trades
    for t in sorted(trades, key=lambda t: t['ts']):
        if t['ts'] <= last_t: continue
        ga = ', '.join(p['n'] for p in t['ga']) or 'nothing'
        gb = ', '.join(p['n'] for p in t['gb']) or 'nothing'
        queue('trades', f'🤝 Trade: {nm(t["a"])} and {nm(t["b"])}', f'{nm(t["a"])} gets {ga}. {nm(t["b"])} gets {gb}.', SITE + '#activity',
              dedupe=f'trade:{cur}:{t["ts"]}:{t["a"]}:{t["b"]}')
    new_state['trade_ts'] = str(max([t['ts'] for t in trades] + [last_t]))
    # Weekly finals: one personal note per manager when a week goes final.
    led = d['current'].get('ledger') or []
    if led:
        L = led[-1]
        key = f'{cur}:{L["wk"]}'
        if not st.get('final_wk'):
            new_state['final_wk'] = key  # first run: start from here
        elif st['final_wk'] != key:
            for g in L['games']:
                for me, op, mp, opp in ((g['a'], g['b'], g['ap'], g['bp']), (g['b'], g['a'], g['bp'], g['ap'])):
                    verb = 'beat' if mp > opp else 'lost to' if mp < opp else 'tied'
                    emoji = '✅' if mp > opp else '❌' if mp < opp else '🤝'
                    queue('final', f'{emoji} Week {L["wk"]} final', f'You {verb} {nm(op)}, {mp:.2f} to {opp:.2f}.', SITE + '#me',
                          target=me, dedupe=f'final:{key}:{me}')
            new_state['final_wk'] = key
    rpc('push_done', ids=[], dead=[], st=new_state)


def tick():
    """Send everything waiting in the queue. Safe to call every minute."""
    if not enabled(): return 0
    from pywebpush import webpush, WebPushException
    w = rpc('push_pull')
    if not w['queue']: return 0
    sent, dead = [], set()
    for q in w['queue']:
        payload = json.dumps(dict(title=q['title'], body=q['body'], url=q['url'], tag=f'{q["topic"]}-{q["id"]}'))
        for s in w['subs']:
            if s['endpoint'] in dead: continue
            if q['target'] and s.get('m') != q['target']: continue
            if q['topic'] != 'test' and q['topic'] not in (s.get('topics') or []): continue
            try:
                webpush(subscription_info=dict(endpoint=s['endpoint'], keys=dict(p256dh=s['p256dh'], auth=s['auth'])),
                        data=payload, vapid_private_key=KEY, vapid_claims={'sub': 'mailto:KobbyPlus@users.noreply.github.com'},
                        ttl=24 * 3600, timeout=15)
            except WebPushException as e:
                code = getattr(e.response, 'status_code', None)
                if code in (404, 410): dead.add(s['endpoint'])
                print('push failed', code, s['endpoint'][:40], flush=True)
            except Exception as e:
                print('push error', e, flush=True)
        sent.append(q['id'])
    rpc('push_done', ids=sent, dead=sorted(dead))
    print(f'sent {len(sent)} notification(s)', flush=True)
    return len(sent)
