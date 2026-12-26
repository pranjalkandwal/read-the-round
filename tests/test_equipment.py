import unittest
from scout.equipment import (summarize, validate, demo_summary, _classify, _COUNT_KEYS, _RIFLES_SNIPERS, _OTHER_PRIMARY, _SIDEARMS)

class EquipmentTests(unittest.TestCase):
    @staticmethod
    def _item(name, quantity=1, equipped=0, stashed=0):
        return {
            "name": name,
            "quantity": quantity,
            "equipped": equipped,
            "stashed": stashed,
        }

    @classmethod
    def _player(cls, *items):
        return {
            "inventory": {
                "items": [
                    cls._item(item) if isinstance(item, str) else item
                    for item in items
                ]
            }
        }

    def _summarize(self, *players):
        result = summarize({"players": list(players)})
        self.assertTrue(validate(result))
        return result

    def test_weapon_names(self):
        for names, category in (
            (_RIFLES_SNIPERS, "riflesSnipers"),
            (_OTHER_PRIMARY, "otherPrimary"),
            (_SIDEARMS, "sidearmOnly"),
        ):
            for name in names:
                with self.subTest(name=name):
                    self.assertEqual(
                        _classify(self._player(name.title())), category
                    )

    def test_owned_inventory_and_primary_precedence(self):
        player = self._player(
            self._item("Vandal", equipped=0, stashed=1),
            self._item("Classic", equipped=1),
            self._item("Spectre", quantity=0),
            "Heavy Shields",
            "Melee",
        )
        self.assertEqual(_classify(player), "riflesSnipers")

    def test_each_player_counted_once(self):
        result = self._summarize(
            self._player("Vandal", "Classic"),
            self._player("Operator", "Sheriff"),
            self._player("Judge", "Shorty"),
            self._player("Ghost", "Knife", "Spike"),
            self._player("Bandit", "Light Shields", "Cloudburst"),
        )
        self.assertEqual(result, {
            "riflesSnipers": 2,
            "otherPrimary": 1,
            "sidearmOnly": 2,
            "unknown": 0,
            "profile": "Mixed primary/sidearm",
        })

    def test_unknown_items_and_conflicting_primaries(self):
        result = self._summarize(
            self._player("Classic", "Unrecognized Item"),
            self._player("Unrecognized Item"),
            self._player("Phantom", "Odin"),
            self._player("Guardian", "Unrecognized Item"),
            self._player("Spectre", "Unrecognized Item"),
        )
        self.assertEqual(result, {
            "riflesSnipers": 1,
            "otherPrimary": 1,
            "sidearmOnly": 0,
            "unknown": 3,
            "profile": "Equipment incomplete",
        })

    def test_no_owned_weapon(self):
        result = self._summarize(
            self._player(),
            self._player("Knife", "Spike"),
            self._player("Heavy Shields"),
            self._player(self._item("Vandal", quantity=0)),
            self._player("Healing Orb", "Melee"),
        )
        self.assertEqual(result["unknown"], 5)

    def test_invalid_team(self):
        player = self._player("Vandal")
        for team in (
            None, {}, {"players": None}, {"players": "abcde"},
            {"players": [player] * 4}, {"players": [player] * 6},
            {"players": (player,) * 5},
        ):
            with self.subTest(team=team):
                result = summarize(team)
                self.assertTrue(validate(result))
                self.assertEqual(result["unknown"], 5)
                self.assertEqual(result["profile"], "Equipment incomplete")

    def test_invalid_inventory(self):
        for player in (
            None, {}, {"inventory": None}, {"inventory": {}},
            {"inventory": {"items": {}}},
            self._player(None),
            self._player({}),
            self._player({"name": "Ghost"}),
            self._player({"quantity": 1}),
            self._player(self._item(" ", 1)),
            self._player(self._item(None, 1)),
            self._player(self._item("Vandal", True)),
            self._player(self._item("Vandal", -1)),
            self._player(self._item("Vandal", 1.0)),
            self._player(self._item("Vandal", "1")),
            self._player("Vandal", {}),
        ):
            with self.subTest(player=player):
                self.assertEqual(_classify(player), "unknown")

    def test_profiles(self):
        cases = (
            ((5, 0, 0, 0), "Rifle/sniper-heavy"),
            ((4, 0, 0, 1), "Rifle/sniper-heavy"),
            ((0, 1, 4, 0), "Sidearm-heavy"),
            ((0, 0, 4, 1), "Sidearm-heavy"),
            ((3, 0, 1, 1), "Equipment incomplete"),
            ((0, 5, 0, 0), "Mixed primary/sidearm"),
            ((3, 0, 2, 0), "Mixed primary/sidearm"),
            ((0, 0, 0, 5), "Equipment incomplete"),
        )
        for values, expected in cases:
            with self.subTest(values=values):
                counts = dict(zip(_COUNT_KEYS, values))
                result = demo_summary(counts)
                self.assertEqual(result["profile"], expected)
                self.assertTrue(validate(result))
                self.assertNotIn("profile", counts)

    def test_strict_validation(self):
        valid = demo_summary(dict(zip(_COUNT_KEYS, (1, 1, 2, 1))))
        invalid = (
            None,
            {},
            {**valid, "extra": 0},
            {**valid, "riflesSnipers": True},
            {**valid, "otherPrimary": 1.0},
            {**valid, "unknown": "1"},
            {**valid, "unknown": -1, "sidearmOnly": 4},
            {**valid, "unknown": 2},
            {**valid, "profile": "Sidearm-heavy"},
            {**valid, "profile": None},
            {key: value for key, value in valid.items() if key != "unknown"},
        )
        for summary in invalid:
            with self.subTest(summary=summary):
                with self.assertRaises(ValueError):
                    validate(summary)

    def test_invalid_demo_counts(self):
        for counts in (
            None, {}, [1, 1, 2, 1],
            dict(zip(_COUNT_KEYS, (True, 1, 2, 1))),
            dict(zip(_COUNT_KEYS, (0, 0, 0, 4))),
            dict(zip(_COUNT_KEYS, (6, 0, 0, -1))),
        ):
            with self.subTest(counts=counts):
                with self.assertRaises(ValueError):
                    demo_summary(counts)


if __name__ == "__main__":
    unittest.main()
