# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Maya UV menu search and context-sensitive, bilingual discovery."""
import bpy
from bpy.props import EnumProperty

from axismeld.workflows import uv
from . import can_edit, in_editor, translate as t


_CACHE = {}
NEW = uv.SUBMENUS['whats_new'][2]
_HOST = 'https://help.autodesk.com/cloudhelp/2026/ENU/'
_REFERENCE = _HOST + 'Maya-Tech-Docs/'
LINKS = (
    ('Maya Help', 'Maya 帮助', 'https://help.autodesk.com/view/MAYAUL/2026/ENU/'),
    ('UV Editor Overview', 'UV 编辑器概述', _HOST + 'Maya-Modeling/files/GUID-73BF7546-3BF2-44F3-9192-15A024CEC173.htm'),
    ('MEL Command Reference', 'MEL 命令参考', _REFERENCE + 'Commands/index.html'),
    ('Python Command Reference', 'Python 命令参考', _REFERENCE + 'CommandsPython/index.html'),
    ('Mesh Node and Attributes', '网格节点与属性', _REFERENCE + 'Nodes/mesh.html'),
    ('Maya Home Page', 'Maya 主页', 'https://www.autodesk.com/products/maya/overview'),
)


def references(layout, context):
    for en, zh, href in LINKS:
        layout.operator('wm.url_open', text=t(context, en, zh), translate=False, icon='URL').url = href


def _entries(self, context):
    if not context:
        return []
    locale = t(context, 'en', 'zh')
    if locale in _CACHE:
        return _CACHE[locale]
    paths = {}

    def group(name, keys):
        for key in keys:
            if key in uv.SUBMENUS:
                a, b, nested = uv.SUBMENUS[key]
                group(name + ' / ' + t(context, a, b), nested)
            elif key and key not in {'find', 'find_menu'}:
                paths.setdefault(key, name)
    for en, zh, keys in uv.MENUS.values():
        group(t(context, en, zh), keys)
    # Omit context-dependent rows that require a specific index or direction.
    for key in (*NEW, 'density_get', 'density_set', 'reset_soft', 'get_position', 'reset_pivot',
                'edit_pivot', 'rotate_left', 'rotate_right', 'scale', 'sew_ab', 'sew_ba',
                'snap_ab', 'snap_ba', 'layout_u', 'layout_v', 'unfold_u', 'unfold_v'):
        paths.setdefault(key, t(context, 'UV Toolkit', 'UV 工具包'))
    entries = []
    for key, section in paths.items():
        en, zh, icon = (uv.TOOLKIT_ACTIONS.get(key) or uv.EDITOR_ACTIONS[key])[:3]
        label = en if locale == 'en' or en == zh else f'{zh}   {en}'
        entries.append((key, section + '   ›   ' + label, label, icon, len(entries)))
    _CACHE[locale] = entries  # Blender retains references to dynamic enum strings.
    return entries


class UV_OT_axismeld_uv_find(bpy.types.Operator):
    bl_idname = 'uv.axismeld_uv_find'
    bl_label = 'Search UV Commands'
    bl_translation_context = 'AxisMeldUV'
    bl_property = 'command'
    bl_options = {'INTERNAL'}

    command: EnumProperty(items=_entries, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return in_editor(context)

    def invoke(self, context, event):
        context.window_manager.invoke_search_popup(self)
        return {'FINISHED'}

    def execute(self, context):
        from .buttons import VIEW_ACTIONS
        from .shortcuts import run
        key = self.command
        if key not in VIEW_ACTIONS and not can_edit(context):
            self.report({'WARNING'}, t(context, 'Enter mesh Edit Mode with an active UV set', '请在网格编辑模式选择 UV 集'))
            return {'CANCELLED'}
        if key == 'image_range':
            result = bpy.ops.uv.axismeld_uv_options('INVOKE_REGION_WIN', action=key)
        else:
            result = run(context, key)
        if 'CANCELLED' in result:
            self.report({'INFO'}, t(context, 'Check the current selection or editor mode', '请检查当前选择或编辑器模式'))
        return {'FINISHED'} if 'RUNNING_MODAL' in result else result


def external(layout, context):
    from .buttons import button
    def label(en, zh):
        layout.label(text=t(context, en, zh), translate=False)

    label('PSD networks and baking use external workflows', 'PSD 网络和烘焙使用外部流程')
    layout.separator()
    label('Export UV lines for an image editor', '导出 UV 线框，在图像编辑器中制作 PSD 图层')
    button(layout, context, 'snapshot')
    label('Open or reload the flattened texture', '打开或重新加载合成贴图')
    button(layout, context, 'image_open')
    button(layout, context, 'image_reload')
    layout.separator()
    label('For shader baking use Render Properties in Cycles', '材质烘焙请使用 Cycles 渲染属性中的烘焙面板')
    label('Warp Image transfers pixels without lighting', '变形图像仅重映射贴图像素，不计算光照')
    button(layout, context, 'warp_image')
