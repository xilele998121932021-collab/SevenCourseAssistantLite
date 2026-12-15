"""Locate installed Windows browsers for the assistant."""

import os
import winreg
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class BrowserInstallation:
    name: str
    executable: Path
    profile_name: str


APP_PATHS = r"Software\Microsoft\Windows\CurrentVersion\App Paths"
BROWSERS = (
    ("Google Chrome", "ChromeProfile", Path("Google/Chrome/Application/chrome.exe")),
    ("Microsoft Edge", "EdgeProfile", Path("Microsoft/Edge/Application/msedge.exe")),
)


def registered_paths(executable):
    key_name = APP_PATHS + "\\" + executable
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for view in (0, winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            try:
                with winreg.OpenKey(hive, key_name, 0, winreg.KEY_QUERY_VALUE | view) as key:
                    value, kind = winreg.QueryValueEx(key, "")
            except OSError:
                continue
            if kind in (winreg.REG_SZ, winreg.REG_EXPAND_SZ) and value:
                yield Path(os.path.expandvars(value.strip().strip('"')))


def candidate_paths(relative_path):
    yield from registered_paths(relative_path.name)
    for name in ("LOCALAPPDATA", "ProgramW6432", "ProgramFiles", "ProgramFiles(x86)"):
        folder = os.environ.get(name)
        if folder:
            yield Path(folder) / relative_path
    for folder in os.environ.get("PATH", "").split(os.pathsep):
        if folder:
            yield Path(os.path.expandvars(folder.strip().strip('"'))) / relative_path.name


def find_browser():
    for name, profile_name, relative_path in BROWSERS:
        for path in candidate_paths(relative_path):
            try:
                if path.is_absolute() and path.name.lower() == relative_path.name and path.is_file():
                    return BrowserInstallation(name, path, profile_name)
            except (OSError, ValueError):
                continue
    return None
