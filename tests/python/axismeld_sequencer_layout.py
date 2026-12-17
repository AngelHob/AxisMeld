# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Background capture and validation of Sequencer views saved in a personal layout."""
from copy import deepcopy
import json
from pathlib import Path
import sys

import bpy

ctx = bpy.context
ops = bpy.ops.workspace
assert __debug__ and bpy.app.background and not bpy.app.online_access
if '--' in sys.argv and sys.argv[sys.argv.index('--') + 1:]:
    src = Path(sys.argv[sys.argv.index('--') + 1]).resolve(strict=True)
    assert bpy.ops.wm.open_mainfile(filepath=str(src), load_ui=True) == {'FINISHED'}
    assert len(ctx.scene.sequence_editor.strips) == 4
screen = ctx.screen
area = max(screen.areas, key=lambda a: a.width * a.height)
if area.type != 'SEQUENCE_EDITOR':
    area.type = 'SEQUENCE_EDITOR'
space = area.spaces.active
assert space.type == 'SEQUENCE_EDITOR'
print('Background dimensions', ctx.window.width, ctx.window.height)


def capture():
    assert ops.axismeld_capture('EXEC_DEFAULT', False) == {'FINISHED'}
    return json.loads(ctx.window_manager.axismeld_layout_buffer)


def seq_page(layout):
    return next(p for a in layout['areas'] for p in a['spaces'] if p['type'] == 'SEQUENCE_EDITOR')


def check(layout, valid=True):
    before = len(bpy.data.workspaces)
    result = ops.axismeld_layout('EXEC_DEFAULT', False, layout=json.dumps(layout), check=True)
    assert result == ({'FINISHED'} if valid else {'CANCELLED'}), (result, valid)
    assert len(bpy.data.workspaces) == before


for mode in ('PREVIEW', 'SEQUENCER', 'SEQUENCER_PREVIEW'):
    space.view_type = mode
    layout = capture()
    page = seq_page(layout)
    assert page.get('sequencer_view') == mode, (mode, page)
    check(layout)

    assert space.view_type == mode

layout = deepcopy(layout)
page = seq_page(layout)
page['preview_height'] = 238
check(layout)

for invalid in (-1, 0, 9, 32768, 2.25, '340', None, False):
    page['preview_height'] = invalid
    check(layout, False)
del page['preview_height']
for invalid in ('', 'TIMELINE', 'PREVIEW ', 1, None, [], {}):
    page['sequencer_view'] = invalid
    check(layout, False)
page['sequencer_view'] = 'PREVIEW'
page['preview_height'] = 240
check(layout, False)
del page['preview_height']
page['type'] = 'CONSOLE'
check(layout, False)
page['type'] = 'SEQUENCE_EDITOR'
del page['sequencer_view']
check(layout)

assert screen == ctx.screen
if ctx.scene.sequence_editor:
    assert len(ctx.scene.sequence_editor.strips) == 4
print('AXISMELD_SEQUENCER_LAYOUT_PASS')
