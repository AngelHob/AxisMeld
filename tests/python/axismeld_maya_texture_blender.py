# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline background test. Requires AXM_TMP_TEST and a local Maya license."""
import hashlib
import os
from pathlib import Path
import tempfile

import bpy


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(scene, texture):
    cube = scene.objects['Mark']
    assert cube.data.uv_layers.active
    links = cube.active_material.node_tree.links
    image, = [link.from_node.image for link in links
              if link.to_socket.name == 'Base Color' and link.from_node.type == 'TEX_IMAGE']
    actual = Path(bpy.path.abspath(image.filepath)).resolve()
    print('TEXTURE', list(image.size), str(actual), flush=True)
    assert actual == texture and not image.packed_file and image.has_data
    assert tuple(image.size) == (13, 7) and image.pixels[0] > image.pixels[2]


assert bpy.app.background and not bpy.data.filepath
work = Path(tempfile.mkdtemp(prefix='maya texture ', dir=os.environ['AXM_TMP_TEST'])).resolve()
texture = work / 'sourceimages' / 'mark.png'
texture.parent.mkdir()
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_cube_add()
cube = bpy.context.object
cube.name = 'Mark'
material = bpy.data.materials.new('Paint')
cube.data.materials.append(material)
tree = material.node_tree
node = tree.nodes.new('ShaderNodeTexImage')
node.image = image = bpy.data.images.new('Mark', width=13, height=7)
image.pixels[:] = [0.8, 0.3, 0.1, 1.0] * 91
image.file_format = 'PNG'
image.filepath_raw = str(texture)
image.save()
tree.links.new(node.outputs['Color'], tree.nodes.get('Principled BSDF').inputs['Base Color'])
before = digest(texture)
for ext in ('ma', 'mb'):
    path = work / ('scene.' + ext)
    assert bpy.ops.export_scene.axismeld_export_maya(filepath=str(path)) == {'FINISHED'}
for ext in ('ma', 'mb'):
    path = work / ('scene.' + ext)
    signature = digest(path)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    assert bpy.ops.import_scene.axismeld_import_maya(filepath=str(path), trusted=True) == {'FINISHED'}
    check(bpy.context.scene, texture)
    blend = work / ('received_' + ext + '.blend')
    assert bpy.ops.wm.save_as_mainfile(filepath=str(blend)) == {'FINISHED'}
    assert bpy.ops.wm.open_mainfile(filepath=str(blend), load_ui=False, use_scripts=False) == {'FINISHED'}
    check(bpy.context.scene, texture)
    assert digest(path) == signature and digest(texture) == before
    assert not list(work.glob('axm-*'))
print('PASS_MAYA_TEXTURE', work)
