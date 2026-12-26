# Methodology: historical opponent evidence review

## Problem and design

A coach has limited preparation time and needs an understandable historical pattern, the cases that support or contradict it, and explicit uncertainty. Read the Round focuses on attack-side completed-plant outcomes on one map. It does not reconstruct exact utility trajectories or recommend a tactical call.

## Pipeline

1. Stream licensed event records from an authorized local checkout. Match rounds to the relevant team, map, and side. Retain observed freeze-end context and completed plant/round-end evidence.
2. Assign broad site labels from public community coordinate anchors with a radius and separation margin. Historical map geometry can differ. Ambiguous or incomplete records are excluded; N means no observed completed plant, not an attempted site or failed execute.
3. Split whole series chronologically, keeping date ties together. Calculate earlier outcome distributions overall and by relative team equipment value; Even means attacking and defending totals differ by 5,000 or less. Use the case's loadout group when it contains at least eight eligible earlier attacks, otherwise the overall earlier distribution. The reference comprises every outcome tied for the largest count. The threshold is a practical fallback rule, not a guarantee of statistical reliability.
4. Select later cases chronologically. Brief, Cases and Review share the selected loadout scope. Each case displays score, relative loadouts, role-grouped lineups, coarse opening counts, observed outcome/time, and the earlier reference. Owned-item profiles describe equipment, not verified buy classes. The outcome can be hidden for discussion but there is no accuracy or confidence score.
5. Review compares distributions for the earlier scope and the selected later cases. A match means the observed outcome is among the most frequent in that case's earlier sample, including ties. Cases with no earlier reference are excluded from the matched denominator and identified separately. The table links to the observed evidence.

## Evaluation and limitations

Synthetic examples demonstrate interface behavior only. The authorized licensed-local build was tested separately with desktop and mobile browser regressions. Selected later cases are not exhaustive or a representative sample of later attacks. These counts describe history, not calibrated probabilities, predictive generalization, learning improvement, causal rotations, intended sites, precise positions, or prescribed decisions. The historical reference is a descriptive comparison, not a trained AI model.

## Data and attribution
- [Competition data and proprietary license](https://github.com/cloud9esports/stl-hackathon-2026-grid-starter/blob/main/LICENSE.md): authorized local use only, no raw or reconstructable material redistributed.
- [Community playable-agent metadata](https://valorant-api.com/v1/agents?isPlayableCharacter=true&language=en-US): role names and public agent metadata.
- [Official map overview](https://playvalorant.com/en-us/news/dev/lotus-unearthing-valorant-s-lost-city/) and [historical map patch notes](https://playvalorant.com/en-us/news/game-updates/valorant-patch-notes-12-05/): map context and change limitations. Broad community coordinates are inference anchors only; no Riot artwork or map assets are included.
- [Official hackathon rules](https://cloud9.devpost.com/rules) and [category requirements](https://cloud9.devpost.com/details/submission-specifics).

The demo uses invented teams and events. Authorized judges may rebuild the local licensed analysis using the source and official data, but the public demo does not serve it.
