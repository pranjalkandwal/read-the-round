"""Aggregate freeze-end equipment from owned items without inferring buy types."""




_RIFLES_SNIPERS = frozenset({
    "bulldog", "guardian", "phantom", "vandal",
    "marshal", "outlaw", "operator",
})

_OTHER_PRIMARY = frozenset({
    "stinger", "spectre", "bucky", "judge", "ares", "odin",
})

_SIDEARMS = frozenset({
    "classic", "shorty", "frenzy", "ghost", "sheriff", "bandit",
})

# Keep this allowlist conservative. Unrecognized names may be weapons.
_NONWEAPONS = frozenset({
    "melee", "knife", "spike",
    "light shields", "heavy shields", "regen shield",
    "light armor", "heavy armor",
    "cloudburst", "updraft", "tailwind", "blade storm",
    "recon bolt", "shock bolt", "owl drone", "hunter's fury",
    "barrier orb", "slow orb", "healing orb", "resurrection",
    "flashpoint", "fault line", "aftershock", "rolling thunder",
    "sky smoke", "incendiary", "stim beacon", "orbital strike",
    "paint shells", "blast pack", "boom bot", "showstopper",
})

_COUNT_KEYS = ("riflesSnipers", "otherPrimary", "sidearmOnly", "unknown")
_SUMMARY_KEYS = frozenset((*_COUNT_KEYS, "profile"))
_TEAM_SIZE = 5


def _classify(player):
    """Return one equipment category for a single player."""
    if not isinstance(player, dict):
        return "unknown"

    inventory = player.get("inventory")
    if not isinstance(inventory, dict):
        return "unknown"

    items = inventory.get("items")
    if not isinstance(items, list):
        return "unknown"

    rifle = other = sidearm = unrecognized = False

    for item in items:
        if not isinstance(item, dict):
            return "unknown"

        quantity = item.get("quantity")
        if type(quantity) is not int or quantity < 0:
            return "unknown"
        if quantity == 0:
            continue

        name = item.get("name")
        if not isinstance(name, str) or not name.strip():
            return "unknown"

        name = name.strip().casefold()
        if name in _RIFLES_SNIPERS:
            rifle = True
        elif name in _OTHER_PRIMARY:
            other = True
        elif name in _SIDEARMS:
            sidearm = True
        elif name not in _NONWEAPONS:
            unrecognized = True

    if rifle and other:
        return "unknown"
    if rifle:
        return "riflesSnipers"
    if other:
        return "otherPrimary"
    if sidearm and not unrecognized:
        return "sidearmOnly"
    return "unknown"


def _profile(counts):
    if counts["riflesSnipers"] >= 4:
        return "Rifle/sniper-heavy"
    if counts["sidearmOnly"] >= 4:
        return "Sidearm-heavy"
    if counts["unknown"]:
        return "Equipment incomplete"
    return "Mixed primary/sidearm"


def validate(summary):
    """Return True for a valid aggregate summary or raise ValueError."""
    if not isinstance(summary, dict) or set(summary) != _SUMMARY_KEYS:
        raise ValueError("Invalid equipment summary keys")

    for key in _COUNT_KEYS:
        value = summary[key]
        if type(value) is not int or not 0 <= value <= _TEAM_SIZE:
            raise ValueError(f"Invalid equipment count for {key}")

    if sum(summary[key] for key in _COUNT_KEYS) != _TEAM_SIZE:
        raise ValueError("Equipment counts must total five")

    if type(summary["profile"]) is not str or summary["profile"] != _profile(summary):
        raise ValueError("Equipment profile does not match counts")

    return True


def _make_summary(counts):
    summary = {**counts, "profile": _profile(counts)}
    validate(summary)
    return summary


def summarize(team):
    """Summarize owned equipment without retaining player or item details."""
    counts = dict.fromkeys(_COUNT_KEYS, 0)
    players = team.get("players") if isinstance(team, dict) else None

    if not isinstance(players, list) or len(players) != _TEAM_SIZE:
        counts["unknown"] = _TEAM_SIZE
    else:
        for player in players:
            counts[_classify(player)] += 1

    return _make_summary(counts)


def demo_summary(counts):
    """Build a synthetic demo summary from a dictionary of four counts."""
    if not isinstance(counts, dict) or set(counts) != set(_COUNT_KEYS):
        raise ValueError("Expected exactly four equipment count keys")

    for key in _COUNT_KEYS:
        if type(counts[key]) is not int:
            raise ValueError(f"Invalid equipment count for {key}")

    return _make_summary(counts)
