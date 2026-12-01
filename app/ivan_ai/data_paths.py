"""Persistent per-user storage paths for downloaded local AI assets.

The application bundle may be unpacked into a temporary PyInstaller directory.
Downloaded runtimes and model files therefore belong in a stable user data
directory, never beside the executable or below sys._MEIPASS.
"""
from __future__ import annotations

import os
import platform
from pathlib import Path
from typing import Mapping


def reject_reparse_point(path: str | Path) -> None:
    """Reject symlinks and Windows reparse points anywhere in an existing path."""
    raw_path = Path(path)
    if os.pardir in raw_path.parts:
        raise ValueError("Managed storage paths must not contain parent-directory traversal.")
    absolute_path = Path(os.path.abspath(os.fspath(raw_path)))
    for candidate in (absolute_path, *absolute_path.parents):
        try:
            info = candidate.lstat()
        except FileNotFoundError:
            continue
        attributes = getattr(info, "st_file_attributes", 0)
        if candidate.is_symlink() or bool(attributes & 0x400):
            raise ValueError(
                "Путь хранилища или его родительский каталог не может быть "
                "символической ссылкой или junction."
            )


def get_managed_data_root(
    app_name: str = "IvanAI",
    *,
    environ: Mapping[str, str] | None = None,
    platform_name: str | None = None,
    home: str | Path | None = None,
    create: bool = True,
) -> Path:
    """Return the stable per-user directory reserved for managed model assets.

    Windows uses %LOCALAPPDATA%\<app_name>. Other platforms follow XDG_DATA_HOME
    or ~/.local/share. The directory is created only when explicitly requested.
    """
    if not app_name or app_name in {".", ".."} or any(sep in app_name for sep in ("/", "\\")):
        raise ValueError("app_name must be a single non-empty directory name")
    env = os.environ if environ is None else environ
    system = platform_name or platform.system()
    user_home = Path(home).expanduser() if home is not None else Path.home()

    if system.lower() == "windows":
        base_value = env.get("LOCALAPPDATA", "").strip()
        if base_value:
            base = Path(base_value).expanduser()
        else:
            profile = env.get("USERPROFILE", "").strip()
            base = (Path(profile).expanduser() if profile else user_home) / "AppData" / "Local"
    else:
        xdg_value = env.get("XDG_DATA_HOME", "").strip()
        xdg_path = Path(xdg_value).expanduser() if xdg_value else None
        base = xdg_path if xdg_path is not None and xdg_path.is_absolute() else user_home / ".local" / "share"

    target = base / app_name
    if create:
        reject_reparse_point(target)
        target.mkdir(parents=True, exist_ok=True)
        reject_reparse_point(target)
    return target
