from __future__ import annotations

import json
import os
import shutil
import socket
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path

from .config import Settings


@dataclass(frozen=True)
class RequiredFile:
    relative_path: str
    size: int


REQUIRED_MODEL_FILES = [
    RequiredFile("length_estimator/model/finest.tar", 1_745_581),
    RequiredFile("rvq_nq6_dc512_nc512_noshare_qdp0.2/opt.txt", 687),
    RequiredFile("rvq_nq6_dc512_nc512_noshare_qdp0.2/meta/mean.npy", 2_232),
    RequiredFile("rvq_nq6_dc512_nc512_noshare_qdp0.2/meta/std.npy", 2_232),
    RequiredFile("rvq_nq6_dc512_nc512_noshare_qdp0.2/model/net_best_fid.tar", 84_070_519),
    RequiredFile("t2m_nlayer8_nhead6_ld384_ff1024_cdp0.1_rvq6ns/opt.txt", 576),
    RequiredFile("t2m_nlayer8_nhead6_ld384_ff1024_cdp0.1_rvq6ns/model/latest.tar", 55_933_307),
    RequiredFile("tres_nlayer8_ld384_ff1024_rvq6ns_cdp0.2_sw/opt.txt", 601),
    RequiredFile("tres_nlayer8_ld384_ff1024_rvq6ns_cdp0.2_sw/model/net_best_fid.tar", 61_196_511),
]


class ModelFileError(RuntimeError):
    pass


class ModelInstallLock:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.lock_dir = settings.models_dir / ".install.lock"
        self.acquired = False

    def __enter__(self) -> "ModelInstallLock":
        deadline = time.time() + self.settings.model_lock_timeout_sec
        self.settings.models_dir.mkdir(parents=True, exist_ok=True)
        while True:
            try:
                self.lock_dir.mkdir()
                self.acquired = True
                self._write_owner()
                return self
            except FileExistsError:
                self._break_stale_lock_if_allowed()
                if time.time() >= deadline:
                    raise ModelFileError("Timed out waiting for model install lock.")
                time.sleep(1)

    def __exit__(self, exc_type, exc, tb) -> None:
        if self.acquired:
            shutil.rmtree(self.lock_dir, ignore_errors=True)

    def _write_owner(self) -> None:
        owner = {
            "pid": os.getpid(),
            "created_at": time.time(),
            "hostname": socket.gethostname(),
        }
        (self.lock_dir / "owner.json").write_text(json.dumps(owner), encoding="utf-8")

    def _break_stale_lock_if_allowed(self) -> None:
        owner_path = self.lock_dir / "owner.json"
        try:
            owner = json.loads(owner_path.read_text(encoding="utf-8"))
        except Exception:
            owner = {}
        created_at = float(owner.get("created_at", 0) or 0)
        hostname = owner.get("hostname")
        pid = owner.get("pid")
        age = time.time() - created_at
        same_host_dead_pid = hostname == socket.gethostname() and isinstance(pid, int) and not _pid_exists(pid)
        too_old = age > self.settings.model_lock_stale_sec
        if same_host_dead_pid or too_old:
            shutil.rmtree(self.lock_dir, ignore_errors=True)


def _pid_exists(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def checkpoints_t2m_dir(settings: Settings) -> Path:
    return settings.models_dir / "checkpoints" / "t2m"


def validate_model_files(settings: Settings) -> list[str]:
    base = checkpoints_t2m_dir(settings)
    errors: list[str] = []
    for required in REQUIRED_MODEL_FILES:
        path = base / required.relative_path
        if not path.exists():
            errors.append(f"missing: {path}")
            continue
        size = path.stat().st_size
        if size != required.size:
            errors.append(f"size mismatch: {path} expected={required.size} actual={size}")
    return errors


def ensure_model_files(settings: Settings) -> None:
    if not validate_model_files(settings):
        return
    with ModelInstallLock(settings):
        if not validate_model_files(settings):
            return
        if settings.model_zip_path is None:
            errors = validate_model_files(settings)
            raise ModelFileError(
                "MoMask model files are missing or invalid. "
                "Set MOMASK_MODEL_ZIP_PATH to a local humanml3d_models.zip file. "
                f"Validation errors: {'; '.join(errors)}"
            )
        last_error: Exception | None = None
        for _attempt in range(1, 4):
            try:
                _install_from_zip(settings, settings.model_zip_path)
                errors = validate_model_files(settings)
                if errors:
                    raise ModelFileError("; ".join(errors))
                return
            except Exception as exc:
                last_error = exc
                shutil.rmtree(settings.models_dir / ".tmp", ignore_errors=True)
        raise ModelFileError(f"Failed to install or validate MoMask models from MOMASK_MODEL_ZIP_PATH: {last_error}")


def _install_from_zip(settings: Settings, zip_path: Path) -> None:
    zip_path = zip_path.expanduser().resolve()
    if not zip_path.exists():
        raise ModelFileError(f"Model zip does not exist: {zip_path}")

    tmp_dir = settings.models_dir / ".tmp"
    extract_dir = tmp_dir / "extract"
    shutil.rmtree(extract_dir, ignore_errors=True)
    extract_dir.mkdir(parents=True, exist_ok=True)

    try:
        with zipfile.ZipFile(zip_path) as archive:
            archive.extractall(extract_dir)
    except zipfile.BadZipFile as exc:
        raise ModelFileError("Model zip is invalid.") from exc

    install_dir = checkpoints_t2m_dir(settings)
    install_dir.parent.mkdir(parents=True, exist_ok=True)
    staging_dir = settings.models_dir / ".tmp" / "t2m-staging"
    if staging_dir.exists():
        shutil.rmtree(staging_dir)
    staging_dir.mkdir(parents=True)

    for child in extract_dir.iterdir():
        shutil.move(str(child), str(staging_dir / child.name))

    errors = []
    for required in REQUIRED_MODEL_FILES:
        path = staging_dir / required.relative_path
        if not path.exists() or path.stat().st_size != required.size:
            errors.append(required.relative_path)
    if errors:
        raise ModelFileError(f"Extracted model files failed validation: {errors}")

    if install_dir.exists():
        shutil.rmtree(install_dir)
    shutil.move(str(staging_dir), str(install_dir))
    shutil.rmtree(tmp_dir, ignore_errors=True)
