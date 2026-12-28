# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Native 3D sidebar destinations. A shelf key is data, never an import or a command."""
import re
import sys
import unicodedata


PREFIX = 'sidebar:'
_NAME = r'[a-zA-Z_][a-zA-Z_0-9]*'
_MODULE = re.compile(rf'(?:bl_ext\.{_NAME}\.)?{_NAME}')
_PANEL = re.compile(r'[A-Z0-9_]+_PT_[A-Za-z0-9_]+')
_INTERNAL = {'axismeld', 'bl_ui', 'bl_operators', 'bpy', 'bl_ext', '__main__',
             'bl_pkg', 'io_anim_bvh', 'io_curve_svg', 'io_mesh_uv_layout', 'io_scene_fbx', 'rigify', 'cycles'}


def identity(key):
    """Return the exact (package, panel, category) or reject a non-canonical key."""
    if type(key) is not str or not key.startswith(PREFIX) or len(key) > 320:
        return None
    parts = key[len(PREFIX):].split(':', 2)
    if len(parts) != 3:
        return None
    package, panel, category = parts
    if (package in _INTERNAL or len(package) > 127 or not _MODULE.fullmatch(package) or
            len(panel) > 63 or not _PANEL.fullmatch(panel) or
            not category or category != category.strip() or
            any(unicodedata.category(c) in {'Cc', 'Cf', 'Cs', 'Zl', 'Zp'} for c in category) or
            len(category.encode('utf8')) > 63):
        return None
    return package, panel, category


def _owner(cls):
    module = cls.__module__ or ''
    package = '.'.join(module.split('.')[:3]) if module.startswith('bl_ext.') else module.partition('.')[0]
    owner = getattr(cls, 'bl_owner_id', '')
    if isinstance(owner, str) and owner and owner != package:
        return ''
    loaded = sys.modules.get(package)
    if loaded is not None and vars(loaded).get('__addon_enabled__') is True:
        return package
    return ''


class Catalog:
    """One synchronous snapshot. Do not retain panel classes over unregister/load."""
    def __init__(self, types, workspace):
        self.panels = {}
        self.owners = {'Item': {''}}  # Native panels registered in view3d_buttons.cc have no Python subclass.
        self.filters = ({item.name for item in workspace.owner_ids}
                        if getattr(workspace, 'use_filter_by_owner', False) else None)
        pending = type.__subclasses__(types.Panel)
        seen = set()
        while pending:
            cls = pending.pop()
            if cls in seen:
                continue
            seen.add(cls)
            pending.extend(type.__subclasses__(cls))
            if (not getattr(cls, 'is_registered', False) or
                    getattr(cls, 'bl_space_type', '') != 'VIEW_3D' or
                    getattr(cls, 'bl_region_type', '') != 'UI' or getattr(cls, 'bl_parent_id', '')):
                continue
            category = getattr(cls, 'bl_category', '') or 'Misc'
            identifier = cls.bl_rna.identifier
            # Look up the live RNA registration directly. A recursive search per panel is quadratic.
            if getattr(types, identifier, None) is not cls:
                continue
            owner = _owner(cls)
            # Also count built-in and unowned panels. Blender selects a whole category.
            self.owners.setdefault(category, set()).add(owner)
            key = f'{PREFIX}{owner}:{identifier}:{category}'
            if owner and identity(key):
                self.panels[key] = cls

    def choices(self):
        candidates = {}
        for key in sorted(self.panels):
            package, _, category = identity(key)
            candidates.setdefault((category, package), key)
        return [candidates[pair] for pair in sorted(candidates)]

    def reason(self, key):
        if key not in self.panels:
            return ('Add-on disabled or missing, or panel changed',
                    '插件已停用、未安装，或面板标识与分类已变化')
        package, _, category = identity(key)
        if self.owners[category] != {package}:
            return ('Other panels share this tab name', '其他插件或内置面板也使用此分类，无法准确定位')
        if self.filters is not None and package not in self.filters:
            return ('Add-on hidden by workspace filter', '当前工作区已过滤此插件')
        return None
