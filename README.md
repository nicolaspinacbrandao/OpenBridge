# OpenBridge 0.4.0

**A personal AI software-engineering workspace powered by NVIDIA Nemotron and GitHub.**

OpenBridge 0.4.0 adds individual accounts, persistent user/project records, a personal workspace, encrypted per-user GitHub credentials, supervised multi-file operations, and an installable Progressive Web App (PWA). It preserves the existing repository analysis, chat, repair-plan and Pull Request workflow.

## What is new

- Email + password registration and login; each account has isolated projects, sessions, quotas and GitHub credentials.
- Passwords are stored as scrypt hashes. Browser sessions use opaque random tokens stored as SHA-256 digests, `HttpOnly` cookies, `SameSite=Lax`, and CSRF double-submit checks.
- GitHub tokens are encrypted at rest using Fernet derived from the server `SECRET_KEY`. They are never sent to Nemotron and are never embedded in browser JavaScript.
- PostgreSQL persistence for accounts, sessions, projects, GitHub credentials and usage counters. SQLite is for local development only.
- Repository analysis, project history, streaming AI chat and supervised repair. The deterministic scanner also parses Python syntax and JSON/TOML/XML structure without executing project code, and flags selected risky Python patterns such as `shell=True`, `eval`/`exec` and disabled TLS verification.
- Workspace plans can propose creating, updating or deleting files and creating/removing directories. Plans are limited to eight operations, validated against the analyzed tree, scanned for credentials and shown for review.
- Publishing creates a new Git branch and Pull Request. It does not write directly to the default branch. The base commit is checked again before and after publishing.
- Daily per-user usage caps, registration/login throttling, secure response headers, and a mobile-first animated interface.
- PWA installation from a supported browser, in addition to Docker and Render deployment options.

## Important boundaries

OpenBridge does not execute repository code on the web server. It does not run arbitrary Gradle, Maven, npm, shell or Python commands from an analyzed repository. File operations are proposals created by the model, validated by the server, displayed to the user, and published only after the user requests a Pull Request. Review the diff and all GitHub Actions checks before merging.

The workspace snapshot and proposed plans are intentionally short-lived in server memory (default: one hour). Account and project metadata persist in PostgreSQL, but a page reload or server restart can require a fresh repository analysis before chatting or generating another change plan. The project history keeps the completed report, not a full copy of repository files.

Registration currently does not send an email verification or password-reset message. Provide a real transactional email and recovery flow before treating the service as a fully managed public SaaS. Login throttling is per application process; larger deployments should also configure a shared gateway/WAF and centralized rate limiting.

Automated findings are a best-effort scanner, not a guarantee that the repository is secure, correct, or buildable. Nemotron can make mistakes. Model inference, quotas and cost depend on the configured NVIDIA account.

## Requirements

- Python 3.12+ for direct execution, or Docker for container deployment.
- A valid NVIDIA API key with access to the configured Nemotron model.
- Persistent PostgreSQL for production multi-user hosting.
- Optional GitHub Fine-grained Personal Access Token for private repositories and Pull Request publishing.

## Local development

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

Add a new NVIDIA key to `.env`, then start the service:

```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000`. Local SQLite will create `openbridge.db` in the working directory. Do not use this local database for a public deployment.

## Install on Android / mobile

The web app is a PWA, not a native APK. Publish it over HTTPS, open its URL in Chrome on Android, then use **Instalar** in the OpenBridge header or Chrome's `⋮` menu → **Instalar app** / **Adicionar à tela inicial** (the wording depends on the browser). The app gets a home-screen icon and standalone launch window. Browser support determines whether the installation prompt appears.

## Docker

```bash
docker build -t openbridge:0.4.0 .
docker run --rm -p 8000:8000 \
  -e NVIDIA_API_KEY="$NVIDIA_API_KEY" \
  -e SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')" \
  -e DATABASE_URL="postgresql+psycopg://USER:PASSWORD@HOST:5432/openbridge" \
  -e APP_ENV=production \
  openbridge:0.4.0
```

The PostgreSQL database must exist and be reachable by the container. Store all secrets in the deployment platform, not in the image or source repository.

## Render deployment

1. Create or choose a persistent PostgreSQL database on Render or another trusted provider.
2. Import this repository in Render using **New → Blueprint**.
3. In the web service environment, set `DATABASE_URL` to the PostgreSQL connection URL (prefer the provider's internal/private URL when available).
4. Set `NVIDIA_API_KEY` to a newly generated, valid NVIDIA key. Keep `SECRET_KEY` generated by Render; never rotate it casually after users have saved encrypted GitHub tokens, because those tokens must be encrypted with the same key to be read back.
5. Confirm `APP_ENV=production`, deploy, and open the HTTPS service URL.

The Blueprint intentionally does not provision a paid database automatically. If `DATABASE_URL` is missing or points to SQLite in production, startup stops instead of silently storing account data on an ephemeral filesystem. A free web instance may sleep when idle, and availability/wake time depend on the hosting provider's plan.

## NVIDIA configuration

Defaults:

```dotenv
NVIDIA_BASE_URL=https://integrate.api.nvidia.com/v1
NVIDIA_MODEL=nvidia/nemotron-3-ultra-550b-a55b
NVIDIA_MAX_TOKENS=12288
NVIDIA_TEMPERATURE=0.35
NVIDIA_ENABLE_THINKING=true
```

The service streams only the model's user-facing answer content; internal reasoning fields are not sent to the browser. The NVIDIA key remains on the server.

## GitHub integration

Connect a GitHub Fine-grained Personal Access Token in **Integrações**. Grant only the repositories that the user needs:

- Repository metadata: read-only.
- Contents: read-only for repository analysis.
- Contents: read and write for Pull Request branches.
- Pull requests: read and write for opening PRs.

Tokens are per user and encrypted at rest. Users can disconnect/delete their saved token from the integration settings. Do not use the repository import workflow token as an end-user token.

## Configuration reference

- `NVIDIA_API_KEY`: required for AI features.
- `DATABASE_URL`: SQLite for local development; PostgreSQL for production.
- `SECRET_KEY`: required, unique 32+ character secret in production. It also protects stored GitHub credentials.
- `SESSION_DAYS`: session lifetime (1–30 days).
- `DAILY_AI_LIMIT`: maximum calls per feature per user in a rolling 24-hour window.
- `DAILY_GLOBAL_AI_LIMIT`: instance-wide rolling 24-hour AI usage cap to help protect the service owner's provider quota.
- `MAX_REPO_FILES`, `MAX_FILE_BYTES`, `MAX_CONTEXT_CHARS`: repository analysis boundaries.
- `SNAPSHOT_TTL_SECONDS`: lifetime of in-memory repository context and proposed plans.

## Tests

```bash
python -m compileall -q app tests
python -m pip install pytest
pytest
```

GitHub Actions should also run the project's CI workflow, lint, tests and Docker build on the repository after importing the update.

## License

MIT. NVIDIA APIs/models and GitHub services are separate products governed by their own terms.


## Minecraft project factory

OpenBridge 0.4.0 can generate Paper plugins and Fabric mods from a natural-language specification. It creates a GitHub repository under the connected user's account, commits a server-controlled Gradle build and GitHub Actions workflow, compiles the project on GitHub-hosted runners, and uploads the JAR as a 30-day workflow artifact. GitHub permissions required: Repository creation write (or Administration write), Contents write, Workflows write, and Metadata read. Paper and Fabric are supported in this release; Forge and NeoForge are not yet included. The AI-generated code is not guaranteed to compile on the first attempt; the actual result is the GitHub Actions build status.
