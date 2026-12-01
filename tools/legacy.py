"""Convert the recovered 2018 and 2019 seasons (old league 1188913) into data/raw.json's format.

Usage: python tools/legacy.py <raw.json export> <full-detail.json export>
The exports came from ESPN's API for the original league before it moved to 13367691.
"""
import json, sys

raw_path, detail_path = sys.argv[1], sys.argv[2]
R, D = json.load(open(raw_path)), json.load(open(detail_path))
OUT = 'data/raw.json'
store = json.load(open(OUT))
NONE = -2147483648

for y in ('2018', '2019'):
    L = R[y]['league']; S_ = L['settings']['scheduleSettings']; st = L['status']
    picks = R[y]['draft']['draftDetail']['picks']
    players = {}
    for p in R[y]['players']:
        players[str(p['id'])] = [p.get('fullName'), p.get('defaultPositionId'), p.get('proTeamId')]
    for pid, v in D['players'].items():
        players.setdefault(str(pid), v)
    lu = {}
    for sp, _mp, tid, rows in D[y]['lineups']:
        lu.setdefault(str(sp), {})[str(tid)] = [[slot, pid, pts, None, 0] for pid, slot, pts in rows]
    tx = []
    for typ, status, ts, _proc, sp, tid, bid, items, _rel, tid8 in D[y]['trans']:
        if status != 'EXECUTED' or typ in ('ROSTER', 'DRAFT', 'FUTURE_ROSTER'): continue
        its = [[i[0], i[1], 0 if i[2] in (-1, NONE) else i[2], 0 if i[3] in (-1, NONE) else i[3]] for i in items]
        if tid == NONE:
            tid = next((i[3] for i in its if i[0] == 'ADD'), next((i[2] for i in its if i[0] == 'DROP'), None))
        tx.append([tid8[:8], typ, sp, tid, ts, bid or 0, its])
    # The old league kept every trade proposal with its players. A proposal went through if, right after it,
    # each player shows up on the receiving roster. Those become TRADE_ACCEPT entries the engine already reads.
    own = {int(sp): {e[1]: int(t) for t, rows in v.items() for e in rows} for sp, v in lu.items()}
    own[0] = {p['playerId']: p['teamId'] for p in picks}
    done = {}
    for typ, status, ts, _proc, sp, tid, bid, items, _rel, tid8 in D[y]['trans']:
        if typ != 'TRADE_PROPOSAL': continue
        its = [i for i in items if i[0] == 'TRADE']
        if not its or len({i[2] for i in its} | {i[3] for i in its}) != 2: continue
        before = own.get(sp - 1, own[0])
        if not all(before.get(i[1]) == i[2] for i in its): continue
        moved_at = next((w for w in range(sp, sp + 4) if w in own and all(own[w].get(i[1]) == i[3] for i in its)), None)
        if moved_at is None: continue
        key = tuple(sorted((i[1], i[2], i[3]) for i in its))
        if key not in done or done[key][4] < ts:
            done[key] = [tid8[:8], 'TRADE_ACCEPT', moved_at, tid, ts, 0, [list(i) for i in its]]
    tx += sorted(done.values(), key=lambda x: x[4])
    print(y, 'trades found from proposals', len(done))
    store[y] = dict(
        year=int(y), name=L['settings']['name'],
        settings=dict(reg=S_['matchupPeriodCount'], po=S_['playoffTeamCount'], mp=S_['matchupPeriods'],
                      tie=S_.get('playoffSeedingRule'), slots=L['settings']['rosterSettings']['lineupSlotCounts'],
                      final=max(int(k) for k in S_['matchupPeriods']), finalSP=st['finalScoringPeriod'], cur=st['currentMatchupPeriod'], curSP=L.get('scoringPeriodId'),
                      latestSP=st['latestScoringPeriod'], complete=True,
                      scoring=L['settings'].get('scoringSettings', {}).get('scoringType'),
                      budget=L['settings'].get('acquisitionSettings', {}).get('acquisitionBudget'),
                      divisions=S_.get('divisions'), league=L['id']),
        members=[dict(id=m['id'], dn=m.get('displayName'), fn=m.get('firstName', ''), ln=m.get('lastName', '')) for m in L['members']],
        teams=[dict(id=t['id'], name=(t.get('name') or f"{t.get('location', '')} {t.get('nickname', '')}").strip(), abbrev=t.get('abbrev'),
                    owners=t.get('owners', []), logo=t.get('logo'), seed=t.get('playoffSeed'), rank=t.get('rankCalculatedFinal'),
                    div=t.get('divisionId'), w=t['record']['overall']['wins'], l=t['record']['overall']['losses'],
                    t=t['record']['overall']['ties'], pf=t['record']['overall']['pointsFor'], pa=t['record']['overall']['pointsAgainst'],
                    acq=t.get('transactionCounter')) for t in L['teams']],
        sched=[[m['matchupPeriodId'], m['home']['teamId'], (m.get('away') or {}).get('teamId'), m['home'].get('totalPoints', 0),
                (m.get('away') or {}).get('totalPoints'), m.get('winner'), m.get('playoffTierType')] for m in L['schedule']],
        draft=[[p['overallPickNumber'], p['roundId'], p['roundPickNumber'], p['teamId'], p['playerId'], 1 if p.get('keeper') else 0, p.get('bidAmount', 0)] for p in picks],
        lu=lu, tx=tx, players=players)
    print(y, 'teams', len(store[y]['teams']), 'games', len(store[y]['sched']), 'weeks', len(lu), 'tx', len(tx), 'picks', len(picks), 'players', len(players))

json.dump(dict(sorted(store.items(), key=lambda kv: int(kv[0]))), open(OUT, 'w'), separators=(',', ':'))
