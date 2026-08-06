# Task 8 Brief — TestFeedback + run_tests 工具

**来源：** `PLAN.md` Task 8

**文件：**
- 创建：`src/safecode_harness/feedback/__init__.py`、`src/safecode_harness/feedback/test_feedback.py`、`src/safecode_harness/tools/tests_runner.py`、`tests/test_feedback.py`（可能已有未完成的测试文件）
- 修改：`src/safecode_harness/tools/router.py` — 接入 `run_tests`

**接口：**
- 产出：`summarize(stdout, stderr, exit_code) -> dict`，含 `passed`、`exit_code`、`excerpt`

**TDD 步骤：**

1. 失败测试（若 `tests/test_feedback.py` 已存在则对齐下列内容）：

```python
from safecode_harness.feedback.test_feedback import summarize

def test_failed_test_summary():
    s = summarize(stdout="FAILED tests/test_x.py::test_y", stderr="", exit_code=1)
    assert s["passed"] is False
    assert s["exit_code"] == 1
    assert "FAILED" in s["excerpt"]

def test_passed_test_summary():
    s = summarize(stdout="1 passed", stderr="", exit_code=0)
    assert s["passed"] is True
```

2. `pytest tests/test_feedback.py -v` 期望 RED（模块不存在）
3. 实现：

```python
def summarize(stdout: str, stderr: str, exit_code: int, limit: int = 4096) -> dict:
    text = (stdout + "\n" + stderr).strip()
    return {
        "passed": exit_code == 0,
        "exit_code": exit_code,
        "excerpt": text[:limit],
    }
```

在 ToolRouter 中接入 `run_tests`：运行可配置命令（默认 `pytest -q`，cwd=workspace root），将 summarize 的 JSON 追加到结果字符串。可用 `tests_runner.py` 封装执行。

4. GREEN：`pytest tests/test_feedback.py -v` PASS；再跑全量 `pytest -q`
5. Commit：`feat: add TestFeedback summarizer`

**约束：** TDD；无网络依赖；YAGNI；工作目录为项目根 `c:\Users\13879\Desktop\项目A`；用 `py -3.12 -m pytest`；国内可用清华镜像。
