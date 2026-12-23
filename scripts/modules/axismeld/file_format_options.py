# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One-shot settings for the native file selectors. No paths, conversion or custom presets."""

from math import isfinite

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, StringProperty

from . import export_selection, file_save_options
from .translations import iface


_IMPORT = 'file.import.options'
_EXPORT = 'file.export.options'
_SELECTED = 'file.export_selection.options'
_TITLES = {_IMPORT: 'Import Options', _EXPORT: 'Export All Options', _SELECTED: 'Export Selection Options'}

# Stable integer values and module-owned strings are needed by Blender's dynamic enums.
# Each map explicitly identifies the supported RNA parameters of *one* direction.
_FORMATS = (
    (('OBJ', 'Wavefront (.obj)', '', 1),
     'wm.obj_import', dict(scale='global_scale', validate='validate_meshes'),
     'wm.obj_export', dict(scale='global_scale', modifiers='apply_modifiers', triangulate='export_triangulated_mesh',
                           animation='export_animation', materials='export_materials')),
    (('FBX', 'FBX (.fbx)', '', 2),
     'wm.fbx_import', dict(scale='global_scale', validate='validate_meshes', animation='use_anim'),
     'export_scene.fbx', dict(scale='global_scale', modifiers='use_mesh_modifiers',
                              triangulate='use_triangles', animation='bake_anim')),
    (('STL', 'STL (.stl)', '', 3),
     'wm.stl_import', dict(scale='global_scale', units='use_scene_unit'),
     'wm.stl_export', dict(scale='global_scale', units='use_scene_unit', modifiers='apply_modifiers')),
    (('PLY', 'Stanford PLY (.ply)', '', 4),
     'wm.ply_import', dict(scale='global_scale', units='use_scene_unit', merge='merge_verts'),
     'wm.ply_export', dict(scale='global_scale', modifiers='apply_modifiers', triangulate='export_triangulated_mesh')),
    (('ABC', 'Alembic (.abc)', '', 5),
     'wm.alembic_import', dict(scale='scale', frame_range='set_frame_range', validate='validate_meshes'),
     'wm.alembic_export', dict(scale='global_scale', triangulate='triangulate')),
    (('USD', 'Universal Scene Description (.usd)', '', 6),
     'wm.usd_import', dict(scale='scale', frame_range='set_frame_range', validate='validate_meshes'),
     'wm.usd_export', dict(triangulate='triangulate_meshes', animation='export_animation', materials='export_materials')),
    (('GLTF', 'glTF 2.0 (.glb/.gltf)', '', 7),
     'import_scene.gltf', dict(merge='merge_vertices', pack_images='import_pack_images'),
     'export_scene.gltf', dict(modifiers='export_apply', animation='export_animations')),
)
_CHOICES = (('NATIVE', 'Use Native Setting', ''), ('ON', 'On', ''), ('OFF', 'Off', ''))
_ERRORS = (AttributeError, KeyError, ReferenceError, RuntimeError, TypeError, ValueError)


def _operator(identifier):
    group, name = identifier.split('.')
    return getattr(getattr(bpy.ops, group), name)


def _formats(context, command):
    if command not in _TITLES:
        return
    importing = command == _IMPORT
    if not importing:
        presets = {name: opts for name, _, opts in
                   export_selection.formats(context, bpy.ops, selected=command == _SELECTED) if opts is not None}
    for item, importer, import_flags, exporter, export_flags in _FORMATS:
        if importing:
            identifier, flags, preset = importer, import_flags, {}
        elif exporter in presets:
            identifier, flags, preset = exporter, export_flags, presets[exporter]
        else:
            continue
        try:
            op = _operator(identifier)
            props = op.get_rna_type().properties
            if 'filepath' not in props or not op.poll():
                continue
            controls = {}
            for attr, key in flags.items():
                prop = props.get(key)
                if prop and not prop.is_readonly and not prop.is_array and (
                        prop.type == ('FLOAT' if attr == 'scale' else 'BOOLEAN')):
                    controls[attr] = key
            if controls:
                yield item, identifier, controls, preset
        except _ERRORS:
            continue  # Disabled add-on or optional I/O library.


def _source(context, command):
    base = file_save_options._source(context)
    if not base or context.window.view_layer != context.view_layer:
        return None
    selection = None
    if command == _SELECTED:
        if not export_selection.available(context):
            return None
        selection = export_selection.source(context), getattr(context.view_layer.objects.active, 'session_uid', None)
    return (base, context.view_layer.as_pointer(), context.mode, context.blend_data.is_saved,
            context.blend_data.is_dirty, selection)


def available(context, command):
    try:
        if command == _SELECTED and not export_selection.available(context):
            return False, export_selection.NO_SELECTION
        if (bpy.app.background or command not in _TITLES or not _source(context, command) or
                context.screen.is_temporary or context.window_manager.is_interface_locked):
            return False, 'Source window is unavailable'
        if next(_formats(context, command), None):
            return True, ''
    except _ERRORS:
        pass
    return False, 'Use the main File menu to choose an available format'


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.wm.axismeld_file_format_options('INVOKE_DEFAULT', False, command=command)


def _items(self, _context):
    # Enum callbacks receive OperatorProperties, not the live Operator instance.
    mask = self.available_formats
    return [item for item, *_ in _FORMATS if mask & (1 << item[3])]


def _reset(self, _context):
    # Triangulation and animation can have different meanings between exporters.
    # Start from the next format's native settings rather than carrying overrides over.
    self.use_scale = False
    self.scale = 1.0
    for attr in ('validate', 'units', 'merge', 'pack_images', 'frame_range', 'modifiers',
                 'animation', 'triangulate', 'materials'):
        setattr(self, attr, 'NATIVE')


def _choice(name):
    return EnumProperty(name=name, items=_CHOICES, default='NATIVE', options={'SKIP_SAVE'})


class WM_OT_axismeld_file_format_options(bpy.types.Operator):
    bl_idname = 'wm.axismeld_file_format_options'
    bl_label = 'File Format Options'
    bl_options = {'INTERNAL'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    available_formats: IntProperty(options={'HIDDEN', 'SKIP_SAVE'})
    file_format: EnumProperty(name='File Type', items=_items, update=_reset, options={'SKIP_SAVE'})
    use_scale: BoolProperty(name='Override Scale', options={'SKIP_SAVE'})
    scale: FloatProperty(name='Scale', default=1.0, min=1e-6, soft_max=100.0, precision=6, options={'SKIP_SAVE'})
    validate: _choice('Validate Meshes')
    units: _choice('Scene Unit')
    merge: _choice('Merge Vertices')
    pack_images: _choice('Pack Images')
    frame_range: _choice('Set Frame Range')
    modifiers: _choice('Apply Modifiers')
    animation: _choice('Animation')
    triangulate: _choice('Triangulate')
    materials: _choice('Export Materials')

    def invoke(self, context, event):
        if not available(context, self.command)[0]:
            return {'CANCELLED'}
        self._command = self.command
        self._origin = _source(context, self.command)
        self._formats = {entry[0][0]: entry for entry in _formats(context, self.command)}
        if not self._origin or not self._formats:
            return {'CANCELLED'}
        self.available_formats = sum(1 << entry[0][3] for entry in self._formats.values())
        self.file_format = next(iter(self._formats))
        return context.window_manager.invoke_props_dialog(
            self, width=430, title=iface(_TITLES[self.command]), confirm_text=iface('Choose File...'), translate=False)

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.prop(self, 'file_format')
        if self.command != _IMPORT:
            label = 'Selected Objects is on' if self.command == _SELECTED else 'Selected Objects is off'
            layout.label(text=iface(label), translate=False, icon='INFO')
        for attr in self._formats[self.file_format][2]:
            if attr == 'scale':
                layout.prop(self, 'use_scale')
                row = layout.row()
                row.active = self.use_scale
                row.prop(self, 'scale')
            else:
                layout.prop(self, attr)
        layout.label(text=iface('Review all settings in the file browser.'), translate=False)

    def execute(self, context):
        origin = getattr(self, '_origin', None)
        self._origin = None
        if (not origin or self.command != self._command or not available(context, self.command)[0] or
                origin != _source(context, self.command)):
            self.report({'WARNING'}, iface('Reopen options for the current file or selection'))
            return {'CANCELLED'}
        entry = next((item for item in _formats(context, self.command) if item[0][0] == self.file_format), None)
        if not entry or entry != self._formats.get(self.file_format):
            self.report({'WARNING'}, iface('File format settings have changed'))
            return {'CANCELLED'}
        _, identifier, controls, native = entry
        values = dict(native)
        try:
            op = _operator(identifier)
            for attr, prop in controls.items():
                if attr == 'scale':
                    if self.use_scale:
                        rna = op.get_rna_type().properties[prop]
                        if not isfinite(self.scale) or not rna.hard_min <= self.scale <= rna.hard_max:
                            self.report({'WARNING'}, iface('Scale is outside the supported range for this format'))
                            return {'CANCELLED'}
                        values[prop] = self.scale
                elif getattr(self, attr) != 'NATIVE':
                    values[prop] = getattr(self, attr) == 'ON'
            # Supplying a path could bypass Blender's file browser. The child owns
            # the next modal handler, cancellation, undo and overwrite prompt.
            result = op('INVOKE_AREA', **values)
        except _ERRORS:
            self.report({'WARNING'}, iface('File browser is unavailable'))
            return {'CANCELLED'}
        return {'CANCELLED'} if 'CANCELLED' in result else {'FINISHED'}


classes = (WM_OT_axismeld_file_format_options,)
