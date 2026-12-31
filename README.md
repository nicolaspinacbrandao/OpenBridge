# OpenBridge

**Open-source AI-assisted software engineering, powered by NVIDIA Nemotron 3 Ultra.**

OpenBridge is a self-hostable web application that analyzes GitHub repositories, provides project-aware chat, and prepares supervised source fixes as GitHub pull requests.

> Version 0.2.0 — functional MVP for repository analysis and supervised repair. The AI does not merge changes or modify the default branch.

## Features

- Responsive web UI, including mobile browsers.
- Public and private GitHub repository inspection.
- Deterministic checks for CI, tests, README, wrappers, TODO/FIXME markers, and possible hard-coded credentials.
- Repository-aware Nemotron analysis and chat.
- Supervised repair: describe an issue, generate a structured patch proposal, review a unified diff, and create a pull request.
- A proposal may replace at most four existing text files included in the current analysis snapshot.
- Secret files, binaries, and `.github/workflows` are blocked from AI edits.
- Changes are committed to an isolated `openbridge/fix/...` branch. The default branch is never directly modified.
- The base branch SHA is checked again before publishing; if it changed since analysis, the operation is rejected to avoid overwriting newer work.
- Repository code is not executed by the OpenBridge server. GitHub Actions can run the repository's own CI checks on the resulting pull request.
- NVIDIA Nemotron via the OpenAI-compatible NVIDIA API.
- Optional access token, Dockerfile, Render Blueprint, GitHub Actions CI, and tests.

## Requirements

- Python 3.12+ for local execution.
- NVIDIA API key for the Nemotron endpoint.
- GitHub fine-grained Personal Access Token for private repositories and/or PR creation.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

Set `NVIDIA_API_KEY` in `.env`, then run:

```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000.

## NVIDIA Nemotron

Defaults:

```dotenv
NVIDIA_BASE_URL=https://integrate.api.nvidia.com/v1
NVIDIA_MODEL=nvidia/nemotron-3-ultra-550b-a55b
NVIDIA_MAX_TOKENS=8192
NVIDIA_TEMPERATURE=0.6
NVIDIA_ENABLE_THINKING=true
```

OpenBridge uses the OpenAI Python SDK with an `AsyncOpenAI` client. Analysis and chat use streaming; fix proposals request JSON in the prompt and validate the result with Pydantic before a PR can be created. Internal `reasoning_content` is not exposed. The NVIDIA key stays server-side.

## GitHub permissions

Public repositories can be inspected without a token. For private repositories, use a fine-grained token restricted to the required repository with `Metadata: Read-only` and `Contents: Read-only`.

To create a pull request, the token needs:

- `Contents: Read and write`
- `Pull requests: Read and write`
- `Metadata: Read-only`

The browser sends the token to the OpenBridge server over HTTPS only for GitHub requests. OpenBridge does not persist it, include it in model prompts, or store it in repository snapshots. Use a token limited to the specific repositories you intend to manage.

## Supervised repair workflow

1. Analyze a repository.
2. In **Correção automática**, describe the issue and expected result.
3. Nemotron prepares a structured proposal. The server validates paths, file limits, and potential secrets.
4. Review the diff shown in the UI.
5. Provide a fine-grained GitHub token with write permissions and confirm **Criar Pull Request**.
6. OpenBridge creates an isolated branch, a commit, and a pull request.
7. GitHub Actions runs the checks configured in the repository. Review the diff and CI results before merging.

OpenBridge 0.2.0 does not execute Gradle, Maven, npm, Python scripts, or any code from analyzed repositories. Automated project tests run in GitHub Actions, subject to repository settings and permissions. AI-generated changes may be wrong and require human review.

## Deploy on Render

1. In Render, choose **New → Blueprint** and connect this repository.
2. Render reads `render.yaml` and builds the Docker image.
3. Set `NVIDIA_API_KEY` and a strong `OPENBRIDGE_ACCESS_TOKEN` in the service's secret environment settings.
4. Keep `APP_ENV=production` and use HTTPS.

Do not expose an internet-accessible instance without `OPENBRIDGE_ACCESS_TOKEN`, additional access controls, and suitable usage limits. The shared token is a simple gate, not a full multi-user identity system.

## Tests

```bash
python -m compileall -q app tests
python -m pip install pytest ruff
ruff check app tests
pytest
```

GitHub Actions runs compile checks, lint, tests, and a Docker build on pushes and pull requests targeting the default branches.

## Known limitations

- Repository contexts and fix plans are held in short-lived process memory (30 minutes by default); restarts clear them.
- Large repositories are sampled under configurable file and context limits.
- AI edits are restricted to up to four existing, analyzed, allowlisted text files.
- GitHub workflow files, secrets, binary files, and files not included in the current analysis cannot be modified automatically.
- Secret detection is heuristic and cannot guarantee that every credential is found. Rotate exposed credentials.
- NVIDIA controls endpoint availability, model access, quotas, and pricing.

## License

OpenBridge source is licensed under the MIT License. NVIDIA Nemotron and the NVIDIA API are separate services and remain subject to NVIDIA's terms.

## Português

See [`README.pt-BR.md`](README.pt-BR.md) for the Portuguese guide.
