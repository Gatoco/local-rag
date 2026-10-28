"""Smoke check: does the API module's exception surface actually resolve?

ast-only, no imports of the dependency chain (fastapi/pydantic/chroma are not
installed in this venv, so a real import would fail on those first and tell us
nothing about APIException).

Run from the repo root:  python3 tests/smoke_api_exception.py
"""

import ast
import sys
from pathlib import Path

ADAPTER = Path("src/infrastructure/entrypoints/fastapi_adapter.py")
SCHEMAS = Path("src/infrastructure/entrypoints/api_schemas.py")


def names_imported_from(node: ast.AST, module_suffix: str) -> list[str]:
    out = []
    for child in ast.walk(node):
        if not isinstance(child, ast.ImportFrom):
            continue
        if child.module and child.module.endswith(module_suffix):
            out.extend(alias.name for alias in child.names)
    return out


def top_level_definitions(node: ast.AST) -> set[str]:
    return {
        child.name
        for child in node.body
        if isinstance(child, (ast.ClassDef, ast.FunctionDef))
    }


def main() -> int:
    if not ADAPTER.exists() or not SCHEMAS.exists():
        print("FAIL: run from the repo root")
        return 1

    adapter_src = ADAPTER.read_text()
    schemas_src = SCHEMAS.read_text()
    adapter_tree = ast.parse(adapter_src)
    schemas_tree = ast.parse(schemas_src)

    wanted = names_imported_from(adapter_tree, "api_schemas")
    defined = top_level_definitions(schemas_tree)
    missing = [name for name in wanted if name not in defined]

    # APIException must also be constructible with the kwargs the call sites use.
    calls = {
        tuple(sorted(kw.arg for kw in node.keywords if kw.arg))
        for node in ast.walk(adapter_tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "APIException"
    }
    allowed = {("detail", "error", "message"), ("detail", "error", "message", "status_code")}
    bad_calls = calls - allowed

    if missing:
        print(f"FAIL: imported but not defined in api_schemas: {missing}")
        return 1
    if bad_calls:
        print(f"FAIL: APIException called with unsupported kwargs: {sorted(bad_calls)}")
        return 1

    print(f"OK: {len(wanted)} names resolve, {len(calls)} APIException call shape(s) supported")
    return 0


if __name__ == "__main__":
    sys.exit(main())
