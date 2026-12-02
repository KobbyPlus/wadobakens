"""One-off audit pull: commissioner actions in ESPN's own logs (both leagues, every season).

Writes probe.json with, per season: score adjustments on matchups, and every transaction that ESPN
flags as done by a league manager on someone else's behalf (isActingAsTeamOwner), plus all
transactions around weeks of interest with their raw fields.
"""
import json, os, requests
S = requests.Session(); S.headers['User-Agent'] = 'Mozilla/5.0 WadobakensHQ'
S.cookies.set('espn_s2', os.environ['ESPN_S2'], domain='.espn.com'); S.cookies.set('SWID', os.environ['SWID'], domain='.espn.com')
B = 'https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/seasons/{y}/segments/0/leagues/{L}?'
out = {}
for L, years in (('1188913', (2018, 2019)), ('13367691', range(2020, 2027))):
    for y in years:
        k = f'{L}:{y}'; o = out[k] = dict(adj=[], lm=[], keep=[], members=[], errors=[])
        try:
            j = S.get(B.format(y=y, L=L) + 'view=mMatchup&view=mTeam&view=mSettings', timeout=60).json()
            o['members'] = [dict(id=m['id'], name=f"{m.get('firstName','')} {m.get('lastName','')}", lm=m.get('isLeagueManager')) for m in j.get('members', [])]
            o['teams'] = {t['id']: t.get('owners') for t in j.get('teams', [])}
            for g in j.get('schedule', []):
                for side in ('home', 'away'):
                    s = g.get(side) or {}
                    if s.get('adjustment'):
                        o['adj'].append(dict(wk=g['matchupPeriodId'], team=s['teamId'], adj=s['adjustment'], total=s.get('totalPoints'),
                                             opp=(g.get('away' if side == 'home' else 'home') or {}).get('teamId'),
                                             opp_total=(g.get('away' if side == 'home' else 'home') or {}).get('totalPoints'), winner=g.get('winner')))
            final = j.get('status', {}).get('finalScoringPeriod', 17)
        except Exception as e:
            o['errors'].append(f'matchups: {e}'); final = 17
        for sp in range(0, final + 1):
            try:
                t = S.get(B.format(y=y, L=L) + f'view=mTransactions2&scoringPeriodId={sp}', timeout=60).json()
            except Exception as e:
                o['errors'].append(f'tx {sp}: {e}'); continue
            for x in t.get('transactions', []):
                row = dict(sp=sp, id=x.get('id'), type=x.get('type'), status=x.get('status'), team=x.get('teamId'), member=x.get('memberId'),
                           acting=x.get('isActingAsTeamOwner'), proposed=x.get('proposedDate'), processed=x.get('processDate'),
                           period=x.get('scoringPeriodId'), rel=x.get('relatedTransactionId'), bid=x.get('bidAmount'),
                           items=[dict(type=i.get('type'), pid=i.get('playerId'), fr=i.get('fromTeamId'), to=i.get('toTeamId'),
                                       fs=i.get('fromLineupSlotId'), ts=i.get('toLineupSlotId')) for i in x.get('items', [])])
                if x.get('isActingAsTeamOwner'): o['lm'].append(row)
                if (y, sp) in ((2020, 8), (2020, 9), (2020, 11), (2020, 12)) or (y == 2018 and x.get('type', '').startswith('TRADE')):
                    o['keep'].append(row)
        print(k, 'adjustments', len(o['adj']), 'LM actions', len(o['lm']), 'errors', len(o['errors']), flush=True)
json.dump(out, open('probe.json', 'w'))
