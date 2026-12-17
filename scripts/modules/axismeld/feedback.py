# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Open the first-party GitHub issue editor. Never read credentials or the clipboard."""
from pathlib import Path
import os
import subprocess
import sys
from urllib.parse import urlencode
import webbrowser


ISSUES = "https://github.com/AngelHob/AxisMeld/issues/new"


def issue_url(chinese):
    sections = (("反馈内容", "操作步骤", "预期结果与实际表现", "截图（可选）") if chinese else
                ("Feedback", "Steps to reproduce", "Expected and actual results", "Screenshots (optional)"))
    return ISSUES + '?' + urlencode({"body": "".join("### " + heading + "\n\n\n" for heading in sections)})


def _windows_browser():
    """Prefer the user's registered browser. Avoid PATH and project-local executables."""
    if sys.platform != "win32":
        return None
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice") as key:
            browser = winreg.QueryValueEx(key, "ProgId")[0]
    except OSError:
        browser = "MSEdgeHTM"
    if browser.startswith("MSEdgeHTM"):
        relative = "Microsoft/Edge/Application/msedge.exe"
    elif browser.startswith("ChromeHTML"):
        relative = "Google/Chrome/Application/chrome.exe"
    else:
        return None
    for name in ("ProgramFiles", "ProgramFiles(x86)"):
        base = os.environ.get(name)
        if base and Path(base).is_absolute():
            program = Path(base) / relative
            if program.is_file():
                return program
    return None


def open_editor(chinese):
    url = issue_url(chinese)
    program = _windows_browser()
    if program is not None:
        try:
            subprocess.Popen([str(program), "--app=" + url], cwd=program.parent, close_fds=True)
            return True
        except OSError:
            pass
    try:
        return webbrowser.open_new(url)
    except (OSError, webbrowser.Error):
        return False
