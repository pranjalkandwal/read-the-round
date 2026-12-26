"""Synthetic-only regression tests for the Lotus attack lab."""
import copy
import unittest
from collections import Counter
from unittest.mock import patch

from scout import tactical as t


def synthetic_events(outcome="A", wrong_roster=False, missing_freeze=False, defense=False):
    rid = "round-synthetic"
    gid = "game-synthetic"
    own = "team-attack"
    enemy = "team-defense"
    roster = {"team": own, "players": {f"p{i}" for i in range(5)}}
    own_players = [
        {"id": f"p{i}", "character": {"name": f"Agent {i}"},
         "position": {"x": 2686 if i < 3 else 3565, "y": 2927 if i < 3 else 668}}
        for i in range(5)
    ]
    enemy_players = [
        {"id": f"e{i}", "character": {"name": f"Defender {i}"},
         "position": {"x": 9000, "y": 1000}}
        for i in range(5)
    ]
    game = {
        "id": gid,
        "teams": [
            {"id": own, "name": "Example Team", "side": "defender" if defense else "attacker",
             "score": 2, "loadoutValue": 19000, "players": own_players},
            {"id": enemy, "name": "Other Team", "side": "attacker" if defense else "defender",
             "score": 3, "loadoutValue": 20000, "players": enemy_players},
        ],
        "segments": [{"id": rid, "type": "round", "sequenceNumber": 6}],
    }
    def entity(kind, id, **state):
        return {"type": kind, "id": id, "state": {"id": id, **state}}
    round_entity = entity("round", rid, sequenceNumber=6)
    def event(kind, actor, target, game_state=None):
        return {"type": kind, "actor": actor, "target": target, "gameId": gid,
                "seriesState": {"games": [copy.deepcopy(game_state or game)]}}
    events = [event(t.START, entity("game", gid), round_entity)]
    if not missing_freeze:
        events.append(event(t.FREEZE, round_entity, entity("freezetime", "freeze")))
    if outcome != "N":
        plant_game = copy.deepcopy(game)
        x, y = t.SITES[outcome][0] if outcome in t.SITES else (0, 0)
        plant_game["teams"][0]["players"][0]["position"] = {"x": x, "y": y}
        player = "e0" if wrong_roster else "p0"
        events.append(event(t.PLANT, entity("player", player), entity("plantBomb", "plant"), plant_game))
    events.extend([event(t.WIN, entity("team", own), round_entity),
                   event(t.END, entity("game", gid), round_entity)])
    envelopes = [
        {"occurredAt": f"2026-01-01T00:00:{i:02d}Z", "events": [e]}
        for i, e in enumerate(events)
    ]
    return envelopes, {gid: roster}


class TacticalTests(unittest.TestCase):
    def parse(self, **kwargs):
        envelopes, roster = synthetic_events(**kwargs)
        with patch.object(t, "records", return_value=iter(envelopes)):
            return t._series(None, roster, Counter())

    def test_three_distinct_site_anchors_and_ambiguity(self):
        for site, anchors in t.SITES.items():
            self.assertEqual(t.plant_site(anchors[0]), site)
        self.assertIsNone(t.plant_site((0, 0)))
        a, b = t.SITES["A"][0], t.SITES["B"][0]
        self.assertIsNone(t.plant_site(((a[0]+b[0])/2, (a[1]+b[1])/2)))

    def test_plant_and_pre_action_context(self):
        rows, rejected = self.parse(outcome="A")
        self.assertEqual(rejected, 0)
        context, outcome, won, elapsed = rows[0]
        self.assertEqual(outcome, "A")
        self.assertTrue(won)
        self.assertEqual(elapsed, 1)
        self.assertEqual(context["score"], [2, 3])
        self.assertEqual(context["round"], 6)
        self.assertEqual(context["opening"], {"A": 3, "B": 2, "C": 0, "Other": 0})

    def test_snapshot_parser_normalizes_and_rejects_missing_or_duplicate(self):
        game = {"id": "example-game"}
        for games in ([game], {"example-game": game}):
            self.assertEqual(t._snapshot({"seriesState": {"games": games}}, "example-game"), game)
        for games in (None, [], [game, game], ["not a snapshot"], [{"id": "other"}]):
            with self.assertRaises(ValueError):
                t._snapshot({"seriesState": {"games": games}}, "example-game")

    def test_no_plant_is_observed_not_inferred_site(self):
        rows, rejected = self.parse(outcome="N")
        self.assertEqual(rejected, 0)
        self.assertEqual(rows[0][1], "N")
        self.assertIsNone(rows[0][3])

    def test_missing_or_ambiguous_plant_never_counts_as_n(self):
        for args in ({"outcome": "ambiguous"}, {"wrong_roster": True}, {"missing_freeze": True}):
            rows, rejected = self.parse(**args)
            self.assertFalse(rows, args)
            self.assertEqual(rejected, 1, args)

    def test_defense_does_not_enter_attack_sample(self):
        rows, rejected = self.parse(defense=True)
        self.assertEqual(rows, [])
        self.assertEqual(rejected, 0)

    def test_prior_threshold_and_holdout_isolation(self):
        d = t.demo()
        self.assertTrue(t.validate(d, "synthetic"))
        self.assertEqual(d["drills"][0]["prior"]["basis"], "same economy")
        self.assertEqual(d["drills"][1]["prior"]["basis"], "all attacks")
        altered = copy.deepcopy(d)
        altered["drills"][0]["reveal"]["outcome"] = "C"
        self.assertTrue(t.validate(altered, "synthetic"))
        self.assertEqual(altered["scout"], d["scout"])
        altered["drills"][0]["prior"]["counts"]["A"] += 1
        with self.assertRaises(ValueError):
            t.validate(altered, "synthetic")

    def test_schema_rejects_unknown_fields_and_wrong_mode(self):
        d = t.demo()
        with self.assertRaises(ValueError):
            t.validate(d, "licensed-local")
        d["drills"][0]["context"]["futurePosition"] = "bad"
        with self.assertRaises(ValueError):
            t.validate(d, "synthetic")


if __name__ == "__main__":
    unittest.main()
