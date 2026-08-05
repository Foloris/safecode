from pathlib import Path


def test_gitlab_has_unit_test_job():
    text = Path(".gitlab-ci.yml").read_text(encoding="utf-8")
    assert "unit-test:" in text
