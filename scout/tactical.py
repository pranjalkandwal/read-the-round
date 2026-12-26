"""Offline historical Lotus attack practice. No network or live-game inputs."""

import argparse
import json
import math
import os
import tempfile
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path

from . import equipment
from .build import (
    metadata, local_path, records, obj, game_id, round_id, snapshots,
)


OUTCOMES = ("A", "B", "C", "N")
ECONOMIES = ("behind", "even", "ahead")
METRIC = "Completed spike plant outcome"
MAX_ROUNDS = 1_000_000
MAX_DRILLS = 12

SITES = {
    "A": ((7735.54, 5557.31),),
    "B": ((6368.03, 668.18),),
    "C": ((6676.66, -4265.88),),
}
APPROACHES = {
    "A": ((2686, 2927), (4401, 3294)),
    "B": ((3565, 668), (4877, -48)),
    "C": ((1404, -1577), (3864, -1577)),
    "Other": ((1401, 777),),
}

START = "game-started-round"
FREEZE = "round-ended-freezetime"
PLANT = "player-completed-plantBomb"
WIN = "team-won-round"
END = "game-ended-round"
RELEVANT = frozenset((START, FREEZE, PLANT, WIN, END))
INVALID = (ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError)


def _require(condition):
    if not condition:
        raise ValueError("Invalid tactical data")


def _integer(value, minimum=0, maximum=MAX_ROUNDS):
    _require(type(value) is int and minimum <= value <= maximum)
    return value


def _number(value):
    _require(type(value) in (int, float) and math.isfinite(value))
    return value


def _text(value, limit=80):
    _require(type(value) is str and 0 < len(value) <= limit)
    _require(value == value.strip() and value.isprintable())
    _require("<" not in value and ">" not in value)
    return value


def _keys(value, fields):
    _require(type(value) is dict and set(value) == set(fields.split()))
    return value


def _list(value, length):
    _require(type(value) is list and len(value) == length)
    return value


def _identifier(value):
    _require(type(value) in (str, int))
    return _text(str(value), 160)


def _entity(event, role, kind):
    entity = event[role]
    _require(type(entity) is dict and entity.get("type") == kind)
    state = obj(entity.get("state"))
    value = _identifier(entity.get("id", state.get("id")))
    if "id" in state:
        _require(_identifier(state["id"]) == value)
    return value


def _instant(value):
    _require(type(value) is str)
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    _require(parsed.tzinfo is not None)
    return parsed.astimezone(timezone.utc)


def _day(value):
    if isinstance(value, datetime):
        if value.tzinfo is not None:
            value = value.astimezone(timezone.utc)
        return value.date()
    if type(value) is date:
        return value
    if type(value) in (int, float):
        return datetime.fromtimestamp(_number(value), timezone.utc).date()
    _require(type(value) is str)
    if len(value) == 10:
        return date.fromisoformat(value)
    return _day(datetime.fromisoformat(value.replace("Z", "+00:00")))


def _position(player):
    position = player["position"]
    _require(type(position) is dict)
    return _number(position["x"]), _number(position["y"])


def _nearest(position, groups, radius, margin):
    x, y = position
    distances = sorted(
        (min(math.hypot(x - a, y - b) for a, b in anchors), group)
        for group, anchors in groups.items()
    )
    distance, group = distances[0]
    if distance <= radius and distances[1][0] - distance >= margin:
        return group
    return None


def plant_site(position):
    return _nearest(position, SITES, 1500, 1000)


def opening_group(position):
    return _nearest(position, APPROACHES, 1200, 200) or "Other"


def economy(own, enemy):
    difference = own - enemy
    return "behind" if difference < -5000 else "ahead" if difference > 5000 else "even"


def _snapshot(event, gid):
    # Use the shared one-argument snapshot parser to normalize list/mapping forms.
    matches = [
        game for game in snapshots(event)
        if isinstance(game, dict) and str(game.get("id", "")) == gid
    ]
    _require(len(matches) == 1)
    return matches[0]


def _round_number(start, game, rid):
    values = []
    state = obj(obj(start.get("target")).get("state"))
    if "sequenceNumber" in state:
        values.append(_integer(state["sequenceNumber"], 1, 200))
    for segment in game.get("segments", []):
        if (isinstance(segment, dict) and str(segment.get("id", "")) == rid
                and segment.get("type", "round") == "round"
                and "sequenceNumber" in segment):
            values.append(_integer(segment["sequenceNumber"], 1, 200))
    _require(values and len(set(values)) == 1)
    return values[0]


def _team_side(team):
    value = _text(team["side"], 32).casefold()
    if value in {"attack", "attacker", "attackers", "attacking", "offense", "atk"}:
        return "attack"
    if value in {"defense", "defender", "defenders", "defending", "defence", "def"}:
        return "defense"
    raise ValueError("Unknown team side")


def _composition(players):
    _list(players, 5)
    names = [_text(player["character"]["name"], 48) for player in players]
    _require(len({name.casefold() for name in names}) == 5)
    return names


def _context(start, freeze, gid, rid, roster):
    _require(_entity(freeze, "actor", "round") == rid)
    game = _snapshot(freeze, gid)
    teams = _list(game["teams"], 2)
    indexed = {_identifier(team["id"]): team for team in teams}
    own_id = roster["team"]
    _require(len(indexed) == 2 and own_id in indexed)
    own = indexed[own_id]
    enemy_id = next(key for key in indexed if key != own_id)
    enemy = indexed[enemy_id]
    own_side, enemy_side = _team_side(own), _team_side(enemy)
    _require(own_side != enemy_side)
    if own_side != "attack":
        return None, None

    number = _round_number(start, game, rid)
    score = [_integer(team["score"], 0, 199) for team in (own, enemy)]
    _require(sum(score) == number - 1)
    loadout = [_integer(team["loadoutValue"], 0, 100_000) for team in (own, enemy)]
    agents = _composition(own["players"])
    enemy_agents = _composition(enemy["players"])
    opening = dict.fromkeys(APPROACHES, 0)
    seen = set()
    for player in own["players"]:
        if "id" in player:
            pid = _identifier(player["id"])
            _require(pid in roster["players"] and pid not in seen)
            seen.add(pid)
        opening[opening_group(_position(player))] += 1

    return {
        "opponent": _text(enemy["name"]),
        "round": number,
        "score": score,
        "loadout": loadout,
        "economy": economy(*loadout),
        "agents": agents,
        "enemyAgents": enemy_agents,
        "opening": opening,
        "equipment": {"own": equipment.summarize(own), "enemy": equipment.summarize(enemy)},
    }, {own_id, enemy_id}


def _plant(event, gid, roster):
    pid = _entity(event, "actor", "player")
    _require(pid in roster["players"])
    game = _snapshot(event, gid)
    matches = []
    for team in _list(game["teams"], 2):
        for player in team["players"]:
            if str(player.get("id", "")) == pid:
                matches.append((team, player))
    _require(len(matches) == 1)
    team, player = matches[0]
    _require(_identifier(team["id"]) == roster["team"])
    outcome = plant_site(_position(player))
    _require(outcome is not None)
    return outcome


def _decode(window, gid, rid, roster):
    kinds = [event["type"] for event, _ in window]
    _require(kinds in ([START, FREEZE, WIN, END], [START, FREEZE, PLANT, WIN, END]))
    start, freeze = window[0][0], window[1][0]
    context, teams = _context(start, freeze, gid, rid, roster)
    if context is None:
        return False

    winner = window[-2][0]
    _require(_entity(winner, "target", "round") == rid)
    winner_id = _entity(winner, "actor", "team")
    _require(winner_id in teams)
    outcome, seconds = "N", None
    if len(window) == 5:
        plant, planted_at = window[2]
        outcome = _plant(plant, gid, roster)
        seconds = round((planted_at - window[1][1]).total_seconds(), 3)
        _require(0 <= seconds <= 86400)
    return context, outcome, winner_id == roster["team"], seconds


def _series(path, selected, errors):
    results = {}
    key = None
    window = None
    previous = None
    for envelope in records(path, errors, "event"):
        try:
            _require(type(envelope) is dict and type(envelope["events"]) is list)
            when = _instant(envelope["occurredAt"])
            ordered = previous is None or when >= previous
            if ordered:
                previous = when
            else:
                window = None
            events = envelope["events"]
        except INVALID:
            window = None
            continue

        for event in events:
            try:
                _require(type(event) is dict and type(event["type"]) is str)
                kind = event["type"]
                if kind not in RELEVANT:
                    continue
                gid = game_id(event)
                rid = round_id(event)
                gid = _identifier(gid) if gid not in (None, "") else ""
                rid = _identifier(rid) if rid not in (None, "") else ""

                if kind == START:
                    key, window = None, None
                    if gid not in selected:
                        continue
                    key = (gid, rid)
                    duplicate = key in results
                    results[key] = None
                    if rid and ordered and not duplicate:
                        _require(_entity(event, "target", "round") == rid)
                        window = [(event, when)]
                    continue

                if key is None:
                    if gid in selected and rid:
                        results[(gid, rid)] = None
                    continue
                active_gid, active_rid = key
                if (gid and gid != active_gid) or (rid and rid != active_rid):
                    window = None
                    if gid in selected and rid:
                        results[(gid, rid)] = None
                    continue
                if window is None:
                    if results[key] is not False:
                        results[key] = None
                    continue
                _require(ordered and len(window) < 5)
                if kind in (FREEZE, WIN, END):
                    _require(rid == active_rid)
                window.append((event, when))
                if kind == END:
                    results[key] = _decode(window, active_gid, active_rid, selected[active_gid])
                    window = None
            except INVALID:
                window = None

    rows = [row for row in results.values() if row]
    return rows, sum(row is None for row in results.values())


def _summary(outcomes):
    counts = dict.fromkeys(OUTCOMES, 0)
    for outcome in outcomes:
        counts[outcome] += 1
    sample = sum(counts.values())
    return {
        "sample": sample,
        "counts": counts,
        "baseline": max(OUTCOMES, key=counts.get) if sample else None,
    }


def _prior(scout, bucket):
    matching = next(row for row in scout["byEconomy"] if row["bucket"] == bucket)
    same = matching["sample"] >= 8
    source = matching if same else scout["overall"]
    return {
        "sample": source["sample"],
        "counts": source["counts"].copy(),
        "baseline": source["baseline"],
        "basis": "same economy" if same else "all attacks",
    }


def _spaced(rows):
    if len(rows) <= MAX_DRILLS:
        return rows
    return [
        rows[round(i * (len(rows) - 1) / (MAX_DRILLS - 1))]
        for i in range(MAX_DRILLS)
    ]


def _report(mode, training, holdout, training_series, holdout_series, excluded, extra):
    team = "NRG" if mode == "licensed-local" else "Example Team"
    _require(training and holdout)
    scout = {
        "overall": _summary(outcome for _, outcome in training),
        "byEconomy": [
            {"bucket": bucket, **_summary(
                outcome for group, outcome in training if group == bucket
            )}
            for bucket in ECONOMIES
        ],
    }
    overall = scout["overall"]
    ratios = ", ".join(
        f"{key} {overall['counts'][key]}/{overall['sample']}" for key in OUTCOMES
    )
    notes = [
        "Licensed local historical data only. Offline practice."
        if mode == "licensed-local" else
        "Synthetic demonstration only. All teams, rounds, and statistics are fictional.",
        f"These counts describe where {team} completed plants, not their intended attack.",
        f"Training outcomes across all eligible attacks, including N in the denominator. {ratios}.",
        "N means no completed plant was observed. It does not establish a failed site hit.",
        "Unknown or ambiguous plant locations and incomplete round records are excluded.",
        "Plant areas are inferred from the planter snapshot using approximate current public callout centers.",
        "Historical patches differ from the current map, notably Lotus A-site changes in patch 12.05. Diagram is not to scale.",
        "Opening approaches are coarse estimates from freeze-end positions, not exact positions.",
        "Economy compares loadout totals; optional owned-item counts summarize rifle/sniper, other primary, sidearm only, and unknown. Neither determines full buy, force, or eco.",
        "Scores and loadouts list the attacking team first. Plant seconds are measured from freeze end.",
        "Priors use earlier series only, with the same economy when at least eight attacks qualify.",
        "Public callout centers https://valorant-api.com/v1/maps?language=en-US",
        "Official Lotus topology https://playvalorant.com/en-us/news/dev/lotus-unearthing-valorant-s-lost-city/",
        *extra,
    ]
    drills = []
    for index, (context, outcome, won, seconds) in enumerate(_spaced(holdout), 1):
        explanation = (
            "No completed spike plant was observed in this complete round."
            if outcome == "N" else
            f"The planter snapshot placed the completed spike plant near the {outcome} area."
        )
        drills.append({
            "id": f"lotus-{index:02d}",
            "context": context,
            "prior": _prior(scout, context["economy"]),
            "reveal": {
                "outcome": outcome, "won": won, "seconds": seconds,
                "explanation": explanation,
            },
        })
    data = {
        "schemaVersion": 2, "mode": mode, "team": team, "map": "Lotus",
        "metric": METRIC,
        "provenance": {
            "trainingSeries": training_series, "holdoutSeries": holdout_series,
            "trainingRounds": len(training), "holdoutRounds": len(holdout),
            "excluded": excluded, "notes": notes,
        },
        "scout": scout, "drills": drills,
    }
    validate(data, mode)
    return data


def build(root):
    root = Path(root).expanduser().resolve(strict=True)
    _require(root.is_dir())
    errors = Counter()
    index, games, dates = metadata(root, errors)
    _require(all(isinstance(item, dict) for item in (index, games, dates)))
    series = []
    skipped = 0
    for sid, selected in games.items():
        if not selected:
            continue
        try:
            _require(type(selected) is dict)
            valid = {}
            for gid, roster in selected.items():
                _require(type(gid) is str and _identifier(gid) == gid)
                _require(type(roster) is dict and type(roster["team"]) is str)
                _identifier(roster["team"])
                players = roster["players"]
                _require(type(players) is set and len(players) >= 5)
                _require(all(type(pid) is str and _identifier(pid) == pid for pid in players))
                valid[gid] = roster
            path = Path(local_path(root, index[sid]["file"])).resolve(strict=True)
            _require(path.is_relative_to(root) and path.is_file())
            series.append((_day(dates[sid]), _identifier(sid), path, valid))
        except INVALID + (OSError,):
            skipped += 1

    series.sort(key=lambda item: (item[0], item[1]))
    _require(len(series) >= 3)
    cutoff = series[-2][0]
    split = next(i for i, item in enumerate(series) if item[0] >= cutoff)
    _require(split > 0)
    training, holdout = [], []
    excluded = 0
    for i, (_, _, path, selected) in enumerate(series):
        rows, rejected = _series(path, selected, errors)
        excluded += rejected
        if i < split:
            training.extend((context["economy"], outcome) for context, outcome, _, _ in rows)
        else:
            holdout.extend(rows)
    notes = ["The latest two series are held out, including any additional series tied at the cutoff date."]
    if skipped:
        notes.append(f"{skipped} series with unusable metadata were omitted. Their round counts are unknown.")
    if errors:
        notes.append("Source parsing issues were encountered. Unreadable records cannot establish outcomes.")
    return _report(
        "licensed-local", training, holdout, split, len(series) - split, excluded, notes
    )


def _validate_summary(row, additional=""):
    _keys(row, "sample counts baseline " + additional)
    sample = _integer(row["sample"])
    counts = _keys(row["counts"], "A B C N")
    _require(sum(_integer(counts[key]) for key in OUTCOMES) == sample)
    expected = max(OUTCOMES, key=counts.get) if sample else None
    _require(row["baseline"] == expected)


def _validate_context(context):
    _keys(context, "opponent round score loadout economy agents enemyAgents opening"
          + (" equipment" if "equipment" in context else ""))
    if "equipment" in context:
        breakdown = _keys(context["equipment"], "own enemy")
        equipment.validate(breakdown["own"])
        equipment.validate(breakdown["enemy"])
    _text(context["opponent"])
    number = _integer(context["round"], 1, 200)
    score = _list(context["score"], 2)
    _require(sum(_integer(value, 0, 199) for value in score) == number - 1)
    loadout = _list(context["loadout"], 2)
    for value in loadout:
        _integer(value, 0, 100_000)
    _require(context["economy"] == economy(*loadout))
    for key in ("agents", "enemyAgents"):
        names = _list(context[key], 5)
        _require(len({_text(name, 48).casefold() for name in names}) == 5)
    opening = _keys(context["opening"], "A B C Other")
    _require(sum(_integer(value, 0, 5) for value in opening.values()) == 5)


def validate(data, mode):
    _require(mode in ("licensed-local", "synthetic"))
    _keys(data, "schemaVersion mode team map metric provenance scout drills")
    _integer(data["schemaVersion"], 2, 2)
    _require(data["mode"] == mode)
    _require(data["team"] == ("NRG" if mode == "licensed-local" else "Example Team"))
    _require(data["map"] == "Lotus" and data["metric"] == METRIC)

    provenance = _keys(
        data["provenance"],
        "trainingSeries holdoutSeries trainingRounds holdoutRounds excluded notes",
    )
    _integer(provenance["trainingSeries"], 1, 100_000)
    _integer(provenance["holdoutSeries"], 2, 100_000)
    training_count = _integer(provenance["trainingRounds"], 1)
    holdout_count = _integer(provenance["holdoutRounds"], 1)
    _integer(provenance["excluded"])
    notes = provenance["notes"]
    _require(type(notes) is list and 1 <= len(notes) <= 24)
    for note in notes:
        _text(note, 512)
    if mode == "synthetic":
        _require(any("synthetic" in note.casefold() for note in notes))

    scout = _keys(data["scout"], "overall byEconomy")
    overall = scout["overall"]
    _validate_summary(overall)
    _require(overall["sample"] == training_count)
    buckets = _list(scout["byEconomy"], 3)
    for row in buckets:
        _validate_summary(row, "bucket")
        _require(row["bucket"] in ECONOMIES)
    _require({row["bucket"] for row in buckets} == set(ECONOMIES))
    for outcome in OUTCOMES:
        _require(sum(row["counts"][outcome] for row in buckets) == overall["counts"][outcome])

    ids = set()
    for drill in _list(data["drills"], min(MAX_DRILLS, holdout_count)):
        _keys(drill, "id context prior reveal")
        drill_id = _text(drill["id"], 64)
        _require(drill_id not in ids)
        ids.add(drill_id)
        context = drill["context"]
        _validate_context(context)
        prior = drill["prior"]
        _validate_summary(prior, "basis")
        _require(prior == _prior(scout, context["economy"]))
        _require(prior["baseline"] in OUTCOMES)
        reveal = _keys(drill["reveal"], "outcome won seconds explanation")
        _require(reveal["outcome"] in OUTCOMES and type(reveal["won"]) is bool)
        _text(reveal["explanation"], 512)
        if reveal["outcome"] == "N":
            _require(reveal["seconds"] is None)
        else:
            _require(0 <= _number(reveal["seconds"]) <= 86400)
    return True


def demo():
    training = [
        (bucket, outcome)
        for bucket, outcomes in (
            ("behind", "ANNC"),
            ("even", "AABBCNAA"),
            ("ahead", "BCCN"),
        )
        for outcome in outcomes
    ]
    holdout = []
    examples = [
        ("Example North", [2, 2], [18000, 19000], [3, 1, 1, 0], "B", True, 38.5),
        ("Example North", [3, 4], [9000, 21000], [1, 1, 2, 1], "N", False, None),
        ("Example South", [1, 0], [22000, 14000], [2, 2, 1, 0], "C", True, 51.0),
        ("Example South", [4, 5], [20500, 20000], [2, 1, 1, 1], "A", False, 44.2),
    ]
    for opponent, score, loadout, opening, outcome, won, seconds in examples:
        context = {
            "opponent": opponent,
            "round": sum(score) + 1,
            "score": score,
            "loadout": loadout,
            "economy": economy(*loadout),
            "agents": ["Amber", "Breeze", "Cinder", "Dusk", "Echo"],
            "enemyAgents": ["Flint", "Glint", "Harborlight", "Iris", "Juniper"],
            "opening": dict(zip(APPROACHES, opening)),
            "equipment": {
                "own": equipment.demo_summary({"riflesSnipers": 3, "otherPrimary": 1, "sidearmOnly": 1, "unknown": 0}),
                "enemy": equipment.demo_summary({"riflesSnipers": 4, "otherPrimary": 0, "sidearmOnly": 1, "unknown": 0}),
            },
        }
        holdout.append((context, outcome, won, seconds))
    return _report(
        "synthetic", training, holdout, 4, 2, 0,
        ["Fictional agent names and invented examples demonstrate the practice format."],
    )


def _write(data):
    validate(data, "licensed-local")
    directory = Path(__file__).resolve().parent.parent / "artifacts"
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / "tactical.json"
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=directory,
            prefix=".tactical-", suffix=".tmp", delete=False,
        ) as stream:
            temporary = Path(stream.name)
            json.dump(data, stream, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description="Build offline historical Lotus attack drills.")
    parser.add_argument("--data-dir", required=True, type=Path)
    args = parser.parse_args()
    try:
        data = build(args.data_dir)
        _write(data)
    except Exception:
        parser.exit(1, "Tactical build failed. Check local data and chronological eligibility.\n")
    provenance = data["provenance"]
    print(json.dumps({
        key: provenance[key]
        for key in ("trainingSeries", "holdoutSeries", "trainingRounds", "holdoutRounds", "excluded")
    } | {"drills": len(data["drills"])}))


if __name__ == "__main__":
    main()
