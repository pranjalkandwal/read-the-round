# JetBrains engineering evidence

## Actual use
PyCharm 2026.3.2 (build PY-263.9005.85) was configured for the project and its Python virtual environment. During release engineering, PyCharm's background inspection analyzed the Python scouting code using the included release audit profile. The first completed inspection identified an invalid two-argument call to the shared one-argument snapshot parser, and five unused imports. The redundant, incorrect fallback was replaced by the existing shared normalizer. Synthetic regression coverage now verifies both supported snapshot shapes and malformed or duplicate observations.

We rebuilt the authorized licensed-local analysis and compared the complete generated artifact locally: it was identical. No licensed artifact or private inspection output is included. A fresh source-only PyCharm inspection finished successfully; its report no longer listed the incorrect-argument or unused-import inspection findings. Type-inference and broad-exception diagnostics remain and are not represented as zero warnings. The CLI exception handling deliberately returns a sanitized failure message rather than dumping potentially sensitive data. Browser and Python regressions verified the candidate.

## Reproduce the inspection
Open the repository in PyCharm. Configure the Python interpreter and dependencies from the README. Choose Code > Analyze Code > Inspect Code with the release profile (or import docs/jetbrains/ReleaseAudit.xml), targeting the scout directory. Alternatively, the [official CLI inspector](https://www.jetbrains.com/help/pycharm/command-line-code-inspector.html) can run a background inspection with the project, profile file, existing output folder, and -d pointing at scout. Do not include proprietary data, personal IDE settings, or raw IDE logs in public artifacts.

## Attribution
The project was designed through Pranjal's direction and feedback. Independent Codex and Antigravity CLI agents helped implement code and tests, and Gemini Neon critiqued sanitized synthetic screenshots. Remy coordinated, reviewed, integrated, tested and triaged the IDE inspection. Those independent CLI calls are not represented as JetBrains Air or Junie usage. PyCharm's source inspection and its corrective development work are the verified JetBrains contribution.
