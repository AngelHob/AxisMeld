# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Opt-in General scene for isolated tests that require the upstream Blender sample objects."""
import os
from pathlib import Path


def ensure_factory_objects():
    """Prepare only the sample collection. Never replace the active UI or touch a saved file."""
    import bpy

    root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    if (not Path(bpy.app.tempdir).resolve().is_relative_to(root) or
            not Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(root) or
            bpy.data.filepath or len(bpy.data.scenes) != 1 or bpy.context.mode != 'OBJECT'):
        raise RuntimeError('The factory test fixture requires an isolated unsaved General scene')
    scene, layer = bpy.context.scene, bpy.context.view_layer
    expected = {'Cube': 'MESH', 'Camera': 'CAMERA', 'Light': 'LIGHT'}
    if not bpy.data.objects and not bpy.data.collections and not scene.collection.children:
        # Read the exact upstream transforms, vertex order, UVs, camera and light.
        # Do not load a screen, workspace, scene, preferences or user startup file.
        source = Path(__file__).resolve().parents[2] / 'release/datafiles/startup.blend'
        with bpy.data.libraries.load(str(source), link=False) as (available, loaded):
            if 'Collection' not in available.collections:
                raise RuntimeError('Missing General startup collection')
            loaded.collections = ['Collection']
        collection, = loaded.collections
        scene.collection.children.link(collection)
        layer.update()
        layer.active_layer_collection = layer.layer_collection.children[collection.name]
        scene.camera = collection.objects['Camera']
        for obj in collection.objects:
            obj.select_set(obj.name == 'Cube', view_layer=layer)
        layer.objects.active = collection.objects['Cube']
        layer.update()
    # Old reference builds already have these objects. Reject partial setups,
    # different startup scenes and name collisions instead of overwriting them.
    if (list(scene.collection.children.keys()) != ['Collection'] or len(bpy.data.collections) != 1 or
            len(bpy.data.objects) != 3 or scene.collection.objects or
            {o.name: o.type for o in scene.collection.children[0].objects} != expected or
            scene.camera != bpy.data.objects['Camera'] or layer.objects.active != bpy.data.objects['Cube'] or
            [o.name for o in layer.objects if o.select_get(view_layer=layer)] != ['Cube']):
        raise RuntimeError('Unexpected General scene objects, hierarchy or selection')
