"""Fronteras entre módulos.

Un módulo nunca importa los modelos de otro: usa las funciones públicas de su
`services.py` o eventos de dominio. Y la capa común no depende de ningún módulo.
"""

import ast
from pathlib import Path

from django.conf import settings

MODULES_DIR = Path(settings.BASE_DIR) / "modules"
COMMON_DIR = Path(settings.BASE_DIR) / "common"
PUBLIC_PARTS = ("services",)


def _imported_modules(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.extend(f"{node.module}.{alias.name}" for alias in node.names)
    return names


def _python_files(folder: Path) -> list[Path]:
    return [path for path in folder.rglob("*.py") if "tests" not in path.parts]


def test_a_module_only_uses_the_public_services_of_another() -> None:
    violations = []
    for module_dir in sorted(path for path in MODULES_DIR.iterdir() if path.is_dir()):
        for path in _python_files(module_dir):
            for name in _imported_modules(path):
                parts = name.split(".")
                if len(parts) < 3 or parts[0] != "modules" or parts[1] == module_dir.name:
                    continue
                if parts[2] not in PUBLIC_PARTS:
                    violations.append(f"{path.relative_to(settings.BASE_DIR)} importa {name}")

    assert violations == [], "\n".join(violations)


def test_common_does_not_depend_on_any_module() -> None:
    violations = [
        f"{path.relative_to(settings.BASE_DIR)} importa {name}"
        for path in _python_files(COMMON_DIR)
        for name in _imported_modules(path)
        if name.split(".")[0] == "modules"
    ]

    assert violations == [], "\n".join(violations)


def test_every_module_has_the_same_shape() -> None:
    expected = {"__init__.py", "apps.py", "models.py", "permissions.py"}
    incomplete = {
        module: sorted(expected - {path.name for path in (MODULES_DIR / module).iterdir()})
        for module in settings.MODULES
        if expected - {path.name for path in (MODULES_DIR / module).iterdir()}
    }

    assert incomplete == {}
    assert len(settings.MODULES) == 16
