from app.scanner import build_repository_context, collect_findings, redact_secrets, should_include_file


def test_redacts_nvidia_and_assignment_secrets():
    source = 'NVIDIA_API_KEY="nvapi-abcdefghijklmnopqrstuvwxyz123456"\npassword=verylongsecretvalue'
    result, found = redact_secrets(source)
    assert found is True
    assert "nvapi-abcdefghijklmnopqrstuvwxyz123456" not in result
    assert "verylongsecretvalue" not in result
    assert "[REDACTED" in result


def test_skips_env_files_and_build_output():
    assert should_include_file(".env", 200, 1000) is False
    assert should_include_file("build/classes/Main.class", 200, 1000) is False
    assert should_include_file("src/Main.java", 200, 1000) is True


def test_collects_missing_ci_and_tests():
    findings = collect_findings({"README.md": "Hello"}, ["README.md", "src/Main.java"])
    titles = {finding.title for finding in findings}
    assert "CI workflow not found" in titles
    assert "Test suite not detected" in titles


def test_build_context_obeys_character_limit():
    context = build_repository_context({"full_name": "owner/repo", "default_branch": "main"}, {"README.md": "x" * 8000}, ["README.md"], 1200)
    assert len(context) <= 1300
    assert "owner/repo" in context


def test_detects_python_syntax_and_malformed_json_without_execution():
    findings = collect_findings(
        {"src/broken.py": "def broken(:\n    pass\n", "config.json": '{"enabled": tru}'},
        ["src/broken.py", "config.json", "tests/test_sample.py", ".github/workflows/ci.yml", "README.md"],
    )
    issues = {(item.title, item.detail) for item in findings}
    assert any(title == "Python syntax error" and "src/broken.py:1" in detail for title, detail in issues)
    assert any(title == "Invalid JSON document" and "config.json:1" in detail for title, detail in issues)


def test_flags_high_risk_python_patterns():
    findings = collect_findings(
        {"src/run.py": "import subprocess\nsubprocess.run(user_input, shell=True)\n"},
        ["src/run.py", "tests/test_run.py", "README.md", ".github/workflows/ci.yml"],
    )
    assert any(item.title == "Subprocess shell execution detected" for item in findings)
