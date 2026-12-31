import pytest

from app.fix_plans import FixPlan, validate_plan_against_snapshot


def make_plan(path="app/example.py", content="print('fixed')\n"):
    return FixPlan.model_validate({
        "summary": "Corrige a saída e preserva o comportamento existente.",
        "pull_request_title": "fix: correct example output",
        "pull_request_body": "Esta alteração corrige a saída do exemplo e mantém o restante comportamento.",
        "changes": [{"path": path, "reason": "Corrige o retorno do método.", "content": content}],
    })


def test_fix_plan_only_replaces_analyzed_file():
    plan = make_plan()
    checked = validate_plan_against_snapshot(plan, {"app/example.py": "print('broken')\n"})
    assert checked.changes[0].path == "app/example.py"


def test_fix_plan_rejects_path_traversal():
    with pytest.raises(ValueError):
        make_plan("../outside.py")


def test_fix_plan_rejects_workflow_edits():
    with pytest.raises(ValueError):
        make_plan(".github/workflows/ci.yml")


def test_fix_plan_rejects_unanalyzed_file():
    with pytest.raises(ValueError, match="não fazia parte da análise"):
        validate_plan_against_snapshot(make_plan(), {"app/other.py": "print('x')"})


def test_fix_plan_rejects_redacted_source_files():
    with pytest.raises(ValueError, match="credenciais ocultadas"):
        validate_plan_against_snapshot(
            make_plan(), {"app/example.py": "API_TOKEN='[REDACTED]'\n"}
        )


def test_fix_plan_rejects_credentials_in_generated_content():
    plan = make_plan(content="API_TOKEN='nvapi-012345678901234567890123456789'\n")
    with pytest.raises(ValueError, match="credencial"):
        validate_plan_against_snapshot(plan, {"app/example.py": "print('broken')\n"})
