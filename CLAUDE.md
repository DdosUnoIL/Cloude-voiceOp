# Working on Voice Operator

Releasing a new version:

1. Bump `version` in `.claude-plugin/plugin.json`.
2. Add an entry `## X.Y.Z — date` at the top of `CHANGELOG.md` listing what improved.
3. Commit, tag `vX.Y.Z` and push the tag: `.github/workflows/release.yml` publishes the GitHub Release with that entry.

Run every `tests/test_*.py` with the Voice Operator venv Python before committing.
