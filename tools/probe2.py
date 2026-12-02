"""One-off check: who acted as commissioner in 2020-2021, and what happened around the 2020 week 11-12 ties.
Prints results as GitHub notices so they can be read through the API."""
import json, os, requests, datetime
S = requests.Session(); S.headers['User-Agent'] = 'Mozilla/5.0 WadobakensHQ'
S.cookies.set('espn_s2', os.environ['ESPN_S2'], domain='.espn.com'); S.cookies.set('SWID', os.environ['SWID'], domain='.espn.com')
B = 'https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/seasons/{y}/segments/0/leagues/13367691?'
ET = datetime.timezone(datetime.timedelta(hours=-5))
ts = lambda x: datetime.datetime.fromtimestamp(x / 1000, ET).strftime('%m-%d %H:%M') if x else None
out = []
for y in (2020, 2021, 2022):
    j = S.get(B.format(y=y) + 'view=mMatchup&view=mTeam&view=mSettings', timeout=60).json()
    mem = {m['id']: f"{m.get('firstName','')} {m.get('lastName','')}".strip() for m in j.get('members', [])}
    lms = [mem[m['id']] for m in j.get('members', []) if m.get('isLeagueManager')]
    owner = {t['id']: mem.get((t.get('owners') or [None])[0], '?') for t in j.get('teams', [])}
    adj = []
    for g in j.get('schedule', []):
        for side in ('home', 'away'):
            s = g.get(side) or {}
            if s.get('adjustment'): adj.append([g['matchupPeriodId'], owner.get(s['teamId']), s['adjustment'], s.get('totalPoints')])
    acts = {}; detail = []
    for sp in range(0, 18):
        t = S.get(B.format(y=y) + f'view=mTransactions2&scoringPeriodId={sp}', timeout=60).json()
        for x in t.get('transactions', []):
            who = mem.get(x.get('memberId'), x.get('memberId'))
            if x.get('isActingAsTeamOwner'):
                a = acts.setdefault(who, [0, None, None]); a[0] += 1
                d = ts(x.get('processDate') or x.get('proposedDate'))
                a[1] = min(a[1] or d, d); a[2] = max(a[2] or d, d)
            if y == 2020 and sp in (11, 12) and owner.get(x.get('teamId')) and (x.get('isActingAsTeamOwner') or x.get('type') in ('ROSTER', 'LINEUP')):
                detail.append([sp, x.get('type'), x.get('status'), owner.get(x.get('teamId')), who, bool(x.get('isActingAsTeamOwner')),
                               ts(x.get('proposedDate')), ts(x.get('processDate')),
                               [[i.get('type'), i.get('playerId'), i.get('fromLineupSlotId'), i.get('toLineupSlotId')] for i in x.get('items', [])]])
    out.append(dict(y=y, lm_flag=lms, acting=acts, adj=adj, detail=detail))
s = json.dumps(out, separators=(',', ':'))
for i in range(0, len(s), 3500):
    print(f'::notice title=probe2 part {i // 3500}::{s[i:i + 3500]}', flush=True)
