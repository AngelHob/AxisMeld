# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Invoke native export selectors with a format-specific selection preset."""

# Native exporters use three different spellings. Never infer a property from
# the label of an add-on, nor fall back to executing without a selection flag.
_FORMATS = (
    ('export_scene.fbx', 'FBX (.fbx)', dict(use_selection=True, use_active_collection=False, batch_mode='OFF')),
    ('export_scene.gltf', 'glTF 2.0 (.glb/.gltf)', dict(use_selection=True, use_active_collection=False,
                                                        use_active_scene=True)),
    ('wm.obj_export', 'Wavefront (.obj)', dict(export_selected_objects=True)),
    ('wm.ply_export', 'Stanford PLY (.ply)', dict(export_selected_objects=True)),
    ('wm.stl_export', 'STL (.stl)', dict(export_selected_objects=True, use_batch=False)),
    ('wm.alembic_export', 'Alembic (.abc)', dict(selected=True)),
    ('wm.usd_export', 'Universal Scene Description (.usd)', dict(selected_objects_only=True)),
)

HINT = 'Choose a format with Selected Objects enabled in its export dialog'
NO_SELECTION = 'Select objects in Object Mode to export the selection'


def available(context):
    return getattr(context, 'mode', None) == 'OBJECT' and bool(getattr(context, 'selected_objects', None))


def source(context):
    return (context.view_layer.as_pointer(), frozenset(obj.session_uid for obj in context.selected_objects))


_SELECTION = frozenset({'use_selection', 'export_selected_objects', 'selected', 'selected_objects_only'})


def formats(context, ops, *, selected=True):
    for identifier, label, preset in _FORMATS:
        group, name = identifier.split('.')
        try:
            operator = getattr(getattr(ops, group), name)
            properties = operator.get_rna_type().properties
        except (AttributeError, KeyError, RuntimeError):
            continue  # Optional native module or disabled add-on.
        values = dict(preset, collection='', check_existing=True)
        selectors = _SELECTION.intersection(values)
        if len(selectors) != 1:
            continue
        values[next(iter(selectors))] = selected
        if not all(key in properties for key in values):
            continue
        # The bundled glTF exporter reloads saved scene settings in invoke(),
        # overriding even explicit arguments. Don't change the user's preset.
        saved = identifier == 'export_scene.gltf' and 'glTF2ExportSettings' in context.scene
        yield identifier, label, None if saved else values


def draw(layout, context):
    import bpy
    if not available(context):
        layout.label(text=NO_SELECTION, icon='INFO')
        return
    layout.operator_context = 'INVOKE_AREA'
    listed = False
    for identifier, label, values in formats(context, bpy.ops):
        listed = True
        if values is None:
            layout.label(text='glTF has saved settings. Check selection in Export All.', icon='INFO')
            continue
        props = layout.operator(identifier, text=label, translate=False)
        for name, value in values.items():
            setattr(props, name, value)
    if not listed:
        layout.label(text='No compatible selection exporter is enabled', icon='INFO')
