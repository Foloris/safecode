def summarize(stdout: str, stderr: str, exit_code: int, limit: int = 4096) -> dict:
    text = (stdout + "\n" + stderr).strip()
    return {
        "passed": exit_code == 0,
        "exit_code": exit_code,
        "excerpt": text[:limit],
    }
