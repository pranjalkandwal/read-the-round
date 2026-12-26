# Methodology: from telemetry to pre-match rehearsal

## Problem and design
A coach needs to identify recurring opponent outcomes without reviewing every match manually, and players need to rehearse a decision rather than simply memorize a percentage. Read the Round pairs a historical scouting summary with an interactive holdout exercise. The project focuses on attack-side completed-plant outcomes on one map; it is a deliberate alternative to exact utility landing-location reconstruction.

## Pipeline
1. Stream licensed event records from an authorized local checkout. Match rounds to the relevant team, map, and side. Retain observed freeze-end context and completed plant/round-end evidence.
2. Assign broad site labels from public community coordinate anchors with a radius and separation margin. This is a coarse mapping, not authenticated map geometry; historical patches can change the map. Ambiguous or incomplete records are excluded. N means no observed completed plant, not an attempted site or a failed execute.
3. Separate earlier whole series from later series (ties grouped conservatively). Calculate an overall outcome distribution and, when there are at least eight eligible earlier rounds in an economy bucket, a bucket-specific prior. Otherwise use the overall prior. The most frequent eligible outcome is the baseline.
4. Select later cases chronologically for rehearsal. Present observed pre-action score, match context, relative loadout value, role-grouped compositions, and estimated opening counts before lock. Owned-item profiles are descriptive equipment summaries, not verified buy classes.
5. Reveal observed outcome and timing after the learner locks, with optional prior peek tracked. Compare against the same-case earlier-series baseline, including a no-in-drill-peek subset and confidence misses.

## Evaluation and limitations
Synthetic examples demonstrate mechanics only. The licensed-local build was validated across earlier and held-out series, separately from the synthetic fixture, with desktop and mobile browser tests. The sample sizes are small. We do not claim calibrated probabilities, predictive generalization, improved learning outcomes, causal rotations, intended sites, or exact positions. The historical majority is a simple descriptive comparison, not a trained AI model. Prior information remains available in Scout, so this is self-practice rather than adversarial testing.

## Data and attribution
- [Competition data and proprietary license](https://github.com/cloud9esports/stl-hackathon-2026-grid-starter/blob/main/LICENSE.md): authorized local use only, no raw or reconstructable material redistributed.
- [Community playable-agent metadata](https://valorant-api.com/v1/agents?isPlayableCharacter=true&language=en-US): role names and public agent metadata.
- [Official map overview](https://playvalorant.com/en-us/news/dev/lotus-unearthing-valorant-s-lost-city/) and [historical map patch notes](https://playvalorant.com/en-us/news/game-updates/valorant-patch-notes-12-05/): map context and change limitations. Broad community coordinates are inference anchors only; no Riot artwork or map assets are included.
- [Official hackathon rules](https://cloud9.devpost.com/rules) and [category requirements](https://cloud9.devpost.com/details/submission-specifics).

The demo uses invented teams and events. Authorized judges may rebuild the local licensed analysis using the source and official data, but the public demo does not serve it.
