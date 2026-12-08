"""Enforces the dependency rules: UI -> application -> services -> drivers/core; core knows nothing else."""

import ast
from pathlib import Path

import pytest

PKG = Path(__file__).resolve().parent.parent / "laser_dashboard"
LAYERS = ["ui", "application", "services", "drivers", "core"]
DEVICE_LIBS = {"serial", "cv2"}

# layer -> top-level packages it may NOT import
FORBIDDEN = {
    "core": {"PySide6", "ui", "application", "services", "drivers", "app", "sim", "config", *DEVICE_LIBS},
    "drivers": {"PySide6", "ui", "application", "services", "app"},
    "services": {"ui", "application", "app"},
    "application": {"ui", "app", "serial", "cv2"},
    "ui": {"app", "services", "drivers", *DEVICE_LIBS},
}


def imports(path: Path):
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            for a in node.names:
                yield a.name
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            yield node.module


def top(module: str) -> str:
    parts = module.split(".")
    if parts[0] == "laser_dashboard" and len(parts) > 1:
        return parts[1]
    return parts[0]


@pytest.mark.parametrize("layer", sorted(FORBIDDEN))
def test_layer_imports(layer):
    offenders = []
    for f in (PKG / layer).rglob("*.py"):
        for mod in imports(f):
            if top(mod) in FORBIDDEN[layer]:
                offenders.append(f"{f.relative_to(PKG)} imports {mod}")
    assert not offenders, offenders


def test_all_layers_exist():
    for layer in LAYERS + ["app", "sim", "config"]:
        assert (PKG / layer / "__init__.py").is_file()
