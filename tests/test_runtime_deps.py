"""Every third-party package imported by app/ must be a runtime dependency. Render installs with --no-dev, so a
dev-only package imported by the app crashes production while every local test passes (that happened: httpx)."""

import ast
import sys
import tomllib
from importlib.metadata import packages_distributions
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_app_imports_only_declared_runtime_dependencies():
    deps = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["dependencies"]
    declared = {d.split("[")[0].split(">")[0].split("=")[0].split("<")[0].strip().lower() for d in deps}
    dist_of = packages_distributions()
    # Packages that arrive with a declared one (FastAPI brings pydantic and starlette, mcp brings httpx2, ...).
    transitive = {"pydantic", "starlette", "sqlalchemy", "anyio", "httpx2", "multipart", "jwt", "mcp_types"}
    missing = set()
    for path in (ROOT / "app").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                [node.module] if isinstance(node, ast.ImportFrom) and node.module and node.level == 0 else []
            for name in names:
                top = name.split(".")[0]
                if top == "app" or top in sys.stdlib_module_names or top in transitive:
                    continue
                dists = {d.lower() for d in dist_of.get(top, [top])}
                if not dists & declared:
                    missing.add(f"{top} (in {path.name})")
    assert not missing, f"imported by app/ but not a runtime dependency: {sorted(missing)}"
