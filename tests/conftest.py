"""Общие фикстуры тестов."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@pytest.fixture
def project_root() -> Path:
    """Возвращает корень проекта.

    Returns:
        Путь к корневой папке проекта.
    """
    return ROOT


@pytest.fixture
def dataset_csv(project_root: Path) -> Path:
    """Возвращает путь к основному CSV с данными кейса.

    Args:
        project_root: Корень проекта.

    Returns:
        Путь к data/sources.csv.
    """
    return project_root / "data" / "sources.csv"
