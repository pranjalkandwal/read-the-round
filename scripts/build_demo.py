"""Build the offline synthetic tactical demo."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scout.tactical import demo, validate


def replace_once(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise ValueError(f"Expected exactly one occurrence of {old!r}")
    return text.replace(old, new, 1)


def build(output: Path) -> None:
    output = output.absolute()
    for path in (output, *output.parents):
        if path.is_symlink() or path.is_junction():
            raise ValueError("Output path must not contain links")
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise ValueError("Output must be an empty or nonexistent directory")

    data = demo()
    validate(data, "synthetic")
    if data["mode"] != "synthetic" or data["team"] != "Example Team":
        raise ValueError("Expected synthetic Example Team data")

    web = ROOT / "web"
    html = (web / "tactical.html").read_text(encoding="utf-8")
    js = (web / "tactical.js").read_text(encoding="utf-8")
    css = (web / "tactical.css").read_bytes()
    html = replace_once(html, 'href="/tactical.css"', 'href="./tactical.css"')
    html = replace_once(html, 'src="/tactical.js"', 'src="./tactical.js"')
    closing = "</main>" if "</main>" in html else "</body>"
    note = (
        '<p class="scope-note">Synthetic data only. No live advice. '
        "Read the Round isn't endorsed by Riot Games and doesn't reflect the "
        "views or opinions of Riot Games or anyone officially involved in "
        "producing or managing Riot Games properties. Riot Games, and all "
        "associated properties are trademarks or registered trademarks of "
        "Riot Games, Inc.</p>\n"
    )
    html = replace_once(html, closing, note + closing)
    js = replace_once(js, "fetch('/api/tactical',", "fetch('./demo-data.json',")
    payload = json.dumps(data, indent=2, sort_keys=True, allow_nan=False) + "\n"

    files = {
        "index.html": html.encode("utf-8"),
        "tactical.js": js.encode("utf-8"),
        "tactical.css": css,
        "demo-data.json": payload.encode("utf-8"),
    }
    output.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        with (output / name).open("xb") as stream:
            stream.write(content)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("dist/demo"))
    args = parser.parse_args()
    build(args.output)


if __name__ == "__main__":
    main()
