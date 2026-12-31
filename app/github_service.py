"""GitHub repository reading plus supervised branch/PR publishing."""
from __future__ import annotations

import asyncio
import base64
import secrets
from datetime import datetime, timezone
from urllib.parse import quote, urlparse

import httpx

from .config import Settings
from .scanner import redact_secrets, should_include_file


class GitHubServiceError(Exception):
    pass


def parse_github_repository_url(value: str) -> tuple[str, str]:
    parsed = urlparse(value.strip())
    if parsed.scheme not in {"https", "http"} or parsed.netloc.lower() not in {"github.com", "www.github.com"}:
        raise GitHubServiceError("Use a URL do GitHub no formato https://github.com/usuario/repositorio.")
    parts = [part for part in parsed.path.strip("/").split("/") if part]
    if len(parts) < 2:
        raise GitHubServiceError("A URL precisa conter o usuário e o nome do repositório.")
    owner, repo = parts[0], parts[1]
    if repo.endswith(".git"):
        repo = repo[:-4]
    if not owner or not repo or any(c in owner + repo for c in "?#"):
        raise GitHubServiceError("URL de repositório inválida.")
    return owner, repo


class GitHubService:
    def __init__(self, settings: Settings):
        self.settings = settings

    async def fetch_repository(self, repository_url: str, token: str | None = None) -> dict:
        owner, repo = parse_github_repository_url(repository_url)
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "OpenBridge/0.2.0",
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"

        timeout = httpx.Timeout(30.0, connect=10.0)
        async with httpx.AsyncClient(timeout=timeout, headers=headers) as client:
            metadata_response = await client.get(
                f"{self.settings.github_api_base}/repos/{quote(owner)}/{quote(repo)}"
            )
            self._raise_for_github(metadata_response)
            metadata = metadata_response.json()

            branch = metadata.get("default_branch") or "main"
            ref_response = await client.get(
                f"{self.settings.github_api_base}/repos/{quote(owner)}/{quote(repo)}/git/ref/heads/{quote(branch, safe='')}"
            )
            self._raise_for_github(ref_response)
            base_sha = ref_response.json().get("object", {}).get("sha")
            if not base_sha:
                raise GitHubServiceError("O GitHub não informou o commit da branch padrão.")

            tree_response = await client.get(
                f"{self.settings.github_api_base}/repos/{quote(owner)}/{quote(repo)}/git/trees/{quote(branch, safe='')}?recursive=1"
            )
            self._raise_for_github(tree_response)
            tree_payload = tree_response.json()

            tree_entries = tree_payload.get("tree", [])
            paths = [entry.get("path", "") for entry in tree_entries if entry.get("type") == "blob"]
            candidate_entries = [
                entry for entry in tree_entries
                if entry.get("type") == "blob"
                and entry.get("path")
                and should_include_file(entry["path"], entry.get("size"), self.settings.max_file_bytes)
            ]
            candidate_entries.sort(key=lambda entry: self._file_priority(entry["path"]))
            candidate_entries = candidate_entries[: self.settings.max_repo_files]

            semaphore = asyncio.Semaphore(5)

            async def fetch_blob(entry: dict) -> tuple[str, str] | None:
                async with semaphore:
                    blob_url = f"{self.settings.github_api_base}/repos/{quote(owner)}/{quote(repo)}/git/blobs/{quote(entry['sha'])}"
                    response = await client.get(blob_url)
                    if response.status_code != 200:
                        return None
                    payload = response.json()
                    if payload.get("encoding") != "base64":
                        return None
                    try:
                        raw = base64.b64decode(payload.get("content", ""), validate=False)
                        text = raw.decode("utf-8")
                    except (ValueError, UnicodeDecodeError):
                        return None
                    safe_text, _ = redact_secrets(text)
                    return entry["path"], safe_text[: self.settings.max_file_bytes]

            fetched = await asyncio.gather(*(fetch_blob(entry) for entry in candidate_entries))
            files = {path: content for item in fetched if item for path, content in [item]}
            return {
                "repository": metadata,
                "files": files,
                "tree_paths": paths,
                "tree_truncated": bool(tree_payload.get("truncated", False)),
                "base_sha": base_sha,
            }

    @staticmethod
    def _file_priority(path: str) -> tuple[int, int, str]:
        lower = path.lower()
        basename = lower.rsplit("/", 1)[-1]
        priority_names = {
            "readme.md": 0, "readme": 0, "build.gradle.kts": 1,
            "build.gradle": 1, "settings.gradle.kts": 1, "settings.gradle": 1,
            "pom.xml": 1, "pyproject.toml": 1, "package.json": 1,
            "gradle.properties": 2, "requirements.txt": 2,
            "dockerfile": 2, "render.yaml": 2,
        }
        priority = priority_names.get(basename, 5)
        return (priority, lower.count("/"), lower)

    @staticmethod
    def _raise_for_github(response: httpx.Response) -> None:
        if response.status_code in {401, 403}:
            raise GitHubServiceError(
                "O GitHub recusou o acesso. Para analisar repositórios privados, use Contents: Read-only. Para abrir PRs, habilite Contents: Read and write e Pull requests: Read and write. Confira também as permissões da organização."
            )
        if response.status_code == 404:
            raise GitHubServiceError(
                "Repositório não encontrado ou sem permissão de leitura. Confira a URL e, se for privado, informe um token com acesso."
            )
        if response.status_code >= 400:
            if response.status_code == 422:
                raise GitHubServiceError(
                    "O GitHub não aceitou a operação (HTTP 422). Verifique permissões, regras de branch e se já existe uma PR equivalente."
                )
            raise GitHubServiceError(f"Falha ao consultar o GitHub (HTTP {response.status_code}). Tente novamente mais tarde.")

    async def create_pull_request(
        self,
        owner: str,
        repo: str,
        base_branch: str,
        expected_base_sha: str,
        title: str,
        body: str,
        changes: list[dict],
        token: str,
    ) -> dict:
        """Commit validated file replacements to a new branch and open a pull request."""
        if not token or len(token.strip()) < 20:
            raise GitHubServiceError("Informe um Fine-grained Personal Access Token com permissões de escrita.")
        if not changes or len(changes) > 4:
            raise GitHubServiceError("O plano precisa conter de 1 a 4 arquivos alterados.")

        owner_path, repo_path = quote(owner, safe=""), quote(repo, safe="")
        api_repo = f"{self.settings.github_api_base}/repos/{owner_path}/{repo_path}"
        headers = {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token.strip()}",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "OpenBridge/0.2.0",
        }
        timeout = httpx.Timeout(45.0, connect=10.0)
        async with httpx.AsyncClient(timeout=timeout, headers=headers) as client:
            async def call(method: str, path: str, payload: dict | None = None) -> dict:
                response = await client.request(method, f"{api_repo}/{path.lstrip('/')}", json=payload)
                self._raise_for_github(response)
                if response.status_code == 204 or not response.content:
                    return {}
                return response.json()

            current_ref = await call(
                "GET", f"git/ref/heads/{quote(base_branch, safe='')}"
            )
            current_sha = current_ref.get("object", {}).get("sha")
            if current_sha != expected_base_sha:
                raise GitHubServiceError(
                    "A branch principal mudou desde a análise. Faça uma nova análise para evitar sobrescrever alterações recentes."
                )

            base_commit = await call("GET", f"git/commits/{quote(expected_base_sha, safe='')}")
            base_tree_sha = base_commit.get("tree", {}).get("sha")
            if not base_tree_sha:
                raise GitHubServiceError("Não foi possível identificar a árvore do commit base.")

            tree_entries = []
            for change in changes:
                raw = change["content"].encode("utf-8")
                blob = await call(
                    "POST",
                    "git/blobs",
                    {"content": base64.b64encode(raw).decode("ascii"), "encoding": "base64"},
                )
                blob_sha = blob.get("sha")
                if not blob_sha:
                    raise GitHubServiceError(f"O GitHub não criou o blob de {change['path']}.")
                tree_entries.append({
                    "path": change["path"],
                    "mode": "100644",
                    "type": "blob",
                    "sha": blob_sha,
                })

            tree = await call(
                "POST", "git/trees", {"base_tree": base_tree_sha, "tree": tree_entries}
            )
            new_tree_sha = tree.get("sha")
            if not new_tree_sha:
                raise GitHubServiceError("O GitHub não criou a árvore com as alterações.")

            commit = await call(
                "POST",
                "git/commits",
                {
                    "message": f"fix: apply OpenBridge suggestions ({len(changes)} files)",
                    "tree": new_tree_sha,
                    "parents": [expected_base_sha],
                },
            )
            commit_sha = commit.get("sha")
            if not commit_sha:
                raise GitHubServiceError("O GitHub não criou o commit da correção.")

            stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
            branch_name = f"openbridge/fix/{stamp}-{secrets.token_hex(3)}"
            await call(
                "POST",
                "git/refs",
                {"ref": f"refs/heads/{branch_name}", "sha": commit_sha},
            )

            pr_body = (
                body.rstrip()
                + "\n\n---\n"
                + "Criado pelo OpenBridge. As alterações foram geradas por IA e precisam de revisão humana. "
                + "Confira os arquivos e os resultados dos workflows antes de fazer merge."
            )
            try:
                # Close the race where the default branch moves while the AI plan is being published.
                latest_ref = await call(
                    "GET", f"git/ref/heads/{quote(base_branch, safe='')}"
                )
                if latest_ref.get("object", {}).get("sha") != expected_base_sha:
                    raise GitHubServiceError(
                        "A branch principal mudou durante a publicação. A branch temporária foi removida; faça uma nova análise."
                    )
                pull = await call(
                    "POST",
                    "pulls",
                    {
                        "title": title[:120],
                        "head": branch_name,
                        "base": base_branch,
                        "body": pr_body[:8000],
                        "draft": False,
                    },
                )
            except Exception:
                # Best-effort cleanup if PR creation or the final branch check fails.
                try:
                    await call("DELETE", f"git/refs/heads/{quote(branch_name, safe='')}")
                except Exception:
                    pass
                raise

            return {
                "number": pull.get("number"),
                "html_url": pull.get("html_url"),
                "title": pull.get("title", title),
                "head_branch": branch_name,
                "base_branch": base_branch,
                "commit_sha": commit_sha,
                "changed_files": [item["path"] for item in changes],
            }
