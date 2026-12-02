"""Pull the Wadobakens league from ESPN's fantasy API into data/raw.json.

Past seasons are cached in data/raw.json and only re-pulled when missing.
The current season is re-pulled every run.
Private leagues need ESPN_S2 and SWID (GitHub Actions secrets).
"""
import json, os, sys, time
from concurrent.futures import ThreadPoolExecutor
import requests

LEAGUE = os.environ.get('LEAGUE_ID', '13367691')
BASE = 'https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/seasons/'
OUT = 'data/raw.json'
S = requests.Session()
S.headers['User-Agent'] = 'Mozilla/5.0 WadobakensHQ'
if os.environ.get('ESPN_S2') and os.environ.get('SWID'):
    S.cookies.set('espn_s2', os.environ['ESPN_S2'], domain='.espn.com')
    S.cookies.set('SWID', os.environ['SWID'], domain='.espn.com')


def get(year, query, headers=None, tries=4):
    url = f'{BASE}{year}/segments/0/leagues/{LEAGUE}?{query}'
    for i in range(tries):
        try:
            r = S.get(url, headers=headers or {}, timeout=30)
            if r.ok:
                return r.json()
            if r.status_code in (401, 403):
                sys.exit(f'ESPN refused access ({r.status_code}). Check the ESPN_S2 and SWID secrets.')
        except requests.RequestException:
            pass
        time.sleep(1.5 * (i + 1))
    return None


r2 = lambda x: round(x * 100) / 100


def season(y):
    base = get(y, 'view=mSettings&view=mStatus&view=mTeam&view=mMatchup&view=mDraftDetail')
    S_ = base['settings']['scheduleSettings']; st = base['status']
    players = {}
    out = dict(year=y, name=base['settings']['name'],
               settings=dict(reg=S_['matchupPeriodCount'], po=S_['playoffTeamCount'], mp=S_['matchupPeriods'],
                             tie=S_.get('playoffSeedingRule'), slots=base['settings']['rosterSettings']['lineupSlotCounts'],
                             final=st['finalScoringPeriod'], cur=st['currentMatchupPeriod'], curSP=base.get('scoringPeriodId'),
                             latestSP=st['latestScoringPeriod'], complete=not st['isActive'],
                             scoring=base['settings'].get('scoringSettings', {}).get('scoringType'),
                             budget=base['settings'].get('acquisitionSettings', {}).get('acquisitionBudget'),
                             divisions=S_.get('divisions')),
               members=[dict(id=m['id'], dn=m.get('displayName'), fn=m.get('firstName', ''), ln=m.get('lastName', ''), lm=bool(m.get('isLeagueManager'))) for m in base.get('members', [])],
               teams=[dict(id=t['id'], name=(t.get('name') or f"{t.get('location', '')} {t.get('nickname', '')}").strip(), abbrev=t.get('abbrev'),
                           owners=t.get('owners', []), logo=t.get('logo'), seed=t.get('playoffSeed'), rank=t.get('rankCalculatedFinal'),
                           div=t.get('divisionId'), w=t['record']['overall']['wins'], l=t['record']['overall']['losses'],
                           t=t['record']['overall']['ties'], pf=t['record']['overall']['pointsFor'], pa=t['record']['overall']['pointsAgainst'],
                           acq=t.get('transactionCounter')) for t in base['teams']],
               sched=[[m['matchupPeriodId'], m['home']['teamId'], (m.get('away') or {}).get('teamId'), m['home'].get('totalPoints', 0),
                       (m.get('away') or {}).get('totalPoints'), m.get('winner'), m.get('playoffTierType')] for m in base['schedule']],
               draft=[[p['overallPickNumber'], p['roundId'], p['roundPickNumber'], p['teamId'], p['playerId'], 1 if p.get('keeper') else 0, p.get('bidAmount', 0)]
                      for p in (base.get('draftDetail') or {}).get('picks', [])],
               lu={}, tx=[], players=players)
    complete = out['settings']['complete']
    last_sp = out['settings']['final'] if complete else min(st['latestScoringPeriod'], out['settings']['final'])
    mp_of = {sp: int(k) for k, v in S_['matchupPeriods'].items() for sp in v}

    def do_sp(sp):
        b = get(y, f'view=mMatchupScore&view=mBoxscore&scoringPeriodId={sp}')
        L = {}
        if b:
            for m in [x for x in b['schedule'] if x['matchupPeriodId'] == mp_of.get(sp)]:
                for side in ('home', 'away'):
                    s = m.get(side)
                    if not s or not s.get('rosterForCurrentScoringPeriod'): continue
                    rows = []
                    for e in s['rosterForCurrentScoringPeriod']['entries']:
                        p = e['playerPoolEntry']['player']
                        players[str(p['id'])] = [p.get('fullName'), p.get('defaultPositionId'), p.get('proTeamId')]
                        stats = p.get('stats') or []
                        act = next((z for z in stats if z.get('scoringPeriodId') == sp and z.get('statSourceId') == 0), None)
                        pr = next((z for z in stats if z.get('scoringPeriodId') == sp and z.get('statSourceId') == 1), None)
                        inj = p.get('injuryStatus')
                        rows.append([e['lineupSlotId'], p['id'], r2(act['appliedTotal']) if act else None, r2(pr['appliedTotal']) if pr else None,
                                     inj if inj and inj != 'ACTIVE' else 0])
                    L[str(s['teamId'])] = rows
        t = get(y, f'view=mTransactions2&scoringPeriodId={sp}')
        tx = []
        for x in (t or {}).get('transactions', []):
            if x.get('status') != 'EXECUTED' or x.get('type') in ('ROSTER', 'DRAFT', 'FUTURE_ROSTER'): continue
            tx.append([x['id'][:8], x['type'], x.get('scoringPeriodId'), x.get('teamId'), x.get('proposedDate'), x.get('bidAmount', 0),
                       [[i['type'], i.get('playerId'), i.get('fromTeamId'), i.get('toTeamId')] for i in x.get('items', []) if i['type'] != 'LINEUP']])
        return sp, L, tx

    with ThreadPoolExecutor(4) as ex:
        for sp, L, tx in ex.map(do_sp, range(1, last_sp + 1)):
            out['lu'][str(sp)] = L
            out['tx'] += tx
    need = [p[4] for p in out['draft'] if str(p[4]) not in players]
    need += list({i[1] for x in out['tx'] for i in x[6] if i[1] and i[1] > 0 and str(i[1]) not in players} - set(need))
    if need:
        r = S.get(f'{BASE}{y}/players?view=players_wl', headers={'x-fantasy-filter': json.dumps({'filterIds': {'value': need}})}, timeout=30)
        if r.ok:
            for p in r.json(): players[str(p['id'])] = [p.get('fullName'), p.get('defaultPositionId'), p.get('proTeamId')]
    return out


NAMES = 'data/names.json'


def backfill_names(raw):
    """Some players (cut, retired, practice squad) don't come back from the batched lookup.
    Try again in small batches, then fall back to the full player list for that season.
    Results live in data/names.json so they survive the current season being re-pulled."""
    cache = json.load(open(NAMES)) if os.path.exists(NAMES) else {'p': {}, 'nf': []}
    for y, c in raw.items():
        P = c['players']
        P.update({k: v for k, v in cache['p'].items() if k not in P})
        ids = {p[4] for p in c.get('draft', [])} | {i[1] for x in c.get('tx', []) for i in x[6] if i[1]}
        need = sorted(i for i in ids if i and i > 0 and str(i) not in P and f'{y}:{i}' not in cache['nf'])
        if not need: continue
        print(f'{y}: looking up {len(need)} missing player names', flush=True)
        def take(rows):
            for p in rows or []:
                if p.get('id') and p.get('fullName'):
                    P[str(p['id'])] = cache['p'][str(p['id'])] = [p['fullName'], p.get('defaultPositionId'), p.get('proTeamId')]
        for k in range(0, len(need), 25):
            chunk = need[k:k + 25]
            flt = {'filterIds': {'value': chunk}, 'filterActive': None, 'limit': len(chunk)}
            try:
                r = S.get(f'{BASE}{y}/players?scoringPeriodId=0&view=players_wl', headers={'x-fantasy-filter': json.dumps(flt)}, timeout=30)
                if r.ok: take(r.json())
            except requests.RequestException: pass
        left = [i for i in need if str(i) not in P]
        if left:
            try:
                r = S.get(f'{BASE}{y}/players?scoringPeriodId=0&view=players_wl', timeout=60)
                if r.ok: take(r.json())
            except requests.RequestException: pass
        left = [i for i in need if str(i) not in P]
        if left:
            for cy in sorted({int(z) for z in raw}, reverse=True):
                if not left or str(cy) == y: continue
                try:
                    flt = {'filterIds': {'value': left}, 'filterActive': None, 'limit': len(left)}
                    r = S.get(f'{BASE}{cy}/players?scoringPeriodId=0&view=players_wl', headers={'x-fantasy-filter': json.dumps(flt)}, timeout=30)
                    if r.ok: take(r.json())
                except requests.RequestException: pass
                left = [i for i in left if str(i) not in P]
        POSID = {'QB': 1, 'RB': 2, 'FB': 2, 'WR': 3, 'TE': 4, 'K': 5, 'PK': 5}
        for i in list(left):
            for url in (f'https://sports.core.api.espn.com/v2/sports/football/leagues/nfl/athletes/{i}',
                        f'https://site.web.api.espn.com/apis/common/v3/sports/football/nfl/athletes/{i}'):
                try:
                    r = S.get(url, timeout=20)
                    if not r.ok: continue
                    j = r.json(); j = j.get('athlete', j)
                    if j.get('fullName') or j.get('displayName'):
                        ab = (j.get('position') or {}).get('abbreviation', '')
                        P[str(i)] = cache['p'][str(i)] = [j.get('fullName') or j['displayName'], POSID.get(ab), 0]
                        break
                except (requests.RequestException, ValueError): pass
        left = [i for i in left if str(i) not in P]
        print(f'{y}: still unknown {len(left)}', flush=True)
        cache['nf'] += [f'{y}:{i}' for i in left]
    json.dump(cache, open(NAMES, 'w'), separators=(',', ':'))


def main():
    raw = json.load(open(OUT)) if os.path.exists(OUT) else {}
    probe = get(time.gmtime().tm_year if time.gmtime().tm_mon >= 8 else time.gmtime().tm_year - 1, 'view=mStatus&view=mSettings')
    cur = probe['seasonId']
    years = sorted(set([int(y) for y in raw] + [int(y) for y in probe['status'].get('previousSeasons', [])] + [cur]))
    for y in years:
        if str(y) in raw and y < cur:
            c = raw[str(y)]
            # keep a cached past season only if it reached its final week (a copy saved mid-season gets refreshed)
            if y < 2020 or max(map(int, c['lu'] or {'0': 0})) >= c['settings']['final']:
                continue
        print('pulling', y, flush=True)
        raw[str(y)] = season(y)
    os.makedirs('data', exist_ok=True)
    backfill_names(raw)
    json.dump(raw, open(OUT, 'w'), separators=(',', ':'))
    print('ok', {y: len(raw[y]['lu']) for y in raw})


if __name__ == '__main__':
    main()
