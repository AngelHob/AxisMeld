# SPDX-FileCopyrightText: 2026 AxisMeld contributors
#
# SPDX-License-Identifier: GPL-2.0-or-later

import argparse
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/axismeld"))
import preview_version as preview

version = preview.source_version((ROOT / preview.IDENTITY).read_text(encoding="utf-8"))
VERSION_LINE_PATTERN = preview.line_pattern(version)


for valid_line in (
    f"AxisMeld {version} (based on Blender 5.3.0)",
    f"AxisMeld {version} (based on Blender 5.3.0 Alpha)",
    f"AxisMeld {version} (based on Blender 5.3.0 Beta)",
    f"AxisMeld {version} (based on Blender 5.3.0 Release Candidate)",
    f"AxisMeld {version} (based on Blender 4.5.1 LTS)",
):
    assert VERSION_LINE_PATTERN.fullmatch(valid_line), valid_line

for invalid_line in (
    "AxisMeld 0.1.0-dev (based on Blender 5.3.0)",
    "AxisMeld 2026.12.21-RC6 (based on Blender 5.3.0)",
    f"AxisMeld {version} (based on Blender 5.3)",
    f"AxisMeld {version} (based on Blender 5.3.0 Preview)",
    f"AxisMeld {version} (based on Blender 5.3.0 Release)",
    f"AxisMeld {version} (based on Blender 5.3.0 LTS extra)",
):
    assert not VERSION_LINE_PATTERN.fullmatch(invalid_line), invalid_line


parser = argparse.ArgumentParser()
parser.add_argument("--blender", required=True)
args = parser.parse_args()

result = subprocess.run(
    [args.blender, "--version"],
    check=True,
    capture_output=True,
    text=True,
    encoding="utf-8",
)
first_line = result.stdout.splitlines()[0]
assert VERSION_LINE_PATTERN.fullmatch(first_line), first_line
