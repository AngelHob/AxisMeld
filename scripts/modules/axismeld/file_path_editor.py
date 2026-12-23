# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Browse an in-memory snapshot of external references. Never resolve files on disk."""

from dataclasses import dataclass
import os

import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty, StringProperty

from .translations import iface


KEY = 'window.file_paths'
_LIMIT = 10000
_PAGE = 8
_CHOICES = (('NONE', 'None', ''), *(('ROW_' + str(i), str(i + 1), '') for i in range(_PAGE)))


def _origin(context):
    win = context.window
    if (not win or bpy.app.background or win.scene != context.scene or win.screen != context.screen or
            not any(w == win for w in context.window_manager.windows)):
        return None
    return (win.as_pointer(), win.screen.session_uid, win.workspace.session_uid,
            win.scene.session_uid, bpy.data.filepath)


def available(context):
    if not _origin(context):
        return False, 'Source window is unavailable'
    return True, ''


def run(context):
    if not available(context)[0]:
        return {'CANCELLED'}
    return bpy.ops.wm.axismeld_file_path_editor('INVOKE_DEFAULT', False)


def _display(text):
    return ''.join('\uFFFD' if ord(c) < 32 or 127 <= ord(c) <= 159 or 0xD800 <= ord(c) <= 0xDFFF
                   else c for c in text)


def _absolute(path, library):
    # Do not use the process working directory as a substitute for an unsaved .blend.
    if not path.startswith('//') or (library and library.parent):
        return ''
    base = library.filepath if library else bpy.data.filepath
    if not base or (base.startswith('//') and not bpy.data.filepath):
        return ''
    absolute = bpy.path.abspath(path, library=library)
    return os.path.normpath(absolute) if os.path.isabs(absolute) else ''


@dataclass(frozen=True)
class _Entry:
    owner: str
    library: str
    path: str
    absolute: str
    tags: tuple


def _paths(owner, paths):
    # file_path_map skips packed files. A packed image can have more than one path.
    if isinstance(owner, bpy.types.Image) and owner.packed_files:
        seen = set()
        for item in owner.packed_files:
            if item.filepath and item.filepath not in seen:
                seen.add(item.filepath)
                yield item.filepath, 'Packed'
        if owner.filepath and owner.filepath not in seen:
            yield owner.filepath, 'Has Packed Data'
    elif getattr(owner, 'packed_file', None):
        if owner.filepath:
            yield owner.filepath, 'Packed'
    else:
        for path in paths:
            yield path, ''


def _entries():
    for owner, paths in bpy.data.file_path_map().items():
        if not paths and not getattr(owner, 'packed_file', None):
            continue
        is_library = isinstance(owner, bpy.types.Library)
        library = owner.parent if is_library else owner.library
        source = owner.source if isinstance(owner, (bpy.types.Image, bpy.types.MovieClip)) else ''
        sequence = source == 'SEQUENCE' or getattr(owner, 'is_sequence', False)
        for path, packed in _paths(owner, paths):
            tags = [owner.bl_rna.name, 'Linked' if library else 'Local']
            if packed:
                tags.append(packed)
            if sequence:
                tags.append('Sequence')
            if source == 'TILED' or '<UDIM>' in path or '<UVTILE>' in path:
                tags.append('UDIM')
            if path.startswith('//') or not os.path.isabs(path):
                tags.append('Relative')
            yield _Entry(owner.name, library.filepath if library else '', path,
                         '' if is_library and library else _absolute(path, library), tuple(tags))


def _brief(value, length):
    text = _display(value)
    return text if len(text) <= length else text[:length // 3] + '…' + text[-(2 * length // 3):]


class WM_OT_axismeld_file_path_editor(bpy.types.Operator):
    bl_idname = 'wm.axismeld_file_path_editor'
    bl_label = 'File Paths (Read Only)'
    bl_options = {'INTERNAL'}

    query: StringProperty(name='Filter by Name or Path', options={'SKIP_SAVE', 'TEXTEDIT_UPDATE'})
    page: IntProperty(name='Page', min=1, default=1, options={'SKIP_SAVE'})
    choice: EnumProperty(items=_CHOICES, default='NONE', options={'SKIP_SAVE'})
    absolute: BoolProperty(name='Copy Absolute Path', options={'SKIP_SAVE'})

    def invoke(self, context, _event):
        self._source = _origin(context)
        if not self._source:
            return {'CANCELLED'}
        self._rows = []
        self._truncated = False
        for row in _entries():
            if len(self._rows) == _LIMIT:
                self._truncated = True
                break
            self._rows.append(row)
        if not self._rows:
            self.report({'INFO'}, iface('No file paths to display'))
            return {'CANCELLED'}
        self._rows.sort(key=lambda r: (r.owner.casefold(), r.library, r.path))
        self._visible = self._rows
        self._filter = ''
        self._page = 1
        scale = max(.5, context.preferences.system.ui_scale)
        self._size = max(1, min(_PAGE, int(context.window.height / scale / 26) - 12))
        width = max(340, min(840, int(context.window.width / scale) - 48))
        self._chars = max(32, width // 10)
        return context.window_manager.invoke_props_dialog(
            self, width=width, title=iface(self.bl_label), confirm_text=iface('Copy Path'), translate=False)

    def _pages(self):
        return max(1, (len(self._visible) + self._size - 1) // self._size)

    def check(self, context):
        text = self.query.strip().casefold()
        if text != self._filter:
            self._filter = text
            self._visible = [r for r in self._rows if text in r.owner.casefold() or
                             text in r.path.casefold() or text in r.library.casefold() or
                             text in r.absolute.casefold()] if text else self._rows
            self.page = 1
            self.choice = 'NONE'
        if self.page > self._pages():
            self.page = self._pages()
        if self._page != self.page:
            self._page = self.page
            self.choice = 'NONE'
        selected = self._selected()
        if not selected or not selected.absolute:
            self.absolute = False
        return True

    def _slice(self):
        start = (self.page - 1) * self._size
        return self._visible[start:start + self._size]

    def _selected(self):
        if self.choice == 'NONE' or self.page != self._page or self.query.strip().casefold() != self._filter:
            return None
        index = int(self.choice[4:])
        rows = self._slice()
        return rows[index] if index < len(rows) else None

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = False
        layout.use_property_decorate = False
        if self._source != _origin(context):
            layout.label(text='Source window is unavailable', icon='ERROR')
            return
        if self._truncated:
            layout.label(text='Partial list: first 10,000 paths only', icon='ERROR')
        controls = layout.row()
        controls.prop(self, 'query', text='', icon='VIEWZOOM', placeholder=iface('Filter by Name or Path'))
        if self._pages() > 1:
            controls.prop(self, 'page', text=iface('Page') + f' / {self._pages()}', translate=False)
        controls.label(text=f'{len(self._visible)} / {len(self._rows)}', translate=False)
        for i, entry in enumerate(self._slice()):
            row = layout.split(factor=.33)
            key = 'ROW_' + str(i)
            row.prop_enum(self, 'choice', key, text=_brief(entry.owner, self._chars // 3),
                          icon='RADIOBUT_ON' if self.choice == key else 'RADIOBUT_OFF', translate=False)
            row.label(text=_brief(entry.path, self._chars * 2 // 3), translate=False)
        entry = self._selected()
        if entry is None:
            layout.label(text='Select a data-block to copy its path', icon='INFO')
            return
        detail = layout.box()
        detail.label(text=' · '.join(iface(tag) for tag in entry.tags), translate=False)
        if entry.library:
            detail.label(text=_brief(entry.library, self._chars), icon='LINKED', translate=False)
        if entry.absolute:
            detail.prop(self, 'absolute')
        path = entry.absolute if self.absolute else entry.path
        if len(path) <= 3 * self._chars:
            for start in range(0, len(path), self._chars):
                detail.label(text=_display(path[start:start + self._chars]), translate=False)
        else:
            detail.label(text=_brief(path, self._chars), translate=False, icon='COPYDOWN')

    def execute(self, context):
        if not getattr(self, '_source', None) or self._source != _origin(context):
            return {'CANCELLED'}
        entry = self._selected()
        if not entry:
            self.report({'WARNING'}, iface('Select a data-block to copy its path'))
            return {'CANCELLED'}
        path = entry.absolute if self.absolute else entry.path
        if not path or path != _display(path):
            self.report({'WARNING'}, iface('Cannot copy this path without losing characters'))
            return {'CANCELLED'}
        context.window_manager.clipboard = path
        return {'FINISHED'}


classes = (WM_OT_axismeld_file_path_editor,)
