/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edinterface
 *
 * A short list of real redo properties. The registered operator and its macro children
 * remain Blender's sole source of values and callbacks. No per-mesh state is retained.
 */

#include <algorithm>
#include <array>
#include <map>
#include <string>
#include <vector>

#include "BKE_context.hh"
#include "BKE_screen.hh"

#include "BLI_listbase.hh"
#include "BLI_utildefines.hh"

#include "BLT_translation.hh"

#include "DNA_screen_types.h"
#include "DNA_userdef_types.h"

#include "ED_screen.hh"
#include "UI_axismeld_dock.hh"

#include "RNA_access.hh"
#include "RNA_define.hh"

#include "UI_axismeld_hud.hh"
#include "UI_interface_layout.hh"
#include "WM_api.hh"
#include "WM_types.hh"

#include "interface_axismeld_inview.hh"
#include "interface_intern.hh"

namespace blender::ui::axismeld_inview {

struct Recipe {
  const char *id;
  bool primitive;
  int visible_count;
  std::array<const char *, 12> fields;
  const char *child = nullptr;
  const char *kind = nullptr;
};

/* Use exact operator identifiers. Never infer an editable result from the selected object. */
static constexpr Recipe recipes[] = {
    {"MESH_OT_primitive_cube_add", true, 1, {"size", "location", "rotation", "calc_uvs"}},
    {"MESH_OT_primitive_plane_add", true, 1, {"size", "location", "rotation", "calc_uvs"}},
    {"MESH_OT_primitive_grid_add",
     true, 3, {"size", "x_subdivisions", "y_subdivisions", "location", "rotation", "calc_uvs"}},
    {"MESH_OT_primitive_circle_add",
     true, 3, {"radius", "vertices", "fill_type", "location", "rotation", "calc_uvs"}},
    {"MESH_OT_primitive_cylinder_add",
     true, 4, {"radius", "depth", "vertices", "end_fill_type", "location", "rotation", "calc_uvs"}},
    {"MESH_OT_primitive_cone_add",
     true, 5, {"radius1", "radius2", "depth", "vertices", "end_fill_type", "location", "rotation", "calc_uvs"}},
    {"MESH_OT_primitive_uv_sphere_add",
     true, 3, {"radius", "segments", "ring_count", "location", "rotation", "calc_uvs"}},
    {"MESH_OT_primitive_ico_sphere_add",
     true, 2, {"radius", "subdivisions", "location", "rotation", "calc_uvs"}},
    {"MESH_OT_primitive_monkey_add", true, 1, {"size", "location", "rotation", "calc_uvs"}},
    {"MESH_OT_primitive_torus_add",
     true, 4, {"major_radius", "minor_radius", "major_segments", "minor_segments", "location", "rotation", "generate_uvs"}},
    {"MESH_OT_bevel",
     false, 5, {"offset_type", "offset", "segments", "profile", "clamp_overlap", "affect", "loop_slide", "material"}},
    {"MESH_OT_inset",
     false, 4, {"thickness", "depth", "use_outset", "use_individual", "use_boundary", "use_even_offset", "use_relative_offset"}},
    {"MESH_OT_axismeld_connect_components", false, 3, {"cuts", "slide", "pinch"}},
    {"MESH_OT_axismeld_extrude_faces",
     false, 4, {"thickness", "offset", "divisions", "keep_faces_together"}},
    {"MESH_OT_subdivide",
     false, 2, {"number_cuts", "smoothness", "ngon", "quadcorner", "fractal", "fractal_along_normal", "seed"}},
    {"MESH_OT_subdivide_edgering",
     false, 3, {"number_cuts", "interpolation", "smoothness", "profile_shape", "profile_shape_factor"}},
    {"MESH_OT_bridge_edge_loops",
     false, 4, {"type", "twist_offset", "number_cuts", "interpolation", "smoothness", "profile_shape", "profile_shape_factor", "use_merge", "merge_factor"}},
    {"MESH_OT_extrude_region_move", false, 1, {"value"}, "TRANSFORM_OT_translate"},
    {"MESH_OT_extrude_edges_move", false, 1, {"value"}, "TRANSFORM_OT_translate"},
    {"MESH_OT_extrude_faces_move",
     false, 2, {"value", "use_even_offset"}, "TRANSFORM_OT_shrink_fatten"},
    {"MESH_OT_extrude_region_shrink_fatten",
     false, 2, {"value", "use_even_offset"}, "TRANSFORM_OT_shrink_fatten"},
    {"OBJECT_OT_axismeld_m3_create", true, 2,
     {"subdivisions", "radius"}, nullptr, "ICOSPHERE"},
    {"OBJECT_OT_axismeld_m3_create", true, 3,
     {"x_subdivisions", "y_subdivisions", "size"}, nullptr, "GRID"},
    {"OBJECT_OT_axismeld_m3_create", true, 3,
     {"vertices", "radius", "fill_type"}, nullptr, "CIRCLE"},
    {"OBJECT_OT_axismeld_m3_create", true, 1,
     {"size"}, nullptr, "MONKEY"},
    {"OBJECT_OT_axismeld_m3_create", true, 4,
     {"pyramid_sides", "radius", "depth", "end_fill_type"}, nullptr, "PYRAMID"},
    {"OBJECT_OT_axismeld_m3_create", true, 4,
     {"prism_sides", "radius", "depth", "end_fill_type"}, nullptr, "PRISM"},
    {"OBJECT_OT_axismeld_m3_create", true, 3,
     {"segments", "ring_count", "radius"}, nullptr, "SUBDIV_SPHERE"},
    {"OBJECT_OT_axismeld_m3_create", true, 1,
     {"size"}, nullptr, "SUBDIV_CUBE"},
    {"OBJECT_OT_axismeld_m3_create", true, 1,
     {"size"}, nullptr, "SUBDIV_PLANE"},
    {"OBJECT_OT_axismeld_m3_create", true, 4,
     {"vertices", "radius", "depth", "end_fill_type"}, nullptr, "SUBDIV_CYLINDER"},
    {"OBJECT_OT_axismeld_m3_create", true, 5,
     {"vertices", "radius1", "radius2", "depth", "end_fill_type"}, nullptr, "SUBDIV_CONE"},
    {"OBJECT_OT_axismeld_m3_create", true, 4,
     {"major_segments", "minor_segments", "major_radius", "minor_radius"}, nullptr, "SUBDIV_TORUS"},
    {"MESH_OT_axismeld_m3_polygon_extra", true, 3,
     {"width", "depth", "height"}, nullptr, "CUBE"},
    {"MESH_OT_axismeld_m3_polygon_extra", true, 4,
     {"width", "height", "columns", "rows"}, nullptr, "PLANE"},
    {"MESH_OT_axismeld_m3_polygon_extra", true, 3,
     {"radius", "height", "sides"}, nullptr, "CYLINDER"},
    {"MESH_OT_axismeld_m3_polygon_extra", true, 3,
     {"radius", "height", "sides"}, nullptr, "CONE"},
    {"MESH_OT_axismeld_m3_polygon_extra", true, 2,
     {"radius", "sides"}, nullptr, "DISC"},
    {"MESH_OT_axismeld_m3_polygon_extra", true, 3,
     {"radius", "segments", "rings"}, nullptr, "SPHERE"},
    {"MESH_OT_axismeld_m3_polygon_extra", true, 4,
     {"radius", "wire", "sides", "rings"}, nullptr, "TORUS"},
    {"MESH_OT_axismeld_m3_polygon_extra", true, 3,
     {"side_length", "height", "sides"}, nullptr, "PRISM"},
    {"MESH_OT_axismeld_m3_polygon_extra", true, 2,
     {"side_length", "base_sides"}, nullptr, "PYRAMID"},
    {"MESH_OT_axismeld_m3_polygon_extra", true, 3,
     {"solid", "size_by", "radius"}, nullptr, "PLATONIC"},
    {"MESH_OT_axismeld_m3_polygon_extra", true, 1,
     {"radius"}, nullptr, "SOCCER_BALL"},
    {"MESH_OT_axismeld_m3_polygon_extra", true, 5,
     {"radius", "bore", "teeth", "tooth_height", "height"}, nullptr, "GEAR"},
    {"MESH_OT_axismeld_m3_polygon_extra", true, 4,
     {"radius", "wall", "height", "segments"}, nullptr, "PIPE"},
    {"MESH_OT_axismeld_m3_polygon_extra", true, 5,
     {"radius", "wire", "height", "coils", "steps", "segments", "reverse"}, nullptr, "HELIX"},
    {"MESH_OT_axismeld_m3_polygon_extra", true, 5,
     {"radius", "horizontal_divisions", "vertical_divisions", "vertical_exponent", "mirror_exponents", "horizontal_exponent"}, nullptr, "SUPER_ELLIPSE"},
    {"MESH_OT_axismeld_m3_polygon_extra", true, 3,
     {"radius", "horizontal_divisions", "vertical_divisions"}, nullptr, "SPHERICAL_HARMONICS"},
    {"MESH_OT_axismeld_m3_polygon_extra", true, 4,
     {"ultra_preset", "radius", "horizontal_divisions", "vertical_divisions"}, nullptr, "ULTRA_SHAPE"},
};

static const Recipe *recipe_for(const wmOperator &op)
{
  const char *kind = nullptr;
  if (STREQ(op.type->idname, "OBJECT_OT_axismeld_m3_create") ||
      STREQ(op.type->idname, "MESH_OT_axismeld_m3_polygon_extra"))
  {
    PropertyRNA *prop = op.ptr ? RNA_struct_find_property(op.ptr, "kind") : nullptr;
    if (!prop || RNA_property_type(prop) != PROP_ENUM ||
        !RNA_property_enum_identifier(nullptr, op.ptr, prop, RNA_property_enum_get(op.ptr, prop), &kind))
    {
      return nullptr;
    }
  }
  for (const Recipe &recipe : recipes) {
    if (STREQ(op.type->idname, recipe.id) && (!recipe.kind || (kind && STREQ(recipe.kind, kind)))) {
      return &recipe;
    }
  }
  return nullptr;
}

static bool maya_view(const bContext *C)
{
  const ScrArea *area = CTX_wm_area(C);
  return area && area->spacetype == SPACE_VIEW3D &&
         STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") && CTX_wm_window(C) &&
         screen_maya_view_interface(CTX_wm_window(C));
}

static ARegion *visible_hud(const bContext *C)
{
  if (!maya_view(C)) {
    return nullptr;
  }
  ARegion *hud = BKE_area_find_region_type(CTX_wm_area(C), RGN_TYPE_HUD);
  if (!hud || !hud->regiondata || !hud->runtime->visible ||
      (hud->flag & (RGN_FLAG_HIDDEN | RGN_FLAG_HIDDEN_BY_USER | RGN_FLAG_TOO_SMALL)))
  {
    return nullptr;
  }
  return hud;
}

struct Preferences {
  std::vector<int> order;
  std::array<bool, 12> visible{};
  bool full = false;
};

static Preferences &preferences(const Recipe &recipe)
{
  /* Window-manager main thread only. Bounded by recipes, no pointers to ID or operator data. */
  static std::map<const Recipe *, Preferences> layouts;
  Preferences &prefs = layouts[&recipe];
  if (prefs.order.empty()) {
    for (int i = 0; i < int(recipe.fields.size()) && recipe.fields[i]; i++) {
      prefs.order.push_back(i);
      prefs.visible[i] = i < recipe.visible_count;
    }
  }
  return prefs;
}

static wmOperator *owner(wmOperator &op, const Recipe &recipe)
{
  if (!recipe.child) {
    return &op;
  }
  for (wmOperator &child : op.macro) {
    if (STREQ(child.type->idname, recipe.child)) {
      return &child;
    }
  }
  return nullptr;
}

static PropertyRNA *resolve(const bContext *C,
                            wmOperator &op,
                            PointerRNA &ptr,
                            const Recipe &recipe,
                            const int index)
{
  const char *name = recipe.fields[index];
  /* Bevel uses a distinct property (and unit) in percent mode. */
  if (STREQ(recipe.id, "MESH_OT_bevel") && STREQ(name, "offset") &&
      RNA_enum_is_equal(const_cast<bContext *>(C), &ptr, "offset_type", "PERCENT"))
  {
    name = "offset_pct";
  }
  if (STREQ(recipe.id, "MESH_OT_primitive_torus_add") &&
      RNA_enum_is_equal(const_cast<bContext *>(C), &ptr, "mode", "EXT_INT"))
  {
    if (STREQ(name, "major_radius")) {
      name = "abso_major_rad";
    }
    else if (STREQ(name, "minor_radius")) {
      name = "abso_minor_rad";
    }
  }
  if (recipe.kind && STREQ(recipe.kind, "PLATONIC") && STREQ(name, "radius") &&
      RNA_enum_is_equal(const_cast<bContext *>(C), &ptr, "size_by", "EDGE"))
  {
    name = "side_length";
  }
  if (recipe.kind && STREQ(recipe.kind, "SUPER_ELLIPSE") &&
      STREQ(name, "horizontal_exponent") && RNA_boolean_get(&ptr, "mirror_exponents"))
  {
    return nullptr;
  }
  PropertyRNA *prop = RNA_struct_find_property(&ptr, name);
  if (!prop || (RNA_property_flag(prop) & PROP_HIDDEN) ||
      (op.type->poll_property && !op.type->poll_property(C, &op, prop)))
  {
    return nullptr;
  }
  return prop;
}

/* Keep the same attribute meanings as the shape's native options dialog. */
static const char *attribute_name(const Recipe &recipe, PropertyRNA *prop, PointerRNA &ptr)
{
  const char *name = RNA_property_identifier(prop);
  if (recipe.kind && STREQ(recipe.id, "MESH_OT_axismeld_m3_polygon_extra")) {
    const char *kind = recipe.kind;
    if (STREQ(name, "columns")) {
      return IFACE_("Width Divisions");
    }
    if (STREQ(name, "rows")) {
      return IFACE_("Height Divisions");
    }
    if (STREQ(name, "wire")) {
      return STREQ(kind, "TORUS") ? IFACE_("Section Radius") : IFACE_("Wire Radius");
    }
    if (STREQ(name, "wall")) {
      return IFACE_("Thickness");
    }
    if (STREQ(name, "bore")) {
      return IFACE_("Bore Radius");
    }
    if (STREQ(name, "coils")) {
      return IFACE_("Turns");
    }
    if (STREQ(name, "steps")) {
      return IFACE_("Steps per Turn");
    }
    if (STREQ(name, "radius") && STREQ(kind, "TORUS")) {
      return IFACE_("Major Radius");
    }
    if (STREQ(name, "sides") && STREQ(kind, "TORUS")) {
      return IFACE_("Major Segments");
    }
    if (STREQ(name, "rings") && STREQ(kind, "TORUS")) {
      return IFACE_("Section Segments");
    }
    if (STREQ(name, "segments") && !STREQ(kind, "SPHERE")) {
      return IFACE_("Section Segments");
    }
  }
  return RNA_property_ui_name(prop, &ptr);
}

static bool redo_panel(const Block *block)
{
  return block && !block->handle && block->panel && block->panel->type &&
         STREQ(block->panel->type->idname, "OPERATOR_PT_redo");
}

static bool in_editor(const bContext *C, const Block *block)
{
  const ARegion *region = CTX_wm_region(C);
  return region && region->regiontype == RGN_TYPE_HUD && redo_panel(block) && maya_view(C);
}

void draw_header(const bContext *C, wmOperator &op, Layout &layout)
{
  if (in_editor(C, layout.block()) && recipe_for(op)) {
    layout.menu_fn("", ICON_OPTIONS, draw_menu, nullptr);
  }
}

bool draw_properties(const bContext *C, wmOperator &op, Layout &layout)
{
  if (!in_editor(C, layout.block())) {
    return false;
  }
  const Recipe *recipe = recipe_for(op);
  if (!recipe || preferences(*recipe).full) {
    return false;
  }
  wmOperator *part = owner(op, *recipe);
  if (!part || !part->ptr || !part->ptr->data || !WM_operator_repeat_check(C, part)) {
    return false;
  }
  const Preferences &prefs = preferences(*recipe);
  bool found = false;
  bool shown = false;
  for (const int index : prefs.order) {
    PropertyRNA *prop = resolve(C, *part, *part->ptr, *recipe, index);
    if (!prop) {
      continue;
    }
    found = true;
    if (!prefs.visible[index]) {
      continue;
    }
    if (!shown) {
      layout.use_property_split_set(true);
      layout.use_property_decorate_set(false);
      shown = true;
    }
    layout.prop(part->ptr,
                prop,
                RNA_NO_INDEX,
                0,
                UI_ITEM_NONE,
                attribute_name(*recipe, prop, *part->ptr),
                ICON_NONE);
  }
  if (found && !shown) {
    layout.label(IFACE_("Choose attributes in the header"), ICON_INFO);
  }
  return found;
}

enum Action : int {
  Full,
  Toggle,
  MoveUp,
  MoveDown,
  ResetFields,
  ResetFrame,
};

static void item(Layout &layout,
                 const Recipe &recipe,
                 const Action action,
                 const int index,
                 const char *label,
                 const int icon)
{
  PointerRNA ptr = layout.op("UI_OT_axismeld_in_view_settings",
                             label,
                             icon,
                             wm::OpCallContext::ExecDefault,
                             UI_ITEM_NONE);
  if (ptr.data) {
    RNA_string_set(&ptr, "operation", recipe.id);
    RNA_string_set(&ptr, "kind", recipe.kind ? recipe.kind : "");
    RNA_int_set(&ptr, "action", action);
    RNA_int_set(&ptr, "field", index);
  }
}

static int tick(const bool on)
{
  return on ? ICON_CHECKBOX_HLT : ICON_CHECKBOX_DEHLT;
}

void draw_menu(bContext *C, Layout *layout, void * /*arg*/)
{
  wmOperator *op = WM_operator_last_redo(C);
  const Recipe *recipe = op ? recipe_for(*op) : nullptr;
  if (!recipe || !visible_hud(C)) {
    return;
  }
  const Preferences &prefs = preferences(*recipe);
  item(*layout, *recipe, Full, 0, IFACE_("All Operator Properties"), tick(prefs.full));
  wmOperator *part = owner(*op, *recipe);
  if (part && part->ptr && part->ptr->data) {
    layout->separator();
    layout->label(IFACE_("In-View Attributes"), ICON_NONE);
    for (const int index : prefs.order) {
      PropertyRNA *prop = resolve(C, *part, *part->ptr, *recipe, index);
      if (prop) {
        item(*layout, *recipe, Toggle, index,
             attribute_name(*recipe, prop, *part->ptr), tick(prefs.visible[index]));
      }
    }
  }
  layout->separator();
  item(*layout, *recipe, ResetFields, 0, IFACE_("Reset Attribute List"), ICON_LOOP_BACK);
  item(*layout, *recipe, ResetFrame, 0, IFACE_("Reset Editor Position and Width"), ICON_WINDOW);
}

/* Move through displayed rows, not hidden gaps. */
static int adjacent(const bContext *C,
                    wmOperator &part,
                    const Recipe &recipe,
                    const Preferences &prefs,
                    const int pos,
                    const int step)
{
  for (int i = pos + step; i >= 0 && i < int(prefs.order.size()); i += step) {
    const int index = prefs.order[i];
    if (prefs.visible[index] && resolve(C, part, *part.ptr, recipe, index)) {
      return i;
    }
  }
  return -1;
}

void context_menu(const bContext *C, Layout &layout, const Button &button)
{
  if (!button.rnaprop || !in_editor(C, button.block)) {
    return;
  }
  wmOperator *op = WM_operator_last_redo(C);
  const Recipe *recipe = op ? recipe_for(*op) : nullptr;
  if (!recipe) {
    return;
  }
  wmOperator *part = owner(*op, *recipe);
  if (!part || !part->ptr || !part->ptr->data || part->ptr->data != button.rnapoin.data) {
    return;
  }
  const Preferences &prefs = preferences(*recipe);
  if (prefs.full) {
    return;
  }
  for (int pos = 0; pos < int(prefs.order.size()); pos++) {
    const int index = prefs.order[pos];
    if (!prefs.visible[index] ||
        button.rnaprop != resolve(C, *part, *part->ptr, *recipe, index))
    {
      continue;
    }
    if (adjacent(C, *part, *recipe, prefs, pos, -1) >= 0) {
      item(layout, *recipe, MoveUp, index, IFACE_("Move Attribute Up"), ICON_TRIA_UP);
    }
    if (adjacent(C, *part, *recipe, prefs, pos, 1) >= 0) {
      item(layout, *recipe, MoveDown, index, IFACE_("Move Attribute Down"), ICON_TRIA_DOWN);
    }
    item(layout, *recipe, Toggle, index, IFACE_("Remove from In-View Editor"), ICON_REMOVE);
    layout.separator();
    return;
  }
}

static wmOperatorStatus settings_exec(bContext *C, wmOperator *settings)
{
  ARegion *hud = visible_hud(C);
  wmOperator *op = WM_operator_last_redo(C);
  const Recipe *recipe = op ? recipe_for(*op) : nullptr;
  if (!hud || !recipe || RNA_string_get(settings->ptr, "operation") != recipe->id ||
      RNA_string_get(settings->ptr, "kind") != (recipe->kind ? recipe->kind : ""))
  {
    return OPERATOR_CANCELLED;
  }
  const Action action = Action(RNA_int_get(settings->ptr, "action"));
  const int index = RNA_int_get(settings->ptr, "field");
  Preferences &prefs = preferences(*recipe);
  if (action == ResetFrame) {
    axismeld_hud_reset(CTX_wm_area(C));
  }
  else if (action == Full) {
    prefs.full = !prefs.full;
  }
  else if (action == ResetFields) {
    prefs = {};
  }
  else {
    wmOperator *part = owner(*op, *recipe);
    const auto it = std::find(prefs.order.begin(), prefs.order.end(), index);
    if (it == prefs.order.end() || !part || !part->ptr || !part->ptr->data ||
        !resolve(C, *part, *part->ptr, *recipe, index))
    {
      return OPERATOR_CANCELLED;
    }
    if (action == Toggle) {
      prefs.visible[index] = !prefs.visible[index];
      prefs.full = false;
    }
    else {
      if (!prefs.visible[index] || prefs.full || !ELEM(action, MoveUp, MoveDown)) {
        return OPERATOR_CANCELLED;
      }
      const int pos = int(it - prefs.order.begin());
      const int to = adjacent(C, *part, *recipe, prefs, pos, action == MoveUp ? -1 : 1);
      if (to == -1) {
        return OPERATOR_CANCELLED;
      }
      std::swap(prefs.order[pos], prefs.order[to]);
    }
  }
  ED_area_tag_region_size_update(CTX_wm_area(C), hud);
  ED_region_tag_redraw(hud);
  return OPERATOR_FINISHED;
}

static Panel *redo_panel(ARegion &region)
{
  for (Panel &panel : region.panels) {
    if (panel.type && STREQ(panel.type->idname, "OPERATOR_PT_redo")) {
      return &panel;
    }
  }
  return nullptr;
}

bool initial_expansion(const bContext *C, ARegion &region, bool &restore, bool &was_closed)
{
  Panel *panel = redo_panel(region);
  if (!panel) {
    return false;
  }
  wmOperator *op = WM_operator_last_redo(C);
  const Recipe *recipe = op && maya_view(C) ? recipe_for(*op) : nullptr;
  const bool closed = (panel->flag & PNL_CLOSED) != 0;
  if (!recipe && !restore) {
    return false;
  }
  if (recipe && !restore) {
    was_closed = closed;
  }
  restore = recipe != nullptr;
  const bool close = recipe ? recipe->primitive : was_closed;
  SET_FLAG_FROM_TEST(panel->flag, close, PNL_CLOSED);
  return close != closed;
}

static bool show_poll(bContext *C)
{
  ARegion *source = CTX_wm_region(C);
  ARegion *hud = visible_hud(C);
  if (!hud || !source || source->regiontype != RGN_TYPE_WINDOW ||
      ED_area_type_hud_redo_region_find(CTX_wm_area(C), hud) != source || !redo_panel(*hud))
  {
    return false;
  }
  wmOperator *op = WM_operator_last_redo(C);
  const Recipe *recipe = op ? recipe_for(*op) : nullptr;
  return recipe && recipe->primitive && WM_operator_repeat_check(C, op) &&
         WM_operator_ui_poll(op->type, op->ptr) && WM_operator_poll(C, op->type) &&
         WM_operator_check_ui_enabled(C, op->type->name);
}

static wmOperatorStatus show_exec(bContext *C, wmOperator * /*op*/)
{
  if (!show_poll(C)) {
    return OPERATOR_CANCELLED;
  }
  ARegion *hud = visible_hud(C);
  Panel *panel = redo_panel(*hud);
  panel->flag &= ~PNL_CLOSED;
  ED_area_tag_region_size_update(CTX_wm_area(C), hud);
  ED_region_tag_redraw(hud);
  return OPERATOR_FINISHED;
}

static void UI_OT_axismeld_in_view_editor(wmOperatorType *ot)
{
  ot->name = "Show In-View Editor";
  ot->description = "Expand the last adjustable mesh primitive in its original viewport";
  ot->idname = "UI_OT_axismeld_in_view_editor";
  ot->flag = OPTYPE_INTERNAL;
  ot->poll = show_poll;
  ot->exec = show_exec;
}

static void UI_OT_axismeld_in_view_settings(wmOperatorType *ot)
{
  ot->name = "In-View Editor Settings";
  ot->description = "Change the in-view controls without repeating the operation";
  ot->idname = "UI_OT_axismeld_in_view_settings";
  ot->flag = OPTYPE_INTERNAL;
  ot->exec = settings_exec;

  PropertyRNA *prop = RNA_def_string(ot->srna, "operation", nullptr, 0, "Operation", "");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
  prop = RNA_def_string(ot->srna, "kind", nullptr, 0, "Primitive", "");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
  prop = RNA_def_int(ot->srna, "action", Full, Full, ResetFrame, "Action", "", Full, ResetFrame);
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
  prop = RNA_def_int(ot->srna, "field", 0, 0, 11, "Attribute", "", 0, 11);
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
}

void register_operators()
{
  WM_operatortype_append(UI_OT_axismeld_in_view_editor);
  WM_operatortype_append(UI_OT_axismeld_in_view_settings);
}

}  // namespace blender::ui::axismeld_inview
