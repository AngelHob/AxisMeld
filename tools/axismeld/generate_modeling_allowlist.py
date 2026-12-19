# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Generate the explicit native M3 allowlist; --check fails on source drift."""
from pathlib import Path
import argparse
import json
import sys

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / 'scripts/modules'))
from axismeld.modeling_registry import SPECS
from axismeld import mask_menu

parser = argparse.ArgumentParser()
parser.add_argument('--check', action='store_true')
args = parser.parse_args()
target = root / 'source/blender/editors/space_view3d/view3d_axismeld_modeling_commands.inc'
expected = ('/* Generated from the trusted M3 registry; no prefix or arbitrary operator admission. */\n' +
            ''.join('"' + identifier + '",\n' for identifier in sorted(SPECS)))
if args.check:
    if not target.exists() or target.read_text(encoding='utf8') != expected:
        raise SystemExit('Native M3 allowlist is stale')
else:
    target.write_text(expected, encoding='utf8')
print(f'Native M3 allowlist: {len(SPECS)} explicit commands')

# The extra tool menus are strict subsets. Most leaves use ordinary M3 commands,
# so allowing command IDs alone would admit a valid operation in the wrong slot.
mask_target = target.with_name('view3d_axismeld_mask_rows.inc')
mask_rows = tuple(mask_menu.slots())
mask_source = '/* Generated from mask_menu.py. Preserve parent, direction and semantics. */\n'
mask_source += ''.join('{' + ', '.join(map(json.dumps, row)) + '},\n' for row in mask_rows)
if args.check:
    if not mask_target.exists() or mask_target.read_text(encoding='utf8') != mask_source:
        raise SystemExit('Native selection mask rows are stale')
else:
    mask_target.write_text(mask_source, encoding='utf8')
print(f'Selection masks: {len(mask_rows)} radial items')
