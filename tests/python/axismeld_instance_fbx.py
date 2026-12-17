# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read prior GLB/FBX exports, then test a shared, identically assigned FBX mesh.

Run under an isolated offline background host with -- --baseline|--current and
the output folder of axismeld_instance_compatibility.py. Use a fresh cwd.
"""
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
import sys

import bpy


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def check(path):
    assert bpy.ops.wm.read_factory_settings(use_empty=True) == {'FINISHED'}
    if path.suffix == '.fbx':
        status = bpy.ops.import_scene.fbx(filepath=str(path), use_image_search=False)
    else:
        status = bpy.ops.import_scene.gltf(filepath=str(path))
    assert status == {'FINISHED'}
    items = bpy.context.scene.objects
    panel_names = ('PanelA', 'PanelB', 'PanelCopy', 'PlainProperty')
    assert all(items.get(k) for k in panel_names)
    assert items['PlainProperty']['_axismeld_source_v1'] == 'artist-authored-source-note'
    for name in panel_names:
        o = items[name]
        assert o.type == 'MESH' and len(o.data.polygons) == 2
        assert len(o.material_slots) == 1 and o.material_slots[0].material is not None, name
        assert o.material_slots[0].material.name.startswith('PanelBlue')
        assert all(p.material_index == 0 for p in o.data.polygons)
        if name != 'PlainProperty':
            assert '_axismeld_source_v1' not in o
    print('MATERIALS_OK', path.name, list(panel_names), flush=True)


def main():
    mode, root = sys.argv[-2:]
    assert sys.argv[-3] == '--' and mode in {'--baseline', '--current'}
    directory = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    assert directory == Path.cwd() and bpy.app.background and not bpy.app.online_access
    assert not bpy.data.filepath and Path(bpy.app.tempdir).resolve().is_relative_to(directory)
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(directory)
    root = Path(root).resolve(strict=True)
    results = json.loads((root / 'result.json').read_text('utf8'))
    assert results['passed']
    if mode == '--baseline':
        for ext in ('glb', 'fbx'):
            path = root / ('share.' + ext)
            assert digest(path) == results['exports'][ext]
            check(path)
        return

    assert bpy.ops.wm.open_mainfile(filepath=str(root / 'linked-ma.blend'), load_ui=False,
                                    use_scripts=False) == {'FINISHED'}
    ctx = bpy.context
    a, b = (ctx.scene.objects[k] for k in ('PanelA', 'PanelB'))
    assert a.data == b.data and len(a.material_slots) == 1
    obj = bpy.data.objects.new('PlainProperty', a.data.copy())
    ctx.scene.collection.objects.link(obj)
    obj['_axismeld_source_v1'] = 'artist-authored-source-note'
    for item in ctx.scene.objects:
        item.select_set(True)
    ctx.view_layer.update()
    assert a.material_slots[0].material == b.material_slots[0].material
    target = directory / 'linked.fbx'
    assert not target.exists()
    messages = StringIO()
    with redirect_stdout(messages):
        status = bpy.ops.export_scene.fbx(filepath=str(target), use_selection=True, object_types={'MESH'},
                                          use_custom_props=True, bake_anim=False)
    assert status == {'FINISHED'}
    assert 'Cannot register a valid material index' not in messages.getvalue(), messages.getvalue()
    check(target)


if __name__ == '__main__':
    main()
