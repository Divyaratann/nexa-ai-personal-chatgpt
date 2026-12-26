import ast
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.config import settings
from app.security import get_system_setting


FORBIDDEN_MODULES = {
    "os",
    "subprocess",
    "sys",
    "socket",
    "http",
    "urllib",
    "requests",
    "httpx",
    "shutil",
    "pathlib",
    "ctypes",
    "importlib",
    "multiprocessing",
    "threading",
    "pickle",
    "marshal",
    "pty",
    "signal",
    "webbrowser",
    "sqlite3",
    "glob",
}

FORBIDDEN_CALLS = {"eval", "exec", "compile", "__import__", "open", "input", "breakpoint", "globals", "locals", "vars"}
FORBIDDEN_ATTRS = {"__subclasses__", "__bases__", "__mro__", "__globals__", "__builtins__", "__code__", "__class__"}


def _validate_python_ast(code: str) -> None:
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        raise ValueError(f"SyntaxError at line {exc.lineno}: {exc.msg}") from exc

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root_mod = alias.name.split(".")[0]
                if root_mod in FORBIDDEN_MODULES:
                    raise ValueError(f"Security policy blocked import '{alias.name}' in sandbox")
        elif isinstance(node, ast.ImportFrom):
            root_mod = (node.module or "").split(".")[0]
            if root_mod in FORBIDDEN_MODULES:
                raise ValueError(f"Security policy blocked import from '{node.module}' in sandbox")
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in FORBIDDEN_CALLS:
                raise ValueError(f"Security policy blocked call '{node.func.id}()' in sandbox")
        elif isinstance(node, ast.Attribute):
            if node.attr in FORBIDDEN_ATTRS:
                raise ValueError(f"Security policy blocked access to '{node.attr}' in sandbox")


def execute_python_sandbox(db: Session, code: str, timeout_seconds: int | None = None) -> dict[str, Any]:
    enabled = get_system_setting(db, "sandbox_enabled", True)
    if not enabled:
        raise PermissionError("Python code execution sandbox is currently disabled by administrator")

    _validate_python_ast(code)

    timeout = min(10, max(1, timeout_seconds or settings.SANDBOX_TIMEOUT_SECONDS))
    start = time.perf_counter()

    with tempfile.TemporaryDirectory(prefix="nexa_sandbox_") as tmpdir:
        script_path = Path(tmpdir) / "main.py"
        script_path.write_text(code, encoding="utf-8")

        try:
            proc = subprocess.run(
                [sys.executable, "-I", "-B", str(script_path)],
                cwd=tmpdir,
                capture_output=True,
                text=True,
                timeout=timeout,
                env={"PYTHONIOENCODING": "utf-8"},
            )
            elapsed_ms = int((time.perf_counter() - start) * 1000)
            return {
                "success": proc.returncode == 0,
                "exit_code": proc.returncode,
                "stdout": (proc.stdout or "")[:32000],
                "stderr": (proc.stderr or "")[:16000],
                "duration_ms": elapsed_ms,
                "timed_out": False,
            }
        except subprocess.TimeoutExpired as exc:
            elapsed_ms = int((time.perf_counter() - start) * 1000)
            return {
                "success": False,
                "exit_code": -1,
                "stdout": (exc.stdout or "")[:16000] if isinstance(exc.stdout, str) else "",
                "stderr": f"Execution timed out after {timeout}s.",
                "duration_ms": elapsed_ms,
                "timed_out": True,
            }
