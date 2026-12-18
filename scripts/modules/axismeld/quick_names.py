# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Object-mode status field. The invoking operator owns the source token and undo."""
from fnmatch import fnmatchcase
import re


_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError, OverflowError)
_UNAVAILABLE = (False, 'Use Object Mode in a 3D View', '请在三维视窗中使用物体模式')
_RESTORED = (False, 'Could not apply the change. Original state restored.', '操作失败，已恢复原状')
# Never report CANCELLED to an undo-owning parent if a failed restore left a write.
_INCOMPLETE = (True, 'Could not restore all changes. Use Undo.', '未能恢复全部更改，请撤销')


def _select(context, text):
    layer = context.view_layer
    active = layer.objects.active
    selectable = tuple(context.selectable_objects)
    # Unlike object.select_pattern, brackets are ordinary object-name characters.
    pattern = text.replace('[', '[[]')
    matches = [obj for obj in selectable if fnmatchcase(obj.name, pattern)]
    if not matches:
        return False, 'No selectable objects matched', '没有匹配的可选物体'
    target = set(matches)
    new_active = active if active in target else matches[0]
    previous = set(context.selected_objects).intersection(selectable)
    diff = previous ^ target
    if not diff and active == new_active:
        return None, 'Selection unchanged', '选择未改变'
    try:
        for obj in diff:
            obj.select_set(obj in target, view_layer=layer)
        if active != new_active:
            layer.objects.active = new_active
        if (layer.objects.active != new_active or
                any(obj.select_get(view_layer=layer) != (obj in target) for obj in diff)):
            raise RuntimeError('Selection rejected')
    except _ERRORS:
        for obj in diff:
            try:
                if obj.select_get(view_layer=layer) != (obj in previous):
                    obj.select_set(obj in previous, view_layer=layer)
            except _ERRORS:
                pass
        try:
            if layer.objects.active != active:
                layer.objects.active = active
            if (layer.objects.active == active and
                    all(obj.select_get(view_layer=layer) == (obj in previous) for obj in diff)):
                return _RESTORED
        except _ERRORS:
            pass
        return _INCOMPLETE
    return True, 'Selected 1 object' if len(matches) == 1 else f'Selected {len(matches)} objects', f'已选中 {len(matches)} 个物体'


def _rename(context, text):
    base = text.replace(' ', '_')
    if not base.isidentifier() or not base.isprintable():
        return False, 'Use letters, digits and underscores. Do not start with a digit.', '请用文字、数字和下划线，不能以数字开头'
    selected = list(context.selected_objects)
    if not selected:
        return False, 'Select objects to rename', '请选择要重命名的物体'
    selectable = set(context.selectable_objects)
    if any(obj not in selectable or not obj.is_editable or obj.library or obj.override_library or
           obj.is_property_readonly('name') for obj in selected):
        return False, 'All selected objects must be selectable, local and editable', '所选物体必须全部可选、本地且可编辑'
    # The native selection list is in view-layer order, not chronological order.
    active = context.view_layer.objects.active
    selected.sort(key=lambda obj: obj != active)
    digits = re.search(r'[0-9]+$', base)
    prefix, start, width = (base[:digits.start()], int(digits[0]), len(digits[0])) if digits else (base, 0, 0)
    changes = []
    for index, obj in enumerate(selected):
        name = base if not index else prefix + str(start + index).zfill(width)
        if len(name.encode('utf8')) > 255:
            return False, 'An object name exceeds 255 UTF-8 bytes', '物体名称超过 255 个 UTF-8 字节'
        if obj.name != name:
            changes.append((obj, obj.name, name))
    if not changes:
        return None, 'Names unchanged', '名称未改变'
    return rename_batch(context, changes)


def rename_batch(context, changes):
    """Apply a nonempty, preflighted list of (local object, old name, new name)."""
    # Include hidden and other-scene objects. Avoid temporary names and cycles.
    targets = {name for _, _, name in changes}
    if any(obj.name in targets for obj in context.blend_data.objects):
        return False, 'A requested object name is already in use', '目标物体名称已被占用'
    written = []
    try:
        for change in changes:
            obj, old, name = change
            written.append(change)
            obj.name = name  # RNA uses RenameExistingNever.
            if obj.name != name:
                raise RuntimeError('Name adjusted')
        if any(obj.name != name for obj, _, name in written):
            raise RuntimeError('Object name changed during rename')
    except _ERRORS:
        for obj, old, _ in reversed(written):
            try:
                if obj.name != old:
                    obj.name = old
            except _ERRORS:
                pass
        try:
            if all(obj.name == old for obj, old, _ in written):
                return _RESTORED
        except _ERRORS:
            pass
        return _INCOMPLETE
    return True, 'Renamed 1 object' if len(changes) == 1 else f'Renamed {len(changes)} objects', f'已重命名 {len(changes)} 个物体'


def apply(context, mode, text):
    """Return (changed, English, Chinese). None means an accepted no-op, False a refusal."""
    try:
        if (context.mode != 'OBJECT' or context.area.type != 'VIEW_3D' or
                context.region.type != 'WINDOW' or context.window.view_layer != context.view_layer or
                context.window.screen != context.screen or context.window.scene != context.scene or
                mode not in ('SELECT', 'RENAME')):
            return _UNAVAILABLE
        if not isinstance(text, str) or not text.strip() or not text.isprintable():
            return False, 'Enter a name or pattern', '请输入名称或匹配模式'
        if len(text.encode('utf8')) > 255:
            return False, 'Input exceeds 255 UTF-8 bytes', '输入超过 255 个 UTF-8 字节'
        return _select(context, text) if mode == 'SELECT' else _rename(context, text)
    except _ERRORS:
        return _UNAVAILABLE
