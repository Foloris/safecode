from safecode_harness.feedback.test_feedback import summarize


def test_failed_test_summary():
    s = summarize(stdout="FAILED tests/test_x.py::test_y", stderr="", exit_code=1)
    assert s["passed"] is False
    assert s["exit_code"] == 1
    assert "FAILED" in s["excerpt"]


def test_passed_test_summary():
    s = summarize(stdout="1 passed", stderr="", exit_code=0)
    assert s["passed"] is True
