from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from momask_api.config import Settings
from momask_api import model_files
from momask_api.model_files import ModelFileError, RequiredFile, ensure_model_files, validate_model_files


TEST_REQUIRED_FILES = [
    RequiredFile("length_estimator/model/finest.tar", 3),
    RequiredFile("rvq/model/net_best_fid.tar", 5),
]


@pytest.fixture(autouse=True)
def small_required_files(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(model_files, "REQUIRED_MODEL_FILES", TEST_REQUIRED_FILES)


def _write_model_zip(path: Path) -> None:
    with zipfile.ZipFile(path, "w") as archive:
        for required in TEST_REQUIRED_FILES:
            archive.writestr(required.relative_path, b"0" * required.size)


def test_ensure_model_files_requires_zip_when_models_are_missing(tmp_path: Path) -> None:
    settings = Settings(
        cache_dir=tmp_path / "cache",
        models_dir=tmp_path / "cache" / "models",
        model_zip_path=None,
        model_lock_timeout_sec=1,
    )

    with pytest.raises(ModelFileError, match="MOMASK_MODEL_ZIP_PATH"):
        ensure_model_files(settings)


def test_ensure_model_files_installs_from_env_zip(tmp_path: Path) -> None:
    zip_path = tmp_path / "humanml3d_models.zip"
    _write_model_zip(zip_path)
    settings = Settings(
        cache_dir=tmp_path / "cache",
        models_dir=tmp_path / "cache" / "models",
        model_zip_path=zip_path,
        model_lock_timeout_sec=1,
    )

    ensure_model_files(settings)

    assert validate_model_files(settings) == []
    assert not (settings.models_dir / ".tmp").exists()


def test_ensure_model_files_uses_existing_valid_models_without_zip(tmp_path: Path) -> None:
    zip_path = tmp_path / "humanml3d_models.zip"
    _write_model_zip(zip_path)
    settings = Settings(
        cache_dir=tmp_path / "cache",
        models_dir=tmp_path / "cache" / "models",
        model_zip_path=zip_path,
        model_lock_timeout_sec=1,
    )
    ensure_model_files(settings)

    settings_without_zip = Settings(
        cache_dir=tmp_path / "cache",
        models_dir=settings.models_dir,
        model_zip_path=None,
        model_lock_timeout_sec=1,
    )

    ensure_model_files(settings_without_zip)

    assert validate_model_files(settings_without_zip) == []
