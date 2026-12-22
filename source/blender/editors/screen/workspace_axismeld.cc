/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edscr
 *
 * Materialize a workspace from editor kinds and rectangles only. Never append a
 * .blend library, copy scene pointers, or mutate an existing editor to restore it.
 */

#include <algorithm>
#include <sstream>

#include "BLI_listbase.hh"
#include "BLI_math_rotation_c.hh"
#include "BLI_serialize.hh"
#include "BLI_string_utf8.hh"
#include "BLI_utildefines.hh"
#include "BKE_context.hh"
#include "BKE_idprop.hh"
#include "BKE_main.hh"
#include "BKE_node.hh"
#include "BKE_screen.hh"
#include "BKE_workspace.hh"
#include "DNA_action_types.h"
#include "DNA_screen_types.h"
#include "DNA_space_types.h"
#include "DNA_view3d_types.h"
#include "DNA_windowmanager_types.h"
#include "DNA_workspace_types.h"
#include "ED_axismeld_layout.hh"
#include "ED_screen.hh"
#include "ED_view3d.hh"
#include "RNA_access.hh"
#include "RNA_define.hh"
#include "UI_axismeld_dock.hh"
#include "WM_api.hh"
#include "WM_types.hh"
#include "screen_dock_state.hh"
#include "screen_intern.hh"
#include "screen_maya_bar.hh"

namespace blender {
namespace {

using namespace io::serialize;
using Dict = DictionaryValue;

/* Keep the identifiers shared by panel replacement, the shelf and workspaces.
 * Dynamic RNA enum values (notably node tree indices) are not stable on disk. */
struct Editor {
  const char *key;
  eSpace_Type type;
  int subtype = -1;
};
constexpr Editor editors[] = {
    {"VIEW_3D", SPACE_VIEW3D}, {"OUTLINER", SPACE_OUTLINER},
    {"PROPERTIES", SPACE_PROPERTIES}, {"SPREADSHEET", SPACE_SPREADSHEET},
    {"PREFERENCES", SPACE_USERPREF}, {"UV", SPACE_IMAGE, SI_MODE_UV},
    {"IMAGE_EDITOR", SPACE_IMAGE, SI_MODE_VIEW},
    {"GeometryNodeTree", SPACE_NODE}, {"TextureNodeTree", SPACE_NODE},
    {"GRAPH_EDITOR", SPACE_GRAPH, SIPO_MODE_ANIMATION}, {"DRIVERS", SPACE_GRAPH, SIPO_MODE_DRIVERS},
    {"DOPESHEET_EDITOR", SPACE_ACTION, SACTCONT_DOPESHEET},
    {"TIMELINE", SPACE_ACTION, SACTCONT_TIMELINE}, {"NLA_EDITOR", SPACE_NLA},
    {"ShaderNodeTree", SPACE_NODE}, {"CompositorNodeTree", SPACE_NODE},
    {"SEQUENCE_EDITOR", SPACE_SEQ}, {"CLIP_EDITOR", SPACE_CLIP},
    {"FILE_BROWSER", SPACE_FILE, FILE_BROWSE_MODE_FILES},
    {"ASSETS", SPACE_FILE, FILE_BROWSE_MODE_ASSETS}, {"PROJECT", SPACE_PROJECT},
    {"TEXT_EDITOR", SPACE_TEXT}, {"CONSOLE", SPACE_CONSOLE}, {"INFO", SPACE_INFO},
};

static const Editor *editor_for(const Dict &data)
{
  const auto key = data.lookup_str("type");
  for (const Editor &item : editors) {
    if (key && *key == item.key) {
      return &item;
    }
  }
  /* A registered add-on is allowed to supply a node editor. A missing add-on
   * must never cause a named layout to be rewritten with a different tree. */
  if (key && !key->is_empty() && key->size() < 64 && bke::node_tree_type_find(*key)) {
    static constexpr Editor custom = {"", SPACE_NODE};
    return &custom;
  }
  return nullptr;
}

static const char *editor_key(const SpaceLink &sl)
{
  int subtype = -1;
  switch (sl.spacetype) {
    case SPACE_IMAGE:
      subtype = reinterpret_cast<const SpaceImage &>(sl).mode == SI_MODE_UV ? SI_MODE_UV :
                                                                             SI_MODE_VIEW;
      break;
    case SPACE_FILE:
      subtype = reinterpret_cast<const SpaceFile &>(sl).browse_mode;
      break;
    case SPACE_GRAPH:
      subtype = reinterpret_cast<const SpaceGraph &>(sl).mode;
      break;
    case SPACE_ACTION:
      subtype = reinterpret_cast<const SpaceAction &>(sl).mode == SACTCONT_TIMELINE ?
                    SACTCONT_TIMELINE : SACTCONT_DOPESHEET;
      break;
    case SPACE_NODE:
      return reinterpret_cast<const SpaceNode &>(sl).tree_idname;
  }
  for (const Editor &item : editors) {
    if (item.type == sl.spacetype && item.subtype == subtype) {
      return item.key;
    }
  }
  return "";
}

static int number(const Dict &data, const char *key, int fallback = 0)
{
  const int64_t n = data.lookup_int(key).value_or(fallback);
  return n < 0 || n > 32767 ? -1 : int(n);
}

/* These names match SpaceSequenceEditor.view_type. Never persist DNA enum numbers. */
static constexpr struct {
  const char *key;
  eSpaceSeq_Displays mode;
} sequencer_views[] = {
    {"SEQUENCER", SEQ_VIEW_SEQUENCE},
    {"PREVIEW", SEQ_VIEW_PREVIEW},
    {"SEQUENCER_PREVIEW", SEQ_VIEW_SEQUENCE_PREVIEW},
};

static bool valid_sequencer_view(const Dict &page, const eSpace_Type type)
{
  if (!page.lookup("sequencer_view")) {
    return !page.lookup("preview_height");
  }
  const auto view = page.lookup_str("sequencer_view");
  if (type != SPACE_SEQ || !view) {
    return false;
  }
  for (const auto &item : sequencer_views) {
    if (*view == item.key) {
      return !page.lookup("preview_height") ||
             (item.mode == SEQ_VIEW_SEQUENCE_PREVIEW && number(page, "preview_height") >= 10);
    }
  }
  return false;
}

struct Box {
  int x, y, w, h;
  const Dict *data;
};

struct Plan {
  std::unique_ptr<Value> root;
  int width = 0, height = 0;
  Vector<Box> boxes;
};

static bool parse_layout(const char *layout, Plan &plan)
{
  if (!layout || !*layout || strlen(layout) > 512 * 1024) {
    return false;
  }
  /* Also bound nesting for direct operator calls, before recursive conversion. */
  int depth = 0;
  bool quoted = false;
  for (const char *p = layout; *p; p++) {
    if (quoted && *p == '\\' && p[1]) {
      p++;
    }
    else if (*p == '"') {
      quoted = !quoted;
    }
    else if (!quoted && ELEM(*p, '[', '{') && ++depth > 12) {
      return false;
    }
    else if (!quoted && ELEM(*p, ']', '}')) {
      depth--;
    }
  }
  std::istringstream stream(layout);
  plan.root = JsonFormatter().deserialize(stream);
  const Dict *root = plan.root ? plan.root->as_dictionary_value() : nullptr;
  const ArrayValue *areas = root ? root->lookup_array("areas") : nullptr;
  if (!areas || areas->elements().size() > 128 ||
      (root->lookup("toolbox") && !root->lookup_bool("toolbox").has_value()))
  {
    return false;
  }
  plan.width = number(*root, "width");
  plan.height = number(*root, "height");
  if (plan.width < 1 || plan.height < 1) {
    return false;
  }
  int64_t pixels = 0;
  int total = 0;
  for (const auto &item : areas->elements()) {
    const Dict *area = item->as_dictionary_value();
    const ArrayValue *spaces = area ? area->lookup_array("spaces") : nullptr;
    if (!spaces || spaces->elements().is_empty() || spaces->elements().size() > 256) {
      return false;
    }
    const int x = number(*area, "x", -1), y = number(*area, "y", -1);
    const int w = number(*area, "w"), h = number(*area, "h");
    if (x < 0 || y < 0 || w < 1 || h < 1 || x + w > plan.width || y + h > plan.height ||
        number(*area, "side") < 0 || number(*area, "side") > 2 ||
        (area->lookup("container") && !IN_RANGE_INCL(number(*area, "container", -1), 0, 2)) ||
        !ELEM(number(*area, "fold"), 0, 1, 2, 5, 6))
    {
      return false;
    }
    for (const Box &other : plan.boxes) {
      if (x < other.x + other.w && y < other.y + other.h && x + w > other.x && y + h > other.y) {
        return false;
      }
    }
    plan.boxes.append({x, y, w, h, area});
    pixels += w * h;
    bool ranked[dock_max_tabs + 1] = {};
    int tabs = 0, max_rank = 0;
    for (const auto &entry : spaces->elements()) {
      const Dict *page = entry->as_dictionary_value();
      const Editor *editor = page ? editor_for(*page) : nullptr;
      if (!editor || !BKE_spacetype_from_id(editor->type) || ++total > 512 ||
          !valid_sequencer_view(*page, editor->type))
      {
        return false;
      }
      if (page->lookup("reference_editor") &&
          (editor->type != SPACE_OUTLINER || !page->lookup_bool("reference_editor").has_value()))
      {
        return false;
      }
      for (const char *key : {"shape_keys", "grease_pencil"}) {
        if (page->lookup(key) &&
            (editor->type != SPACE_ACTION || editor->subtype != SACTCONT_DOPESHEET ||
             !page->lookup_bool(key).has_value()))
        {
          return false;
        }
      }
      if ((page->lookup_bool("shape_keys").value_or(false) &&
           page->lookup_bool("grease_pencil").value_or(false)) ||
          (page->lookup("clip_mask") &&
           (editor->type != SPACE_CLIP || !page->lookup_bool("clip_mask").has_value())) ||
          (page->lookup("image_paint") &&
           (editor->type != SPACE_IMAGE || editor->subtype != SI_MODE_VIEW ||
            !page->lookup_bool("image_paint").has_value())) ||
          (page->lookup("physics_page") &&
           (editor->type != SPACE_PROPERTIES || !page->lookup_bool("physics_page").has_value() ||
            (page->lookup_bool("physics_page").value_or(false) &&
             page->lookup_bool("common_page").value_or(false)))))
      {
        return false;
      }
      for (const char *key : {"navigation_right", "properties_tool", "common_page", "common_visible"}) {
        if (page->lookup(key) && (editor->type != SPACE_PROPERTIES ||
                                  !page->lookup_bool(key).has_value()))
        {
          return false;
        }
      }
      if (page->lookup("common_page") || page->lookup("common_layer_split") ||
          page->lookup("common_modifier_split"))
      {
        const int layer = number(*page, "common_layer_split", ui::channel_layer_split_default);
        const int modifier = number(*page, "common_modifier_split", ui::channel_modifier_split_default);
        if (editor->type != SPACE_PROPERTIES || !page->lookup_bool("navigation_right").has_value() ||
            (page->lookup("common_layer_split") && !page->lookup_int("common_layer_split")) ||
            (page->lookup("common_modifier_split") && !page->lookup_int("common_modifier_split")) ||
            !(0 < layer && layer < modifier && modifier < 10000))
        {
          return false;
        }
      }
      if (page->lookup("properties_visible_tabs")) {
        /* A tab mask can use all 21 native bits, beyond the layout coordinate limit. */
        const int64_t mask = page->lookup_int("properties_visible_tabs").value_or(-1);
        const bool tool = (mask & (1 << BCONTEXT_TOOL)) != 0;
        if (editor->type != SPACE_PROPERTIES || mask < 0 ||
            mask >= (1 << BCONTEXT_AXISMELD_CHANNEL) ||
            page->lookup_bool("properties_tool").value_or(tool) != tool)
        {
          return false;
        }
      }
      if (page->lookup("channel_split") &&
          (editor->type != SPACE_VIEW3D || !IN_RANGE_INCL(number(*page, "channel_split"), 1, 9999)))
      {
        return false;
      }
      if (const ArrayValue *views = page->lookup_array("views")) {
        if (editor->type != SPACE_VIEW3D || !ELEM(views->elements().size(), 1, 4)) {
          return false;
        }
        for (const auto &part : views->elements()) {
          const Dict *view = part->as_dictionary_value();
          if (!view || !IN_RANGE_INCL(number(*view, "axis"), 0, 6) ||
              !IN_RANGE_INCL(number(*view, "roll"), 0, 3) ||
              !IN_RANGE_INCL(number(*view, "locks"), 0, 7))
          {
            return false;
          }
        }
      }
      const int rank = number(*page, "rank");
      if (rank < 0 || rank > dock_max_tabs || (rank && ranked[rank])) {
        return false;
      }
      ranked[rank] = true;
      max_rank = std::max(max_rank, rank);
      tabs += rank > 0;
    }
    if (tabs != max_rank || tabs == 1 ||
        (tabs && !number(*spaces->elements().first()->as_dictionary_value(), "rank")))
    {
      return false;
    }
  }
  return pixels == plan.width * plan.height;
}

static std::string extent_key(int index)
{
  return "axismeld_dock_extent_" + std::to_string(index);
}

static void capture_regions(const ListBaseT<ARegion> &regions, const SpaceLink &sl, Dict &page)
{
  auto views = sl.spacetype == SPACE_VIEW3D ? page.append_array("views") : nullptr;
  const ARegion *nav = sl.spacetype == SPACE_PROPERTIES ?
                           BKE_region_find_in_listbase_by_type(&regions, RGN_TYPE_NAV_BAR) :
                           nullptr;
  if (sl.spacetype == SPACE_OUTLINER &&
      screen_dock_reference_editor(reinterpret_cast<const SpaceOutliner &>(sl)))
  {
    page.append_bool("reference_editor", true);
  }
  if (sl.spacetype == SPACE_ACTION &&
      reinterpret_cast<const SpaceAction &>(sl).mode == SACTCONT_SHAPEKEY)
  {
    page.append_bool("shape_keys", true);
  }
  if (sl.spacetype == SPACE_ACTION &&
      reinterpret_cast<const SpaceAction &>(sl).mode == SACTCONT_GPENCIL)
  {
    page.append_bool("grease_pencil", true);
  }
  if (sl.spacetype == SPACE_CLIP && reinterpret_cast<const SpaceClip &>(sl).mode == SC_MODE_MASKEDIT)
  {
    page.append_bool("clip_mask", true);
  }
  if (sl.spacetype == SPACE_IMAGE && reinterpret_cast<const SpaceImage &>(sl).mode == SI_MODE_PAINT)
  {
    page.append_bool("image_paint", true);
  }
  if (sl.spacetype == SPACE_SEQ) {
    const auto &seq = reinterpret_cast<const SpaceSeq &>(sl);
    for (const auto &item : sequencer_views) {
      if (seq.view == item.mode) {
        page.append_str("sequencer_view", item.key);
        break;
      }
    }
    if (seq.view == SEQ_VIEW_SEQUENCE_PREVIEW) {
      for (const ARegion &region : regions) {
        if (region.regiontype == RGN_TYPE_PREVIEW && region.sizey >= 10) {
          page.append_int("preview_height", region.sizey);
          break;
        }
      }
    }
  }
  for (const ARegion &region : regions) {
    if (views && region.regiontype == RGN_TYPE_WINDOW && region.regiondata) {
      const auto &rv = *static_cast<const RegionView3D *>(region.regiondata);
      auto view = views->append_dict();
      view->append_int("axis", RV3D_VIEW_IS_AXIS(rv.view) ? int(rv.view) : 0);
      view->append_int("roll", int(rv.view_axis_roll));
      view->append_int("locks", int(rv.viewlock) & 7);
      view->append_bool("ortho", rv.persp == RV3D_ORTHO);
      /* Camera IDs, scene-dependent framing and local view membership stay
       * in the project. Only the orientation belongs to the layout. */
      if (rv.persp != RV3D_CAMOB && rv.view == RV3D_VIEW_USER) {
        for (int i = 0; i < 4; i++) {
          view->append_double("q" + std::to_string(i), rv.viewquat[i]);
        }
      }
    }
    const bool show = !(region.flag & RGN_FLAG_HIDDEN);
    switch (region.regiontype) {
      case RGN_TYPE_NAV_BAR:
        if (sl.spacetype == SPACE_PROPERTIES) {
          const uint32_t tabs = reinterpret_cast<const SpaceProperties &>(sl).visible_tabs;
          const bool right = region.alignment == RGN_ALIGN_RIGHT;
          page.append_bool("navigation_right", right);
          const bool common = reinterpret_cast<const SpaceProperties &>(sl).mainbuser ==
                              BCONTEXT_AXISMELD_CHANNEL;
          if (reinterpret_cast<const SpaceProperties &>(sl).mainbuser == BCONTEXT_PHYSICS) {
            page.append_bool("physics_page", true);
          }
          if (right || common) {
            page.append_bool("common_page", common);
          }
          if (!(tabs & (1u << BCONTEXT_AXISMELD_CHANNEL))) {
            page.append_bool("common_visible", false);
          }
          page.append_bool("properties_tool", (tabs & (1u << BCONTEXT_TOOL)) != 0);
          page.append_int("properties_visible_tabs", tabs & ((1u << BCONTEXT_AXISMELD_CHANNEL) - 1));
        }
        break;
      case RGN_TYPE_WINDOW:
        if (nav && region.runtime) {
          const int layer = ui::channel_split_get(region);
          const int modifier = ui::channel_modifier_split_get(region);
          if (layer < modifier && (layer != ui::channel_layer_split_default ||
                                   modifier != ui::channel_modifier_split_default))
          {
            page.append_int("common_layer_split", layer);
            page.append_int("common_modifier_split", modifier);
          }
        }
        break;
      case RGN_TYPE_UI:
        page.append_bool("show_sidebar", show);
        if (sl.spacetype == SPACE_VIEW3D) {
          int regular = region.sizex, attribute = region.sizex;
          ED_axismeld_sidebar_widths(reinterpret_cast<const View3D *>(&sl), regular, attribute);
          page.append_int("sidebar_width", regular);
          page.append_int("attribute_width", attribute);
          const int split = ui::channel_split_get(region);
          if (split != ui::channel_split_default) {
            page.append_int("channel_split", split);
          }
        }
        else {
          page.append_int("sidebar_width", region.sizex);
        }
        if (!region.panels_category_active.is_empty()) {
          page.append_str("sidebar", region.panels_category_active.first()->idname);
        }
        page.append_bool("detached", screen_dock_page(&region) != nullptr);
        break;
      case RGN_TYPE_TOOLS:
        if (sl.spacetype != SPACE_OUTLINER) {
          page.append_bool("tools", show);
          page.append_int("tools_width", region.sizex);
        }
        break;
      case RGN_TYPE_CHANNELS:
        page.append_bool("channels", show);
        page.append_int("channels_width", region.sizex);
        break;
      case RGN_TYPE_HEADER:
        page.append_bool("header", show);
        page.append_bool("bottom", region.alignment == RGN_ALIGN_BOTTOM);
        break;
      case RGN_TYPE_TOOL_HEADER:
        page.append_bool("tool_header", show && !(region.flag & RGN_FLAG_HIDDEN_BY_USER));
        break;
      default:
        break;
    }
  }
}

static wmOperatorStatus capture_exec(bContext *C, wmOperator * /*op*/)
{
  const bScreen *screen = CTX_wm_screen(C);
  if (!screen || screen->temp || screen->state != SCREENNORMAL || screen->areabase.is_empty()) {
    return OPERATOR_CANCELLED;
  }
  int x0 = 32767, y0 = 32767, x1 = 0, y1 = 0;
  for (const ScrArea &area : screen->areabase) {
    x0 = std::min<int>(x0, area.v1->vec.x);
    y0 = std::min<int>(y0, area.v1->vec.y);
    x1 = std::max<int>(x1, area.v3->vec.x);
    y1 = std::max<int>(y1, area.v3->vec.y);
  }
  Dict root;
  root.append_int("width", x1 - x0);
  root.append_int("height", y1 - y0);
  const IDProperty *closed = IDP_GetPropertyFromGroup_null(screen->id.properties,
                                                          maya_toolbox_hidden);
  if (closed && closed->type == IDP_INT && IDP_int_get(closed) == 1) {
    root.append_bool("toolbox", false);
  }
  auto areas = root.append_array("areas");
  int index = 0;
  for (const ScrArea &area : screen->areabase) {
    auto data = areas->append_dict();
    data->append_int("x", area.v1->vec.x - x0);
    data->append_int("y", area.v1->vec.y - y0);
    data->append_int("w", area.v3->vec.x - area.v1->vec.x);
    data->append_int("h", area.v3->vec.y - area.v1->vec.y);
    data->append_int("side", (int(area.flag) & dock_side_mask) >> 10);
    if (screen_dock_container_mode(&area) != DockContainer::Automatic) {
      data->append_int("container", int(screen_dock_container_mode(&area)));
    }
    data->append_double("quad_x", area.quadview_ratio[0]);
    data->append_double("quad_y", area.quadview_ratio[1]);
    data->append_int("fold", (int(area.flag) & dock_collapse_mask) >> 12);
    const IDProperty *extent = IDP_GetPropertyFromGroup_null(screen->id.properties,
                                                            extent_key(index++).c_str());
    if (extent && extent->type == IDP_INT && screen_dock_collapsed(&area)) {
      data->append_int("extent", IDP_int_get(extent));
    }
    auto pages = data->append_array("spaces");
    for (const SpaceLink &sl : area.spacedata) {
      if (sl.link_flag & SPACE_FLAG_TYPE_TEMPORARY) {
        return OPERATOR_CANCELLED;
      }
      auto page = pages->append_dict();
      page->append_str("type", editor_key(sl));
      page->append_int("rank", screen_dock_rank(&sl));
      capture_regions(&sl == area.spacedata.first() ? area.regionbase : sl.regionbase, sl, *page);
    }
  }
  std::ostringstream stream;
  JsonFormatter().serialize(stream, root);
  const std::string json = stream.str();
  if (!ED_screen_axismeld_layout_validate(json.c_str())) {
    return OPERATOR_CANCELLED;
  }
  PointerRNA manager = RNA_id_pointer_create(&CTX_wm_manager(C)->id);
  if (!RNA_struct_find_property(&manager, "axismeld_layout_buffer")) {
    return OPERATOR_CANCELLED;
  }
  RNA_string_set(&manager, "axismeld_layout_buffer", json.c_str());
  return OPERATOR_FINISHED;
}

static void set_visible(ARegion &region, bool visible)
{
  if (visible) {
    region.flag &= ~(RGN_FLAG_HIDDEN | RGN_FLAG_HIDDEN_BY_USER);
  }
  else {
    region.flag |= RGN_FLAG_HIDDEN;
    if (region.regiontype == RGN_TYPE_TOOL_HEADER) {
      region.flag |= RGN_FLAG_HIDDEN_BY_USER;
    }
  }
}

static void build_page(ScrArea *area, const Scene *scene, const Dict &page)
{
  const Editor &item = *editor_for(page);
  /* Construct backwards so the active page is first, with each inactive
   * page retaining its own regions (including ordinary, unranked history). */
  if (SpaceLink *previous = area->spacedata.first()) {
    previous->regionbase = area->regionbase;
    area->regionbase.clear_no_delete();
  }
  area->spacetype = item.type;
  area->type = BKE_spacetype_from_id(item.type);
  screen_area_spacelink_add(scene, area, item.type);
  SpaceLink *sl = area->spacedata.first();
  screen_dock_rank_set(sl, number(page, "rank"));
  if (item.type == SPACE_OUTLINER && page.lookup_bool("reference_editor").value_or(false)) {
    SpaceOutliner &space = *area->spacedata.first_as<SpaceOutliner>();
    space.outlinevis = SO_LIBRARIES;
    space.filter_id_type = ID_LI;
    space.filter |= SO_FILTER_ID_TYPE;
  }
  else if (item.type == SPACE_NODE) {
    const auto tree = page.lookup_str("type");
    STRNCPY_UTF8(area->spacedata.first_as<SpaceNode>()->tree_idname, tree->c_str());
  }
  else if (item.type == SPACE_CLIP && page.lookup_bool("clip_mask").value_or(false)) {
    area->spacedata.first_as<SpaceClip>()->mode = SC_MODE_MASKEDIT;
  }
  else if (item.type == SPACE_SEQ) {
    if (const auto view = page.lookup_str("sequencer_view")) {
      for (const auto &option : sequencer_views) {
        if (*view == option.key) {
          area->spacedata.first_as<SpaceSeq>()->view = option.mode;
          break;
        }
      }
      if (ARegion *region = BKE_area_find_region_type(area, RGN_TYPE_PREVIEW)) {
        /* Match sequencer_refresh before the new screen has its first layout. */
        if (area->spacedata.first_as<SpaceSeq>()->view == SEQ_VIEW_PREVIEW) {
          region->alignment = RGN_ALIGN_NONE;
        }
        else if (const int height = number(page, "preview_height")) {
          region->sizey = height;
        }
      }
    }
  }
  else if (item.subtype >= 0) {
    area->type->space_subtype_set(area, item.subtype);
    /* The native area subtype only distinguishes Timeline from Dope Sheet.
     * Initialize the editor mode once, including its return from Timeline. */
    if (item.type == SPACE_ACTION && item.subtype == SACTCONT_DOPESHEET &&
        (page.lookup_bool("shape_keys").value_or(false) ||
         page.lookup_bool("grease_pencil").value_or(false)))
    {
      SpaceAction *action = area->spacedata.first_as<SpaceAction>();
      action->mode = page.lookup_bool("grease_pencil").value_or(false) ? SACTCONT_GPENCIL :
                                                                        SACTCONT_SHAPEKEY;
      action->mode_prev = action->mode;
    }
    if (item.type == SPACE_IMAGE && page.lookup_bool("image_paint").value_or(false)) {
      SpaceImage *image = area->spacedata.first_as<SpaceImage>();
      image->mode = image->mode_prev = SI_MODE_PAINT;
    }
  }

  const bool timeline = item.type == SPACE_ACTION && item.subtype == SACTCONT_TIMELINE;
  for (ARegion &region : area->regionbase) {
    const bool show = !(region.flag & RGN_FLAG_HIDDEN);
    switch (region.regiontype) {
      case RGN_TYPE_NAV_BAR:
        if (item.type == SPACE_PROPERTIES) {
          if (const auto right = page.lookup_bool("navigation_right")) {
            region.alignment = *right ? RGN_ALIGN_RIGHT : RGN_ALIGN_LEFT;
          }
          SpaceProperties &space = *area->spacedata.first_as<SpaceProperties>();
          SET_FLAG_FROM_TEST(space.visible_tabs,
                             page.lookup_bool("common_visible").value_or(true),
                             1u << BCONTEXT_AXISMELD_CHANNEL);
          if (page.lookup_bool("common_page").value_or(false)) {
            space.mainb = space.mainbuser = BCONTEXT_AXISMELD_CHANNEL;
          }
          else if (page.lookup_bool("physics_page").value_or(false)) {
            space.mainb = space.mainbuser = BCONTEXT_PHYSICS;
          }
          if (const auto visible = page.lookup_int("properties_visible_tabs")) {
            constexpr uint32_t mask = (1u << BCONTEXT_AXISMELD_CHANNEL) - 1;
            space.visible_tabs = (space.visible_tabs & ~mask) | (uint32_t(*visible) & mask);
          }
          if (const auto tool = page.lookup_bool("properties_tool")) {
            SET_FLAG_FROM_TEST(space.visible_tabs, *tool, 1u << BCONTEXT_TOOL);
          }
        }
        break;
      case RGN_TYPE_WINDOW:
        if (item.type == SPACE_PROPERTIES && page.lookup_bool("navigation_right").has_value()) {
          ui::channel_split_set(region, number(page, "common_layer_split", ui::channel_layer_split_default));
          ui::channel_modifier_split_set(
              region, number(page, "common_modifier_split", ui::channel_modifier_split_default));
        }
        break;
      case RGN_TYPE_UI: {
        const auto category = page.lookup_str("sidebar");
        if (category && !category->is_empty()) {
          auto *tab = MEM_new<PanelCategoryStack>(__func__);
          STRNCPY_UTF8(tab->idname, category->c_str());
          BLI_addhead(&region.panels_category_active, tab);
          if (item.type == SPACE_VIEW3D && page.lookup_bool("detached").value_or(false)) {
            region.flag |= dock_page_flag;
          }
        }
        region.sizex = std::clamp(number(page, "sidebar_width", region.sizex), 0, 8192);
        if (item.type == SPACE_VIEW3D && page.lookup("channel_split")) {
          ui::channel_split_set(region, number(page, "channel_split"));
        }
        if (item.type == SPACE_VIEW3D && number(page, "attribute_width") > 0) {
          ED_axismeld_sidebar_restore(area->spacedata.first_as<View3D>(),
                                      region.sizex,
                                      std::clamp(number(page, "attribute_width"), 1, 8192));
        }
        set_visible(region, page.lookup_bool("show_sidebar").value_or(
                                category ? !category->is_empty() : show));
        break;
      }
      case RGN_TYPE_TOOLS:
        region.sizex = std::clamp(number(page, "tools_width", region.sizex), 0, 8192);
        set_visible(region, page.lookup_bool("tools").value_or(show));
        break;
      case RGN_TYPE_CHANNELS:
        region.sizex = std::clamp(number(page, "channels_width", region.sizex), 0, 8192);
        set_visible(region, page.lookup_bool("channels").value_or(show && !timeline));
        break;
      case RGN_TYPE_HEADER:
        set_visible(region, page.lookup_bool("header").value_or(show));
        if (ELEM(region.alignment, RGN_ALIGN_BOTTOM, RGN_ALIGN_TOP)) {
          region.alignment = page.lookup_bool("bottom").value_or(timeline ||
                                                                  region.alignment == RGN_ALIGN_BOTTOM) ?
                                 RGN_ALIGN_BOTTOM : RGN_ALIGN_TOP;
        }
        break;
      case RGN_TYPE_TOOL_HEADER:
        set_visible(region, page.lookup_bool("tool_header").value_or(item.type == SPACE_VIEW3D || show));
        break;
      default:
        break;
    }
  }
  if (const auto bottom = page.lookup_bool("bottom")) {
    for (ARegion &region : area->regionbase) {
      if (!ELEM(region.alignment, RGN_ALIGN_BOTTOM, RGN_ALIGN_TOP)) {
        continue;
      }
      if (region.regiontype == RGN_TYPE_TOOL_HEADER) {
        region.alignment = *bottom ? RGN_ALIGN_BOTTOM : RGN_ALIGN_TOP;
      }
      else if (region.regiontype == RGN_TYPE_FOOTER) {
        region.alignment = *bottom ? RGN_ALIGN_TOP : RGN_ALIGN_BOTTOM;
      }
    }
  }
  if (item.type == SPACE_VIEW3D) {
    const bool separate = page.lookup_bool("detached").value_or(false);
    for (const int type : {RGN_TYPE_TOOL_HEADER, RGN_TYPE_UI}) {
      if (type == RGN_TYPE_UI && !separate && !page.lookup_bool("show_sidebar").value_or(false)) {
        continue;
      }
      if (ARegion *region = BKE_area_find_region_type(area, type)) {
        BLI_remlink(&area->regionbase, region);
        BLI_addhead(&area->regionbase, region);
      }
    }
    ARegion *window = BKE_area_find_region_type(area, RGN_TYPE_WINDOW);
    auto *rv3d = static_cast<RegionView3D *>(window->regiondata);
    const float orbit[] = {0.800103f, -0.461940f, 0.191342f, 0.331414f};
    std::copy_n(orbit, 4, rv3d->viewquat);
    rv3d->dist = 18.0f;
    if (const ArrayValue *views = page.lookup_array("views")) {
      /* A quad split lives in one area and survives when this is a dormant tab. */
      if (views->elements().size() == 4) {
        window->alignment = RGN_ALIGN_QSPLIT;
        for (int i = 0; i < 3; i++) {
          BLI_addtail(&area->regionbase, BKE_area_region_copy(area->type, window));
        }
      }
      for (const auto &entry : views->elements()) {
        const Dict &view = *entry->as_dictionary_value();
        auto &rv = *static_cast<RegionView3D *>(window->regiondata);
        rv.view = eRegionView3D_View(number(view, "axis"));
        rv.view_axis_roll = eRegionView3D_ViewAxisRoll(number(view, "roll"));
        rv.viewlock = eRegionView3D_ViewLock(number(view, "locks"));
        rv.persp = view.lookup_bool("ortho").value_or(false) ? RV3D_ORTHO : RV3D_PERSP;
        if (rv.view != RV3D_VIEW_USER) {
          ED_view3d_quat_from_axis_view(rv.view, rv.view_axis_roll, rv.viewquat);
        }
        else {
          float q[4];
          for (int i = 0; i < 4; i++) {
            q[i] = float(view.lookup_double("q" + std::to_string(i)).value_or(0.0));
          }
          const float norm = normalize_qt(q);
          if (IN_RANGE_INCL(norm, 0.99f, 1.01f)) {
            copy_qt_qt(rv.viewquat, q);
          }
        }
        window = window->next;
      }
    }
  }
}

static bool materialize(bScreen *screen, const Scene *scene, const Plan &plan)
{
  ScrArea *first = screen->areabase.first();
  if (!screen->areabase.is_single() || !first->spacedata.is_empty()) {
    return false;
  }
  const int x0 = first->v1->vec.x, y0 = first->v1->vec.y;
  const int width = first->v3->vec.x - x0, height = first->v3->vec.y - y0;
  auto x = [&](int u) { return x0 + (u * width + plan.width / 2) / plan.width; };
  auto y = [&](int v) { return y0 + (v * height + plan.height / 2) / plan.height; };
  /* Check all scaled edges before the first mutation, even on a small monitor. */
  for (const Box &box : plan.boxes) {
    if (x(box.x + box.w) - x(box.x) < 3 || y(box.y + box.h) - y(box.y) < 3) {
      return false;
    }
  }
  const auto requested = plan.root->as_dictionary_value()->lookup_bool("toolbox");
  bool toolbox = requested.value_or(true);
  int index = 0;
  for (const Box &box : plan.boxes) {
    ScrArea *area = first;
    if (index != 0) {
      area = MEM_new<ScrArea>(__func__);
      BLI_addtail(&screen->areabase, area);
    }
    area->v1 = screen_geom_vertex_add(screen, x(box.x), y(box.y));
    area->v2 = screen_geom_vertex_add(screen, x(box.x), y(box.y + box.h));
    area->v3 = screen_geom_vertex_add(screen, x(box.x + box.w), y(box.y + box.h));
    area->v4 = screen_geom_vertex_add(screen, x(box.x + box.w), y(box.y));
    screen_geom_edge_add(screen, area->v1, area->v2);
    screen_geom_edge_add(screen, area->v2, area->v3);
    screen_geom_edge_add(screen, area->v3, area->v4);
    screen_geom_edge_add(screen, area->v4, area->v1);
    const Dict &data = *box.data;
    area->flag = eScrArea_Flag((number(data, "side") << 10) | (number(data, "fold") << 12));
    screen_dock_container_set(area, DockContainer(number(data, "container")));
    const double qx = data.lookup_double("quad_x").value_or(0.0);
    const double qy = data.lookup_double("quad_y").value_or(0.0);
    if (qx > 0 && qy > 0) {
      area->quadview_ratio[0] = float(std::clamp(qx, 0.1, 0.9));
      area->quadview_ratio[1] = float(std::clamp(qy, 0.2, 0.8));
    }
    const int extent = number(data, "extent");
    if (extent > 0 && screen_dock_collapsed(area)) {
      IDP_AddToGroup(IDP_EnsureProperties(&screen->id),
                     IDP_NewInt(extent, extent_key(index).c_str()));
    }
    const auto pages = data.lookup_array("spaces")->elements();
    for (int i = int(pages.size()) - 1; i >= 0; --i) {
      const Dict &page = *pages[i]->as_dictionary_value();
      if (!requested.has_value() && editor_for(page)->type == SPACE_OUTLINER &&
          page.lookup_int("tools_width").has_value() && !page.lookup_bool("tools").value_or(true))
      {
        toolbox = false;
      }
      build_page(area, scene, page);
    }
    index++;
  }
  if (!toolbox) {
    IDP_ReplaceInGroup(IDP_EnsureProperties(&screen->id), IDP_NewInt(1, maya_toolbox_hidden));
  }
  BKE_screen_remove_double_scrverts(screen);
  BKE_screen_remove_double_scredges(screen);
  BKE_screen_remove_unused_scredges(screen);
  BKE_screen_remove_unused_scrverts(screen);
  return true;
}

static wmOperatorStatus layout_exec(bContext *C, wmOperator *op)
{
  wmWindow *win = CTX_wm_window(C);
  Main *bmain = CTX_data_main(C);
  const bool check = RNA_boolean_get(op->ptr, "check");
  const std::string existing = RNA_string_get(op->ptr, "existing");
  if (win && check && !existing.empty()) {
    /* Reuse the exact check used before activating a freshly built screen. */
    for (WorkSpace &workspace : bmain->workspaces) {
      if (existing == workspace.id.name + 2) {
        return workspace_change_tool_test(bmain, CTX_wm_manager(C), win, &workspace) ?
                   OPERATOR_FINISHED :
                   OPERATOR_CANCELLED;
      }
    }
    return OPERATOR_CANCELLED;
  }

  Plan plan;
  if (!win || !parse_layout(RNA_string_get(op->ptr, "layout").c_str(), plan)) {
    return OPERATOR_CANCELLED;
  }
  if (check) {
    return OPERATOR_FINISHED;
  }
  const std::string name = RNA_string_get(op->ptr, "name");
  if (name.empty() || win->parent || WM_window_get_active_screen(win)->temp) {
    return OPERATOR_CANCELLED;
  }
  /* This workspace exclusively owns its new screens until we queue the notifier.
   * Remove the layouts as well on failure. The regular UI delete can leave a screen
   * with its initial user after dropping the layout reference. */
  WorkSpace *workspace = ED_workspace_add(bmain, name.c_str());
  WorkSpaceLayout *layout = ED_workspace_layout_add(bmain, workspace, win, name.c_str());
  if (!materialize(layout->screen, WM_window_get_active_scene(win), plan)) {
    BKE_workspace_remove(bmain, workspace);
    WM_global_report(RPT_WARNING, "Cannot fit the workspace in this window");
    return OPERATOR_CANCELLED;
  }
  if (!workspace_change_tool_test(bmain, CTX_wm_manager(C), win, workspace)) {
    /* No child layouts, tags, delayed restore or workspace notifier on refusal. */
    BKE_workspace_remove(bmain, workspace);
    return OPERATOR_CANCELLED;
  }
  /* Existing child windows follow WM_window_set_active_workspace in list order.
   * Offer those windows their own unused screens before Blender would duplicate
   * the new main view. Missing windows are opened only after the switch. */
  const ArrayValue *children = plan.root->as_dictionary_value()->lookup_array("children");
  if (children) {
    int index = 0;
    for (wmWindow &child : CTX_wm_manager(C)->windows) {
      if (index >= children->elements().size()) {
        break;
      }
      if (child.parent != win || WM_window_get_active_screen(&child)->temp) {
        continue;
      }
      WorkSpaceLayout *other = ED_workspace_layout_add(bmain, workspace, &child, name.c_str());
      const auto *value = children->elements()[index++]->as_string_value();
      if (!value || !ED_screen_axismeld_layout_build(
                        other->screen, WM_window_get_active_scene(&child), value->value().c_str()))
      {
        BKE_workspace_remove(bmain, workspace);
        WM_global_report(RPT_WARNING, "Cannot fit the workspace in this window");
        return OPERATOR_CANCELLED;
      }
    }
  }
  IDP_AddToGroup(IDP_EnsureProperties(&workspace->id), IDP_NewInt(1, "axismeld_maya_layout"));
  WM_event_add_notifier(C, NC_SCREEN | ND_WORKSPACE_SET, workspace);
  return OPERATOR_FINISHED;
}
}  // namespace

static const ScrArea *window_toolbox(const wmWindow *win)
{
  if (!win || !win->workspace_hook || !screen_maya_layout(win)) {
    return nullptr;
  }
  for (const ScrArea &area : win->global_areas.areabase) {
    if (area.global && area.global->align == GLOBAL_AREA_ALIGN_LEFT) {
      return &area;
    }
  }
  return nullptr;
}

bool ED_axismeld_toolbox_visible(const wmWindow *win)
{
  const ScrArea *area = window_toolbox(win);
  return area && !(area->global->flag & GLOBAL_AREA_IS_HIDDEN);
}

static bool toolbox_poll(bContext *C)
{
  wmWindow *win = CTX_wm_window(C);
  return window_toolbox(win) && CTX_wm_screen(C) == WM_window_get_active_screen(win) &&
         !screen_maya_layout_locked(win);
}

static wmOperatorStatus toolbox_exec(bContext *C, wmOperator * /*op*/)
{
  if (!toolbox_poll(C)) {
    return OPERATOR_CANCELLED;
  }
  wmWindow *win = CTX_wm_window(C);
  bScreen *screen = CTX_wm_screen(C);
  const int hide = int(ED_axismeld_toolbox_visible(win));
  IDP_ReplaceInGroup(IDP_EnsureProperties(&screen->id), IDP_NewInt(hide, maya_toolbox_hidden));
  screen->do_refresh = true;
  ED_screen_global_areas_refresh(win);
  WM_event_add_notifier(C, NC_SCREEN | NA_EDITED, nullptr);
  WM_event_add_mousemove(win);
  return OPERATOR_FINISHED;
}
void WORKSPACE_OT_axismeld_toolbox(wmOperatorType *ot)
{
  ot->name = "Toggle AxisMeld Tool Box";
  ot->idname = "WORKSPACE_OT_axismeld_toolbox";
  ot->poll = toolbox_poll;
  ot->exec = toolbox_exec;
  ot->flag = OPTYPE_INTERNAL;
}

bool ED_screen_axismeld_layout_validate(const char *layout)
{
  Plan plan;
  return parse_layout(layout, plan);
}

bool ED_screen_axismeld_layout_build(bScreen *screen, const Scene *scene, const char *layout)
{
  Plan plan;
  return parse_layout(layout, plan) && materialize(screen, scene, plan);
}

void WORKSPACE_OT_axismeld_capture(wmOperatorType *ot)
{
  ot->name = "Read Workspace Layout";
  ot->idname = "WORKSPACE_OT_axismeld_capture";
  ot->exec = capture_exec;
  ot->flag = OPTYPE_INTERNAL;
}

void WORKSPACE_OT_axismeld_layout(wmOperatorType *ot)
{
  ot->name = "Restore Workspace Layout";
  ot->idname = "WORKSPACE_OT_axismeld_layout";
  ot->exec = layout_exec;
  ot->flag = OPTYPE_INTERNAL;
  RNA_def_property_flag(
      RNA_def_string(ot->srna, "layout", nullptr, 0, "Layout", ""), PROP_SKIP_SAVE);
  RNA_def_property_flag(
      RNA_def_string(ot->srna, "name", "Maya", 0, "Name", ""), PROP_SKIP_SAVE);
  RNA_def_property_flag(
      RNA_def_boolean(ot->srna, "check", false, "Validate Only", ""), PROP_SKIP_SAVE);
  RNA_def_property_flag(
      RNA_def_string(ot->srna, "existing", nullptr, 0, "Existing Workspace", ""), PROP_SKIP_SAVE);
}

}  // namespace blender
