# Read the Round

**Scout the tendency. Rehearse the decision. Review the evidence.**

Read the Round is an independent, local-first historical esports scouting and prediction-practice prototype for the Cloud9 x JetBrains Sky's The Limit 2026, Category 1. It turns earlier-series attack outcomes into a coach-readable prior and uses later held-out rounds as player rehearsal cases. It is not a live-match tool, an automated anti-strat system, or a claim that a player improved.

## Run the current app

Python 3.12+ is recommended. Start from a clean checkout; no API key, cloud account, or match data is needed for the synthetic demonstration.

Windows (PowerShell):

```powershell
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe tactical_app.py
```

macOS/Linux:

```sh
python3 -m venv venv
venv/bin/python -m pip install -r requirements.txt
venv/bin/python tactical_app.py
```

Open http://127.0.0.1:8001 in a modern browser. The server listens only on loopback. Stop with Ctrl+C. Without a valid local artifact, the app displays fictional examples labeled Synthetic data.

## Try the three-stage workflow

1. **Scout:** Compare earlier-series frequencies for broad A/B/C completed-plant outcomes or no observed completed plant, using relative equipment-value filters and sample counts.
2. **Drill:** Read the round context, role lineups and coarse opening setup. Pick the outcome and confidence, optionally peek at a prior, then lock and reveal the observed historical result.
3. **Results:** Compare accuracy against the training-only majority on the exact same locked rounds, both overall and for drills with no prior peek. Review confident misses and rounds where the opponent followed or departed from the baseline.

No in-drill peek is not an anti-cheat guarantee: the Scout view is always accessible. No outcome is inferred from a player's intention. Missing or ambiguous observations are excluded rather than labeled no plant.

## Licensed historical data (authorized participants only)

Read the [official data license](https://github.com/cloud9esports/stl-hackathon-2026-grid-starter/blob/main/LICENSE.md) before accessing data. The repository and generated demo contain no licensed match data. A registered, eligible participant or organizer with authorized access can place the official starter checkout in a **separate sibling folder**, with the required event files and indexes, then build the local tactical artifact:

```sh
python -m scout.tactical --data-dir ../stl-hackathon-2026-grid-starter
python tactical_app.py
```

The artifact stays in ignored artifacts/. Do not upload it, bundle it, or use the licensed data after the event license ends. See the [methodology](docs/METHODOLOGY.md) for inference limits and the [official rules](https://cloud9.devpost.com/rules).

## Build the public-safe demo locally

```sh
python scripts/build_demo.py --output dist/demo
python -m http.server 8080 --bind 127.0.0.1 --directory dist/demo
```

Open http://127.0.0.1:8080. Use a new or empty output directory for each build. The export generates only fictional demo data and three UI assets plus the HTML. It uses relative URLs and can be hosted as a static site under a repository subpath. Do not deploy the licensed-local server or its artifacts.

## Verify

```sh
python -m unittest discover -s tests -v
node --check web/tactical.js
```

Optional browser tests: install requirements-dev.txt and Playwright Chromium (or set SCOUT_BROWSER to an installed Chromium-family browser), then run python tests/ui_tactical.py. The optional --licensed-local flag checks an already-built authorized local artifact only. No raw routes or external requests are permitted by the browser regression.

The original utility-origin prototype remains in app.py on port 8000 as an earlier experiment; the submission candidate is tactical_app.py on port 8001.

Read the Round is independent and not endorsed by Riot Games or the game publisher. All relevant marks belong to their respective owners. No live or ranked-account scouting, official artwork, wagering, or paid API calls.

## License

Original project code and documentation are released under the [MIT License](LICENSE). The separate GRID competition data is proprietary and is not included or licensed under MIT. Third-party names and trademarks remain the property of their owners.
