# SPDX-FileCopyrightText: 2009-2023 Blender Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

import bpy
from . import space_axismeld_outliner_content as _tree_content
from . import space_axismeld_outliner_filters as _tree_filters
from . import space_axismeld_outliner_objects as _tree_objects
from bpy.props import EnumProperty
from bpy.types import Header, Menu, Operator, Panel

from bpy.app.translations import (
    contexts as i18n_contexts,
)


def has_selected_ids_in_context(context):
    if getattr(context, "id", None) is not None:
        return True
    if len(context.selected_ids) > 0:
        return True

    return False


class OUTLINER_HT_header(Header):
    bl_space_type = 'OUTLINER'

    def draw(self, context):
        layout = self.layout

        space = context.space_data
        display_mode = space.display_mode
        scene = context.scene
        ks = context.scene.keying_sets.active

        two_rows = _maya_outliner(context) and context.region.height >= 35 * context.preferences.system.ui_scale
        if two_rows:
            # Both lines belong to the original native header and scroll together.
            lines = layout.column(align=True)
            # Reserve the top row for the editor picker, search, filter and New Collection.
            layout = lines.row(align=True)
            # Use natural menu widths below the native controls, even in a wide dock.
            menus = lines.row(align=True)
            menus.alignment = 'LEFT'
            _tree_menus(menus, context)
        layout.template_header()

        layout.prop(space, "display_mode", icon_only=True)
        if display_mode == 'VIEW_LAYER' and _maya_outliner(context):
            from axismeld import north_membership
            north_membership.draw(context, layout)

        if display_mode == 'DATA_API':
            OUTLINER_MT_editor_menus.draw_collapsible(context, layout)
        if display_mode == 'LIBRARY_OVERRIDES':
            layout.prop(space, "lib_override_view_mode", text="")

        if two_rows:
            layout.separator(factor=0.3)
        else:
            layout.separator_spacer()

        filter_text_supported = True
        # No text filtering for library override hierarchies. The tree is lazy built to avoid
        # performance issues in complex files.
        if display_mode == 'LIBRARY_OVERRIDES' and space.lib_override_view_mode == 'HIERARCHIES':
            filter_text_supported = False

        if filter_text_supported:
            row = layout.row(align=True)
            row.prop(space, "filter_text", icon='VIEWZOOM', text="")

        if two_rows:
            layout.separator(factor=0.3)
        else:
            layout.separator_spacer()

        if display_mode == 'SEQUENCE':
            row = layout.row(align=True)
            row.prop(space, "use_sync_select", icon='UV_SYNC_SELECT', text="")

        row = layout.row(align=True)
        if display_mode in {'SCENES', 'VIEW_LAYER', 'LIBRARY_OVERRIDES'}:
            row.popover(
                panel="OUTLINER_PT_filter",
                text="",
            )

        if display_mode in {'LIBRARIES', 'ORPHAN_DATA'}:
            row.prop(space, "use_filter_id_type", text="", icon=(
                'FILTER_FILLED' if space.use_filter_id_type else 'FILTER'))
            sub = row.row(align=True)
            sub.active = space.use_filter_id_type
            sub.prop(space, "filter_id_type", text="", icon_only=True)

        if display_mode == 'VIEW_LAYER':
            layout.operator("outliner.collection_new", text="", icon='COLLECTION_NEW').nested = True

        elif display_mode == 'ORPHAN_DATA':
            layout.operator("outliner.orphans_purge", text="Purge")

        elif space.display_mode == 'DATA_API':
            layout.separator()

            row = layout.row(align=True)
            row.operator("outliner.keyingset_add_selected", icon='ADD', text="")
            row.operator("outliner.keyingset_remove_selected", icon='REMOVE', text="")

            if ks:
                row = layout.row()
                row.prop_search(scene.keying_sets, "active", scene, "keying_sets", text="")

                row = layout.row(align=True)
                row.operator("anim.keyframe_insert", text="", icon='KEY_HLT')
                row.operator("anim.keyframe_delete", text="", icon='KEY_DEHLT')
            else:
                row = layout.row()
                row.label(text="No Keying Set Active")


class OUTLINER_MT_editor_menus(Menu):
    bl_idname = "OUTLINER_MT_editor_menus"
    bl_label = ""

    def draw(self, context):
        layout = self.layout
        space = context.space_data

        if space.display_mode == 'DATA_API':
            layout.menu("OUTLINER_MT_edit_datablocks")


class OUTLINER_MT_context_menu(Menu):
    bl_label = "Outliner"

    @staticmethod
    def draw_common_operators(space, layout, context=None):
        # Mark/clear asset options does not belongs in certain outliner views.
        if space.display_mode not in {'SEQUENCE', 'LIBRARY_OVERRIDES'}:
            layout.menu_contents("OUTLINER_MT_asset")

            layout.separator()

        if space.display_mode in {'LIBRARY_OVERRIDES'}:
            layout.operator(
                "outliner.liboverride_property_remove",
                text="Remove",
            )

            layout.separator()

        layout.menu("OUTLINER_MT_liboverride", icon='LIBRARY_DATA_OVERRIDE')

        layout.separator()

        if context is not None and _maya_outliner(context):
            _tree_menus(layout, context)
        else:
            layout.menu("OUTLINER_MT_context_menu_view")
            layout.separator()
            layout.menu("INFO_MT_area")

    def draw(self, context):
        space = context.space_data

        layout = self.layout

        if space.display_mode == 'VIEW_LAYER':
            OUTLINER_MT_collection_new.draw_without_context_menu(context, layout)
            layout.separator()

        OUTLINER_MT_context_menu.draw_common_operators(space, layout, context)


def _maya_outliner(context):
    from .space_axismeld_layout import is_maya_panel
    space = context.space_data
    return bool(space and space.type == 'OUTLINER' and space.display_mode == 'VIEW_LAYER' and
                is_maya_panel(context))


# These are independent display presets. The native filter popover remains the
# source of truth, including any changes made between menu invocations.
_DISPLAY_PRESETS = {
    'HIERARCHY': ("Object Hierarchy Only", "仅对象层级", {
        "use_filter_object": True, "use_filter_children": True,
        "use_filter_collection": False, "use_filter_object_content": False,
    }),
    'COLLECTIONS': ("Collections and Objects", "集合和对象", {
        "use_filter_object": True, "use_filter_children": True,
        "use_filter_collection": True, "use_filter_object_content": True,
    }),
    'SELECTED': ("Selected Objects Only", "仅选中对象", {
        "use_filter_object": True, "filter_invert": False, "filter_state": 'SELECTED',
    }),
    'ALL': ("Clear Object State Filter", "清除对象状态筛选", {
        "filter_invert": False, "filter_state": 'ALL',
    }),
}


def _apply_display(space, values):
    for prop, value in values.items():
        if getattr(space, prop) != value:
            setattr(space, prop, value)


def init_maya_outliner(space, page=None, *, default=True):
    """Only for newly constructed Maya editors. Existing screens own their filters."""
    if space.type != 'OUTLINER' or space.display_mode != 'VIEW_LAYER':
        return
    hierarchy = _DISPLAY_PRESETS['HIERARCHY'][2]
    if page and all(type(page.get(key)) is bool for key in hierarchy):
        _apply_display(space, {key: page[key] for key in hierarchy})
    elif default:
        _apply_display(space, hierarchy)


def workspace_outliners(screen, layout, *, capture=False, default=False):
    # The native capture and materialize paths preserve area and space order,
    # including inactive dock tabs. No RNA references survive the call.
    for area, box in zip(screen.areas, layout['areas']):
        for space, page in zip(area.spaces, box['spaces']):
            if page['type'] != 'OUTLINER' or space.type != 'OUTLINER' or space.display_mode != 'VIEW_LAYER':
                continue
            if capture:
                page.update({key: getattr(space, key) for key in _DISPLAY_PRESETS['HIERARCHY'][2]})
            else:
                init_maya_outliner(space, page, default=default)


class OUTLINER_OT_axismeld_display(Operator):
    bl_idname = "outliner.axismeld_display"
    bl_label = "Outliner Display"
    bl_options = {'INTERNAL'}

    preset: EnumProperty(
        items=tuple((key, label, "") for key, (label, _, _) in _DISPLAY_PRESETS.items()),
        options={'SKIP_SAVE'},
    )

    @classmethod
    def poll(cls, context):
        return _maya_outliner(context)

    @classmethod
    def description(cls, context, properties):
        from .space_axismeld_layout import _t
        return _t(context, *_DISPLAY_PRESETS[properties.preset][:2])

    def execute(self, context):
        _apply_display(context.space_data, _DISPLAY_PRESETS[self.preset][2])
        return {'FINISHED'}


def _draw_tree_presets(layout, context, presets):
    from .space_axismeld_layout import _t
    space = context.space_data
    for key in presets:
        label, chinese, changes = _DISPLAY_PRESETS[key]
        row = layout.row()
        row.enabled = any(getattr(space, prop) != value for prop, value in changes.items())
        row.operator("outliner.axismeld_display", text=_t(context, label, chinese), translate=False).preset = key


def _tree_menus(layout, context):
    from .space_axismeld_layout import _t
    layout.menu("OUTLINER_MT_axismeld_display", text=_t(context, "Display", "显示"), translate=False)
    layout.menu("OUTLINER_MT_axismeld_show", text=_t(context, "Show", "显示对象"), translate=False)
    layout.menu("OUTLINER_MT_axismeld_panels", text=_t(context, "Panels", "面板"), translate=False)


class OUTLINER_MT_axismeld_window_layout(Menu):
    bl_label = "Window Layout"

    @classmethod
    def poll(cls, context):
        return _maya_outliner(context)

    def draw(self, context):
        from .space_axismeld_layout import _t
        layout = self.layout
        layout.operator_context = 'EXEC_REGION_WIN'
        layout.operator("screen.axismeld_outliner_split_horizontal",
                        text=_t(context, "Split Horizontally", "水平分栏（上下）"),
                        icon='SPLIT_HORIZONTAL', translate=False)
        layout.operator("screen.axismeld_outliner_split_vertical",
                        text=_t(context, "Split Vertically", "垂直分栏（左右）"),
                        icon='SPLIT_VERTICAL', translate=False)
        layout.separator()
        layout.operator("screen.axismeld_outliner_single",
                        text=_t(context, "Single Pane (Keep This Side)", "单栏（保留本侧）"),
                        icon='AREA_JOIN', translate=False)


class OUTLINER_MT_axismeld_display(Menu):
    bl_label = "Display"

    @classmethod
    def poll(cls, context):
        return _maya_outliner(context)

    def draw(self, context):
        from .space_axismeld_layout import _t
        space = context.space_data
        layout = self.layout
        _draw_tree_presets(layout, context, ('HIERARCHY', 'COLLECTIONS'))
        layout.separator()
        layout.prop(space, "use_filter_collection", text=_t(context, "Collections", "集合"), translate=False)
        row = layout.row()
        row.enabled = space.use_filter_object
        row.prop(space, "use_filter_children", text=_t(context, "Object Children", "子对象"), translate=False)
        _tree_content.draw(layout, context)
        layout.separator()
        layout.prop(space, "axismeld_hide_namespaces",
                    text=_t(context, "Show Namespace", "显示命名空间"), invert_checkbox=True, translate=False)
        layout.prop(space, "axismeld_ignore_hidden", text=_t(context, "Ignore Hidden in Outliner", "忽略大纲隐藏"),
                    translate=False)
        layout.prop(space, "axismeld_ignore_colors", text=_t(context, "Ignore Outliner Colors", "忽略名称颜色"),
                    translate=False)
        layout.separator()
        layout.prop_menu_enum(space, "sort_method", text=_t(context, "Sort Order", "排序方式"), translate=False)
        layout.menu("OUTLINER_MT_axismeld_window_layout", text=_t(context, "Window Layout", "窗口布局"),
                    translate=False)
        layout.menu("OUTLINER_MT_context_menu_view", text=_t(context, "View Hierarchy", "查看层级"), translate=False)
        layout.separator()
        layout.prop(space, "use_sync_select", text=_t(context, "Sync Selection", "同步选择"), translate=False)
        row = layout.row()
        row.enabled = space.use_sync_select
        row.prop(space, "scroll_to_active", text=_t(context, "Scroll to Active", "滚动至活动项"), translate=False)
        row = layout.row()
        row.enabled = space.use_sync_select and space.scroll_to_active
        row.prop(space, "expand_on_focus")


class OUTLINER_MT_axismeld_panels(Menu):
    bl_label = "Panels"

    @classmethod
    def poll(cls, context):
        return _maya_outliner(context)

    def draw(self, context):
        from .space_axismeld_layout import _t
        layout = self.layout
        layout.operator("screen.axismeld_panel_editor", text=_t(context, "Panel Editor...", "面板编辑器…"),
                        icon='WINDOW', translate=False)
        layout.separator()
        panel = layout.column()
        panel.operator_context = 'INVOKE_REGION_WIN'
        panel.enabled = not context.workspace.get("axismeld_layout_locked")
        panel.menu("INFO_MT_area", text=_t(context, "Area Options", "区域选项"), translate=False)


class OUTLINER_MT_context_menu_view(Menu):
    bl_label = "View"

    def draw(self, context):
        layout = self.layout

        if _maya_outliner(context):
            layout.operator_context = 'INVOKE_REGION_WIN'
        layout.operator("outliner.show_active")
        if _maya_outliner(context) and context.mode == 'OBJECT' and context.space_data.use_sync_select:
            from .space_axismeld_layout import _t
            layout.operator(
                "outliner.show_active",
                text=_t(context, "Reveal Selected Object Paths", "展开所选物体路径"),
                translate=False,
            ).axismeld_selected_paths = True
            for action, english, chinese in (
                    ('EXPAND', "Expand Selected Object Branches", "展开所选物体分支"),
                    ('COLLAPSE', "Collapse Selected Object Branches", "收起所选物体分支"),
            ):
                layout.operator(
                    "outliner.expanded_toggle",
                    text=_t(context, english, chinese),
                    translate=False,
                ).axismeld_branches = action

        layout.separator()

        layout.operator("outliner.expanded_toggle")
        layout.operator("outliner.show_hierarchy", text="Show Object Hierarchy")
        layout.operator("outliner.show_one_level", text="Show One Level")
        layout.operator("outliner.show_one_level", text="Hide One Level").open = False


class OUTLINER_MT_view_pie(Menu):
    bl_label = "View"

    def draw(self, _context):
        layout = self.layout

        pie = layout.menu_pie()
        pie.operator("outliner.show_hierarchy")
        pie.operator("outliner.show_active", icon='ZOOM_SELECTED')


class OUTLINER_MT_id_data(Menu):
    bl_label = "Data-block"

    @classmethod
    def poll(cls, context):
        return has_selected_ids_in_context(context)

    def draw(self, context):
        layout = self.layout

        layout.operator_enum("outliner.id_operation", "type")

        id_linked = getattr(context, "id", None)
        if id_linked and id_linked.library:
            layout.separator()
            layout.operator("outliner.id_linked_relocate", text="Relocate")


class OUTLINER_MT_edit_datablocks(Menu):
    bl_label = "Edit"

    def draw(self, _context):
        layout = self.layout

        layout.operator("outliner.keyingset_add_selected")
        layout.operator("outliner.keyingset_remove_selected")

        layout.separator()

        layout.operator("outliner.drivers_add_selected")
        layout.operator("outliner.drivers_delete_selected")


class OUTLINER_MT_collection_view_layer(Menu):
    bl_label = "View Layer"

    def draw(self, context):
        layout = self.layout

        layout.operator("outliner.collection_exclude_set")
        layout.operator("outliner.collection_exclude_clear")

        layout.operator("outliner.collection_holdout_set")
        layout.operator("outliner.collection_holdout_clear")

        if context.engine == 'CYCLES':
            layout.operator("outliner.collection_indirect_only_set")
            layout.operator("outliner.collection_indirect_only_clear")


class OUTLINER_MT_collection_visibility(Menu):
    bl_label = "Visibility"

    def draw(self, _context):
        layout = self.layout

        layout.operator("outliner.collection_isolate", text="Isolate")

        layout.separator()

        layout.operator("outliner.collection_show", text="Show", icon='HIDE_OFF')
        layout.operator("outliner.collection_show_inside", text="Show All Inside")
        layout.operator("outliner.collection_hide", text="Hide", icon='HIDE_ON')
        layout.operator("outliner.collection_hide_inside", text="Hide All Inside")

        layout.separator()

        layout.operator("outliner.collection_enable", text="Enable in Viewports", icon='RESTRICT_VIEW_OFF')
        layout.operator("outliner.collection_disable", text="Disable in Viewports")

        layout.separator()

        layout.operator("outliner.collection_enable_render", text="Enable in Render", icon='RESTRICT_RENDER_OFF')
        layout.operator("outliner.collection_disable_render", text="Disable in Render")


class OUTLINER_MT_collection(Menu):
    bl_label = "Collection"

    def draw(self, context):
        layout = self.layout

        space = context.space_data

        layout.operator("outliner.collection_new", text="New", text_ctxt=i18n_contexts.id_collection).nested = True
        layout.operator("outliner.collection_duplicate", text="Duplicate Collection", icon='DUPLICATE')
        layout.operator("outliner.collection_duplicate_linked", text="Duplicate Linked")
        layout.operator("outliner.id_copy", text="Copy", icon='COPYDOWN')
        layout.operator("outliner.id_paste", text="Paste", icon='PASTEDOWN')

        layout.separator()

        layout.operator("outliner.delete", text="Delete", icon='X')
        layout.operator("outliner.delete", text="Delete Hierarchy").hierarchy = True

        layout.separator()

        layout.operator("outliner.collection_objects_select", text="Select Objects", icon='RESTRICT_SELECT_OFF')
        layout.operator("outliner.collection_objects_deselect", text="Deselect Objects")

        layout.separator()

        layout.operator("outliner.collection_instance", text="Instance to Scene")

        if space.display_mode != 'VIEW_LAYER':
            layout.operator("outliner.collection_link", text="Link to Scene")
        layout.operator("outliner.id_operation", text="Unlink").type = 'UNLINK'

        layout.separator()

        layout.menu("OUTLINER_MT_collection_visibility")

        if space.display_mode == 'VIEW_LAYER':
            layout.separator()
            layout.menu("OUTLINER_MT_collection_view_layer", icon='RENDERLAYERS')

        layout.separator()
        row = layout.row(align=True)
        row.operator_enum("outliner.collection_color_tag_set", "color", icon_only=True)

        layout.separator()

        layout.menu("OUTLINER_MT_id_data")

        layout.separator()

        OUTLINER_MT_context_menu.draw_common_operators(space, layout, context)


class OUTLINER_MT_collection_new(Menu):
    bl_label = "Collection"

    @staticmethod
    def draw_without_context_menu(_context, layout):
        layout.operator("outliner.collection_new", text="New Collection").nested = True
        layout.operator("outliner.id_paste", text="Paste Data-Blocks", icon='PASTEDOWN')

    def draw(self, context):
        layout = self.layout

        self.draw_without_context_menu(context, layout)

        layout.separator()

        OUTLINER_MT_context_menu.draw_common_operators(context.space_data, layout, context)


class OUTLINER_MT_object(Menu):
    bl_label = "Object"

    def draw(self, context):
        layout = self.layout

        space = context.space_data

        layout.operator("outliner.id_copy", text="Copy", icon='COPYDOWN')
        layout.operator("outliner.id_paste", text="Paste", icon='PASTEDOWN')

        layout.separator()

        layout.operator("outliner.delete", text="Delete", icon='X')
        layout.operator("outliner.delete", text="Delete Hierarchy").hierarchy = True

        layout.separator()

        layout.operator("outliner.object_operation", text="Select", icon='RESTRICT_SELECT_OFF').type = 'SELECT'
        layout.operator("outliner.object_operation", text="Select Hierarchy").type = 'SELECT_HIERARCHY'
        layout.operator("outliner.object_operation", text="Deselect").type = 'DESELECT'

        layout.separator()

        if not (space.display_mode == 'VIEW_LAYER' and not space.use_filter_collection):
            layout.operator("outliner.id_operation", text="Unlink").type = 'UNLINK'
            layout.separator()

        layout.operator("outliner.collection_new", text="New Collection").nested = True

        layout.separator()

        layout.menu("OUTLINER_MT_id_data")

        layout.separator()

        if _maya_outliner(context):
            _tree_objects.draw_context(layout, context)
            layout.separator()
        OUTLINER_MT_context_menu.draw_common_operators(space, layout, context)


class OUTLINER_MT_asset(Menu):
    bl_label = "Assets"

    @classmethod
    def poll(cls, context):
        return has_selected_ids_in_context(context)

    def draw(self, _context):
        layout = self.layout

        layout.operator("asset.mark", icon='ASSET_MANAGER')
        layout.operator("asset.clear", text="Clear Asset").set_fake_user = False
        layout.operator("asset.clear", text="Clear Asset (Set Fake User)").set_fake_user = True


class OUTLINER_MT_liboverride(Menu):
    bl_label = "Library Override"

    @classmethod
    def poll(cls, context):
        return has_selected_ids_in_context(context)

    def draw(self, _context):
        layout = self.layout

        layout.operator_menu_enum(
            "outliner.liboverride_operation", "selection_set",
            text="Make",
        ).type = 'OVERRIDE_LIBRARY_CREATE_HIERARCHY'
        layout.operator_menu_enum(
            "outliner.liboverride_operation",
            "selection_set",
            text="Reset",
        ).type = 'OVERRIDE_LIBRARY_RESET'
        layout.operator_menu_enum(
            "outliner.liboverride_operation", "selection_set",
            text="Clear",
        ).type = 'OVERRIDE_LIBRARY_CLEAR_SINGLE'

        layout.separator()

        layout.operator_menu_enum(
            "outliner.liboverride_troubleshoot_operation", "type",
            text="Troubleshoot",
        ).selection_set = 'SELECTED'


class OUTLINER_PT_filter(Panel):
    bl_space_type = 'OUTLINER'
    bl_region_type = 'HEADER'
    bl_label = "Options"

    def draw(self, context):
        layout = self.layout

        space = context.space_data
        display_mode = space.display_mode

        if display_mode == 'VIEW_LAYER':
            layout.label(text="Restriction Toggles")
            row = layout.row(align=True)
            row.prop(space, "show_restrict_column_enable", text="")
            row.prop(space, "show_restrict_column_select", text="")
            row.prop(space, "show_restrict_column_hide", text="")
            row.prop(space, "show_restrict_column_viewport", text="")
            row.prop(space, "show_restrict_column_render", text="")
            row.prop(space, "show_restrict_column_holdout", text="")
            row.prop(space, "show_restrict_column_indirect_only", text="")
            layout.separator()
        elif display_mode == 'SCENES':
            layout.label(text="Restriction Toggles")
            row = layout.row(align=True)
            row.prop(space, "show_restrict_column_select", text="")
            row.prop(space, "show_restrict_column_hide", text="")
            row.prop(space, "show_restrict_column_viewport", text="")
            row.prop(space, "show_restrict_column_render", text="")
            layout.separator()

        if display_mode != 'DATA_API':
            col = layout.column()
            col.use_property_split = True
            col.use_property_decorate = False
            sub = col.column()
            sub.prop(space, "sort_method", text="Sort")
            layout.separator()

        if display_mode != 'LIBRARY_OVERRIDES':
            col = layout.column(align=True)
            row = col.row(align=True)
            row.prop(space, "use_sync_select", text="Sync Selection")
            row = col.row(align=True)
            row.active = space.use_sync_select
            row.prop(space, "scroll_to_active", text="Scroll to Active")
            row = col.row(align=True)
            row.active = space.scroll_to_active and space.use_sync_select
            row.prop(space, "expand_on_focus")

            row = layout.row(align=True)
            row.prop(space, "show_mode_column", text="Show Mode Column")

            if display_mode in {'VIEW_LAYER', 'SCENES'}:
                row = layout.row(align=True)
                row.prop(space, "show_users_column", text="Show Users Column")

            layout.separator()

        if display_mode == 'LIBRARY_OVERRIDES' and space.lib_override_view_mode == 'PROPERTIES' and bpy.data.libraries:
            row = layout.row()
            row.label(icon='LIBRARY_DATA_OVERRIDE')
            row.prop(space, "use_filter_lib_override_system", text="System Overrides")


class OUTLINER_PT_options_search(Panel):
    bl_space_type = 'OUTLINER'
    bl_region_type = 'HEADER'
    bl_label = "Search"
    bl_parent_id = "OUTLINER_PT_filter"

    @classmethod
    def poll(cls, context):
        space = context.space_data
        display_mode = space.display_mode

        filter_text_supported = True
        # Same exception for library overrides as in OUTLINER_HT_header.
        if display_mode == 'LIBRARY_OVERRIDES' and space.lib_override_view_mode == 'HIERARCHIES':
            filter_text_supported = False

        return filter_text_supported

    def draw(self, context):
        layout = self.layout
        space = context.space_data

        col = layout.column(align=True)
        col.prop(space, "use_filter_complete", text="Exact Match")
        col.prop(space, "use_filter_case_sensitive", text="Case Sensitive")


class OUTLINER_PT_options_filter(Panel):
    bl_space_type = 'OUTLINER'
    bl_region_type = 'HEADER'
    bl_label = "Filter"
    bl_parent_id = "OUTLINER_PT_filter"

    @classmethod
    def poll(cls, context):
        space = context.space_data
        display_mode = space.display_mode
        return display_mode == 'VIEW_LAYER'

    def draw(self, context):
        layout = self.layout
        space = context.space_data
        col = layout.column(align=True)

        row = col.row()
        row.label(icon='RENDERLAYERS')
        row.prop(space, "use_filter_view_layers", text="All View Layers")

        row = col.row()
        row.label(icon='GROUP')
        row.prop(space, "use_filter_collection", text="Collections")

        row = col.row()
        row.label(icon='OBJECT_DATAMODE')
        row.prop(space, "use_filter_object", text="Objects")
        row = col.row(align=True)
        row.label(icon='BLANK1')
        row.prop(space, "filter_state", text="")
        sub = row.row(align=True)
        sub.enabled = space.filter_state != 'ALL'
        sub.prop(space, "filter_invert", text="", icon='ARROW_LEFTRIGHT')

        sub = col.column(align=True)
        sub.active = space.use_filter_object

        if bpy.data.meshes:
            row = sub.row()
            row.label(icon='MESH_DATA')
            row.prop(space, "use_filter_object_mesh", text="Meshes")
        if bpy.data.armatures:
            row = sub.row()
            row.label(icon='ARMATURE_DATA')
            row.prop(space, "use_filter_object_armature", text="Armatures")
        if bpy.data.lights:
            row = sub.row()
            row.label(icon='LIGHT_DATA')
            row.prop(space, "use_filter_object_light", text="Lights")
        if bpy.data.cameras:
            row = sub.row()
            row.label(icon='CAMERA_DATA')
            row.prop(space, "use_filter_object_camera", text="Cameras")
        if bpy.data.grease_pencils:
            row = sub.row()
            row.label(icon='STROKE')
            row.prop(space, "use_filter_object_grease_pencil", text="Grease Pencil")
        row = sub.row()
        row.label(icon='EMPTY_DATA')
        row.prop(space, "use_filter_object_empty", text="Empties")

        if (
                bpy.data.curves or
                bpy.data.metaballs or
                (hasattr(bpy.data, "hair_curves") and bpy.data.hair_curves) or
                (hasattr(bpy.data, "pointclouds") and bpy.data.pointclouds) or
                bpy.data.volumes or
                bpy.data.lightprobes or
                bpy.data.lattices or
                bpy.data.fonts or
                bpy.data.speakers
        ):
            row = sub.row()
            row.label(icon='BLANK1')
            row.prop(space, "use_filter_object_others", text="Others")

        row = sub.row()
        row.label(icon='BLANK1')
        row.prop(space, "use_filter_children", text="Object Children")


class OUTLINER_PT_options_object_data(Panel):
    bl_space_type = 'OUTLINER'
    bl_region_type = 'HEADER'
    bl_label = ""
    bl_parent_id = "OUTLINER_PT_options_filter"
    bl_options = {'DEFAULT_CLOSED'}

    def draw_header(self, context):
        layout = self.layout
        space = context.space_data
        layout.prop(space, "use_filter_object_content", text="Object Contents")

    def draw(self, context):
        space = context.space_data
        layout = self.layout

        layout.active = space.use_filter_object and space.use_filter_object_content
        panel_column = layout.column(align=True)
        panel_column.use_property_split = False
        panel_column.use_property_decorate = False

        row = panel_column.row(align=True)
        row.label(icon='OBJECT_DATA')
        row.separator()
        row.prop(space, "use_filter_object_data", text="Object Data")
        row = panel_column.row(align=True)
        row.label(icon='GROUP_VERTEX')
        row.separator()
        row.prop(space, "use_filter_object_vertex_groups", text="Vertex Groups")
        row = panel_column.row(align=True)
        row.label(icon='SHAPEKEY_DATA')
        row.separator()
        row.prop(space, "use_filter_object_shape_keys", text="Shape Keys")
        row = panel_column.row(align=True)
        row.label(icon='ANIM_DATA')
        row.separator()
        row.prop(space, "use_filter_object_animation", text="Animation Data")
        row = panel_column.row(align=True)
        row.label(icon='CONSTRAINT')
        row.separator()
        row.prop(space, "use_filter_object_constraints", text="Constraints")
        row = panel_column.row(align=True)
        row.label(icon='MODIFIER_ON')
        row.separator()
        row.prop(space, "use_filter_object_modifiers", text="Modifiers")
        row = panel_column.row(align=True)
        row.label(icon='GROUP_BONE')
        row.separator()
        row.prop(space, "use_filter_bone_collections", text="Bone Collections")
        row = panel_column.row(align=True)
        row.label(icon='SHADERFX')
        row.separator()
        row.prop(space, "use_filter_grease_pencil_effects", text="Grease Pencil Effects")
        row = panel_column.row(align=True)
        row.label(icon='BONE_DATA')
        row.separator()
        row.prop(space, "use_filter_pose_bones", text="Pose Bones")
        row = panel_column.row(align=True)
        row.label(icon='MATERIAL')
        row.separator()
        row.prop(space, "use_filter_object_materials", text="Materials")


classes = (
    OUTLINER_OT_axismeld_display,
    *_tree_content.classes,
    *_tree_filters.classes,
    *_tree_objects.classes,
    OUTLINER_MT_axismeld_window_layout,
    OUTLINER_MT_axismeld_display,
    OUTLINER_MT_axismeld_panels,
    OUTLINER_HT_header,
    OUTLINER_MT_editor_menus,
    OUTLINER_MT_edit_datablocks,
    OUTLINER_MT_collection,
    OUTLINER_MT_collection_new,
    OUTLINER_MT_collection_visibility,
    OUTLINER_MT_collection_view_layer,
    OUTLINER_MT_id_data,
    OUTLINER_MT_object,
    OUTLINER_MT_asset,
    OUTLINER_MT_liboverride,
    OUTLINER_MT_context_menu,
    OUTLINER_MT_context_menu_view,
    OUTLINER_MT_view_pie,
    OUTLINER_PT_filter,
    OUTLINER_PT_options_search,
    OUTLINER_PT_options_filter,
    OUTLINER_PT_options_object_data,
)

if __name__ == "__main__":  # only for live edit.
    from bpy.utils import register_class
    for cls in classes:
        register_class(cls)
