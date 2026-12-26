# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exchange marking pages and button assignments without importing an entire profile."""

from pathlib import Path

import bpy
from bpy.props import BoolProperty, EnumProperty, StringProperty

from . import hotbox_runtime, marking_exchange, marking_templates
from .marking_profile import BUTTONS, CUSTOM, DIRECTIONS, ZONES


_HIDDEN = {'HIDDEN', 'SKIP_SAVE'}
_ZONES_ZH = {'center': '中心', 'north': '北区', 'east': '东区', 'south': '南区', 'west': '西区'}


def _zh(context):
    view = context.preferences.view
    return view.use_translate_interface and view.language.startswith('zh')


def _cancel(op, context, zh, en):
    op.report({'WARNING'}, zh if _zh(context) else en)
    return {'CANCELLED'}


def _read_error(op, context):
    return _cancel(op, context, '无法读取标记菜单，请检查 .axmmenu 文件的内容和权限。',
                   'Cannot read this marking menu. Check the .axmmenu file and permissions.')


def _assignment_count(settings, incoming, zone):
    group = 'center_buttons' if zone == 'center' else 'zone_buttons'
    prefix = '' if zone == 'center' else zone + '.'
    return sum(settings[group][prefix + button] != incoming[group][prefix + button]
               for button in BUTTONS)


class WM_OT_axismeld_marking_import_preview(bpy.types.Operator):
    bl_idname = 'wm.axismeld_marking_import_preview'
    bl_label = 'Import Marking Menus'
    bl_options = {'INTERNAL'}

    filepath: StringProperty(subtype='FILE_PATH', maxlen=1024, options=_HIDDEN)
    include_menus: BoolProperty(default=True, options={'SKIP_SAVE'})
    include_assignments: BoolProperty(default=True, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        self._path = self.filepath
        try:
            self._payload, self._revision = marking_exchange.read(self._path)
            self._base = hotbox_runtime.marking_settings()
            self._incoming = marking_exchange.merge(self._base, self._payload)
        except (OSError, ValueError, RuntimeError):
            return _read_error(self, context)
        zh = _zh(context)
        return context.window_manager.invoke_props_dialog(
            self, width=720, title='导入标记菜单' if zh else 'Import Marking Menus',
            confirm_text='应用' if zh else 'Apply', translate=False)

    def draw(self, context):
        zh = _zh(context)
        layout = self.layout
        base, incoming = self._base, self._incoming
        layout.label(text=Path(self._path).name, translate=False, icon='FILE')
        layout.label(text='不含快捷键和外观设置' if zh else 'Shortcuts and appearance are not included',
                     translate=False, icon='INFO')

        box = layout.box()
        box.prop(self, 'include_menus', text='导入个人页' if zh else 'Import Personal Menus',
                 translate=False)
        pages = box.column(align=True)
        pages.enabled = self.include_menus
        for number, key in enumerate(CUSTOM, 1):
            before = base['marking_menus'][key]
            after = incoming['marking_menus'][key]
            row = pages.split(factor=0.84, align=True)
            # Long page names can contain 32 full-width characters.
            if max(len(entry['label']) for entry in (before, after)) > 16:
                names = row.column(align=True)
            else:
                names = row.row(align=True)
            names.label(text=f"{number}   {before['label']}", translate=False)
            names.label(text=after['label'], translate=False, icon='TRIA_RIGHT')
            status = (('更改' if zh else 'Changed') if before != after else
                      ('不变' if zh else 'Unchanged'))
            row.label(text=status, translate=False)

        box = layout.box()
        box.prop(self, 'include_assignments',
                 text='导入五区分配' if zh else 'Import Zone Assignments', translate=False)
        assignments = box.column(align=True)
        assignments.enabled = self.include_assignments
        assignments.label(text='鼠标键分配变更数' if zh else 'Mouse button assignments changed',
                          translate=False)
        row = assignments.row(align=True)
        for zone in ('center', *ZONES):
            count = _assignment_count(base, incoming, zone)
            name = _ZONES_ZH[zone] if zh else zone.title()
            row.label(text=f'{name}  {count}/{len(BUTTONS)}', translate=False)
        label = '中心右键优先弹出菜单集' if zh else 'Center right-click menu sets first'
        states = ('关', '开') if zh else ('Off', 'On')
        old = states[base.get('center_rmb_popups', False)]
        new = states[incoming.get('center_rmb_popups', False)]
        assignments.label(text=f'{label}   {old} → {new}', translate=False)

        if not self.include_menus and not self.include_assignments:
            layout.label(text='请至少选择一项。' if zh else 'Choose at least one section.',
                         translate=False, icon='ERROR')
        elif not self.include_menus:
            layout.label(text='分配按编号指向本机个人页。' if zh else
                         'Assignments refer to local personal menus by number.', translate=False)
        elif not self.include_assignments:
            layout.label(text='原分配仍指向相同编号的个人页。' if zh else
                         'Current assignments keep their menu numbers.', translate=False)

    def execute(self, context):
        if not hasattr(self, '_incoming') or self.filepath != self._path:
            return {'CANCELLED'}
        if not self.include_menus and not self.include_assignments:
            return _cancel(self, context, '请至少选择一项。', 'Choose at least one section.')
        try:
            payload, revision = marking_exchange.read(self._path)
        except (OSError, ValueError, RuntimeError):
            return _read_error(self, context)
        if (revision != self._revision or payload != self._payload or
                hotbox_runtime.marking_settings() != self._base):
            return _cancel(self, context, '来源文件或当前配置已更改，请重新导入。',
                           'The source file or current settings changed. Import again.')
        try:
            candidate = marking_exchange.merge(self._base, payload,
                                               include_menus=self.include_menus,
                                               include_assignments=self.include_assignments)
            if candidate == self._base:
                self.report({'INFO'}, '所选设置没有变化。' if _zh(context) else
                            'The selected settings are unchanged.')
                return {'FINISHED'}
            hotbox_runtime.apply_marking(context, self._base, candidate)
        except (OSError, ValueError, RuntimeError):
            return _cancel(self, context, '无法应用标记菜单，请检查配置是否冲突及写入权限。',
                           'Cannot apply marking menus. Check for conflicts and write permissions.')
        self.report({'INFO'}, '已导入标记菜单。' if _zh(context) else 'Marking menus imported.')
        return {'FINISHED'}


class WM_OT_axismeld_marking_import(bpy.types.Operator):
    bl_idname = 'wm.axismeld_marking_import'
    bl_label = 'Import Marking Menus'
    bl_options = {'INTERNAL'}

    filepath: StringProperty(subtype='FILE_PATH', maxlen=1024, options=_HIDDEN)
    filter_glob: StringProperty(default='*' + marking_exchange.SUFFIX, options=_HIDDEN)

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        # The file browser finishes here. Only the independent preview dialog can apply.
        result = bpy.ops.wm.axismeld_marking_import_preview('INVOKE_DEFAULT', filepath=self.filepath)
        return {'CANCELLED'} if 'CANCELLED' in result else {'FINISHED'}


class WM_OT_axismeld_marking_export(bpy.types.Operator):
    bl_idname = 'wm.axismeld_marking_export'
    bl_label = 'Export Marking Menus'
    bl_options = {'INTERNAL'}

    filepath: StringProperty(subtype='FILE_PATH', maxlen=1024, options=_HIDDEN)
    filter_glob: StringProperty(default='*' + marking_exchange.SUFFIX, options=_HIDDEN)

    def invoke(self, context, event):
        if not self.filepath:
            self.filepath = 'MarkingMenus' + marking_exchange.SUFFIX
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        if not self.filepath or self.filepath.endswith(('/', '\\')):
            return _cancel(self, context, '请指定新文件名。', 'Choose a new file name.')
        try:
            path = marking_exchange.write(self.filepath, hotbox_runtime.marking_settings())
        except FileExistsError:
            return _cancel(self, context, '文件已存在，请另选新文件名。',
                           'File already exists. Choose a new file name.')
        except (OSError, ValueError, RuntimeError):
            return _cancel(self, context, '无法导出标记菜单，请检查文件名、配置和写入权限。',
                           'Cannot export marking menus. Check the name, settings and permissions.')
        self.report({'INFO'}, ('已导出标记菜单 · ' if _zh(context) else
                              'Marking menus exported · ') + path.name)
        return {'FINISHED'}


_SLOTS = tuple((key, str(i), '') for i, key in enumerate(CUSTOM, 1))


class WM_OT_axismeld_marking_template_export(bpy.types.Operator):
    bl_idname = 'wm.axismeld_marking_template_export'
    bl_label = 'Save Personal Menu Template'
    bl_options = {'INTERNAL'}

    filepath: StringProperty(subtype='FILE_PATH', maxlen=1024, options=_HIDDEN)
    filter_glob: StringProperty(default='*' + marking_templates.SUFFIX, options=_HIDDEN)
    slot: EnumProperty(items=_SLOTS, options={'SKIP_SAVE'})
    template_name: StringProperty(options={'SKIP_SAVE'})

    def invoke(self, context, event):
        if not self.filepath:
            self.filepath = 'Personal' + marking_templates.SUFFIX
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def draw(self, context):
        zh = _zh(context)
        self.layout.label(text='已应用的个人页' if zh else 'Applied personal page', translate=False)
        self.layout.row().prop(self, 'slot', expand=True)
        label = hotbox_runtime.marking_name(self.slot)
        self.layout.label(text=label, translate=False)
        self.layout.prop(self, 'template_name', text='另命名' if zh else 'Rename', placeholder=label, translate=False)

    def execute(self, context):
        try:
            path = marking_templates.write(self.filepath, hotbox_runtime.marking_settings(),
                                           self.slot, name=self.template_name)
        except FileExistsError:
            return _cancel(self, context, '文件已存在，请另选新文件名。', 'Choose a new file name.')
        except (OSError, ValueError, RuntimeError):
            return _cancel(self, context, '保存失败，请检查名称（1–32 字符）、路径和权限。',
                           'Cannot save. Check the name (1–32 characters), path and permissions.')
        self.report({'INFO'}, ('模板已保存 · ' if _zh(context) else 'Template saved · ') + path.name)
        return {'FINISHED'}


class WM_OT_axismeld_marking_template_preview(bpy.types.Operator):
    bl_idname = 'wm.axismeld_marking_template_preview'
    bl_label = 'Apply Personal Menu Template'
    bl_options = {'INTERNAL'}

    filepath: StringProperty(subtype='FILE_PATH', maxlen=1024, options=_HIDDEN)
    slot: EnumProperty(items=_SLOTS, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        self._path = self.filepath
        try:
            self._menu, self._revision = marking_templates.read(self._path)
        except (OSError, ValueError, RuntimeError):
            return _cancel(self, context, '无法读取 .axmtemplate 模板。', 'Cannot read this .axmtemplate file.')
        self._base = hotbox_runtime.marking_settings()
        zh = _zh(context)
        return context.window_manager.invoke_props_dialog(
            self, width=550, title='套用个人菜单模板' if zh else 'Apply Personal Menu Template',
            confirm_text='替换此页' if zh else 'Replace Page', translate=False)

    def draw(self, context):
        from .marking_editor import _choices, _DIRECTION_NAMES, _link_message
        zh = _zh(context)
        layout, menu = self.layout, self._menu
        layout.label(text=Path(self._path).name, translate=False, icon='FILE')
        layout.row().prop(self, 'slot', text='目标页' if zh else 'Target', expand=True, translate=False)
        pages = self._base['marking_menus']
        layout.label(text=pages[self.slot]['label'], translate=False)
        layout.label(text=menu['label'], translate=False, icon='TRIA_RIGHT')
        names = _choices('action', zh)[0]
        grid = layout.grid_flow(columns=2, row_major=True, even_columns=True)
        for direction in DIRECTIONS:
            action = menu['actions'][direction]
            label = menu.get('labels', {}).get(direction)
            title = _DIRECTION_NAMES[direction] if zh else direction
            grid.label(text=title + ' · ' + ((label + ' / ') if label else '') + names[action], translate=False)
        if 'rows' in menu:
            rows = layout.grid_flow(columns=2, row_major=True, even_columns=True)
            for i, row in enumerate(menu['rows'], 1):
                label = '────'
                if row:
                    label = names[row['action']]
                    if 'label' in row:
                        label = row['label'] + ' / ' + label
                rows.label(text=f'{i} · {label}', translate=False)
        layout.label(text='保留快捷键和区域分配，子菜单按本机页号引用。' if zh else
                     'Shortcuts and zones stay unchanged. Submenus refer to local pages by number.',
                     icon='INFO', translate=False)
        warning = _link_message({**pages, self.slot: menu}, zh)
        if warning:
            layout.label(text=warning, icon='ERROR', translate=False)

    def execute(self, context):
        if not hasattr(self, '_base') or self.filepath != self._path:
            return {'CANCELLED'}
        try:
            menu, revision = marking_templates.read(self._path)
            if (revision != self._revision or menu != self._menu or
                    self._base != hotbox_runtime.marking_settings()):
                return _cancel(self, context, '模板或配置已更改，请重新导入。',
                               'Template or settings changed. Import again.')
            candidate = marking_templates.place(self._base, menu, self.slot)
            hotbox_runtime.apply_marking(context, self._base, candidate)
        except (OSError, ValueError, RuntimeError):
            return _cancel(self, context, '套用失败，请检查模板、子菜单链接及写入权限。',
                           'Cannot apply. Check the template, submenu links and permissions.')
        return {'FINISHED'}


class WM_OT_axismeld_marking_template_import(bpy.types.Operator):
    bl_idname = 'wm.axismeld_marking_template_import'
    bl_label = 'Load Personal Menu Template'
    bl_options = {'INTERNAL'}

    filepath: StringProperty(subtype='FILE_PATH', maxlen=1024, options=_HIDDEN)
    filter_glob: StringProperty(default='*' + marking_templates.SUFFIX, options=_HIDDEN)

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        result = bpy.ops.wm.axismeld_marking_template_preview('INVOKE_DEFAULT', filepath=self.filepath)
        return {'CANCELLED'} if 'CANCELLED' in result else {'FINISHED'}


class AXISMELD_MT_marking_files(bpy.types.Menu):
    bl_label = 'Marking Menu Files'

    def draw(self, context):
        layout = self.layout
        zh = _zh(context)
        layout.operator_context = 'INVOKE_DEFAULT'
        layout.operator('wm.axismeld_marking_template_export', icon='FILE_TICK', translate=False,
                        text='另存个人页为模板…' if zh else 'Save Personal Page as Template…')
        layout.operator('wm.axismeld_marking_template_import', icon='FILE_FOLDER', translate=False,
                        text='套用个人菜单模板…' if zh else 'Load Personal Menu Template…')
        layout.separator()
        layout.operator('wm.axismeld_marking_import', icon='IMPORT', translate=False,
                        text='导入标记菜单…' if zh else 'Import Marking Menus…')
        layout.operator('wm.axismeld_marking_export', icon='EXPORT', translate=False,
                        text='导出已应用的菜单…' if zh else 'Export Applied Menus…')


classes = (WM_OT_axismeld_marking_import_preview, WM_OT_axismeld_marking_import,
           WM_OT_axismeld_marking_export, WM_OT_axismeld_marking_template_export,
           WM_OT_axismeld_marking_template_preview, WM_OT_axismeld_marking_template_import,
           AXISMELD_MT_marking_files)
