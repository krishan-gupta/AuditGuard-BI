"""AST-hardened Python sandbox with multiprocessing spawn isolation and 5s timeout."""

from __future__ import annotations

import ast
import io
import json
import math
import multiprocessing
import time
import traceback
from contextlib import redirect_stdout
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats as scipy_stats

from backend.core.schemas import SandboxResult

BLOCKED_AST_NODES = (
    ast.Import,
    ast.ImportFrom,
    ast.Global,
    ast.Nonlocal,
)

BLOCKED_NAMES = frozenset(
    {
        "open",
        "exec",
        "eval",
        "compile",
        "__import__",
        "input",
        "breakpoint",
        "exit",
        "quit",
        "globals",
        "locals",
        "vars",
        "dir",
        "getattr",
        "setattr",
        "delattr",
        "memoryview",
        "type",
        "object",
        "super",
        "os",
        "sys",
        "subprocess",
        "shutil",
        "pathlib",
        "socket",
        "requests",
        "urllib",
        "pickle",
    }
)

BLOCKED_PANDAS_IO_METHODS = frozenset(
    {
        "to_csv",
        "to_excel",
        "to_pickle",
        "to_sql",
        "to_parquet",
        "to_json",
        "to_hdf",
        "to_feather",
        "read_csv",
        "read_excel",
        "read_pickle",
        "read_sql",
        "read_parquet",
        "read_json",
        "read_hdf",
        "read_feather",
    }
)

SAFE_INTERNAL_IMPORT_PREFIXES = (
    "pandas",
    "numpy",
    "scipy",
    "math",
    "datetime",
    "re",
    "collections",
    "itertools",
    "functools",
    "warnings",
    "operator",
    "numbers",
    "decimal",
    "fractions",
    "statistics",
    "copy",
    "enum",
    "typing",
    "abc",
    "dateutil",
    "pytz",
    "tzdata",
    "zoneinfo",
    "_strptime",
    "calendar",
    "time",
    "locale",
    "unicodedata",
)

_REAL_IMPORT = __import__


def _safe_internal_import(
    name: str,
    globals: dict[str, Any] | None = None,
    locals: dict[str, Any] | None = None,
    fromlist: tuple[str, ...] = (),
    level: int = 0,
) -> Any:
    """Allow only internal Pandas/NumPy/SciPy lazy stdlib imports; block everything else."""
    root = name.split(".")[0]
    if root in SAFE_INTERNAL_IMPORT_PREFIXES:
        return _REAL_IMPORT(name, globals, locals, fromlist, level)
    raise ImportError(f"Import of '{name}' is blocked in sandbox.")


SAFE_BUILTINS = {
    "__import__": _safe_internal_import,
    "abs": abs,
    "all": all,
    "any": any,
    "bool": bool,
    "dict": dict,
    "enumerate": enumerate,
    "float": float,
    "int": int,
    "isinstance": isinstance,
    "len": len,
    "list": list,
    "max": max,
    "min": min,
    "pow": pow,
    "range": range,
    "round": round,
    "set": set,
    "sorted": sorted,
    "str": str,
    "sum": sum,
    "tuple": tuple,
    "zip": zip,
    "print": print,
    "Exception": Exception,
    "ValueError": ValueError,
    "KeyError": KeyError,
    "TypeError": TypeError,
    "ZeroDivisionError": ZeroDivisionError,
    "None": None,
    "True": True,
    "False": False,
}


def sanitize_json(obj: Any) -> Any:
    """Recursively convert NumPy/Pandas types to JSON-serializable Python natives."""
    if obj is None:
        return None
    if isinstance(obj, bool):
        return obj
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating, float)):
        val = float(obj)
        if math.isnan(val) or math.isinf(val):
            return None
        return val
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if isinstance(obj, (pd.Timestamp,)):
        return obj.isoformat()
    if isinstance(obj, np.ndarray):
        return [sanitize_json(x) for x in obj.tolist()]
    if isinstance(obj, pd.Series):
        return [sanitize_json(x) for x in obj.tolist()]
    if isinstance(obj, pd.DataFrame):
        return [sanitize_json(rec) for rec in obj.to_dict(orient="records")]
    if isinstance(obj, dict):
        return {str(k): sanitize_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [sanitize_json(v) for v in obj]
    if hasattr(obj, "item"):
        try:
            return sanitize_json(obj.item())
        except Exception:
            pass
    if isinstance(obj, (str, int)):
        return obj
    return str(obj)


def validate_code_ast(code: str) -> tuple[bool, str | None]:
    """Validate Python code against AST security rules."""
    if not code or not code.strip():
        return False, "Empty code provided."

    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return False, f"SyntaxError at line {exc.lineno}: {exc.msg}"

    for node in ast.walk(tree):
        if isinstance(node, BLOCKED_AST_NODES):
            return (
                False,
                f"SecurityError: Statement '{type(node).__name__}' is not allowed in sandbox.",
            )

        if isinstance(node, ast.Name) and node.id in BLOCKED_NAMES:
            return (
                False,
                f"SecurityError: Access to '{node.id}' is blocked in sandbox.",
            )

        if isinstance(node, ast.Attribute):
            if node.attr.startswith("__"):
                return (
                    False,
                    f"SecurityError: Dunder attribute '{node.attr}' is blocked in sandbox.",
                )
            if node.attr in BLOCKED_PANDAS_IO_METHODS:
                return (
                    False,
                    f"SecurityError: Pandas I/O method '{node.attr}' is blocked in sandbox.",
                )

        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in BLOCKED_NAMES:
                return (
                    False,
                    f"SecurityError: Calling '{node.func.id}' is blocked in sandbox.",
                )

    return True, None


def _load_dataframe_robust(csv_path: str) -> pd.DataFrame:
    """Load CSV with UTF-8 / ISO-8859-1 fallback."""
    try:
        return pd.read_csv(csv_path, encoding="utf-8", low_memory=False)
    except UnicodeDecodeError:
        return pd.read_csv(csv_path, encoding="latin-1", encoding_errors="replace", low_memory=False)


def _sandbox_worker(code: str, csv_path: str, result_queue: Any) -> None:
    """Top-level spawn-safe worker executing validated code inside restricted globals."""
    stdout_buffer = io.StringIO()
    try:
        df = _load_dataframe_robust(csv_path)
        result_dict: dict[str, Any] = {}
        exec_globals: dict[str, Any] = {
            "__builtins__": SAFE_BUILTINS,
            "df": df,
            "pd": pd,
            "np": np,
            "scipy_stats": scipy_stats,
            "math": math,
            "result": result_dict,
        }

        compiled = compile(code, "<sandbox>", "exec")
        with redirect_stdout(stdout_buffer):
            exec(compiled, exec_globals, exec_globals)

        raw_result = exec_globals.get("result", result_dict)
        if not isinstance(raw_result, dict):
            raw_result = {"value": raw_result}

        sanitized = sanitize_json(raw_result)
        if isinstance(sanitized, dict) and isinstance(sanitized.get("table"), list):
            sanitized["table"] = sanitized["table"][:50]

        # Verify JSON serializability
        json.dumps(sanitized)

        stdout_text = stdout_buffer.getvalue()
        if len(stdout_text) > 4000:
            stdout_text = stdout_text[:4000] + "\n...[truncated]"

        result_queue.put(
            {
                "success": True,
                "stdout": stdout_text,
                "result": sanitized,
                "error_type": None,
                "error_message": None,
                "traceback": None,
            }
        )
    except Exception as exc:
        tb_str = traceback.format_exc()
        sb_frames = [
            frame
            for frame in traceback.extract_tb(exc.__traceback__)
            if frame.filename == "<sandbox>"
        ]
        if sb_frames:
            ln = sb_frames[-1].lineno
            code_lines = code.splitlines()
            if ln is not None and 1 <= ln <= len(code_lines):
                tb_str = f"Failing sandbox line {ln}: {code_lines[ln - 1].strip()}\n{tb_str}"
        if len(tb_str) > 3000:
            tb_str = tb_str[:3000] + "\n...[truncated]"
        stdout_text = stdout_buffer.getvalue()[:2000]
        result_queue.put(
            {
                "success": False,
                "stdout": stdout_text,
                "result": {},
                "error_type": type(exc).__name__,
                "error_message": str(exc),
                "traceback": tb_str,
            }
        )


def execute_in_sandbox(
    code: str, csv_path: str, timeout: int = 5
) -> SandboxResult:
    """Validate AST and execute Python code in an isolated spawned process."""
    start = time.perf_counter()

    valid, error_msg = validate_code_ast(code)
    if not valid:
        elapsed = int((time.perf_counter() - start) * 1000)
        return SandboxResult(
            success=False,
            error_type="SecurityOrSyntaxError",
            error_message=error_msg,
            traceback=error_msg,
            latency_ms=elapsed,
        )

    effective_timeout = timeout
    try:
        csv_bytes = Path(csv_path).stat().st_size
        if csv_bytes > 60 * 1024 * 1024:
            effective_timeout = max(timeout, 60)
        elif csv_bytes > 30 * 1024 * 1024:
            effective_timeout = max(timeout, 45)
        elif csv_bytes > 10 * 1024 * 1024:
            effective_timeout = max(timeout, 30)
    except OSError:
        pass

    ctx = multiprocessing.get_context("spawn")
    result_queue = ctx.Queue()
    proc = ctx.Process(
        target=_sandbox_worker,
        args=(code, str(csv_path), result_queue),
        daemon=True,
    )
    proc.start()
    proc.join(timeout=effective_timeout)

    if proc.is_alive():
        proc.terminate()
        proc.join(timeout=2)
        elapsed = int((time.perf_counter() - start) * 1000)
        return SandboxResult(
            success=False,
            error_type="TimeoutError",
            error_message=f"Execution exceeded {effective_timeout}-second limit.",
            traceback=f"TimeoutError: Execution exceeded {effective_timeout}-second limit.",
            latency_ms=elapsed,
        )

    elapsed = int((time.perf_counter() - start) * 1000)
    if result_queue.empty():
        return SandboxResult(
            success=False,
            error_type="ProcessCrashError",
            error_message=f"Sandbox process exited with code {proc.exitcode} without returning output.",
            traceback=f"ProcessCrashError: exitcode={proc.exitcode}",
            latency_ms=elapsed,
        )

    payload = result_queue.get()
    return SandboxResult(
        success=payload["success"],
        stdout=payload["stdout"],
        result=payload["result"],
        error_type=payload["error_type"],
        error_message=payload["error_message"],
        traceback=payload["traceback"],
        latency_ms=elapsed,
    )
