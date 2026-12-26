# Read the Round

**See earlier patterns. Review later evidence.**

Read the Round is an independent, local-first historical opponent evidence review prototype for the Cloud9 x JetBrains Sky's The Limit 2026, Category 1. It helps a coach decide which historical attack tendencies deserve discussion, inspect individual exceptions, and compare selected later rounds with an earlier reference. It is not a live-match tool, an automated anti-strat system, or a prediction model.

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

Open http://127.0.0.1:8001 in a modern browser. The server listens only on loopback. Stop with Ctrl+C. Without a valid local artifact, the app displays fictional examples labeled Synthetic demonstration.

## Try the three-stage workflow

1. **Brief:** Understand the most common earlier outcome and the size of the sample, across A/B/C completed-plant outcomes and no observed completed plant. Filter by attacking versus defending team loadout value; Even means totals differ by 5,000 or less.
2. **Cases:** Inspect chronologically selected later rounds in the same loadout scope. See score, loadouts, estimated groups at barrier drop, lineups, equipment, and the observed outcome alongside the historical reference. Hide/reveal the outcome if useful for a coaching discussion.
3. **Review:** Compare the earlier and selected later outcome distributions, see how often an observed outcome matches one of the most frequent earlier outcomes, and return directly to individual cases. Ties count as matches; no earlier reference is reported separately. Selected cases are not representative of all later attacks.

The reference uses the same loadout group when at least eight earlier eligible attacks exist, otherwise all earlier attacks. This threshold is not a guarantee of reliability. No outcome is inferred from player intent. Missing or ambiguous observations are excluded rather than labeled no plant.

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

Open http://127.0.0.1:8080. Use a new or empty output directory for each build. The export generates only fictional demo data and the HTML, JavaScript, CSS and fictional JSON. It uses relative URLs and can be hosted as a static site under a repository subpath. Do not deploy the licensed-local server or its artifacts.

## Verify

```sh
python -m unittest discover -s tests -v
node --check web/tactical.js
```

Optional browser tests: install requirements-dev.txt and Playwright Chromium (or set SCOUT_BROWSER to an installed Chromium-family browser), then run python tests/ui_tactical.py. The optional --licensed-local flag checks an already-built authorized local artifact only. Run python tests/ui_static_demo.py to test the synthetic export at a repository subpath. No raw routes or external requests are permitted by the browser regressions.

The original utility-origin prototype remains in app.py on port 8000 as an earlier experiment; the submission candidate is tactical_app.py on port 8001.

Read the Round is independent and not endorsed by Riot Games or the game publisher. All relevant marks belong to their respective owners. No live or ranked-account scouting, official artwork, wagering, or paid API calls.

## License

Original project code and documentation are released under the [MIT License](LICENSE). The separate GRID competition data is proprietary and is not included or licensed under MIT. Third-party names and trademarks remain the property of their owners.
