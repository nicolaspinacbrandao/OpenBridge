from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.workspace import FileOperation, WorkspacePlan, WorkspacePlanStore, validate_workspace_plan


def operation(action: str, path: str, content: str | None = None) -> FileOperation:
    return FileOperation(action=action, path=path, reason="Alteração solicitada e justificada.", content=content)


def test_path_validation_rejects_traversal_and_protected_paths():
    for action, path in [("create", "../outside.py"), ("delete", ".env"), ("mkdir", ".github/workflows"), ("create", "/tmp/x.py")]:
        with pytest.raises(ValidationError):
            operation(action, path, "print('safe')" if action == "create" else None)


def test_workspace_plan_supports_file_and_folder_operations():
    plan = WorkspacePlan.model_validate({
        "summary": "Cria documentação e remove arquivo obsoleto com segurança.",
        "pull_request_title": "chore: update docs and clean old file",
        "pull_request_body": "Organiza a documentação, atualiza o código e remove um arquivo sem uso.",
        "operations": [
            {"action": "create", "path": "docs/setup.md", "reason": "Falta um guia de instalação.", "content": "# Setup\n"},
            {"action": "update", "path": "src/main.py", "reason": "Corrige a inicialização.", "content": "print('ready')\n"},
            {"action": "delete", "path": "src/unused.py", "reason": "O arquivo não é mais utilizado.", "content": None},
            {"action": "mkdir", "path": "docs/reference", "reason": "Agrupa documentos relacionados.", "content": None},
            {"action": "rmdir", "path": "src/legacy", "reason": "A pasta contém somente código obsoleto.", "content": None},
        ],
    })
    files = {"src/main.py": "print('broken')\n"}
    tree = ["src/main.py", "src/unused.py", "src/legacy/old.py"]
    validated = validate_workspace_plan(plan, files, tree)
    assert len(validated.operations) == 5


def test_rmdir_refuses_protected_contents():
    plan = WorkspacePlan.model_validate({
        "summary": "Remove uma pasta com arquivos antigos da aplicação.",
        "pull_request_title": "chore: remove old source folder",
        "pull_request_body": "Remove uma pasta obsoleta após revisão humana do conteúdo.",
        "operations": [{"action": "rmdir", "path": "src/private", "reason": "A pasta não é mais usada.", "content": None}],
    })
    with pytest.raises(ValueError, match="protegidos"):
        validate_workspace_plan(plan, {}, ["src/private/.env"])


def test_workspace_plan_store_is_user_scoped():
    plan = WorkspacePlan.model_validate({
        "summary": "Cria um arquivo auxiliar de documentação.",
        "pull_request_title": "docs: add helper note",
        "pull_request_body": "Adiciona uma nota pequena para explicar o fluxo de uso.",
        "operations": [{"action": "create", "path": "docs/note.md", "reason": "Documenta o fluxo.", "content": "# Note"}],
    })
    store = WorkspacePlanStore()
    plan_id = store.put(plan, {"html_url": "https://github.com/acme/demo"}, "base", [], "user-a")
    assert store.get(plan_id, "user-a") is not None
    assert store.get(plan_id, "user-b") is None


def test_create_and_folder_removal_are_blocked_when_tree_is_truncated():
    plan = WorkspacePlan.model_validate({
        "summary": "Cria documentação adicional para a aplicação.",
        "pull_request_title": "docs: add more documentation",
        "pull_request_body": "Inclui um arquivo de documentação adicional no projeto.",
        "operations": [{"action": "create", "path": "docs/extra.md", "reason": "Falta documentação complementar.", "content": "# Extra"}],
    })
    with pytest.raises(ValueError, match="truncada"):
        validate_workspace_plan(plan, {}, ["docs/readme.md"], tree_truncated=True)


def test_update_is_blocked_when_source_contains_redacted_secret():
    plan = WorkspacePlan.model_validate({
        "summary": "Atualiza uma configuração que precisa ser revisada.",
        "pull_request_title": "fix: update redacted config",
        "pull_request_body": "A alteração atualizaria um arquivo de configuração que contém valor sensível.",
        "operations": [{"action": "update", "path": "src/config.py", "reason": "Ajusta a configuração existente.", "content": "VALUE = None\n"}],
    })
    with pytest.raises(ValueError, match="ocultado"):
        validate_workspace_plan(plan, {"src/config.py": "TOKEN = '[REDACTED]'\n"}, ["src/config.py"])


def test_delete_can_remove_tracked_binary_but_secret_files_are_protected():
    binary_delete = WorkspacePlan.model_validate({
        "summary": "Remove um artefato binário obsoleto do repositório.",
        "pull_request_title": "chore: remove obsolete artifact",
        "pull_request_body": "Remove um artefato antigo que não faz mais parte da distribuição.",
        "operations": [{"action": "delete", "path": "assets/old-icon.png", "reason": "O ícone antigo não é mais utilizado.", "content": None}],
    })
    validate_workspace_plan(binary_delete, {}, ["assets/old-icon.png"])
    with pytest.raises(ValidationError):
        operation("create", "config/secrets.json", '{"token":"placeholder"}')


def test_folder_removal_cannot_overlap_child_operation():
    plan = WorkspacePlan.model_validate({
        "summary": "Remove um diretório antigo e tenta mexer em um arquivo filho.",
        "pull_request_title": "chore: remove old directory",
        "pull_request_body": "A proposta precisa ser dividida para evitar operações conflitantes.",
        "operations": [
            {"action": "rmdir", "path": "src/legacy", "reason": "A pasta não é mais utilizada.", "content": None},
            {"action": "update", "path": "src/legacy/keep.py", "reason": "Atualiza um arquivo interno.", "content": "print('new')\n"},
        ],
    })
    with pytest.raises(ValueError, match="propostas separadas"):
        validate_workspace_plan(plan, {"src/legacy/keep.py": "print('old')\n"}, ["src/legacy/keep.py"])
