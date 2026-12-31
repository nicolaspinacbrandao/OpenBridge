# Security policy

## Supported safeguards

- Keep `NVIDIA_API_KEY` and `OPENBRIDGE_ACCESS_TOKEN` in server-side environment variables or hosting secrets.
- Use HTTPS for every hosted instance.
- Use a GitHub fine-grained token limited to the smallest required repository set.
- For analysis of private repositories, use only `Metadata: Read-only` and `Contents: Read-only`.
- For Pull Request creation, grant `Contents: Read and write` and `Pull requests: Read and write` only for the selected repository.
- GitHub tokens are passed with the request and are not persisted in snapshots or sent to the model.
- Repository content is treated as untrusted prompt data.
- Secret-like values are redacted with heuristic patterns before model submission; this is best-effort, not complete secret scanning.
- AI repair is limited to at most four existing analyzed text files. Secret-bearing files, binary files, and GitHub workflow files are excluded.
- The server never executes repository code. GitHub Actions runs repository checks in GitHub's CI environment.
- Fix proposals are stored temporarily in process memory and expire. No edit is published until the user explicitly confirms PR creation.
- A PR is created on an isolated branch. OpenBridge never pushes directly to the default branch and refuses to publish if the base branch changed after analysis.

## Responsible use

Review every generated diff and every CI result before merging. Do not grant a token access to repositories you do not intend OpenBridge to modify. Rotate any credential that has been exposed. For public deployments, add rate limiting and stronger user authentication; the shared access token alone is not a full multi-user security boundary.

## Reporting a vulnerability

Do not publish secrets or exploitable details in a public issue. Contact the maintainers privately through the repository's security reporting channel.
