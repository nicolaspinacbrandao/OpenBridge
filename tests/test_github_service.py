import pytest

from app.github_service import GitHubServiceError, parse_github_repository_url


def test_parses_https_repository_url():
    assert parse_github_repository_url("https://github.com/nicolaspinacbrandao/Minefy-New") == (
        "nicolaspinacbrandao", "Minefy-New"
    )


def test_parses_git_suffix_and_subpath():
    assert parse_github_repository_url("https://github.com/org/repo.git/tree/main/src") == (
        "org", "repo"
    )


@pytest.mark.parametrize(
    "value",
    ["https://gitlab.com/org/repo", "not-a-url", "https://github.com/only-owner"],
)
def test_rejects_invalid_github_urls(value):
    with pytest.raises(GitHubServiceError):
        parse_github_repository_url(value)
