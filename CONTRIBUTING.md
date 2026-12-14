# Contributing to BackOnThread

Start with a synthetic project and a conversation that demonstrates the issue. For example, describe what happens when a new chat previews a checkpoint. Report sensitive issues through [private reporting](SECURITY.md).

The plugin lives in `plugins/backonthread/`. Its skill, interactive setup, operation reference, a standard-library helper and its runtime modules and nine HTML templates travel together. Keep both client manifests and marketplace entries consistent. Review [INSTALL.md](INSTALL.md) when changing the first-run experience.

## Developer checks

- Run `python3 -m unittest discover -s tests -v`, `python3 -m unittest discover -s tests/v1 -v` and `sh examples/recovery.sh` from the repository root. The tests exercise the actual bundled helper.
- For browser coverage, install Playwright in a development environment and run `python3 -m playwright install chromium`. Then run the suite again. Confirm the browser test ran. Use `python3 examples/views.py` for synthetic snapshots and `python3 examples/screenshots.py` to refresh screenshots.
- Validate both plugin catalogs with disposable profiles. Install through each client and verify HELP and a read-only preview of a sample project. Never include state, captures from real projects or account credentials.
- Document visible changes and test recovery from existing state. Discuss format changes before implementation. Keep the plugin usable offline after installation.

Include the motivation, test results and any compatibility impact in your pull request. Submit only work you may contribute under MIT. Keep feedback respectful.

## Distribution

Update both plugin versions and the changelog together. Review the plugin inventory, credits and permissions. Require passing compatibility checks and verify the published installation instructions before announcing a release. Preserve previous tags.
