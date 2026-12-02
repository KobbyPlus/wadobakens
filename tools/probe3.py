"""One-off check: which members ESPN flags as league manager in the current season."""
import os, requests
S = requests.Session(); S.headers['User-Agent'] = 'Mozilla/5.0 WadobakensHQ'
S.cookies.set('espn_s2', os.environ['ESPN_S2'], domain='.espn.com'); S.cookies.set('SWID', os.environ['SWID'], domain='.espn.com')
j = S.get('https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/seasons/2026/segments/0/leagues/13367691?view=mTeam', timeout=60).json()
lm = [f"{m.get('firstName','')} {m.get('lastName','')}".strip() for m in j.get('members', []) if m.get('isLeagueManager')]
print(f"::notice title=probe3::flagged={lm} members={len(j.get('members', []))}")
