"""Synthetic tests only. Run python -m unittest discover -s tests -v."""

import csv
import json
import tempfile
import unittest
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import app
from scout.build import build, current_side, local_path
from scout.core import report, tendency, validate, zone


def date(day):
    return datetime(2025, 1, day, tzinfo=timezone.utc)


def observation(day, side, x, y):
    return dict(time=date(day), side=side, x=x, y=y, ability='Example ability')


def write_csv(path, rows):
    with path.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def compressed(path, rows):
    import zstandard
    body = ''.join(json.dumps(row) + '\n' for row in rows).encode()
    path.write_bytes(zstandard.ZstdCompressor().compress(body))


class CoreTests(unittest.TestCase):
    def test_cells_and_empty_sample(self):
        bounds = (0, 9, 0, 9)
        self.assertEqual(zone(0, 9, bounds), 'NW')
        self.assertEqual(zone(4, 4, bounds), 'C')
        self.assertEqual(zone(100, -9, bounds), 'SE')
        empty = tendency('defense', {})
        self.assertIsNone(empty['topZone'])
        self.assertIsNone(empty['topProbability'])
        self.assertEqual(tendency('attack', {'C': 2, 'N': 2})['topZone'], 'N')

    def test_holdout_cannot_change_priors_or_bounds(self):
        dates = {'later': date(3), 'early': date(1), 'middle': date(2)}
        rounds = {'early': [observation(1, 'attack', 0, 0)],
                  'middle': [observation(2, 'attack', 9, 9), observation(2, 'attack', 4, 4)],
                  'later': [observation(3, 'attack', 4, 4)]}
        first = report(dates, rounds, Counter())
        rounds['later'].append(observation(3, 'attack', 9999, -9999))
        second = report(dates, rounds, Counter())
        self.assertEqual(first['tendencies'], second['tendencies'])
        self.assertEqual(second['drills'][0]['actualZone'], 'C')
        self.assertEqual(second['drills'][1]['actualZone'], 'SE')
        self.assertEqual(second['provenance']['trainSeries'], 2)
        self.assertEqual(second['provenance']['trainRounds'], 3)
        self.assertEqual(second['drills'][0]['sample'], 3)
        self.assertNotIn('later', json.dumps(second))

    def test_consistent_verified_training_bounds(self):
        dates = {'a': date(1), 'b': date(2)}
        a = observation(1, 'attack', 4, 4); a['bounds'] = (0, 9, 0, 9)
        b = observation(2, 'attack', 9, 9); b['bounds'] = (0, 999, 0, 999)
        result = report(dates, {'a': [a], 'b': [b]}, Counter())
        self.assertEqual(result['tendencies'][0]['topZone'], 'C')
        self.assertEqual(result['drills'][0]['actualZone'], 'NE')
        self.assertIn('documented map bounds', ' '.join(result['provenance']['notes']))

    def test_insufficient_extent_and_no_side_prior(self):
        dates = {'a': date(1), 'b': date(2)}
        rounds = {'a': [observation(1, 'attack', 1, 1)],
                  'b': [observation(2, 'defense', 9, 9)]}
        result = report(dates, rounds, Counter())
        self.assertEqual(result['provenance']['trainRounds'], 0)
        self.assertEqual(result['drills'], [])
        rounds['a'].append(observation(1, 'attack', 2, 2))
        result = report(dates, rounds, Counter())
        self.assertEqual(result['provenance']['holdoutRounds'], 1)
        self.assertEqual(result['drills'], [])
        self.assertIsNone(result['tendencies'][1]['topZone'])

    def test_drill_limit_and_timestamp_ties(self):
        dates = {'a': date(1), 'b': date(2), 'c': date(2)}
        rounds = {'a': [observation(1, 'attack', 0, 0), observation(1, 'attack', 9, 9)],
                  'b': [observation(2, 'attack', 4, 4)] * 15}
        result = report(dates, rounds, Counter())
        self.assertEqual(result['provenance']['holdoutSeries'], 2)
        self.assertEqual(len(result['drills']), 12)
        self.assertEqual(result['provenance']['holdoutRounds'], 15)

    def test_current_round_over_initial_side(self):
        game = dict(id='g', teams=[dict(id='n', side='attack')], segments=[
            dict(type='round', id='old', teams=[dict(id='n', side='attack')]),
            dict(type='round', id='new', teams=[dict(id='n', side='defense')])])
        event = dict(seriesState=dict(games=[game]))
        self.assertEqual(current_side(event, 'g', 'n', 'new'), 'defense')
        self.assertIsNone(current_side({}, 'g', 'n', 'new'))

    def test_local_references(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                local_path(Path(tmp), '../outside.jsonl')


class PipelineTests(unittest.TestCase):
    def test_synthetic_compressed_series(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            val, meta = root / 'val', root / 'meta'
            val.mkdir()
            meta.mkdir()
            index, games, roster = [], [], []
            for day in (2, 1):
                sid, gid = f's{day}', f'g{day}'
                index.append(dict(series_id=sid, file=sid + '.jsonl.zst',
                                  ability_supplement=sid + '-a.jsonl.zst',
                                  scheduled_start=date(day).isoformat()))
                games.append(dict(title='VALORANT', series_id=sid, game_id=gid, map='Lotus',
                                  team1_id='n', team1_name='NRG', team1_side='attack',
                                  team2_id='o', team2_name='Other', team2_side='defense',
                                  session_valid='true', started_at=date(day).isoformat()))
                roster.append(dict(title='val', series_id=sid, game_id=gid, team_id='n',
                                   player_id='p', character_id='agent', side='attack'))
                feed, supplements = [], []
                for i, (side, x, y) in enumerate([('attack', 0, 0), ('defense', 9, 9),
                                                   ('attack', 4, 4), (None, 5, 5)]):
                    rid = f'r{i}'
                    def emit(second, event):
                        stamp = date(day).replace(minute=i, second=second).isoformat()
                        feed.append(dict(occurredAt=stamp, events=[event]))
                    emit(0, dict(type='game-started-round', actor=dict(type='game', id=gid),
                                 target=dict(type='round', id=rid)))
                    for second in (1, 2, 3):
                        eid = f'e{i}-{second}'
                        position = dict(x=x, y=y, z=0) if second == 2 else dict(x=7, y=1, z=0)
                        supplements.append(dict(series_id=sid, game_id=gid, grid_event_id=eid,
                                                player_id='p', ability=f'Ability {second}',
                                                quality='high', in_grid=second != 1,
                                                interpolated=dict(position=position)))
                        emit(second, dict(type='player-used-ability', id=eid,
                                          actor=dict(id='p', state=dict(side=side))))
                    emit(4, dict(type='game-ended-round', actor=dict(type='game', id=gid),
                                 target=dict(type='round', id=rid)))
                compressed(val / (sid + '.jsonl.zst'), feed)
                compressed(val / (sid + '-a.jsonl.zst'), supplements)
            games.append(dict(games[0], game_id='invalid', session_valid='false'))
            games.append(dict(games[0], game_id='other', map='Other'))
            write_csv(val / 'series.csv', index)
            write_csv(meta / 'games.csv', games)
            write_csv(meta / 'rosters.csv', roster)
            result = build(root)
            self.assertEqual(result['mode'], 'licensed-local')
            self.assertEqual(result['provenance']['trainRounds'], 3)
            self.assertEqual(result['provenance']['holdoutRounds'], 3)
            self.assertEqual([t['sample'] for t in result['tendencies']], [2, 1])
            self.assertEqual([d['actualZone'] for d in result['drills']], ['SW', 'NE', 'C'])
            self.assertTrue(all(d['ability'] == 'Ability 2' for d in result['drills']))
            self.assertIn('invalid_sessions: 1', result['provenance']['notes'])
            self.assertIn('casts_unknown_side: 4', result['provenance']['notes'])
            self.assertNotIn('player_id', json.dumps(result))


class ServerTests(unittest.TestCase):
    def test_demo_and_validation(self):
        demo = app.load_artifact(app.DEMO, 'synthetic')
        self.assertGreaterEqual(len(demo['drills']), 4)
        self.assertEqual({d['side'] for d in demo['drills']}, {'attack', 'defense'})
        demo['drills'][0]['priorCounts']['C'] += 1
        with self.assertRaises(ValueError):
            validate(demo, 'synthetic')

    def test_fallback_and_allowlist(self):
        with tempfile.TemporaryDirectory() as tmp:
            artifact = Path(tmp) / 'scout.json'
            with patch.object(app, 'ARTIFACT', artifact):
                self.assertEqual(app.scout_data()['mode'], 'synthetic')
                artifact.write_text('{"mode":"licensed-local","raw":"private"}', encoding='utf-8')
                status, mime, body = app.route('/api/scout')
                self.assertEqual(status, 200)
                self.assertIn('application/json', mime)
                self.assertEqual(json.loads(body)['mode'], 'synthetic')
                self.assertNotIn(b'private', body)
                artifact.write_text(json.dumps(report({}, {}, Counter())), encoding='utf-8')
                self.assertEqual(app.scout_data()['mode'], 'licensed-local')
        for path in ('/fixtures/demo.json', '/artifacts/scout.json', '/app.py',
                     '/../meta/games.csv', '/%2e%2e/data', '/api/scout/', '/web/index.html'):
            self.assertEqual(app.route(path)[0], 404)


if __name__ == '__main__':
    unittest.main()
