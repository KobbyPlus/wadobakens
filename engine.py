"""Wadobakens stats engine: raw ESPN pull -> site data (data/site.json)."""
import json, statistics as st, re, sys, math
from collections import defaultdict, Counter

RAW = json.load(open(sys.argv[1] if len(sys.argv) > 1 else 'data/raw.json'))
UPDATED = sys.argv[2] if len(sys.argv) > 2 else ''

POS = {1: 'QB', 2: 'RB', 3: 'WR', 4: 'TE', 5: 'K', 16: 'D/ST'}
SLOT = {0: 'QB', 2: 'RB', 4: 'WR', 6: 'TE', 16: 'D/ST', 17: 'K', 20: 'BE', 21: 'IR', 23: 'FLEX'}
SLOT_ELIG = {0: {1}, 2: {2}, 4: {3}, 6: {4}, 16: {16}, 17: {5}, 23: {2, 3, 4}}
PRO = {0: 'FA', 1: 'ATL', 2: 'BUF', 3: 'CHI', 4: 'CIN', 5: 'CLE', 6: 'DAL', 7: 'DEN', 8: 'DET', 9: 'GB', 10: 'TEN',
       11: 'IND', 12: 'KC', 13: 'LV', 14: 'LAR', 15: 'MIA', 16: 'MIN', 17: 'NE', 18: 'NO', 19: 'NYG', 20: 'NYJ',
       21: 'PHI', 22: 'ARI', 23: 'PIT', 24: 'LAC', 25: 'SF', 26: 'SEA', 27: 'TB', 28: 'WSH', 29: 'CAR', 30: 'JAX',
       33: 'BAL', 34: 'HOU'}

# Nicknames the league uses (from the league's own playoff graphic); others fall back to first name.
NICK = {'Kobby Bedzrah': 'Edem', 'Jordon Griffin': 'Don', 'Kamron Epps': 'Kam', 'Phillip Lewis': 'Phil',
        'Olamide Dunni': 'Mide', 'Prince Owusu-Gyamerah': 'Prince', 'Prince Owusu': 'Prince O.',
        'Robert Given': 'Robert G.', 'robert  brown': 'Robert B.', 'Derek The great': 'Derek',
        'Jordan Heard': 'Jordan H.', 'alvin cannon': 'Alvin'}
COLORS = ['#2f7bff', '#ff5a36', '#19c37d', '#ffb800', '#b25cff', '#00c2d1', '#ff3d8b', '#8bd400', '#ff8a00',
          '#5b6cff', '#e84855', '#00b894']
OLD_COLORS = ['#7f8ea3', '#9a8f7a', '#8a7fa3', '#7aa392', '#a37f86', '#8fa37a', '#a3977f', '#7f9aa3', '#a38f7f',
              '#8d8d8d', '#7f86a3', '#a37fa0']

r2 = lambda x: round(x + 0.0, 2)
years = sorted(RAW, key=int)
CUR = years[-1]
# Mid-season handoffs: (season, team id) -> [(first week, manager)]. Each week counts for whoever ran the team.
# 2022: Edem left on Oct 27, 2022 after making his last week 8 moves; Prince ran the team from week 9 on.
SPLITS = {(2022, 8): [(0, 'edem'), (9, 'prince')]}
def own(yi, tid, wk, t2m):
    sp = SPLITS.get((yi, tid))
    if not sp: return t2m.get(tid)
    m = sp[0][1]
    for w, mm in sp:
        if (wk or 0) >= w: m = mm
    return m
adjusted = []  # hand-edited scores that the site replaces with real points
UNOFFICIAL = {2018: dict(title='The Dark Season', note='Year one. Collusion and cheating ran the season, so the league does not count this title as a ring. Every game still counts in the record books, using the points actually scored. Commissioner score edits flipped three of Ryan\'s wins (Prince +8 in week 10, Nkunim +25 in week 11 and +100 in week 12), the schedule had Ryan play Nkunim four times and Prince three, and trades went through with no review or veto. ESPN lists Ryan 2-11 and Nkunim 7-6; on the field it was 5-8 for both.')}

# ---------- managers ----------
mgr = {}
OWNERFULL = {}
SAME_PERSON = {'Prince Owusu': 'Prince Owusu-Gyamerah'}  # confirmed by the league: one Prince, two ESPN accounts
for y in years:
    mem = {m['id']: m for m in RAW[y]['members']}
    for t in RAW[y]['teams']:
        o = t['owners'][0]
        m = mem.get(o, {'fn': '?', 'ln': ''})
        full = (m['fn'].strip() + ' ' + m['ln'].strip()).strip()
        OWNERFULL[o] = full
FULL2O = {}
for o, f in OWNERFULL.items(): FULL2O.setdefault(f, o)
CANON = {o: FULL2O.get(SAME_PERSON.get(f, f), o) for o, f in OWNERFULL.items()}
for y in years:
    for t in RAW[y]['teams']:
        o = CANON[t['owners'][0]]
        mgr.setdefault(o, {'full': OWNERFULL[o], 'seasons': []})['seasons'].append(int(y))
def slug(s): return re.sub(r'[^a-z0-9]+', '', s.lower())
cur_owners = [CANON[t['owners'][0]] for t in RAW[CUR]['teams']]
MID = {}
ci = oi = 0
for o, m in sorted(mgr.items(), key=lambda kv: (kv[0] not in cur_owners, kv[1]['seasons'][0], kv[1]['full'])):
    raw_full = m['full']
    nick = NICK.get(raw_full) or raw_full.split()[0].capitalize()
    full = ' '.join(w.capitalize() if w.islower() else w for w in raw_full.split())
    if full.startswith('Derek'): full = 'Derek'
    mid = slug(nick)
    MID[o] = mid
    active = o in cur_owners
    m.update(id=mid, name=nick, full=full, active=active,
             color=COLORS[ci % 12] if active else OLD_COLORS[oi % 12])
    if active: ci += 1
    else: oi += 1
for o, c in CANON.items(): MID[o] = MID[c]
M = {m['id']: m for m in mgr.values()}
for (yi_, _t), parts in SPLITS.items():
    for _, mm in parts:
        if mm in M and yi_ not in M[mm]['seasons']: M[mm]['seasons'] = sorted(M[mm]['seasons'] + [yi_])

# ---------- per season processing ----------
players = {}
for y in years:
    for pid, v in RAW[y]['players'].items(): players[int(pid)] = v

def pname(pid):
    v = players.get(pid)
    return v[0] if v else f'Player {pid}'
def ppos(pid):
    v = players.get(pid); return POS.get(v[1], '?') if v else '?'

def optimal(entries, slots):
    """entries: list of (pid, pos_id, pts). Returns (best total, set of pids used)."""
    pool = [(p, pos, pts or 0.0) for p, pos, pts in entries]
    used, total = set(), 0.0
    order = [s for s in (0, 2, 4, 6, 16, 17) if slots.get(str(s), 0)] + ([23] if slots.get('23', 0) else [])
    for s in order:
        for _ in range(slots.get(str(s), 0)):
            cands = [x for x in pool if x[0] not in used and x[1] in SLOT_ELIG[s]]
            if not cands: continue
            b = max(cands, key=lambda x: x[2]); used.add(b[0]); total += b[2]
    return total, used

seasons = {}
tw = []   # team-week rows (all seasons)
games = []  # all games
pstarts = []  # player starter performances
benchboom = []
for y in years:
    S = RAW[y]; s = S['settings']; yi = int(y)
    reg, po, final = s['reg'], s['po'], s['final']
    tid2m = {t['id']: MID[t['owners'][0]] for t in S['teams']}
    complete_weeks = final if yi < int(CUR) else s['cur'] - 1
    live_week = None if yi < int(CUR) else s['cur']
    teams = {t['id']: t for t in S['teams']}
    # lineup analysis per team-week
    lu = {}
    for sp, L in S['lu'].items():
        sp = int(sp)
        for tid, ents in L.items():
            tid = int(tid)
            starters = [e for e in ents if e[0] not in (20, 21)]
            bench = [e for e in ents if e[0] == 20]
            act = sum((e[2] or 0) for e in starters)
            proj = sum((e[3] or 0) for e in starters)
            elig = [(e[1], players.get(e[1], [None, 0])[1], e[2]) for e in ents if e[0] != 21]
            opt, used = optimal(elig, s['slots'])
            # worst single start/sit: bench player who'd replace a starter at an eligible slot
            worst = None
            for b in bench:
                bpos = players.get(b[1], [None, 0])[1]
                for st_ in starters:
                    if bpos in SLOT_ELIG.get(st_[0], set()):
                        d = (b[2] or 0) - (st_[2] or 0)
                        if d > 0 and (worst is None or d > worst[0]): worst = (r2(d), b[1], b[2] or 0, st_[1], st_[2] or 0)
            wrong = sum(1 for e in starters if e[1] not in used)
            zeros = [e[1] for e in starters if (e[2] is None or e[2] == 0) and players.get(e[1], [0, 0])[1] not in (16,)]
            lu[(sp, tid)] = dict(act=act, proj=proj, opt=opt, bench=sum((e[2] or 0) for e in bench), worst=worst,
                                 wrong=wrong, zeros=zeros, ents=ents)
            if sp <= (s.get('finalSP', complete_weeks) if yi < int(CUR) else complete_weeks):
                for e in starters:
                    if e[2] is not None: pstarts.append((e[2], e[1], yi, sp, own(yi, tid, sp, tid2m), sp > reg))
                for e in bench:
                    if e[2] is not None: benchboom.append((e[2], e[1], yi, sp, own(yi, tid, sp, tid2m)))
    # Two-week playoff rounds (2018): ESPN scores the matchup period as the sum of its scoring periods.
    for mp_, sps in s['mp'].items():
        if len(sps) < 2: continue
        for tid in tid2m:
            parts = [lu[(sp, tid)] for sp in sps if (sp, tid) in lu]
            if not parts: continue
            ws = [p['worst'] for p in parts if p['worst']]
            lu[(int(mp_), tid)] = dict(act=sum(p['act'] for p in parts), proj=sum(p['proj'] for p in parts), opt=sum(p['opt'] for p in parts),
                                       bench=sum(p['bench'] for p in parts), worst=max(ws) if ws else None, wrong=sum(p['wrong'] for p in parts),
                                       zeros=[z for p in parts for z in p['zeros']], ents=[x for p in parts for x in p['ents']])
    # games
    sched = []
    for mp, h, a, hp, ap, win, tier in S['sched']:
        # Commissioner score adjustments don't count: a finished regular-season game is scored on what the
        # starters actually put up (2018's edits are already outside ESPN's totals; 2020 week 8 isn't).
        if mp <= reg and mp <= complete_weeks:
            for side, tid in (('hp', h), ('ap', a)):
                X = lu.get((mp, tid))
                if X and tid is not None and abs(X['act'] - (hp if side == 'hp' else ap)) > 0.05:
                    adjusted.append(dict(y=yi, wk=mp, m=own(yi, tid, mp, tid2m), espn=r2(hp if side == 'hp' else ap), real=r2(X['act'])))
                    if side == 'hp': hp = X['act']
                    else: ap = X['act']
        sched.append(dict(wk=mp, h=h, a=a, hp=hp, ap=ap))
    # playoff bracket reconstruction
    seeds = {t['id']: t['seed'] for t in S['teams']}
    alive = {tid for tid, sd in seeds.items() if sd and sd <= po}
    bracket = {}
    for wk in range(reg + 1, final + 1):
        if wk > complete_weeks: break
        nxt = set(alive)
        for g in [g for g in sched if g['wk'] == wk]:
            if g['a'] is None: continue
            if g['h'] in alive and g['a'] in alive:
                bracket[(wk, g['h'], g['a'])] = 'W'
                loser = g['a'] if g['hp'] > g['ap'] else g['h']
                nxt.discard(loser)
            else:
                bracket[(wk, g['h'], g['a'])] = 'C'
        alive = nxt
    # build game rows
    for g in sched:
        if g['a'] is None or g['wk'] > complete_weeks: continue
        wk = g['wk']; ptype = 'R' if wk <= reg else bracket.get((wk, g['h'], g['a']), 'C')
        hm, am = own(yi, g['h'], wk, tid2m), own(yi, g['a'], wk, tid2m)
        span = len(s['mp'].get(str(wk), [wk])) or 1  # 2018's playoff rounds ran two weeks; stats use the weekly average
        games.append(dict(y=yi, wk=wk, t=ptype, a=hm, b=am, ap=r2(g['hp']), bp=r2(g['ap']), span=span))
        for me, op, mp_, op_p, tid, otid in ((hm, am, g['hp'], g['ap'], g['h'], g['a']), (am, hm, g['ap'], g['hp'], g['a'], g['h'])):
            L = dict(lu.get((wk, tid), {})); OL = dict(lu.get((wk, otid), {}))
            if span > 1:
                mp_, op_p = mp_ / span, op_p / span
                for X in (L, OL):
                    for k_ in ('act', 'proj', 'opt', 'bench'):
                        if k_ in X: X[k_] /= span
            tw.append(dict(y=yi, wk=wk, t=ptype, m=me, o=op, p=r2(mp_), op=r2(op_p),
                           res='W' if mp_ > op_p else 'L' if mp_ < op_p else 'T',
                           opt=r2(L.get('opt', mp_)), oopt=r2(OL.get('opt', op_p)), proj=r2(L.get('proj', 0)),
                           bench=r2(L.get('bench', 0)), worst=L.get('worst'), wrong=L.get('wrong', 0),
                           zeros=L.get('zeros', []), tid=tid, void=(mp_ == 0 and op_p == 0), span=span))
    seasons[yi] = dict(reg=reg, po=po, final=final, complete=complete_weeks, live=live_week, tid2m=tid2m,
                       teams=teams, lu=lu, sched=sched, slots=s['slots'])

# ---------- all-play / weekly ranks ----------
by_week = defaultdict(list)
for r in tw:
    if r['t'] == 'R' and not r['void']: by_week[(r['y'], r['wk'])].append(r)
for k, rows in by_week.items():
    pts = sorted([r['p'] for r in rows], reverse=True)
    med = st.median(pts)
    n = len(rows)
    for r in rows:
        r['apw'] = sum(1 for x in rows if x is not r and r['p'] > x['p'])
        r['apl'] = sum(1 for x in rows if x is not r and r['p'] < x['p'])
        r['rank'] = 1 + sum(1 for x in pts if x > r['p'])
        r['med'] = 'W' if r['p'] > med else 'L'
        r['n'] = n

def agg(rows):
    w = sum(r['res'] == 'W' for r in rows); l = sum(r['res'] == 'L' for r in rows); t = sum(r['res'] == 'T' for r in rows)
    reg = [r for r in rows if r['t'] == 'R' and 'n' in r]
    apw = sum(r.get('apw', 0) for r in reg); apl = sum(r.get('apl', 0) for r in reg)
    ap_pct = apw / max(1, apw + apl)
    xw = sum(r.get('apw', 0) / max(1, r['n'] - 1) for r in reg)
    rw = sum(r['res'] == 'W' for r in reg) + 0.5 * sum(r['res'] == 'T' for r in reg)
    pf = sum(r['p'] for r in rows); pa = sum(r['op'] for r in rows); opt = sum(r['opt'] for r in rows)
    return dict(w=w, l=l, t=t, g=len(rows), pf=r2(pf), pa=r2(pa), ppg=r2(pf / max(1, len(rows))),
                apw=apw, apl=apl, ap=round(ap_pct, 4), xw=round(xw, 2), luck=round(rw - xw, 2),
                medw=sum(r.get('med') == 'W' for r in reg), medl=sum(r.get('med') == 'L' for r in reg),
                eff=round(pf / opt, 4) if opt else 1, left=r2(opt - pf),
                cw=sum(1 for r in rows if r['res'] == 'L' and r['opt'] > r['op']),
                sl=sum(1 for r in rows if r['res'] == 'W' and r['oopt'] > r['p']),
                wrong=sum(r['wrong'] for r in rows), zeros=sum(len(r['zeros']) for r in rows),
                badbeat=sum(1 for r in reg if r['res'] == 'L' and r.get('rank', 99) <= 3),
                robbery=sum(1 for r in reg if r['res'] == 'W' and r.get('rank', 0) >= r.get('n', 12) - 2),
                heart=sum(1 for r in rows if r['res'] == 'L' and r['op'] - r['p'] < 5),
                clutch=sum(1 for r in rows if r['res'] == 'W' and r['p'] - r['op'] < 5),
                beatproj=sum(1 for r in rows if r['proj'] and r['p'] > r['proj']),
                projdiff=r2(sum(r['p'] - r['proj'] for r in rows if r['proj'])),
                top=sum(1 for r in reg if r.get('rank') == 1), bottom=sum(1 for r in reg if r.get('rank') == r.get('n')),
                opa=r2(pa / max(1, len(rows))))

# ---------- transactions ----------
tx_by = defaultdict(lambda: defaultdict(lambda: dict(adds=0, faab=0, maxbid=0, trades=0)))
pickups = defaultdict(set)  # (y, mid) -> pids acquired via FA/waiver
trades = []
biggest_bids = []
blocked = 0
for y in years:
    yi = int(y); tid2m = seasons[yi]['tid2m']; seen = set()
    for x in RAW[y]['tx']:
        _id, typ, sp, tid, ts, bid, items = x
        m = own(yi, tid, sp, tid2m)
        if typ in ('FREEAGENT', 'WAIVER'):
            adds = [i for i in items if i[0] == 'ADD']
            if not m: continue
            tx_by[yi][m]['adds'] += len(adds)
            if typ == 'WAIVER' and adds:
                tx_by[yi][m]['faab'] += bid; tx_by[yi][m]['maxbid'] = max(tx_by[yi][m]['maxbid'], bid)
                biggest_bids.append(dict(y=yi, wk=sp, m=m, bid=bid, p=pname(adds[0][1])))
            for i in adds: pickups[(yi, m)].add(i[1])
        elif typ == 'TRADE_ACCEPT' and items:
            key = tuple(sorted((i[1], i[2], i[3]) for i in items if i[0] == 'TRADE'))
            if key in seen or not key: continue
            seen.add(key)
            sides = defaultdict(list)
            for i in items:
                if i[0] == 'TRADE': sides[i[3]].append(i[1])
            if len(sides) != 2: continue
            (ta, pa_), (tb, pb_) = sides.items()
            moved = []
            for i in items:
                if i[0] != 'TRADE': continue
                mv = any(any(e[1] == i[1] for e in RAW[y]['lu'].get(str(w), {}).get(str(i[3]), [])) for w in range(sp + 1, sp + 4))
                if any(str(i[3]) in RAW[y]['lu'].get(str(w), {}) for w in range(sp + 1, sp + 4)): moved.append(mv)
            if moved and sum(moved) / len(moved) < 0.5:
                blocked += 1; continue
            trades.append(dict(y=yi, wk=sp, ts=ts, a=own(yi, ta, sp, tid2m), b=own(yi, tb, sp, tid2m), ta=ta, tb=tb, ga=pa_, gb=pb_))
            for t_ in (ta, tb): tx_by[yi][own(yi, t_, sp, tid2m)]['trades'] += 1
    # ESPN only hands over trade details to the teams involved, so the cookie owner sees
    # their own trades. Everyone else's trades are rebuilt from the weekly rosters: a player
    # who goes straight from one roster to another without a waiver or free-agent add was traded.
    lu = RAW[y]['lu']; sps = sorted(int(k) for k in lu)
    added = defaultdict(set)
    for x in RAW[y]['tx']:
        if x[1] in ('FREEAGENT', 'WAIVER'):
            for i in x[6]:
                if i[0] == 'ADD': added[(i[1], i[3])].add(x[2])
    marks = [x for x in RAW[y]['tx'] if x[1] in ('TRADE_ACCEPT', 'TRADE_UPHOLD')]
    mine = [t for t in trades if t['y'] == yi]
    known_p = defaultdict(set)
    for t in mine:
        for w in (t['wk'] - 1, t['wk'], t['wk'] + 1): known_p[max(w, 0)] |= set(t['ga']) | set(t['gb'])
        if t['wk'] <= 1: known_p[0] |= set(t['ga']) | set(t['gb'])
    roster_at = {sp: {e[1]: int(t) for t, rows in lu[str(sp)].items() for e in rows} for sp in sps}
    if RAW[y].get('draft'):
        roster_at[0] = {p[4]: p[3] for p in RAW[y]['draft']}; sps = [0] + sps
    for a_, b_ in zip(sps, sps[1:]):
        own_a, own_b = roster_at[a_], roster_at[b_]
        moves = defaultdict(lambda: defaultdict(list))
        for p, ta in own_a.items():
            tb = own_b.get(p)
            if p in known_p.get(a_, ()) or p in known_p.get(b_, ()): continue
            if tb and tb != ta and not any(s in added[(p, tb)] for s in range(a_, b_ + 1)):
                moves[tuple(sorted((ta, tb)))][tb].append(p)
        for (t1, t2), got in moves.items():
            if t1 not in tid2m or t2 not in tid2m: continue
            if len(got) < 2 and (a_ == 0 or not any(x[1] == 'TRADE_ACCEPT' and x[3] in (t1, t2) and a_ <= x[2] <= b_ for x in marks)): continue
            if any({t['ta'], t['tb']} == {t1, t2} and a_ - 1 <= t['wk'] <= b_ for t in mine): continue
            near = [x for x in marks if x[2] == b_ and x[1] == 'TRADE_ACCEPT' and x[3] in (t1, t2)] or \
                   [x for x in marks if x[2] == b_ and x[1] == 'TRADE_ACCEPT'] or [x for x in marks if x[2] == b_] or \
                   [x for x in marks if x[2] == a_] or [x for x in RAW[y]['tx'] if x[2] == b_ and x[4]]
            wk_, ts_ = b_, (max(x[4] for x in near) if near else 0)
            trades.append(dict(y=yi, wk=wk_, ts=ts_, a=own(yi, t1, wk_, tid2m), b=own(yi, t2, wk_, tid2m), ta=t1, tb=t2, ga=got.get(t1, []), gb=got.get(t2, []), inferred=1))
            for t_ in (t1, t2): tx_by[yi][own(yi, t_, wk_, tid2m)]['trades'] += 1
vote = Counter()
for y in years:
    for x in RAW[y]['tx']:
        if x[1] in ('TRADE_VETO', 'TRADE_UPHOLD', 'TRADE_DECLINE'): vote[x[1]] += 1

def season_points_for(yi, tid, pids, start_wk):
    """points those players scored in starting lineup for team tid from start_wk on (that season)."""
    S = seasons[yi]; tot = 0.0; started = 0.0
    for (sp, t), L in S['lu'].items():
        if t != tid or sp < start_wk or sp > S['complete']: continue
        for e in L['ents']:
            if e[1] in pids:
                tot += e[2] or 0
                if e[0] not in (20, 21): started += e[2] or 0
    return r2(started), r2(tot)

for tr in trades:
    sa, ta_ = season_points_for(tr['y'], tr['ta'], set(tr['ga']), tr['wk'] + 1)
    sb, tb_ = season_points_for(tr['y'], tr['tb'], set(tr['gb']), tr['wk'] + 1)
    tr.update(sa=sa, sb=sb, ga=[dict(n=pname(p), pos=ppos(p)) for p in tr['ga']],
              gb=[dict(n=pname(p), pos=ppos(p)) for p in tr['gb']])
    tr['win'] = tr['a'] if sa > sb + 10 else tr['b'] if sb > sa + 10 else None
    del tr['ta'], tr['tb']

# waiver wizard: started points from picked-up players
pickup_pts = defaultdict(float)
for yi, S in seasons.items():
    for (sp, tid), L in S['lu'].items():
        if sp > S['complete']: continue
        m = own(yi, tid, sp, S['tid2m'])
        pk = pickups.get((yi, m), set())
        for e in L['ents']:
            if e[0] not in (20, 21) and e[1] in pk: pickup_pts[(yi, m)] += e[2] or 0

# ---------- drafts ----------
season_pts = defaultdict(float)  # (y, pid) -> points scored while rostered anywhere
for yi, S in seasons.items():
    for (sp, tid), L in S['lu'].items():
        if sp > min(S['complete'], S['reg']): continue
        for e in L['ents']: season_pts[(yi, e[1])] += e[2] or 0
drafts = {}
for y in years:
    yi = int(y); tid2m = seasons[yi]['tid2m']
    picks = RAW[y]['draft']
    if not picks: continue
    rows = []
    for ov, rd, rp, tid, pid, keeper, bid in picks:
        rows.append(dict(ov=ov, rd=rd, m=own(yi, tid, 0, tid2m), n=pname(pid), pos=ppos(pid), pts=r2(season_pts.get((yi, pid), 0))))
    # value vs slot: rank of pts among all picks vs pick number
    order = sorted(rows, key=lambda r: -r['pts'])
    for i, r in enumerate(order): r['vr'] = i + 1
    for r in rows: r['val'] = r['ov'] - r['vr']
    team = defaultdict(lambda: dict(pts=0, val=0))
    for r in rows:
        team[r['m']]['pts'] += r['pts']; team[r['m']]['val'] += r['val']
    ranked = sorted(team.items(), key=lambda kv: -kv[1]['pts'])
    grades = 'A+ A A- B+ B B- C+ C C- D+ D F'.split()
    tg = {m: dict(pts=r2(v['pts']), grade=grades[min(i, 11)], rank=i + 1) for i, (m, v) in enumerate(ranked)}
    steals = sorted([r for r in rows if r['rd'] >= 5], key=lambda r: -r['val'])[:5]
    busts = sorted([r for r in rows if r['rd'] <= 3], key=lambda r: r['val'])[:5]
    firsts = sorted([r for r in rows if r['rd'] == 1], key=lambda r: r['ov'])
    # Board tags compare each pick with others at the same position: where he went vs where he finished.
    pv = {}
    for pos in {r['pos'] for r in rows} - {'K', 'D/ST', '?'}:
        grp = [r for r in rows if r['pos'] == pos]
        fin = {id(r): i for i, r in enumerate(sorted(grp, key=lambda r: -r['pts']))}
        cut = 4 if pos in ('QB', 'TE') else 8
        for i, r in enumerate(sorted(grp, key=lambda r: r['ov'])):
            d = i - fin[id(r)]
            pv[id(r)] = 1 if d >= cut else -1 if d <= -cut else 0
    r1 = sorted([(rp, own(yi, tid, 0, tid2m)) for ov, rd, rp, tid, pid, keeper, bid in picks if rd == 1])
    board = dict(order=[m for _, m in r1],
                 picks=[[rd, rp, ov, own(yi, tid, 0, tid2m), r['n'], r['pos'], r['pts'], pv.get(id(r), 0), keeper]
                        for (ov, rd, rp, tid, pid, keeper, bid), r in zip(picks, rows)])
    drafts[yi] = dict(teams=tg, steals=steals, busts=busts, firsts=firsts, partial=yi == int(CUR), board=board,
                      date=(RAW[y]['settings'].get('draftDate')))

# ---------- season tables, awards ----------
season_out = {}
for yi, S in seasons.items():
    rows = [r for r in tw if r['y'] == yi]
    table = []
    for tid, t in S['teams'].items():
        m = S['tid2m'][tid]
        mine = [r for r in rows if r['tid'] == tid]
        reg = [r for r in mine if r['t'] == 'R']
        a = agg(reg)
        po = [r for r in mine if r['t'] == 'W']
        a.update(m=m, name=t['name'].strip(), seed=t['seed'], rank=t['rank'] or None,
                 pw=sum(r['res'] == 'W' for r in po), pl=sum(r['res'] == 'L' for r in po),
                 adds=tx_by[yi][m]['adds'], faab=tx_by[yi][m]['faab'], maxbid=tx_by[yi][m]['maxbid'],
                 trades=tx_by[yi][m]['trades'], wiz=r2(pickup_pts[(yi, m)]),
                 hi=max((r['p'] for r in reg), default=0), lo=min((r['p'] for r in reg), default=0))
        if (yi, tid) in SPLITS:
            sp_ = SPLITS[(yi, tid)]
            a['split'] = [dict(m=mm, a=max(w, 1), b=(sp_[i + 1][0] - 1 if i + 1 < len(sp_) else None)) for i, (w, mm) in enumerate(sp_)]
        table.append(a)
    table.sort(key=lambda a: (a['seed'] or 99))
    done = S['complete'] >= S['final']
    champ = next((a['m'] for a in table if a['rank'] == 1), None) if done else None
    runner = next((a['m'] for a in table if a['rank'] == 2), None) if done else None
    def best(key, rev=True, pool=table):
        return max(pool, key=lambda a: a[key])['m'] if rev else min(pool, key=lambda a: a[key])['m']
    reg_rows = [r for r in rows if r['t'] == 'R']
    hi = max(reg_rows, key=lambda r: r['p']) if reg_rows else None
    awards = []
    if champ: awards.append(dict(k='Champion', m=champ))
    if runner: awards.append(dict(k='Runner-up', m=runner))
    if table:
        awards += [dict(k='Regular season #1 seed', m=table[0]['m']),
                   dict(k='Points King', m=best('pf'), v=f"{max(a['pf'] for a in table):.1f} pts"),
                   dict(k='Luckiest', m=best('luck'), v=f"+{max(a['luck'] for a in table):.1f} wins"),
                   dict(k='Most cursed', m=best('luck', False), v=f"{min(a['luck'] for a in table):.1f} wins"),
                   dict(k='GM of the Year', m=best('eff'), v=f"{max(a['eff'] for a in table)*100:.1f}% efficiency"),
                   dict(k='Bench Merchant', m=best('left'), v=f"{max(a['left'] for a in table):.0f} pts left on bench"),
                   dict(k='Waiver Wizard', m=best('wiz'), v=f"{max(a['wiz'] for a in table):.0f} pts from pickups"),
                   dict(k='Last place', m=table[-1]['m'])]
        if hi: awards.append(dict(k='Highest score', m=hi['m'], v=f"{hi['p']:.2f} in week {hi['wk']}"))
    fg = next((g for g in games if g['y'] == yi and g['wk'] == S['final'] and g['t'] == 'W' and champ in (g['a'], g['b'])), None)
    final_game = None
    if fg and champ:
        cp, op_ = (fg['ap'], fg['bp']) if fg['a'] == champ else (fg['bp'], fg['ap'])
        final_game = dict(cp=cp, op=op_, o=fg['b'] if fg['a'] == champ else fg['a'])
    cseed = next((a['seed'] for a in table if a['m'] == champ), None)
    season_out[yi] = dict(fg=final_game, cseed=cseed, table=table, champ=champ, runner=runner, awards=awards, reg=S['reg'], po=S['po'], unofficial=UNOFFICIAL.get(yi),
                          final=S['final'], complete=S['complete'], done=done, live=S['live'],
                          name={a['m']: a['name'] for a in table})

# ---------- careers ----------
careers = {}
for mid, m in M.items():
    rows = [r for r in tw if r['m'] == mid]
    reg = [r for r in rows if r['t'] == 'R']; po = [r for r in rows if r['t'] == 'W']
    a = agg(reg)
    ss = [season_out[y] for y in sorted(season_out) if any(x['m'] == mid or any(s_['m'] == mid for s_ in x.get('split', [])) for x in season_out[y]['table'])]
    a.update(seasons=len(ss), titles=[y for y in season_out if season_out[y]['champ'] == mid and y not in UNOFFICIAL],
             unofficial=[y for y in season_out if season_out[y]['champ'] == mid and y in UNOFFICIAL],
             finals=[y for y in season_out if season_out[y]['runner'] == mid],
             playoffs=sum(1 for s in ss if s['done'] or True for x in s['table'] if x['m'] == mid and x['seed'] and x['seed'] <= s['po'] and s['done']),
             pw=sum(r['res'] == 'W' for r in po), pl=sum(r['res'] == 'L' for r in po),
             lasts=sum(1 for s in ss if s['done'] and s['table'][-1]['m'] == mid),
             adds=sum(tx_by[y][mid]['adds'] for y in tx_by), trades=sum(tx_by[y][mid]['trades'] for y in tx_by),
             faab=sum(tx_by[y][mid]['faab'] for y in tx_by),
             wiz=r2(sum(v for (y, mm), v in pickup_pts.items() if mm == mid)),
             byseason=[dict(y=y, **{k: x[k] for k in ('w', 'l', 't', 'pf', 'seed', 'rank', 'luck', 'ap', 'eff', 'name')})
                       for y in sorted(season_out) for x in season_out[y]['table'] if x['m'] == mid])
    for (yi_, tid_), parts in SPLITS.items():
        if mid not in [mm for _, mm in parts]: continue
        mine_ = [r for r in reg if r['y'] == yi_]
        if not mine_: continue
        A_ = agg(mine_); wk_ = [r['wk'] for r in mine_]
        row_ = next((b for b in a['byseason'] if b['y'] == yi_), None)
        tname_ = next((x['name'] for x in season_out[yi_]['table'] if x.get('split')), '')
        upd = dict(w=A_['w'], l=A_['l'], t=A_['t'], pf=A_['pf'], luck=A_['luck'], ap=A_['ap'], eff=A_['eff'],
                   name=f"{tname_} (weeks {min(wk_)}–{max(wk_)})")
        if row_: row_.update(upd)
        else: a['byseason'].append(dict(y=yi_, seed=None, rank=None, **upd))
    a['byseason'].sort(key=lambda b: b['y'])
    # streaks
    seq = [r['res'] for r in sorted(reg, key=lambda r: (r['y'], r['wk']))]
    def streak(c):
        b = cur = 0
        for x in seq:
            cur = cur + 1 if x == c else 0; b = max(b, cur)
        return b
    a['wstreak'] = streak('W'); a['lstreak'] = streak('L')
    careers[mid] = a


for (yi_, _t), parts in SPLITS.items():
    for i, (w, mm) in enumerate(parts):
        if mm in careers:
            careers[mm].setdefault('partial', []).append(dict(y=yi_, a=max(w, 1), b=parts[i + 1][0] - 1 if i + 1 < len(parts) else None,
                                                              other=[p for _, p in parts if p != mm]))
# ---------- seasons with an asterisk ----------
# 2018 was recovered in full from the original league (1188913), but the league voted it never counts
# as a ring: collusion and cheating ran the year. Its games still count in records, careers and H2H.
LOST = []
# ---------- badges ----------
act = [mid for mid in careers if M[mid]['active']]
def top(key, n=1, rev=True, minss=1):
    pool = [m for m in act if careers[m]['seasons'] >= minss]
    return sorted(pool, key=lambda m: careers[m][key] if rev else -careers[m][key], reverse=True)[:n]
badges = defaultdict(list)
for m in act:
    c = careers[m]
    if len(c['titles']) >= 2: badges[m].append(('Dynasty', f"{len(c['titles'])} titles"))
    elif c['titles']: badges[m].append(('Ring', f"Champion {c['titles'][0]}"))
    if c['seasons'] == len(years): badges[m].append(('Iron Man', 'Every season since 2020'))
for m in top('luck'): badges[m].append(('Blessed', 'Luckiest manager all-time'))
for m in top('luck', rev=False): badges[m].append(('Cursed', 'Unluckiest manager all-time'))
for m in top('eff'): badges[m].append(('Lineup Surgeon', 'Best lineup efficiency all-time'))
for m in top('eff', rev=False): badges[m].append(('Bench Merchant', 'Worst lineup efficiency all-time'))
for m in top('ppg'): badges[m].append(('Point God', 'Best points per game all-time'))
for m in top('adds'): badges[m].append(('Waiver Addict', 'Most pickups all-time'))
for m in top('trades'): badges[m].append(('Trade Baron', 'Most trades all-time'))
for m in top('heart'): badges[m].append(('Heartbreak Kid', 'Most losses by under 5'))
for m in top('cw'): badges[m].append(('Coulda Woulda', 'Most losses the bench would have won'))
for m in top('wstreak'): badges[m].append(('Heater', f"{careers[m]['wstreak']}-game win streak"))
for m in act:
    c = careers[m]
    if c['seasons'] >= 3 and not c['titles'] and c['ap'] > 0.52: badges[m].append(('Paper Tiger', 'Strong all-play, no ring'))
    if c['lasts'] >= 2: badges[m].append(('Toilet Bowl Regular', f"{c['lasts']} last-place finishes"))

# ---------- head to head ----------
h2h = defaultdict(lambda: defaultdict(lambda: dict(w=0, l=0, t=0, pf=0.0, pa=0.0, pw=0, pl=0, last=None, big=None, seq=[])))
for g in sorted(games, key=lambda g: (g['y'], g['wk'])):
    if g['t'] == 'C': continue  # consolation games aren't part of anyone's record
    for me, op, mp_, op_p in ((g['a'], g['b'], g['ap'], g['bp']), (g['b'], g['a'], g['bp'], g['ap'])):
        d = h2h[me][op]
        res = 'W' if mp_ > op_p else 'L' if mp_ < op_p else 'T'
        if g['t'] == 'R': d[{'W': 'w', 'L': 'l', 'T': 't'}[res]] += 1
        elif g['t'] == 'W': d['pw' if res == 'W' else 'pl'] += 1
        d['pf'] += mp_; d['pa'] += op_p
        d['last'] = dict(y=g['y'], wk=g['wk'], p=mp_, op=op_p, t=g['t'])
        if res == 'W' and (d['big'] is None or mp_ - op_p > d['big']['m']): d['big'] = dict(y=g['y'], wk=g['wk'], m=r2(mp_ - op_p))
        d['seq'].append(res)
# "if they'd played every week": weekly score comparison in weeks both were in league
wkscore = defaultdict(dict)
for r in tw:
    if r['t'] == 'R' and not r['void']: wkscore[(r['y'], r['wk'])][r['m']] = r['p']
for me in list(h2h):
    for op in list(h2h[me]):
        d = h2h[me][op]; ew = el = 0
        for k, sc in wkscore.items():
            if me in sc and op in sc:
                if sc[me] > sc[op]: ew += 1
                elif sc[me] < sc[op]: el += 1
        d['ew'], d['el'] = ew, el
        d['pf'] = r2(d['pf']); d['pa'] = r2(d['pa'])
        s_ = d.pop('seq'); c = 0
        for x in reversed(s_):
            if x == s_[-1]: c += 1
            else: break
        d['streak'] = f"{s_[-1]}{c}"
        d['n'] = len(s_)

# ---------- records ----------
def tw_label(r): return dict(m=r['m'], o=r['o'], y=r['y'], wk=r['wk'], t=r['t'])
recs = []
def add(cat, title, rows, valfn, fmt='{:.2f}', n=5, desc=''):
    recs.append(dict(cat=cat, title=title, desc=desc, rows=[dict(v=fmt.format(valfn(r)), **r_) for r, r_ in rows[:n]]))
twc = [r for r in tw if not r['void'] and r.get('span', 1) == 1 and r['t'] != 'C']  # two-week playoff rounds aren't single games
add('Scoring', 'Highest team score', [(r, tw_label(r)) for r in sorted(twc, key=lambda r: -r['p'])], lambda r: r['p'])
add('Scoring', 'Lowest team score', [(r, tw_label(r)) for r in sorted(twc, key=lambda r: r['p'])], lambda r: r['p'])
gpairs = sorted([g for g in games if g['ap'] + g['bp'] > 0 and g['t'] != 'C' and g.get('span', 1) == 1], key=lambda g: -(g['ap'] + g['bp']))
recs.append(dict(cat='Scoring', title='Highest combined score', desc='', rows=[dict(v=f"{g['ap']+g['bp']:.2f}", m=g['a'], o=g['b'], y=g['y'], wk=g['wk'], t=g['t']) for g in gpairs[:5]]))
recs.append(dict(cat='Scoring', title='Lowest combined score', desc='', rows=[dict(v=f"{g['ap']+g['bp']:.2f}", m=g['a'], o=g['b'], y=g['y'], wk=g['wk'], t=g['t']) for g in gpairs[::-1][:5]]))
wins = [r for r in twc if r['res'] == 'W' and r['t'] != 'C']; losses = [r for r in twc if r['res'] == 'L' and r['t'] != 'C']
add('Margins & drama', 'Biggest blowout', [(r, tw_label(r)) for r in sorted(wins, key=lambda r: -(r['p'] - r['op']))], lambda r: r['p'] - r['op'], desc='Margin of victory')
add('Margins & drama', 'Closest game', [(r, tw_label(r)) for r in sorted(wins, key=lambda r: r['p'] - r['op'])], lambda r: r['p'] - r['op'], desc='Margin of victory')
add('Margins & drama', 'Most points in a loss', [(r, tw_label(r)) for r in sorted(losses, key=lambda r: -r['p'])], lambda r: r['p'], desc='Brutal')
add('Margins & drama', 'Fewest points in a win', [(r, tw_label(r)) for r in sorted(wins, key=lambda r: r['p'])], lambda r: r['p'], desc='Daylight robbery')
add('Lineups', 'Most points left on the bench', [(r, tw_label(r)) for r in sorted(twc, key=lambda r: -(r['opt'] - r['p']))], lambda r: r['opt'] - r['p'], desc='Best possible lineup minus actual')
add('Lineups', 'Worst start/sit call', [(r, dict(tw_label(r), note=f"Benched {pname(r['worst'][1])} ({r['worst'][2]:.1f}) for {pname(r['worst'][3])} ({r['worst'][4]:.1f})")) for r in sorted([r for r in tw if r['worst']], key=lambda r: -r['worst'][0])], lambda r: r['worst'][0], desc='Points lost on a single swap')
add('Lineups', 'Perfect lineups', [(r, tw_label(r)) for r in sorted([r for r in tw if r['opt'] - r['p'] < 0.01], key=lambda r: -r['p'])], lambda r: r['p'], desc='Best possible lineup, started exactly')
ps = sorted(pstarts, key=lambda x: -x[0])
recs.append(dict(cat='Players', title='Best single-player game', desc='Started', rows=[dict(v=f"{x[0]:.2f}", m=x[4], y=x[2], wk=x[3], note=pname(x[1])) for x in ps[:5]]))
bb = sorted(benchboom, key=lambda x: -x[0])
recs.append(dict(cat='Players', title='Biggest game on the bench', desc='Rode the pine', rows=[dict(v=f"{x[0]:.2f}", m=x[4], y=x[2], wk=x[3], note=pname(x[1])) for x in bb[:5]]))
recs.append(dict(cat='Players', title='Biggest FAAB bid', desc='Waiver budget spent on one player', rows=[dict(v=f"${b['bid']}", m=b['m'], y=b['y'], wk=b['wk'], note=b['p']) for b in sorted(biggest_bids, key=lambda b: -b['bid'])[:5]]))
srows = [(yi, a) for yi, s in season_out.items() if s['done'] or yi == int(CUR) for a in s['table']]
def sadd(title, key, rev=True, fmt='{:.2f}', desc='', done_only=True):
    pool = [(yi, a) for yi, a in srows if season_out[yi]['done'] or not done_only]
    pool.sort(key=lambda x: x[1][key], reverse=rev)
    recs.append(dict(cat='Seasons', title=title, desc=desc, rows=[dict(v=fmt.format(a[key]), m=a['m'], y=yi) for yi, a in pool[:5]]))
sadd('Most points in a season', 'pf', desc='Regular season')
sadd('Fewest points in a season', 'pf', rev=False, desc='Regular season')
sadd('Luckiest season', 'luck', fmt='{:+.1f}', desc='Wins above all-play expectation')
sadd('Most cursed season', 'luck', rev=False, fmt='{:+.1f}', desc='Wins below all-play expectation')
sadd('Most pickups in a season', 'adds', fmt='{:.0f}', desc='Free agent and waiver adds', done_only=False)
cs = sorted(act, key=lambda m: -careers[m]['wstreak'])
recs.append(dict(cat='Streaks', title='Longest win streak', desc='Regular season, all-time', rows=[dict(v=str(careers[m]['wstreak']), m=m) for m in sorted(careers, key=lambda m: -careers[m]['wstreak'])[:5]]))
recs.append(dict(cat='Streaks', title='Longest losing streak', desc='Regular season, all-time', rows=[dict(v=str(careers[m]['lstreak']), m=m) for m in sorted(careers, key=lambda m: -careers[m]['lstreak'])[:5]]))


# =================== SUPERLATIVES ===================
PO_ = lambda r: r['t'] == 'W'
def grow(title, cat, rows, desc=''):
    recs.append(dict(cat=cat, title=title, desc=desc, rows=rows[:5]))
po_rows = [r for r in twc if r['t'] == 'W']
grow('Highest playoff score', 'Playoffs', [dict(v=f"{r['p']:.2f}", **tw_label(r)) for r in sorted(po_rows, key=lambda r: -r['p'])])
champ_rows = [r for r in po_rows if r['wk'] == seasons[r['y']]['final']]
grow('Highest championship-game score', 'Playoffs', [dict(v=f"{r['p']:.2f}", **tw_label(r)) for r in sorted(champ_rows, key=lambda r: -r['p'])])
pw_ = [r for r in po_rows if r['res'] == 'W']
grow('Biggest playoff blowout', 'Playoffs', [dict(v=f"{r['p']-r['op']:.2f}", **tw_label(r)) for r in sorted(pw_, key=lambda r: -(r['p'] - r['op']))], 'Margin of victory')
grow('Closest playoff game', 'Playoffs', [dict(v=f"{r['p']-r['op']:.2f}", **tw_label(r)) for r in sorted(pw_, key=lambda r: r['p'] - r['op'])], 'Margin of victory')
grow('Most points by an eliminated team', 'Playoffs', [dict(v=f"{r['p']:.2f}", **tw_label(r)) for r in sorted([r for r in po_rows if r['res'] == 'L'], key=lambda r: -r['p'])], 'Lost a playoff game anyway')
seed_titles = sorted([(so['cseed'] or 0, y, so['champ']) for y, so in season_out.items() if so['champ'] and y not in UNOFFICIAL], reverse=True)
grow('Lowest seed to win it all', 'Playoffs', [dict(v=f"#{sd}", m=m, y=y) for sd, y, m in seed_titles])
for pos in ['QB', 'RB', 'WR', 'TE', 'K', 'D/ST']:
    best = sorted([x for x in pstarts if ppos(x[1]) == pos], key=lambda x: -x[0])
    grow(f'Best {pos} game', 'By position', [dict(v=f"{x[0]:.2f}", m=x[4], y=x[2], wk=x[3], note=pname(x[1])) for x in best], 'Started')
for pos in ['QB', 'RB', 'WR', 'TE']:
    best = sorted([x for x in benchboom if ppos(x[1]) == pos], key=lambda x: -x[0])
    grow(f'Best {pos} game on the bench', 'By position', [dict(v=f"{x[0]:.2f}", m=x[4], y=x[2], wk=x[3], note=pname(x[1])) for x in best], 'Points that counted for nothing')
done_rows = [(yi, a) for yi, so in season_out.items() if so['done'] for a in so['table']]
def wp(a): return (a['w'] + .5 * a['t']) / max(1, a['w'] + a['l'] + a['t'])
grow('Best regular-season record', 'Seasons', [dict(v=f"{a['w']}-{a['l']}" + (f"-{a['t']}" if a['t'] else ''), m=a['m'], y=y) for y, a in sorted(done_rows, key=lambda x: (-wp(x[1]), -x[1]['pf']))])
grow('Worst regular-season record', 'Seasons', [dict(v=f"{a['w']}-{a['l']}" + (f"-{a['t']}" if a['t'] else ''), m=a['m'], y=y) for y, a in sorted(done_rows, key=lambda x: (wp(x[1]), x[1]['pf']))])
grow('Most points against', 'Seasons', [dict(v=f"{a['pa']:.1f}", m=a['m'], y=y) for y, a in sorted(done_rows, key=lambda x: -x[1]['pa'])], 'Worst schedule luck')
grow('Best all-play season', 'Seasons', [dict(v=f"{a['apw']}-{a['apl']}", m=a['m'], y=y) for y, a in sorted(done_rows, key=lambda x: -x[1]['ap'])], 'Record if you played everyone every week')
grow('Most weekly high scores', 'Seasons', [dict(v=str(a['top']), m=a['m'], y=y) for y, a in sorted(done_rows, key=lambda x: -x[1]['top'])])
c150 = Counter((r['y'], r['m']) for r in twc if r['t'] == 'R' and r['p'] >= 150)
grow('Most 150-point games in a season', 'Seasons', [dict(v=str(n), m=m, y=y) for (y, m), n in c150.most_common(5)])
grow('Best lineup efficiency, season', 'Seasons', [dict(v=f"{a['eff']*100:.1f}%", m=a['m'], y=y) for y, a in sorted(done_rows, key=lambda x: -x[1]['eff'])])
grow('Worst lineup efficiency, season', 'Seasons', [dict(v=f"{a['eff']*100:.1f}%", m=a['m'], y=y) for y, a in sorted(done_rows, key=lambda x: x[1]['eff'])])
miss = [(y, a) for y, a in done_rows if a['seed'] and a['seed'] > season_out[y]['po']]
grow('Best team to miss the playoffs', 'Seasons', [dict(v=f"{a['w']}-{a['l']}, {a['pf']:.0f} pts", m=a['m'], y=y) for y, a in sorted(miss, key=lambda x: (-wp(x[1]), -x[1]['pf']))])
made = [(y, a) for y, a in done_rows if a['seed'] and a['seed'] <= season_out[y]['po']]
grow('Worst record to make the playoffs', 'Seasons', [dict(v=f"{a['w']}-{a['l']}", m=a['m'], y=y) for y, a in sorted(made, key=lambda x: (wp(x[1]), x[1]['pf']))])
act_c = {m: c for m, c in careers.items()}
def cgrow(title, key, fmt=str, desc='', minss=1, rev=True):
    pool = [(m, c) for m, c in act_c.items() if c['seasons'] >= minss]
    pool.sort(key=lambda x: key(x[1]), reverse=rev)
    grow(title, 'Careers', [dict(v=fmt(key(c)), m=m) for m, c in pool], desc)
cgrow('Most wins', lambda c: c['w'], desc='Regular season, 2020 on')
cgrow('Most titles', lambda c: len(c['titles']), desc='Official titles. The 2018 Dark Season title does not count')
cgrow('Most playoff appearances', lambda c: c['playoffs'])
cgrow('Most playoff wins', lambda c: c['pw'])
cgrow('Best win percentage', lambda c: c['w'] / max(1, c['w'] + c['l'] + c['t']), lambda v: f"{v*100:.1f}%", 'Minimum 3 seasons', 3)
cgrow('Most career points', lambda c: c['pf'], lambda v: f"{v:,.0f}")
cgrow('Best points per game', lambda c: c['ppg'], lambda v: f"{v:.1f}", 'Minimum 2 seasons', 2)
c150c = Counter(r['m'] for r in twc if r['p'] >= 150); c80 = Counter(r['m'] for r in twc if r['p'] < 80 and r['t'] != 'C')
grow('Most 150-point games', 'Careers', [dict(v=str(n), m=m) for m, n in c150c.most_common(5)])
grow('Most sub-80 games', 'Careers', [dict(v=str(n), m=m) for m, n in c80.most_common(5)], 'Ouch')
cgrow('Most last-place finishes', lambda c: c['lasts'])
cgrow('Most finals without a title', lambda c: len(c['finals']) if not c['titles'] else -1, desc='Bridesmaid award')
def drought(m):
    best = cur = 0
    for b in careers[m]['byseason']:
        so = season_out[b['y']]
        if not so['done']: continue
        cur = 0 if (b['seed'] and b['seed'] <= so['po']) else cur + 1; best = max(best, cur)
    return best
grow('Longest playoff drought', 'Careers', [dict(v=f"{d} seasons", m=m) for m, d in sorted(((m, drought(m)) for m in careers), key=lambda x: -x[1])[:5]], 'Consecutive seasons in the league without a playoff spot')
# player superlatives
pseason = defaultdict(float)
for x in pstarts: pseason[(x[2], x[4], x[1])] += x[0]
grow('Most points by one player for one team, season', 'Players', [dict(v=f"{v:.1f}", m=m, y=y, note=pname(p)) for (y, m, p), v in sorted(pseason.items(), key=lambda kv: -kv[1])])
pstarts_by = Counter((x[4], x[1]) for x in pstarts)
grow('Most starts by one player for one manager', 'Players', [dict(v=str(n), m=m, note=pname(p)) for (m, p), n in pstarts_by.most_common(5)], 'Ride or die')
pteams = defaultdict(set)
for x in pstarts: pteams[x[1]].add(x[4])
grow('Most different managers', 'Players', [dict(v=str(len(v)), note=pname(p), m=max(v, key=lambda mm: pstarts_by[(mm, p)])) for p, v in sorted(pteams.items(), key=lambda kv: -len(kv[1]))[:5]], 'League journeymen: how many managers have started him (shown with who started him most)')
allpicks = [dict(r, y=y) for y, d in drafts.items() if not d['partial'] for r in d['steals'] + d['busts']]
dpicks = []
for y, d in drafts.items():
    if d['partial']: continue
for y in years:
    yi = int(y)
    if yi not in drafts or drafts[yi]['partial']: continue
    tid2m = seasons[yi]['tid2m']
    rows = [dict(ov=p[0], rd=p[1], m=own(yi, p[3], 0, tid2m), n=pname(p[4]), pts=season_pts.get((yi, p[4]), 0), y=yi) for p in RAW[y]['draft']]
    order = sorted(rows, key=lambda r: -r['pts'])
    for i, r in enumerate(order): r['val'] = r['ov'] - (i + 1)
    dpicks += rows
grow('Best draft pick ever', 'Players', [dict(v=f"+{r['val']}", m=r['m'], y=r['y'], note=f"{r['n']}, round {r['rd']} (pick {r['ov']}), {r['pts']:.0f} pts") for r in sorted(dpicks, key=lambda r: -r['val'])], 'Picks outperformed their draft slot by this many spots')
grow('Worst first-round pick ever', 'Players', [dict(v=f"{r['pts']:.0f} pts", m=r['m'], y=r['y'], note=f"{r['n']}, pick {r['ov']}") for r in sorted([r for r in dpicks if r['rd'] == 1], key=lambda r: r['pts'])], 'Regular-season points')
# order categories
CAT_ORDER = ['Scoring', 'Margins & drama', 'Playoffs', 'Seasons', 'Careers', 'By position', 'Players', 'Lineups', 'Streaks']
recs.sort(key=lambda r: CAT_ORDER.index(r['cat']) if r['cat'] in CAT_ORDER else 99)
# record holders
held = Counter(r['rows'][0]['m'] for r in recs if r['rows'] and r['rows'][0].get('m'))
for m in careers: careers[m]['records'] = held.get(m, 0)
# personal records
for m, c in careers.items():
    mine = [r for r in twc if r['m'] == m]
    if not mine: continue
    b = max(mine, key=lambda r: r['p']); w = min([r for r in mine if r['t'] != 'C'] or mine, key=lambda r: r['p'])
    wins = [r for r in mine if r['res'] == 'W']; ls = [r for r in mine if r['res'] == 'L']
    c['pr'] = dict(best=dict(p=b['p'], y=b['y'], wk=b['wk'], o=b['o']), worst=dict(p=w['p'], y=w['y'], wk=w['wk'], o=w['o']),
                   bigwin=(lambda r: dict(d=r2(r['p'] - r['op']), y=r['y'], wk=r['wk'], o=r['o']))(max(wins, key=lambda r: r['p'] - r['op'])) if wins else None,
                   badloss=(lambda r: dict(d=r2(r['op'] - r['p']), y=r['y'], wk=r['wk'], o=r['o']))(max(ls, key=lambda r: r['op'] - r['p'])) if ls else None)

# ---------- current season ----------
yi = int(CUR); S = seasons[yi]; SO = season_out[yi]
cur_rows = [r for r in tw if r['y'] == yi and r['t'] == 'R']
weeks_done = S['complete']
# weekly scores grid
grid = {m: [None] * S['reg'] for m in SO['name']}
for r in cur_rows: grid[r['m']][r['wk'] - 1] = r['p']
# schedule swap
opp = defaultdict(dict)
for r in cur_rows: opp[r['m']][r['wk']] = r['o']
swap = {}
for a in SO['name']:
    swap[a] = {}
    for b in SO['name']:
        w = l = 0
        for wk in range(1, weeks_done + 1):
            o = opp[b].get(wk)
            if o is None: continue
            if o == a: o = b
            pa_, po_ = grid[a][wk - 1], grid[o][wk - 1]
            if pa_ is None or po_ is None: continue
            if pa_ > po_: w += 1
            elif pa_ < po_: l += 1
        swap[a][b] = [w, l]
# team strength model
model = {}
lg = [r['p'] for r in cur_rows]; lg_mean = st.mean(lg); lg_sd = st.pstdev(lg)
for m in SO['name']:
    ps_ = [r['p'] for r in sorted(cur_rows, key=lambda r: r['wk']) if r['m'] == m]
    mean = 0.65 * st.mean(ps_) + 0.35 * st.mean(ps_[-4:])
    mean = 0.85 * mean + 0.15 * lg_mean
    sd = max(14.0, 0.5 * st.pstdev(ps_) + 0.5 * lg_sd)
    model[m] = dict(mu=round(mean, 2), sd=round(sd, 2))
# remaining schedule + live week
remaining = []
live = []
def livebox_for(wk, tid):
    L = S['lu'].get((wk, tid))
    if not L: return None
    starters = [e for e in L['ents'] if e[0] not in (20, 21)]
    played = [e for e in starters if e[2]]
    rem = sum((e[3] or 0) for e in starters if not e[2])
    return dict(p=r2(sum((e[2] or 0) for e in starters)), rem=r2(rem), left=len(starters) - len(played),
                ents=[[SLOT.get(e[0], '?'), pname(e[1]), ppos(e[1]), PRO.get(players.get(e[1], [0, 0, 0])[2], ''), e[2], e[3]] for e in L['ents']])
for g in S['sched']:
    if g['wk'] <= weeks_done or g['a'] is None: continue
    if g['wk'] > S['reg'] and g['wk'] != S['live']: continue
    hm, am = S['tid2m'][g['h']], S['tid2m'][g['a']]
    item = dict(wk=g['wk'], a=hm, b=am)
    if g['wk'] == S['live']:
        def livebox(tid):
            L = S['lu'].get((g['wk'], tid))
            if not L: return None
            starters = [e for e in L['ents'] if e[0] not in (20, 21)]
            played = [e for e in starters if e[2]]
            rem = sum((e[3] or 0) for e in starters if not e[2])
            return dict(p=r2(sum((e[2] or 0) for e in starters)), rem=r2(rem), left=len(starters) - len(played),
                        ents=[[SLOT.get(e[0], '?'), pname(e[1]), ppos(e[1]), PRO.get(players.get(e[1], [0, 0, 0])[2], ''), e[2], e[3]] for e in L['ents']])
        item['la'] = livebox(g['h']); item['lb'] = livebox(g['a'])
        live.append(item)
    if g['wk'] <= S['reg']: remaining.append(item)
# power rankings
power = []
for a in SO['table']:
    m = a['m']; ps_ = [r['p'] for r in sorted(cur_rows, key=lambda r: r['wk']) if r['m'] == m]
    form = st.mean(ps_[-3:])
    power.append(dict(m=m, rec=a['w'] / max(1, a['w'] + a['l']), ap=a['ap'], ppg=a['ppg'], form=form))
def norm(vals):
    lo, hi = min(vals), max(vals)
    return [50 if hi == lo else (v - lo) / (hi - lo) * 100 for v in vals]
for key in ('rec', 'ap', 'ppg', 'form'):
    for p_, v in zip(power, norm([p_[key] for p_ in power])): p_[key + 'S'] = round(v)
for p_ in power:
    p_['score'] = round(0.25 * p_['recS'] + 0.30 * p_['apS'] + 0.25 * p_['ppgS'] + 0.20 * p_['formS'], 1)
power.sort(key=lambda p_: -p_['score'])
# previous week's power (for movement)
prev_rows = [r for r in cur_rows if r['wk'] < weeks_done]
# weekly ledger
ledger = []
for wk in range(1, weeks_done + 1):
    rows = [r for r in cur_rows if r['wk'] == wk]
    if not rows: continue
    hi_ = max(rows, key=lambda r: r['p']); lo_ = min(rows, key=lambda r: r['p'])
    wn = [r for r in rows if r['res'] == 'W']
    blow = max(wn, key=lambda r: r['p'] - r['op']); close = min(wn, key=lambda r: r['p'] - r['op'])
    bad = [r for r in rows if r['res'] == 'L' and r['rank'] <= 3]
    rob = [r for r in rows if r['res'] == 'W' and r['rank'] >= len(rows) - 2]
    worst = max([r for r in rows if r['worst']], key=lambda r: r['worst'][0], default=None)
    lft = max(rows, key=lambda r: r['opt'] - r['p'])
    mvp = max([x for x in pstarts if x[2] == yi and x[3] == wk], key=lambda x: x[0], default=None)
    ledger.append(dict(wk=wk, hi=dict(m=hi_['m'], p=hi_['p']), lo=dict(m=lo_['m'], p=lo_['p']),
                       blow=dict(m=blow['m'], o=blow['o'], d=r2(blow['p'] - blow['op'])),
                       close=dict(m=close['m'], o=close['o'], d=r2(close['p'] - close['op'])),
                       bad=[dict(m=r['m'], p=r['p'], rank=r['rank']) for r in bad],
                       rob=[dict(m=r['m'], p=r['p'], rank=r['rank']) for r in rob],
                       worst=dict(m=worst['m'], d=worst['worst'][0], ben=pname(worst['worst'][1]), bp=worst['worst'][2], st=pname(worst['worst'][3]), sp=worst['worst'][4]) if worst else None,
                       left=dict(m=lft['m'], d=r2(lft['opt'] - lft['p'])),
                       mvp=dict(m=mvp[4], n=pname(mvp[1]), p=mvp[0]) if mvp else None,
                       games=[dict(a=g['a'], b=g['b'], ap=g['ap'], bp=g['bp']) for g in games if g['y'] == yi and g['wk'] == wk]))
# hall of shame (current season + all-time)
shame = []
cs_rows = [r for r in tw if r['y'] == yi]
for r in cs_rows:
    for z in r['zeros']:
        shame.append(dict(k='Started a zero', m=r['m'], y=yi, wk=r['wk'], note=f"{pname(z)} put up 0.0 in the lineup"))
current = dict(season=yi, week=weeks_done, live=S['live'], reg=S['reg'], po=S['po'], grid=grid, swap=swap,
               model=model, remaining=remaining, livegames=live, power=power, ledger=ledger,
               shame=shame[-40:], lgmean=round(lg_mean, 2))


# ---------- current rosters + player form (for trade machine) ----------
pl_scores = defaultdict(list)
for (sp, tid), L in S['lu'].items():
    if sp > weeks_done: continue
    for e in L['ents']:
        if e[2] is not None: pl_scores[e[1]].append((sp, e[2]))
rosters = {}
for tid, m in S['tid2m'].items():
    L = S['lu'].get((S['live'] or weeks_done, tid)) or S['lu'].get((weeks_done, tid))
    if not L: continue
    rows = []
    for e in L['ents']:
        sc = [p for _, p in sorted(pl_scores.get(e[1], []))]
        rows.append(dict(id=e[1], n=pname(e[1]), pos=ppos(e[1]), tm=PRO.get(players.get(e[1], [0, 0, 0])[2], ''),
                         slot=SLOT.get(e[0], '?'), gp=len(sc), ppg=r2(st.mean(sc)) if sc else 0,
                         l3=r2(st.mean(sc[-3:])) if sc else 0, proj=e[3] or 0, inj=e[4] or ''))
    rosters[m] = sorted(rows, key=lambda r: ('QB RB WR TE D/ST K'.split().index(r['pos']) if r['pos'] in 'QB RB WR TE D/ST K'.split() else 9, -r['ppg']))
current['rosters'] = rosters
current['slots'] = S['slots']


# =================== NEW STATS ===================
import random
random.seed(7)
# ---- title equity: replay each finished season 3000 times with random schedules, actual weekly scores ----
equity = defaultdict(float); eq_season = {}
for yi, S in seasons.items():
    if S['complete'] < S['final']: continue
    tids = list(S['tid2m']); reg = S['reg']
    sc = {t: [S['lu'].get((w, t), {}).get('act') for w in range(1, S['final'] + 1)] for t in tids}
    for t in tids:
        vals = [v for v in sc[t][:reg] if v]; mu = sum(vals) / len(vals)
        sc[t] = [v if v else mu for v in sc[t]]
    pf = {t: sum(sc[t][:reg]) for t in tids}
    titles = Counter(); N = 3000
    for _ in range(N):
        W = Counter()
        for w in range(reg):
            order = tids[:]; random.shuffle(order)
            for a, b in zip(order[::2], order[1::2]):
                W[a if sc[a][w] > sc[b][w] else b] += 1
        seeds = sorted(tids, key=lambda t: (-W[t], -pf[t]))[:S['po']]
        def play(a, b, wk): return a if sc[a][wk - 1] >= sc[b][wk - 1] else b
        r1 = reg + 1
        if S['po'] == 7:
            w45 = play(seeds[3], seeds[4], r1); w36 = play(seeds[2], seeds[5], r1); w27 = play(seeds[1], seeds[6], r1)
            s1 = play(seeds[0], w45, r1 + 1); s2 = play(w27, w36, r1 + 1)
            titles[play(s1, s2, r1 + 2)] += 1
    eq_season[yi] = {S['tid2m'][t]: round(titles[t] / N, 3) for t in tids}
    for t in tids: equity[S['tid2m'][t]] += titles[t] / N
equity_out = sorted([dict(m=m, exp=round(v, 2), act=len([y for y in careers[m]['titles'] if y >= int(years[0])]),
                          best=max(((y, eq_season[y].get(m, 0)) for y in eq_season), key=lambda x: x[1]))
                     for m, v in equity.items()], key=lambda r: -(r['act'] - r['exp']))

# ---- nemesis / favorite victim ----
rivals = {}
for m, opp in h2h.items():
    rows = [(o, d['w'] + d['pw'], d['l'] + d['pl'], d['w'] + d['l'] + d['t'] + d['pw'] + d['pl']) for o, d in opp.items()]
    rows = [r for r in rows if r[3] >= 3]
    if not rows: continue
    # (wins+2)/(games+4) so a 2-0 sample doesn't beat a 10-3 history. A nemesis needs a losing record
    # against you and a victim a winning one, so one-season managers don't get the same person twice.
    sc = lambda r: (r[1] + 2) / (r[1] + r[2] + 4)
    lose = [r for r in rows if r[2] > r[1]]; win = [r for r in rows if r[1] > r[2]]
    out_ = {}
    if lose: n_ = min(lose, key=lambda r: (sc(r), -r[3])); out_['nem'] = dict(o=n_[0], w=n_[1], l=n_[2])
    if win: v_ = max(win, key=lambda r: (sc(r), r[3])); out_['vic'] = dict(o=v_[0], w=v_[1], l=v_[2])
    if out_: rivals[m] = out_

# ---- boom / bust, clutch gene, rent free ----
season_mean = defaultdict(list)
for r in tw:
    if r['t'] == 'R' and not r['void']: season_mean[(r['y'], r['m'])].append(r['p'])
season_hi = {k: max(v) for k, v in season_mean.items()}
season_mean = {k: sum(v) / len(v) for k, v in season_mean.items()}
style = {}
for m in careers:
    reg = [r['p'] for r in tw if r['m'] == m and r['t'] == 'R' and not r['void']]
    po = [r['p'] for r in tw if r['m'] == m and r['t'] == 'W']
    if len(reg) < 5: continue
    mu = st.mean(reg); sd = st.pstdev(reg)
    rf = [r for r in tw if r['m'] == m and r['t'] == 'R' and not r['void'] and (r['y'], r['o']) in season_mean]
    over = st.mean([r['op'] - season_mean[(r['y'], r['o'])] for r in rf]) if rf else 0
    career_days = sum(1 for r in rf if abs(r['op'] - season_hi[(r['y'], r['o'])]) < 0.001)
    booms = sum(1 for x in reg if x >= mu + 25); busts = sum(1 for x in reg if x <= mu - 25)
    style[m] = dict(mu=r2(mu), sd=r2(sd), cv=round(sd / mu, 3), booms=booms, busts=busts,
                    po_ppg=r2(st.mean(po)) if len(po) >= 2 else None, po_n=len(po),
                    clutch=r2(st.mean(po) - mu) if len(po) >= 2 else None,
                    rent=r2(over), careerdays=career_days, games=len(reg))

# ---- player-level: drops, revenge, liars, ride or die, snipes ----
starts = defaultdict(lambda: defaultdict(lambda: [0, 0.0]))   # m -> pid -> [starts, pts]
liars = defaultdict(lambda: [0, 0.0, 0.0])                      # pid -> [starts, act, proj]
started_for = defaultdict(list)                                 # (y, pid) -> [(wk, tid, pts)]
for yi, S in seasons.items():
    for (sp, tid), L in S['lu'].items():
        if sp > S['complete']: continue
        m = S['tid2m'][tid]
        for e in L['ents']:
            if e[0] in (20, 21) or e[2] is None: continue
            starts[m][e[1]][0] += 1; starts[m][e[1]][1] += e[2]
            started_for[(yi, e[1])].append((sp, tid, e[2]))
            if e[3]: liars[e[1]][0] += 1; liars[e[1]][1] += e[2]; liars[e[1]][2] += e[3]
ride = {m: [dict(n=pname(p), pos=ppos(p), starts=v[0], pts=r2(v[1])) for p, v in sorted(d.items(), key=lambda kv: -kv[1][0])[:3]] for m, d in starts.items()}
lr = [(p, v) for p, v in liars.items() if v[0] >= 12]
liar_out = dict(over=[dict(n=pname(p), pos=ppos(p), starts=v[0], diff=r2((v[1] - v[2]) / v[0])) for p, v in sorted(lr, key=lambda x: (x[1][1] - x[1][2]) / x[1][0])[:8]],
                under=[dict(n=pname(p), pos=ppos(p), starts=v[0], diff=r2((v[1] - v[2]) / v[0])) for p, v in sorted(lr, key=lambda x: -(x[1][1] - x[1][2]) / x[1][0])[:8]])
# opponent lookup per (y, wk, m) -> opponent m
oppof = {(r['y'], r['wk'], r['m']): r['o'] for r in tw}
leaves = []   # (y, sp, pid, from_m, how)
pickups_ev = []
for y in years:
    yi = int(y); tid2m = seasons[yi]['tid2m']
    for x in RAW[y]['tx']:
        _id, typ, sp, tid, ts, bid, items = x
        if typ in ('FREEAGENT', 'WAIVER'):
            for i in items:
                if i[0] == 'DROP' and i[2] in tid2m: leaves.append((yi, sp, i[1], own(yi, i[2], sp, tid2m), 'dropped'))
                if i[0] == 'ADD' and i[3] in tid2m: pickups_ev.append((yi, sp, i[1], own(yi, i[3], sp, tid2m), bid if typ == 'WAIVER' else 0, i[3]))
for tr in trades:
    pass
gotaway = []; revenge = []
seen_ga = set()
for yi, sp, pid, frm, how in leaves:
    if (yi, pid, frm) in seen_ga: continue
    seen_ga.add((yi, pid, frm))
    later = [(wk, tid, pts) for wk, tid, pts in started_for.get((yi, pid), []) if wk > sp and seasons[yi]['tid2m'][tid] != frm]
    if not later: continue
    tot = sum(p for _, _, p in later)
    owners = Counter(seasons[yi]['tid2m'][t] for _, t, _ in later).most_common(1)[0][0]
    gotaway.append(dict(y=yi, wk=sp, m=frm, n=pname(pid), pos=ppos(pid), to=owners, pts=r2(tot), g=len(later)))
    for wk, tid, pts in later:
        if oppof.get((yi, wk, seasons[yi]['tid2m'][tid])) == frm:
            revenge.append(dict(y=yi, wk=wk, n=pname(pid), pos=ppos(pid), m=seasons[yi]['tid2m'][tid], o=frm, pts=r2(pts)))
gotaway.sort(key=lambda r: -r['pts']); revenge.sort(key=lambda r: -r['pts'])
gotaway_by = defaultdict(list)
for g_ in gotaway:
    if len(gotaway_by[g_['m']]) < 3: gotaway_by[g_['m']].append(g_)
snipes = []
seen_pk = set()
for yi, sp, pid, m, bid, tid in pickups_ev:
    if (yi, pid, m) in seen_pk: continue
    seen_pk.add((yi, pid, m))
    pts = sum(p for wk, t, p in started_for.get((yi, pid), []) if wk >= sp and t == tid)
    if pts > 0: snipes.append(dict(y=yi, wk=sp, m=m, n=pname(pid), pos=ppos(pid), bid=bid, pts=r2(pts)))
snipes.sort(key=lambda r: -r['pts'])
snipes_by = defaultdict(list)
for x in snipes:
    if len(snipes_by[x['m']]) < 3: snipes_by[x['m']].append(x)

# ---- champion draft slot ----
for yi in season_out:
    so = season_out[yi]
    if not so['champ']: continue
    tid = next((t for t, mm in seasons[yi]['tid2m'].items() if mm == so['champ']), None)
    first = next((p for p in RAW[str(yi)]['draft'] if p[1] == 1 and p[3] == tid), None)
    so['cslot'] = first[2] if first else None

# ---- timeline & remembrance ----
timeline = [dict(y=L_['y'], name='Wadobakens', champ=L_['champ'], lost=True, title=L_['title'], new=[], back=[], gone=[]) for L_ in LOST]
prev = set(); ever = set()
for y in years:
    yi = int(y); now = set(seasons[yi]['tid2m'].values())
    timeline.append(dict(y=yi, name=RAW[y]['name'].strip().title() if RAW[y]['name'].isupper() else RAW[y]['name'].strip(),
                         champ=season_out[yi]['champ'], unofficial=UNOFFICIAL.get(yi), new=sorted(now - ever),
                         fixes=[f"Week {x['wk']}: a {r2(x['espn'] - x['real']):+.2f} commissioner score adjustment for {M[x['m']]['name'] if x['m'] in M else x['m']} doesn't count here. Scored on real points ({x['real']:.2f})." for x in adjusted if x['y'] == yi and yi not in UNOFFICIAL], back=sorted((now & ever) - prev),
                         gone=sorted(prev - now) if prev else []))
    ever |= now; prev = now
remember = []
allhi = {}
for r in tw:
    if not r['void'] and r['p'] > allhi.get(r['m'], (0,))[0]: allhi[r['m']] = (r['p'], r['y'], r['wk'])
for m, c in careers.items():
    mm = M[m]
    names = [dict(y=b['y'], n=b['name']) for b in c['byseason']]
    best = min(c['byseason'], key=lambda b: (b['rank'] or 99, -(b['w'])))
    lines = []
    if c['titles']: lines.append(f"Champion {', '.join(map(str, c['titles']))}")
    if c['finals']: lines.append(f"Runner-up {', '.join(map(str, c['finals']))}")
    lines.append(f"Best season: {best['y']}, {best['w']}-{best['l']}" + (f", finished #{best['rank']}" if best['rank'] else ''))
    if m in allhi: lines.append(f"Career high: {allhi[m][0]:.2f} in {allhi[m][1]} week {allhi[m][2]}")
    if c['wstreak'] >= 4: lines.append(f"Longest win streak: {c['wstreak']}")
    remember.append(dict(m=m, seasons=mm['seasons'], first=min(mm['seasons']), last=max(mm['seasons']), active=mm['active'],
                         names=names, lines=lines, w=c['w'], l=c['l'], t=c['t']))
remember.sort(key=lambda r: (r['first'], -len(r['seasons'])))
weird = dict(equity=equity_out, eqs=eq_season, rivals=rivals, style=style, ride=ride, liars=liar_out,
             gotaway=gotaway[:12], gotaway_by=gotaway_by, revenge=revenge[:12], snipes=snipes[:12], snipes_by=snipes_by)


# =================== WHAT-IF, WRAPPED, PLAYERS, FAAB ===================
whatif = {}
for yi, S in seasons.items():
    rows = [r for r in tw if r['y'] == yi and r['t'] == 'R' and not r['void']]
    if not rows: continue
    W = defaultdict(lambda: [0, 0, 0, 0, 0, 0])  # actual w,l ; all-perfect w,l ; me-only w,l
    flips = defaultdict(list)
    for r in rows:
        a = W[r['m']]
        a[0 if r['res'] == 'W' else 1] += r['res'] != 'T'
        a[2 if r['opt'] > r['oopt'] else 3] += 1
        a[4 if r['opt'] > r['op'] else 5] += 1
        if r['res'] == 'L' and r['opt'] > r['op']:
            flips[r['m']].append(dict(wk=r['wk'], o=r['o'], p=r['p'], opt=r['opt'], op=r['op']))
    whatif[yi] = dict(rec={m: v for m, v in W.items()}, flips=flips)
wrapped = {}
for yi, S in seasons.items():
    so = season_out[yi]
    for a in so['table']:
        m = a['m']
        mine = [r for r in tw if r['y'] == yi and r['m'] == m and not r['void']]
        if not mine: continue
        tid = next(t for t, mm in S['tid2m'].items() if mm == m)
        ptot = defaultdict(float)
        for (sp, t), L in S['lu'].items():
            if t != tid or sp > S['complete']: continue
            for e in L['ents']:
                if e[0] not in (20, 21) and e[2]: ptot[e[1]] += e[2]
        mvp = max(ptot.items(), key=lambda kv: kv[1]) if ptot else None
        hi = max(mine, key=lambda r: r['p']); lo = min(mine, key=lambda r: r['p'])
        worst = max([r for r in mine if r['worst']], key=lambda r: r['worst'][0], default=None)
        beat = Counter(r['o'] for r in mine if r['res'] == 'L')
        pfr = 1 + sum(1 for b in so['table'] if b['pf'] > a['pf'])
        pk = next((x for x in snipes if x['y'] == yi and x['m'] == m), None)
        wrapped.setdefault(yi, {})[m] = dict(
            team=a['name'], w=a['w'], l=a['l'], t=a['t'], seed=a['seed'], rank=a['rank'], pf=a['pf'], pfr=pfr, luck=a['luck'],
            apw=a['apw'], apl=a['apl'], eff=a['eff'], left=a['left'], adds=a['adds'], faab=a['faab'],
            mvp=dict(n=pname(mvp[0]), pos=ppos(mvp[0]), pts=r2(mvp[1])) if mvp else None,
            hi=dict(p=hi['p'], wk=hi['wk'], o=hi['o']), lo=dict(p=lo['p'], wk=lo['wk'], o=lo['o']),
            worst=dict(d=worst['worst'][0], ben=pname(worst['worst'][1]), st=pname(worst['worst'][3]), wk=worst['wk']) if worst else None,
            bully=beat.most_common(1)[0] if beat else None, pick=pk, eq=eq_season.get(yi, {}).get(m),
            champ=so['champ'] == m, done=so['done'])
# player pages
P = {}
def pent(pid):
    if pid not in P:
        P[pid] = dict(n=pname(pid), pos=ppos(pid), st={}, dr=[], drop=[], best=None, tot=0.0, gs=0)
    return P[pid]
for x in pstarts:
    pts, pid, yi, wk, m, ispo = x
    e = pent(pid); s_ = e['st'].setdefault(m, [0, 0.0]); s_[0] += 1; s_[1] = r2(s_[1] + pts)
    e['tot'] += pts; e['gs'] += 1
    if not e['best'] or pts > e['best'][0]: e['best'] = [pts, yi, wk, m]
for y in years:
    yi = int(y); tid2m = seasons[yi]['tid2m']
    for p in RAW[y]['draft']:
        pent(p[4])['dr'].append([yi, p[1], p[0], own(yi, p[3], 0, tid2m)])
for yi, sp, pid, frm, how in leaves:
    if pid in P: P[pid]['drop'].append([yi, sp, frm])
players_out = {str(k): dict(v, tot=r2(v['tot'])) for k, v in P.items() if v['gs'] or v['dr']}
json.dump(players_out, open('data/players.json', 'w'), separators=(',', ':'))
# FAAB (current season, from ESPN team counters)
faab = {}
for t in RAW[CUR]['teams']:
    m = seasons[int(CUR)]['tid2m'][t['id']]
    bids = tx_by[int(CUR)][m]['faab']; net = t['acq']['acquisitionBudgetSpent']
    budget = RAW[CUR]['settings'].get('budget') or 1000
    faab[m] = dict(spent=net, bids=bids, adj=bids - net, left=budget - net, adds=t['acq']['acquisitions'], drops=t['acq']['drops'], trades=t['acq']['trades'])
cur_bids = sorted([b for b in biggest_bids if b['y'] == int(CUR)], key=lambda b: -b['bid'])[:10]


# =================== FRAUD WATCH + RIVALRY WEEK ===================
fraud = []
prank = {p_['m']: i + 1 for i, p_ in enumerate(current['power'])}
srank = {a['m']: i + 1 for i, a in enumerate(sorted(SO['table'], key=lambda a: (-(a['w'] + a['t'] / 2), -a['pf'])))}
for a in SO['table']:
    score = a['luck'] + (prank[a['m']] - srank[a['m']]) / 3
    if a['w'] > a['l'] and score > 1:
        fraud.append(dict(m=a['m'], score=round(score, 2), luck=a['luck'], seed=srank[a['m']], power=prank[a['m']], ap=a['ap']))
fraud.sort(key=lambda x: -x['score'])
actives = [m for m in SO['name']]
def heat(a, b):
    d = h2h.get(a, {}).get(b)
    if not d or d['n'] == 0: return 0, {}
    w, l = d['w'] + d['pw'], d['l'] + d['pl']
    close = 1 - abs(w - l) / max(1, w + l)
    margins = [abs(g['ap'] - g['bp']) for g in games if {g['a'], g['b']} == {a, b}]
    avgm = sum(margins) / len(margins)
    po = d['pw'] + d['pl']
    score = d['n'] * 0.6 + close * 6 + po * 2.5 + max(0, 30 - avgm) / 6
    return score, dict(n=d['n'], w=w, l=l, po=po, avgm=r2(avgm))
pairs = {}
for i, a in enumerate(actives):
    for b in actives[i + 1:]:
        pairs[(a, b)] = heat(a, b)
from functools import lru_cache
idx = {m: i for i, m in enumerate(actives)}
@lru_cache(None)
def best(mask):
    if mask == (1 << len(actives)) - 1: return 0.0, ()
    i = next(k for k in range(len(actives)) if not mask >> k & 1)
    top = (-1, ())
    for j in range(i + 1, len(actives)):
        if mask >> j & 1: continue
        a, b = actives[i], actives[j]
        sc = (pairs.get((a, b)) or pairs.get((b, a)))[0]
        rest = best(mask | 1 << i | 1 << j)
        if sc + rest[0] > top[0]: top = (sc + rest[0], ((a, b),) + rest[1])
    return top
rw = []
for a, b in best(0)[1]:
    sc, info = pairs.get((a, b)) or pairs.get((b, a))
    rw.append(dict(a=a, b=b, heat=round(sc, 1), **info))
rw.sort(key=lambda r: -r['heat'])
weird['fraud'] = fraud
weird['rivalry'] = rw


# =================== ACTIVITY FEED ===================
def pinfo(pid):
    v = players.get(pid)
    return [pname(pid), ppos(pid), PRO.get(v[2], '') if v else '']
feed = []
for y in years:
    yi = int(y); tid2m = seasons[yi]['tid2m']
    for x in RAW[y]['tx']:
        _id, typ, sp, tid, ts, bid, items = x
        if typ not in ('FREEAGENT', 'WAIVER'): continue
        m = own(yi, tid, sp, tid2m)
        if not m: continue
        adds = [pinfo(i[1]) for i in items if i[0] == 'ADD']
        drops = [pinfo(i[1]) for i in items if i[0] == 'DROP']
        if not adds and not drops: continue
        feed.append([ts, yi, sp, 'W' if typ == 'WAIVER' else 'F', m, adds, drops, bid if typ == 'WAIVER' else 0])
for t in trades:
    feed.append([t['ts'], t['y'], t['wk'], 'T', t['a'], [[p['n'], p['pos'], ''] for p in t['ga']], [[p['n'], p['pos'], ''] for p in t['gb']], 0, t['b']])
feed.sort(key=lambda r: -(r[0] or 0))
json.dump(feed, open('data/activity.json', 'w'), separators=(',', ':'))

# =================== WEEKLY ROSTERS (profile Roster tab) ===================
# One file per season, loaded on demand: every team's lineup every week, keyed by who ran the team that week.
import os
os.makedirs('data/rosters', exist_ok=True)
res_by = {(r['y'], r['wk'], r['m']): r for r in tw}
for y in years:
    yi = int(y); S = seasons[yi]; t2m = S['tid2m']; s_ = RAW[y]['settings']
    sp2mp = {sp: int(k) for k, v in s_['mp'].items() for sp in v}
    P_, W_ = {}, {}
    for sp in sorted(int(k) for k in RAW[y]['lu']):
        for tid, ents in RAW[y]['lu'][str(sp)].items():
            tid = int(tid); m = own(yi, tid, sp, t2m)
            if not m: continue
            for e_ in ents:
                if e_[1] not in P_:
                    v = players.get(e_[1]) or [pname(e_[1]), 0, 0]
                    P_[e_[1]] = [v[0] or pname(e_[1]), POS.get(v[1], '?'), PRO.get(v[2], '') if yi == int(CUR) else '']
            r = res_by.get((yi, sp2mp.get(sp, sp), m))
            W_.setdefault(sp, {})[m] = dict(e=[[e_[0], e_[1], e_[2], e_[3]] for e_ in ents],
                                            **({} if not r else dict(o=r['o'], p=r['p'], op=r['op'], r=r['res'], t=r['t'], span=r.get('span', 1))))
    json.dump(dict(P=P_, W=W_, live=S['live'], reg=S['reg']), open(f'data/rosters/{yi}.json', 'w'), separators=(',', ':'))


# =================== PLAYOFF BRACKETS ===================
brackets = {}
for yi, Sx in seasons.items():
    seeds = {Sx['tid2m'][t]: tm['seed'] for t, tm in Sx['teams'].items() if tm['seed'] and tm['seed'] <= Sx['po']}
    alive = set(seeds)
    rounds = []
    for wk in range(Sx['reg'] + 1, Sx['final'] + 1):
        gs = [g for g in Sx['sched'] if g['wk'] == wk and g['a'] is not None]
        if not gs: break
        rnd = dict(wk=wk, games=[], byes=[])
        inwk = set()
        nxt = set(alive)
        for g in gs:
            a, b = Sx['tid2m'][g['h']], Sx['tid2m'][g['a']]
            if a not in alive or b not in alive: continue
            if seeds.get(b, 99) < seeds.get(a, 99): a, b, ha, hb = b, a, g['a'], g['h']
            else: ha, hb = g['h'], g['a']
            done = wk <= Sx['complete']; islive = wk == Sx['live']
            ap = (g['hp'] if ha == g['h'] else g['ap']); bp = (g['ap'] if ha == g['h'] else g['hp'])
            game = dict(a=a, b=b, sa=seeds.get(a), sb=seeds.get(b), ap=r2(ap or 0), bp=r2(bp or 0), done=done, live=islive)
            if islive:
                game['la'] = livebox_for(wk, ha) if yi == int(CUR) else None; game['lb'] = livebox_for(wk, hb) if yi == int(CUR) else None
            if done:
                game['w'] = a if (ap or 0) > (bp or 0) else b
                nxt.discard(b if game['w'] == a else a)
            inwk |= {a, b}
            rnd['games'].append(game)
        rnd['byes'] = sorted([m for m in alive if m not in inwk], key=lambda m: seeds.get(m, 99))
        rounds.append(rnd)
        alive = nxt
    brackets[yi] = dict(seeds=seeds, rounds=rounds, po=Sx['po'], reg=Sx['reg'], final=Sx['final'], champ=season_out[yi]['champ'],
                        started=bool(rounds))

# luck by season for every manager
luck = {y: {a['m']: dict(luck=a['luck'], xw=a['xw'], w=a['w'], l=a['l'], apw=a['apw'], apl=a['apl'],
                         med=[a['medw'], a['medl']], opa=a['opa']) for a in s['table']} for y, s in season_out.items()}

# =================== SEASON AWARDS (2026 on) ===================
# Offensive POY: most regular-season points. Defensive POY: fewest points allowed. Most Improved: a formula
# against your last season played. MVP: a composite score; the top 3 go to a league vote (Supabase).
AWARDS_FROM = 2026
def awards_for(yi):
    S = seasons[yi]; reg = S['reg']; done_w = min(S['complete'], reg)
    if done_w < 1: return None
    need = 10 if done_w >= reg else max(1, int(done_w * 10 / reg))
    R = defaultdict(list)
    for r in tw:
        if r['y'] == yi and r['t'] == 'R' and not r['void'] and r['wk'] <= done_w: R[r['m']].append(r)
    elig = [m for m, rs in R.items() if len(rs) >= need]
    if len(elig) < 3: return None
    def rec(rs): return sum(r['res'] == 'W' for r in rs) + 0.5 * sum(r['res'] == 'T' for r in rs), len(rs)
    stats = {}
    for m in elig:
        rs = R[m]; w, n = rec(rs)
        apw = sum(r.get('apw', 0) for r in rs); apl = sum(r.get('apl', 0) for r in rs)
        opt = sum(r['opt'] for r in rs); close = [r for r in rs if abs(r['p'] - r['op']) < 10]
        cw = sum(r['res'] == 'W' for r in close)
        acq = pickup_pts[(yi, m)] + sum((t.get('sa') or 0) if t['a'] == m else (t.get('sb') or 0) for t in trades if t['y'] == yi and m in (t['a'], t['b']))
        stats[m] = dict(g=n, w=sum(r['res'] == 'W' for r in rs), l=sum(r['res'] == 'L' for r in rs), t=sum(r['res'] == 'T' for r in rs),
                        pf=r2(sum(r['p'] for r in rs)), pa=r2(sum(r['op'] for r in rs)), win=w / n, ap=apw / max(1, apw + apl),
                        eff=sum(r['p'] for r in rs) / opt if opt else 1, clutch=(cw + 1) / (len(close) + 2), cl=f"{cw}-{len(close) - cw}",
                        acq=r2(acq), floor=sorted(r['p'] for r in rs)[len(rs) // 4], hi=max(r['p'] for r in rs))
    out_ = dict(y=yi, final=done_w >= reg, through=done_w, need=need)
    opo = sorted(elig, key=lambda m: (-stats[m]['pf'], -stats[m]['hi']))
    out_['opoy'] = [dict(m=m, v=stats[m]['pf'], g=stats[m]['g']) for m in opo[:5]]
    dpo = sorted(elig, key=lambda m: (stats[m]['pa'], -stats[m]['pf']))
    out_['dpoy'] = [dict(m=m, v=stats[m]['pa'], g=stats[m]['g']) for m in dpo[:5]]
    # Most Improved: 2/3 change in all-play %, 1/3 change in win %, vs your last season played; needs a winning record now
    mip = []
    for m in elig:
        prev = [y for y in season_out if y < yi and any(x['m'] == m for x in season_out[y]['table'])]
        if not prev: continue
        py = max(prev); P = [r for r in tw if r['y'] == py and r['m'] == m and r['t'] == 'R' and not r['void']]
        if len(P) < 6: continue
        pw, pn = rec(P); papw = sum(r.get('apw', 0) for r in P); papl = sum(r.get('apl', 0) for r in P)
        pap = papw / max(1, papw + papl); s_ = stats[m]
        if s_['w'] <= s_['l']: continue
        score = (2 / 3) * (s_['ap'] - pap) + (1 / 3) * (s_['win'] - pw / pn)
        mip.append(dict(m=m, v=round(score * 100, 1), py=py, pap=round(pap * 100, 1), ap=round(s_['ap'] * 100, 1),
                        prec=f"{sum(r['res'] == 'W' for r in P)}-{sum(r['res'] == 'L' for r in P)}", rec=f"{s_['w']}-{s_['l']}"))
    out_['mip'] = sorted(mip, key=lambda x: -x['v'])[:5]
    # MVP score: each part ranked against the field, weighted
    W = dict(win=.25, ap=.20, eff=.15, clutch=.15, acq=.15, floor=.10)  # floor: your bad weeks (25th percentile score)
    pr = {}
    for k in W:
        order = sorted(elig, key=lambda m: stats[m][k], reverse=True)
        n_ = len(order) - 1 or 1
        pr[k] = {m: 1 - i / n_ for i, m in enumerate(order)}
    mvp = sorted(elig, key=lambda m: -sum(W[k] * pr[k][m] for k in W))
    out_['mvp'] = [dict(m=m, v=round(100 * sum(W[k] * pr[k][m] for k in W), 1), parts={k: round(100 * pr[k][m]) for k in W},
                        rec=f"{stats[m]['w']}-{stats[m]['l']}" + (f"-{stats[m]['t']}" if stats[m]['t'] else ''), ap=round(stats[m]['ap'] * 100, 1),
                        eff=round(stats[m]['eff'] * 100, 1), cl=stats[m]['cl'], acq=stats[m]['acq'], floor=r2(stats[m]['floor'])) for m in mvp]
    out_['weights'] = W
    return out_
awards = {y: a_ for y in sorted(seasons) if y >= AWARDS_FROM and (a_ := awards_for(y))}


# Commissioner by season. Known history is fixed here; later seasons come from the league database's commissioner role
# while that season is current, and are carried forward through the published site (ESPN drops the flag later).
COMMISH_KNOWN = {2018: 'prince', 2019: 'mark', 2020: 'mark', 2021: 'edem', 2022: 'mark', 2023: 'mark', 2024: 'barnabas', 2025: 'barnabas'}
def commish_history():
    hist = dict(COMMISH_KNOWN)
    try:
        import urllib.request
        prev = json.load(urllib.request.urlopen(os.environ.get('SITE_DATA_URL', 'https://kobbyplus.github.io/wadobakens/data.json'), timeout=15))
        for y, m in (prev.get('meta', {}).get('chist') or {}).items():
            if int(y) not in COMMISH_KNOWN and m in set(MID.values()): hist[int(y)] = m
    except Exception:
        pass
    # The current commissioner is whoever holds the 'commissioner' role in the league database
    # (the same role that unlocks the commissioner tools). ESPN doesn't say who its league manager is.
    found = []
    try:
        import urllib.request
        cfg = open('site/config.js').read()
        url = re.search(r'url:"([^"]+)"', cfg).group(1); key = re.search(r'key:"([^"]+)"', cfg).group(1)
        req = urllib.request.Request(url + '/rest/v1/roles?role=eq.commissioner&select=manager_id', headers={'apikey': key, 'Authorization': 'Bearer ' + key})
        found = [r['manager_id'] for r in json.load(urllib.request.urlopen(req, timeout=15))]
    except Exception:
        pass
    global CSRC; CSRC = 'db' if found else 'fallback'
    for y in years:
        yi = int(y)
        if yi in COMMISH_KNOWN: continue
        before = hist.get(yi) or hist.get(yi - 1)
        if y == CUR and found: hist[yi] = before if before in found else found[0]
        elif yi not in hist and before: hist[yi] = before
    return {str(k): v for k, v in sorted(hist.items())}
CHIST = commish_history()
out = dict(awards=awards, brackets=brackets, whatif=whatif, wrapped=wrapped, faab=dict(spent=faab, bids=cur_bids), weird=weird, timeline=timeline, remember=remember, lost=LOST, meta=dict(commish=CHIST.get(str(CUR), 'barnabas'), chist=CHIST, csrc=CSRC, buyin=50, nicks={'steve': 'Papí'}, league=RAW[CUR]['name'].strip(), since=int(years[0]), founded=2018, updated=UPDATED, cur=int(CUR), me='edem',
                     votes=dict(blocked=blocked, veto=vote['TRADE_VETO'], uphold=vote['TRADE_UPHOLD'], declined=vote['TRADE_DECLINE']),
                     ngames=len(games), ntrades=len(trades)),
           managers={k: dict(name=v['name'], full=v['full'], active=v['active'], color=v['color'], seasons=v['seasons']) for k, v in M.items()},
           seasons=season_out, careers=careers, badges=badges, h2h=h2h, records=recs, current=current,
           trades=sorted(trades, key=lambda t: -t['ts']), drafts=drafts, luck=luck)
# strip non-serializables
for y in out['seasons'].values(): pass
json.dump(out, open('data/site.json', 'w'), separators=(',', ':'), default=lambda o: dict(o) if isinstance(o, defaultdict) else str(o))
print('ok', len(json.dumps(out, default=lambda o: dict(o) if isinstance(o, defaultdict) else str(o))))
