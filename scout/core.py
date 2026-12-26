"""Aggregate observations into the public v1 contract and validate artifacts."""

import math
from collections import Counter

METRIC = 'First observed utility cast origin'
SIDES = ('attack', 'defense')
IDS = ('NW', 'N', 'NE', 'W', 'C', 'E', 'SW', 'S', 'SE')
LABELS = ('Northwest', 'North', 'Northeast', 'West', 'Center', 'East',
          'Southwest', 'South', 'Southeast')
ZONES = [dict(id=z, label=LABELS[i], row=i // 3, col=i % 3)
         for i, z in enumerate(IDS)]


def tendency(side, counts):
    counts = {z: counts.get(z, 0) for z in IDS}
    sample = sum(counts.values())
    top = max(IDS, key=counts.get) if sample else None
    return dict(side=side, sample=sample, counts=counts, topZone=top,
                topProbability=counts[top] / sample if sample else None)


def extent(rounds):
    if not rounds:
        return None
    xs = [r['x'] for r in rounds]
    ys = [r['y'] for r in rounds]
    bounds = min(xs), max(xs), min(ys), max(ys)
    if not all(math.isfinite(b - a) and b > a
               for a, b in (bounds[:2], bounds[2:])):
        return None
    return bounds


def zone(x, y, bounds):
    xmin, xmax, ymin, ymax = bounds

    def cell(value, low, high):
        value = min(high, max(low, value))
        return min(2, int((value - low) / (high - low) * 3))

    return IDS[(2 - cell(y, ymin, ymax)) * 3 + cell(x, xmin, xmax)]


def report(dates, observations, errors, holdout=1):
    if type(holdout) is not int or holdout < 1:
        raise ValueError('Invalid holdout size')
    ordered = sorted(dates, key=lambda sid: (dates[sid], sid))
    cut = max(1, len(ordered) - holdout) if ordered else 0
    # Keep identical timestamps together. With no earlier group, train only.
    if cut < len(ordered):
        while cut > 0 and dates[ordered[cut - 1]] == dates[ordered[cut]]:
            cut -= 1
        if cut == 0:
            cut = len(ordered)
    train_ids, test_ids = ordered[:cut], ordered[cut:]

    def collect(ids):
        return [r for sid in ids for r in sorted(observations.get(sid, []),
                                                 key=lambda r: r['time'])]

    train, test = collect(train_ids), collect(test_ids)
    verified_bounds = {tuple(r['bounds']) for r in train if r.get('bounds')}
    use_map_bounds = bool(train) and len(verified_bounds) == 1 and all(r.get('bounds') for r in train)
    bounds = next(iter(verified_bounds)) if use_map_bounds else extent(train)
    errors = Counter(errors)
    notes = [
        'Historical NRG Lotus rounds only. Positions describe cast origins, not landing locations.',
        'One earliest matched eligible cast per completed round, including preparation time. Unknown or unavailable observations are excluded.',
        'Side comes from a current event or explicitly identified round snapshot. Starting roster sides are never projected forward.',
        ('The grid uses consistent documented map bounds observed in training snapshots. Higher Y is abstract north; this is not a callout map.' if use_map_bounds else 'The grid uses training-only observed X/Y extent, not verified map bounds. Higher Y is abstract north.'),
        'Positions outside the chosen training/map extent are clipped to the nearest edge. Majority ties use row-major order.',
        'Samples count eligible observed rounds. Small samples are descriptive and do not establish confidence.',
    ]
    for name, ids in (('Training', train_ids), ('Holdout', test_ids)):
        if ids:
            first, last = dates[ids[0]], dates[ids[-1]]
            notes.append(f'{name}: {len(ids)} series, {first.date()} through {last.date()} UTC.')
        else:
            notes.append(f'{name}: 0 series.')
    if not test_ids:
        notes.append('Insufficient distinct chronological series for holdout drills.')
    if bounds is None:
        errors['unusable_training_extent'] += len(train) + len(test)
        train, test = [], []
        notes.append('Insufficient training evidence to establish a two-dimensional grid.')
    counts = {s: Counter() for s in SIDES}
    for r in train:
        counts[r['side']][zone(r['x'], r['y'], bounds)] += 1
    priors = {s: tendency(s, counts[s]) for s in SIDES}
    drills = []
    for r in test:
        side = r['side']
        prior = priors[side]
        if not prior['sample']:
            errors['holdout_without_side_prior'] += 1
            continue
        if len(drills) == 12:
            errors['drill_limit'] += 1
            continue
        drills.append(dict(id=f'round-{len(drills) + 1:02d}', side=side,
                           context=f'Before round: {side} side',
                           sample=prior['sample'], priorCounts=prior['counts'].copy(),
                           baselineZone=prior['topZone'],
                           actualZone=zone(r['x'], r['y'], bounds),
                           evidence=('Observed cast origin in held-out series ' + str(r['source_series']) + ', round ' + str(r.get('source_round') or 'unknown') + '.' if r.get('source_series') else 'Observed cast origin in a held-out historical round.'),
                           ability=r['ability']))
    for side, prior in priors.items():
        if not prior['sample']:
            notes.append(f'Insufficient training evidence for {side}.')
    notes.append('Exclusion and coverage counters use their named units and may overlap.')
    notes.extend(f'{key}: {value}' for key, value in sorted(errors.items()) if value)
    provenance = dict(label='Authorized local historical observations',
                      trainSeries=len(train_ids), holdoutSeries=len(test_ids),
                      trainRounds=len(train), holdoutRounds=len(test), notes=notes)
    result = dict(schemaVersion=1, mode='licensed-local', team='NRG', map='Lotus',
                  metric=METRIC, provenance=provenance, zones=ZONES,
                  tendencies=list(priors.values()), drills=drills)
    return validate(result, 'licensed-local')


def validate(data, mode):
    def require(condition):
        if not condition:
            raise ValueError('Invalid scouting artifact')

    def keys(obj, names):
        require(type(obj) is dict and set(obj) == set(names.split()))

    def number(value):
        require(type(value) is int and value >= 0)

    def string(value, limit=256):
        require(type(value) is str and 0 < len(value) <= limit and value.isprintable())

    def check_counts(counts):
        require(type(counts) is dict and set(counts) == set(IDS))
        for value in counts.values():
            number(value)

    keys(data, 'schemaVersion mode team map metric provenance zones tendencies drills')
    require(type(data['schemaVersion']) is int and data['schemaVersion'] == 1)
    require(mode in ('synthetic', 'licensed-local') and data['mode'] == mode)
    require(data['team'] == ('NRG' if mode == 'licensed-local' else 'Example Team'))
    require(data['map'] == 'Lotus' and data['metric'] == METRIC)
    require(data['zones'] == ZONES)
    for item in data['zones']:
        number(item['row'])
        number(item['col'])
    p = data['provenance']
    keys(p, 'label trainSeries holdoutSeries trainRounds holdoutRounds notes')
    string(p['label'])
    require(type(p['notes']) is list and 0 < len(p['notes']) <= 128)
    for note in p['notes']:
        string(note, 512)
    for field in ('trainSeries', 'holdoutSeries', 'trainRounds', 'holdoutRounds'):
        number(p[field])
    if mode == 'synthetic':
        require('synthetic' in p['label'].lower())
        require(not any(p[k] for k in ('trainSeries', 'holdoutSeries', 'trainRounds', 'holdoutRounds')))
    else:
        require(p['label'] == 'Authorized local historical observations')
        require(not p['trainRounds'] or p['trainSeries'] > 0)
        require(not p['holdoutRounds'] or p['holdoutSeries'] > 0)
    priors = {}
    require(type(data['tendencies']) is list and 1 <= len(data['tendencies']) <= 2)
    for t in data['tendencies']:
        keys(t, 'side sample counts topZone topProbability')
        side = t['side']
        require(side in SIDES and side not in priors)
        number(t['sample'])
        check_counts(t['counts'])
        expected = tendency(side, t['counts'])
        require(t['sample'] == expected['sample'] and t['topZone'] == expected['topZone'])
        prob = t['topProbability']
        if t['sample']:
            require(type(prob) in (float, int) and 0 <= prob <= 1 and
                    math.isclose(prob, expected['topProbability'], abs_tol=1e-9))
        else:
            require(prob is None)
        priors[side] = t
    require(type(data['drills']) is list and len(data['drills']) <= 12)
    if mode == 'licensed-local':
        require(sum(t['sample'] for t in priors.values()) == p['trainRounds'])
        require(len(data['drills']) <= p['holdoutRounds'])
    seen = set()
    for d in data['drills']:
        keys(d, 'id side context sample priorCounts baselineZone actualZone evidence ability')
        for field in ('id', 'context', 'evidence', 'ability'):
            string(d[field])
        require(d['id'] not in seen and d['side'] in SIDES and d['side'] in priors)
        seen.add(d['id'])
        prior = priors[d['side']]
        number(d['sample'])
        check_counts(d['priorCounts'])
        require(d['sample'] == prior['sample'] > 0 and d['priorCounts'] == prior['counts'])
        require(d['baselineZone'] == prior['topZone'] and d['actualZone'] in IDS)
        require(d['context'] == f"Before round: {d['side']} side")
    return data
