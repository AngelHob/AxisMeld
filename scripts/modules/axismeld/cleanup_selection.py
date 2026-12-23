# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Select problem components in the current domain without repairing geometry."""

import bmesh
import bpy
from bpy.props import EnumProperty
from bpy.types import Operator


_CHECKS = {
    'VERT': {
        'LOOSE': ('Isolated vertices', '未连接边的孤立点', lambda v: not v.link_edges),
        'NON_MANIFOLD': ('Non-manifold vertices', '非流形点', lambda v: not v.is_manifold),
    },
    'EDGE': {
        'LOOSE': ('Edges without faces', '无相邻面的边', lambda e: e.is_wire),
        'NON_MANIFOLD': ('Edges shared by 3 or more faces', '三个及以上面共享的边',
                         lambda e: len(e.link_faces) > 2),
    },
    'FACE': {
        'LOOSE': ('Faces with only boundary edges', '所有边均为边界的面',
                  lambda f: all(e.is_boundary for e in f.edges)),
        'NGON': ('Faces with 5 or more sides', '五边及以上的面', lambda f: len(f.verts) > 4),
    },
}


def _text(context, en, zh):
    view = context.preferences.view
    return zh if view.use_translate_interface and view.language.startswith('zh') else en


def _subject(context):
    obj = context.edit_object
    mode = tuple(context.tool_settings.mesh_select_mode)
    if (context.mode != 'EDIT_MESH' or getattr(context.space_data, 'type', '') != 'VIEW_3D' or
            context.space_data.local_view is not None or not context.scene.is_editable or
            not obj or obj != context.active_object or tuple(context.objects_in_mode) != (obj,) or
            mode.count(True) != 1 or obj.data.users != 1 or
            any(not item.is_editable or item.library or item.override_library for item in (obj, obj.data))):
        return None
    return obj.session_uid, obj.data.session_uid, ('VERT', 'EDGE', 'FACE')[mode.index(True)]


class MESH_OT_axismeld_cleanup_selection(Operator):
    bl_idname = 'mesh.axismeld_cleanup_selection'
    bl_label = 'Select Problem Components'
    bl_options = {'UNDO'}

    issue: EnumProperty(name='Check', options={'SKIP_SAVE'}, items=(
        ('NONE', 'Choose a check', ''),
        ('LOOSE', 'Loose', ''),
        ('NON_MANIFOLD', 'Non-Manifold', ''),
        ('NGON', 'N-gons', ''),
    ))

    @classmethod
    def poll(cls, context):
        return _subject(context) is not None

    def invoke(self, context, _event):
        self._source = _subject(context)
        if self._source is None:
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=340, title=_text(context, 'Select Problem Components', '选择问题组件'), translate=False)

    def draw(self, context):
        for key, (en, zh, _) in _CHECKS[self._source[2]].items():
            self.layout.prop_enum(self, 'issue', key, text=_text(context, en, zh), translate=False)
        self.layout.label(text=_text(context, 'Replace selection only if matches are found',
                                     '仅在找到匹配项时替换选择'), translate=False)

    def execute(self, context):
        source = _subject(context)
        if source is None or source != getattr(self, '_source', source):
            return {'CANCELLED'}
        domain = source[2]
        if self.issue not in _CHECKS[domain]:
            self.report({'WARNING'}, _text(context, 'Choose a check for this selection mode',
                                           '请选择当前模式下的检查项'))
            return {'CANCELLED'}
        bm = bmesh.from_edit_mesh(context.edit_object.data)
        domains = {'VERT': bm.verts, 'EDGE': bm.edges, 'FACE': bm.faces}
        if bm.select_mode != {domain} or any(e.hide for seq in domains.values() for e in seq):
            self.report({'WARNING'}, _text(context, 'Reveal all components and use one selection mode',
                                           '请显示全部组件，并只使用一种选择模式'))
            return {'CANCELLED'}

        en, zh, matches = _CHECKS[domain][self.issue]
        count = 0
        changed = False
        for item in domains[domain]:
            match = matches(item)
            count += match
            changed |= match != item.select
        label = _text(context, en, zh)
        if not count or not changed:
            self.report({'INFO'}, f"{label} · {count} · " + _text(context, 'Selection unchanged', '选择未变'))
            return {'CANCELLED'}

        mesh = bpy.ops.mesh
        if self.issue == 'LOOSE':
            result = mesh.select_loose('EXEC_DEFAULT', False, extend=False)
        elif self.issue == 'NGON':
            result = mesh.select_face_by_sides('EXEC_DEFAULT', False, number=4, type='GREATER', extend=False)
        else:
            result = mesh.select_non_manifold(
                'EXEC_DEFAULT', False, extend=False, use_verts=domain == 'VERT',
                use_multi_face=domain == 'EDGE', use_wire=False, use_boundary=False, use_non_contiguous=False)
        if 'FINISHED' in result:
            self.report({'INFO'}, f"{label} · {count}")
        return result


classes = (MESH_OT_axismeld_cleanup_selection,)
