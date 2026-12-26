# AI workflow story: specialize, review, verify

Pranjal wanted an esports project that made a scouting tendency useful to a player, not just another report. He selected the historical attack-scout plus prediction drill and tested the working interface, directed simplification, selected the palette, and set a feature freeze.

The workflow assigned separate responsibilities instead of asking every assistant for the same product. Codex proposed and implemented parser/review code and regression tests. Antigravity's native Gemini model helped with the interface. Gemini Neon reviewed only fictional screenshots and recommended changes; Pranjal approved which ones to implement. Remy integrated and verified changes, including data provenance boundaries and local browser tests.

JetBrains PyCharm was used for a substantive release code audit: its background code inspection found the incorrect snapshot-parser call and unused imports. The correction reused the project's shared normalizer, extended synthetic coverage, and preserved the licensed-local result exactly when rebuilt. A fresh source-only inspection no longer reported those specific findings. The remaining warnings are not described as a clean zero-warning result. The [reproducible JetBrains evidence](docs/JETBRAINS.md) explains the tool and its role.

The discipline mattered more than model count: source-only prompts, fictional examples for critique, human approval of product changes, chronological holdout, and local validation. No independent model is claimed to have been run through JetBrains Air or Junie. The project uses a descriptive majority baseline, not a trained AI prediction model.
