"""Run python -m scout.build --data-root PATH [--holdout-series 1].

The authorized local checkout is read only. The sole output artifact is
artifacts/scout.json in the project root. Keep artifacts/ ignored by Git.
"""

import argparse
import csv
import io
import json
import math
import os
import tempfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from .core import report

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / 'artifacts' / 'scout.json'


def ident(value):
    return str(value).strip() if type(value) in (str, int) else ''


def norm(value):
    return ident(value).casefold()


def truth(value):
    return value is True or norm(value) in ('1', 'true', 'yes')


def timestamp(value):
    try:
        dt = datetime.fromisoformat(value)
        if dt.tzinfo is not None:
            return dt.astimezone(timezone.utc)
    except (ValueError, TypeError, OverflowError):
        pass
    return None


def obj(value):
    return value if isinstance(value, dict) else {}


def objects(value):
    if isinstance(value, dict):
        value = list(value.values())
    return [x for x in value if isinstance(x, dict)] if isinstance(value, list) else []


def side(value):
    value = norm(value)
    if value in ('attack', 'attacker', 'attackers', 'attacking'):
        return 'attack'
    if value in ('defense', 'defender', 'defenders', 'defending', 'defence'):
        return 'defense'
    return None


def local_path(root, name):
    relative = Path(ident(name))
    if not ident(name) or relative.anchor or '..' in relative.parts:
        raise ValueError('Invalid local reference')
    for base in (root / 'val', root):
        path = (base / relative).resolve()
        if path.is_relative_to(root) and path.is_file():
            return path
    raise FileNotFoundError('Missing local input')


def csv_rows(path):
    with path.open(encoding='utf-8-sig', newline='') as source:
        yield from csv.DictReader(source)


def records(path, errors, kind):
    if path.suffix.lower() == '.csv':
        yield from csv_rows(path)
        return
    with path.open('rb') as source:
        stream = source
        if path.suffix.lower() in ('.zst', '.zstd'):
            import zstandard
            stream = zstandard.ZstdDecompressor().stream_reader(source, read_across_frames=True)
        with io.BufferedReader(stream) as reader:
            for line in reader:
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                    if not isinstance(row, dict):
                        raise ValueError
                except (ValueError, UnicodeError, RecursionError):
                    errors[kind + '_invalid_lines'] += 1
                    yield None
                    continue
                yield row


def metadata(root, errors):
    index = {}
    for row in csv_rows(root / 'val' / 'series.csv'):
        sid = ident(row.get('series_id'))
        if not sid or sid in index:
            errors['invalid_or_duplicate_index_rows'] += 1
            if sid:
                index[sid] = None
            continue
        index[sid] = row
    meta = root / 'meta'
    if not meta.is_dir():
        meta = root / 'val' / 'meta'
    games = defaultdict(dict)
    dates = {}
    for row in csv_rows(meta / 'games.csv'):
        if norm(row.get('title')) not in ('val', 'valorant') or norm(row.get('map')) != 'lotus':
            continue
        teams = [i for i in ('1', '2') if norm(row.get(f'team{i}_name')) in ('nrg', 'nrg esports')]
        if len(teams) != 1:
            continue
        if not truth(row.get('session_valid')):
            errors['invalid_sessions'] += 1
            continue
        sid, gid = ident(row.get('series_id')), ident(row.get('game_id'))
        team = ident(row.get(f'team{teams[0]}_id'))
        entry = index.get(sid)
        when = timestamp(entry.get('scheduled_start')) if entry else None
        when = when or timestamp(row.get('started_at'))
        if not entry or not gid or not team or not when:
            errors['incomplete_game_metadata'] += 1
            continue
        if gid in games[sid]:
            errors['duplicate_game_rows'] += 1
            games[sid][gid] = None
            continue
        games[sid][gid] = dict(team=team, players=set())
        dates[sid] = min(when, dates.get(sid, when))
    for row in csv_rows(meta / 'rosters.csv'):
        if norm(row.get('title')) not in ('val', 'valorant'):
            continue
        game = games.get(ident(row.get('series_id')), {}).get(ident(row.get('game_id')))
        if game and ident(row.get('team_id')) == game['team']:
            player = ident(row.get('player_id'))
            if player:
                game['players'].add(player)
    for sid in list(games):
        for gid, game in list(games[sid].items()):
            if not game or not game['players']:
                errors['games_without_unique_metadata_or_roster'] += 1
                del games[sid][gid]
        if not games[sid]:
            del games[sid]
            dates.pop(sid, None)
    return index, games, dates


def supplements(path, sid, games, errors):
    lookup = {}
    for row in records(path, errors, 'supplement'):
        if row is None:
            continue
        gid, pid = ident(row.get('game_id')), ident(row.get('player_id'))
        if ident(row.get('series_id')) != sid or gid not in games:
            continue
        if pid not in games[gid]['players']:
            continue
        eid = ident(row.get('grid_event_id'))
        if not eid:
            errors['supplements_missing_event_id'] += 1
            continue
        if eid in lookup:
            errors['duplicate_supplement_ids'] += 1
            lookup[eid] = None
            continue
        lookup[eid] = None
        interpolated = row.get('interpolated')
        if isinstance(interpolated, str):
            try:
                interpolated = json.loads(interpolated)
            except ValueError:
                interpolated = None
        interp = obj(interpolated)
        position = obj(interp.get('position'))
        quality = norm(row.get('quality', interp.get('quality')))
        ability = row.get('ability')
        if isinstance(ability, dict):
            ability = ability.get('name')
        if not truth(row.get('in_grid', interp.get('in_grid'))):
            errors['supplements_outside_or_unknown_grid'] += 1
            continue
        if quality not in ('exact', 'high', 'good', 'medium', 'interpolated', 'valid', 'ok', 'observed'):
            errors['supplements_unverified_quality'] += 1
            continue
        if (not isinstance(ability, str) or norm(ability) in ('', 'unknown', 'none', 'null')
                or not ability.isprintable() or len(ability) > 128):
            errors['supplements_unknown_ability'] += 1
            continue
        x, y = position.get('x'), position.get('y')
        try:
            if any(type(v) not in (int, float) or not math.isfinite(v) for v in (x, y)):
                raise ValueError
        except (ValueError, OverflowError):
            errors['supplements_invalid_positions'] += 1
            continue
        lookup[eid] = dict(gid=gid, pid=pid, x=x, y=y, ability=ability.strip(),
                           time=timestamp(row.get('occurred_at')))
    return lookup


def snapshots(event):
    return objects(obj(event.get('seriesState')).get('games'))


def map_bounds(event, gid):
    for game in snapshots(event):
        if ident(game.get('id')) != gid:
            continue
        bounds = obj(obj(game.get('map')).get('bounds'))
        lower, upper = obj(bounds.get('min')), obj(bounds.get('max'))
        values = (lower.get('x'), upper.get('x'), lower.get('y'), upper.get('y'))
        if all(type(v) in (int, float) and math.isfinite(v) for v in values) and values[1] > values[0] and values[3] > values[2]:
            return values
    return None


def game_id(event):
    explicit = ident(event.get('gameId') or event.get('game_id'))
    for key in ('actor', 'target'):
        entity = obj(event.get(key))
        if norm(entity.get('type')) == 'game':
            candidate = ident(entity.get('id'))
            if explicit and candidate and candidate != explicit:
                return ''
            explicit = candidate or explicit
    if explicit:
        return explicit
    games = snapshots(event)
    if len(games) == 1:
        return ident(games[0].get('id'))
    active = [g for g in games if g.get('started') is True and g.get('finished') is False]
    return ident(active[0].get('id')) if len(active) == 1 else ''


def round_id(event):
    for key in ('target', 'actor'):
        entity = obj(event.get(key))
        if norm(entity.get('type')) == 'round':
            return ident(entity.get('id'))
    return ident(event.get('roundId'))


def current_side(event, gid, team, rid, pid=''):
    def team_sides(container):
        values = set()
        for t in objects(container.get('teams')):
            if ident(t.get('id')) != team:
                continue
            values.add(side(t.get('side')))
            for player in objects(t.get('players')):
                if pid and ident(player.get('id')) == pid:
                    values.add(side(player.get('side')))
        return values - {None}

    round_values, values = set(), set()
    for game in snapshots(event):
        if ident(game.get('id')) != gid:
            continue
        values.update(team_sides(game))
        segments = [s for s in objects(game.get('segments')) if norm(s.get('type')) == 'round']
        matching = [s for s in segments if rid and ident(s.get('id')) == rid]
        if not matching:
            matching = [s for s in segments if s.get('started') is True and s.get('finished') is False
                        and (not rid or not ident(s.get('id')))]
        if len(matching) == 1:
            round_values.update(team_sides(matching[0]))
    actor = obj(event.get('actor'))
    if pid and ident(actor.get('id')) == pid:
        actor_side = side(obj(actor.get('state')).get('side'))
        if actor_side:
            round_values.add(actor_side)
    choices = round_values or values
    return next(iter(choices)) if len(choices) == 1 else None


def observe(path, games, lookup, errors):
    result, seen = [], set()
    active = None
    for envelope in records(path, errors, 'event'):
        if not envelope or not isinstance(envelope.get('events'), list):
            errors['invalid_event_envelopes'] += 1
            if active:
                errors['interrupted_rounds'] += 1
            active = None
            continue
        for event in envelope['events']:
            if not isinstance(event, dict):
                errors['malformed_events'] += 1
                if active:
                    errors['interrupted_rounds'] += 1
                active = None
                continue
            kind = event.get('type')
            if kind not in ('game-started-round', 'game-ended-round', 'player-used-ability',
                            'round-started-freezetime', 'round-ended-freezetime'):
                continue
            when = timestamp(event.get('occurredAt')) or timestamp(envelope.get('occurredAt'))
            gid, rid = game_id(event), round_id(event)
            if kind == 'game-started-round':
                if active:
                    errors['incomplete_rounds'] += 1
                active = None
                if gid not in games or not when:
                    if not gid or gid in games:
                        errors['unresolved_round_starts'] += 1
                    continue
                key = (gid, rid or when)
                if key in seen:
                    errors['duplicate_round_starts'] += 1
                    continue
                seen.add(key)
                active = dict(gid=gid, rid=rid, start=when, first=None, side=None,
                              bounds=map_bounds(event, gid))
                if rid:
                    active['side'] = current_side(event, gid, games[gid]['team'], rid)
                continue
            if not active:
                if kind == 'player-used-ability' and ident(event.get('id')) in lookup:
                    errors['casts_without_open_round'] += 1
                continue
            current = active['gid']
            if (gid and gid != current) or (rid and active['rid'] and rid != active['rid']):
                errors['conflicting_round_events'] += 1
                if kind == 'game-ended-round':
                    active = None
                continue
            if kind == 'game-ended-round':
                first = active['first']
                if not when or when < active['start'] or (first and first['time'] > when):
                    errors['invalid_round_windows'] += 1
                elif first:
                    result.append(first)
                else:
                    errors['rounds_without_eligible_cast'] += 1
                active = None
                continue
            if kind != 'player-used-ability':
                if rid and rid == active['rid']:
                    fresh = current_side(event, current, games[current]['team'], rid)
                    if fresh:
                        active['side'] = fresh
                continue
            pid = ident(obj(event.get('actor')).get('id'))
            if pid not in games[current]['players']:
                if not pid:
                    errors['casts_missing_actor'] += 1
                continue
            eid = ident(event.get('id'))
            match = lookup.pop(eid, None)
            if not match or match['gid'] != current or match['pid'] != pid:
                errors['casts_without_exact_eligible_match'] += 1
                continue
            when = when or match['time']
            if not when or when < active['start']:
                errors['casts_invalid_time'] += 1
                continue
            observed = current_side(event, current, games[current]['team'], active['rid'], pid)
            observed = observed or active['side']
            if not observed:
                errors['casts_unknown_side'] += 1
                continue
            if active['first'] is None or when < active['first']['time']:
                active['first'] = dict(time=when, side=observed, ability=match['ability'],
                                       x=match['x'], y=match['y'], bounds=active['bounds'],
                                       source_round=active['rid'])
    if active:
        errors['incomplete_rounds'] += 1
    errors['unmatched_eligible_supplements'] += sum(v is not None for v in lookup.values())
    return result


def build(root, holdout=1):
    root = Path(root).resolve(strict=True)
    errors = Counter()
    index, games, dates = metadata(root, errors)
    observations = {}
    for sid, selected in games.items():
        row = index[sid]
        try:
            supplement = local_path(root, row.get('ability_supplement'))
            feed = local_path(root, row.get('file'))
            lookup = supplements(supplement, sid, selected, errors)
            observations[sid] = observe(feed, selected, lookup, errors)
            for item in observations[sid]:
                item['source_series'] = sid
        except (OSError, ValueError, csv.Error, UnicodeError, EOFError):
            errors['unreadable_series'] += 1
    return report(dates, observations, errors, holdout)


def save(data, output=OUTPUT):
    output = Path(output).resolve()
    if output != OUTPUT.resolve():
        raise ValueError('Only artifacts/scout.json is supported')
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile('w', encoding='utf-8', newline='\n',
                                         dir=OUTPUT.parent, delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(data, stream, ensure_ascii=False, allow_nan=False, indent=2)
            stream.write('\n')
        os.replace(temporary, output)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description='Build offline historical scouting aggregates.')
    parser.add_argument('--data-root', '--data-dir', dest='data_root', required=True, type=Path)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    parser.add_argument('--holdout-series', type=int, default=2)
    args = parser.parse_args()
    try:
        data = build(args.data_root, args.holdout_series)
        save(data, args.output)
    except ImportError:
        print(json.dumps(dict(status='error', reason='missing_dependency')))
        return 1
    except Exception:
        print(json.dumps(dict(status='error', reason='input_or_build_failure')))
        return 1
    p = data['provenance']
    summary = {key: p[key] for key in ('trainSeries', 'holdoutSeries', 'trainRounds', 'holdoutRounds')}
    summary.update(status='ok', drills=len(data['drills']),
                   counters=[n for n in p['notes'] if ': ' in n and n.rsplit(': ', 1)[-1].isdigit()])
    print(json.dumps(summary))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
