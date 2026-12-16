# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check that both editing results reopen with their extensions disabled."""
from pathlib import Path
import json
import os
import bpy
import addon_utils
out = Path(os.environ['TIDE_DIR'])
stage = os.environ['TIDE_STAGE']
C = bpy.context
assert bpy.app.background and not bpy.app.online_access and not C.preferences.filepaths.use_scripts_auto_execute
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(
    Path(os.environ['AXISMELD_TEST_ROOT']).resolve())
C.preferences.use_preferences_save = False
assert stage == 'nodes_back'
assert bpy.ops.wm.open_mainfile(filepath=str(out / 'nodes.blend'), load_ui=False, use_scripts=False) == {'FINISHED'}
assert not addon_utils.check('node_wrangler')[1]
assert not any(a.module.endswith('.f2') for a in C.preferences.addons)
mat = bpy.data.materials['Tide_NodeTest']
links = sorted([link.from_node.type, link.to_node.type] for link in mat.node_tree.links)
assert links == json.loads((out / 'tools.json').read_text('utf8'))['links']
assert all(len(C.scene.objects[n].data.polygons) == 1 for n in ('NativeFace', 'F2Face'))
(out / 'nodes_back.json').write_text(json.dumps(dict(links=links, faces=2, addonsRequired=False), indent=2), 'utf8')
print('TIDE_STAGE_OK nodes_back')
