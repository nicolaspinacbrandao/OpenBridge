# OpenBridge 0.2.0 — Validation report

Validation performed in the artifact-generation environment on 2026-12-31.

## Passed

- `python -m compileall -q app tests` completed successfully.
- `pytest`: **25 tests passed**.
- `node --check app/static/app.js` completed successfully.
- FastAPI smoke checks returned HTTP 200 for `/api/health`, `/`, `/static/app.js`, and `/static/styles.css`.
- Fix proposal tests cover analyzed-file allowlisting, traversal rejection, workflow-edit rejection, redacted-file rejection, and generated credential rejection.
- Mock GitHub API tests cover branch/commit/PR creation and refusal when the base branch SHA has moved.
- API tests cover fix-plan diff generation and PR creation from a server-stored plan.
- Nemotron client tests verify streaming output behavior and JSON-text repair proposal parsing without relying on native structured-output support.
- CI and import workflow YAML files parsed successfully.
- The exact ZIP extraction script embedded in the bootstrap workflow was run against the delivered archive in a temporary directory; it copied the full source tree to the repository root and removed the ZIP as expected.

## Not performed

- No live NVIDIA inference request was made. The credential previously pasted into the conversation must be revoked; a newly generated key should be configured as a server-side secret.
- No live GitHub write operation or real Pull Request was created. GitHub write operations were tested with mocked API responses.
- No live Docker image build was run because Docker is unavailable in this environment.
- `ruff check` could not be run because Ruff was not installed and package installation was blocked by unavailable network access. The included GitHub Actions CI installs Ruff and runs it.
- The ZIP import workflow was syntax-checked, but not executed against a user's GitHub repository or Actions permissions.

## Functional boundary

OpenBridge 0.2.0 analyzes repositories, drafts bounded replacements for existing analyzed text files, presents a diff, and can create an isolated branch and Pull Request after explicit user confirmation. It does not merge PRs, write to the default branch, run untrusted repository code on the application server, or guarantee that AI-generated fixes are correct.

This report is not a claim of a live production deployment, a live NVIDIA API request, or a verified GitHub write permission. Use the included Actions workflow and review every generated pull request before merging.
