# Wadobakens HQ

Stats, history and league tools for the Wadobakens Fantasy Football League (est. 2018).

- `fetch.py` pulls the league from ESPN (current season every run, past seasons cached in `data/raw.json`).
- `engine.py` turns the raw pull into everything the site shows (`site/data.json`, `site/players.json`).
- `site/` is the website, deployed to GitHub Pages by `.github/workflows/update.yml`.
- League accounts, the commissioner panel, the sportsbook and voting run on Supabase (`site/config.js`).

ESPN access for a private league comes from two repository secrets: `ESPN_S2` and `SWID`.
