/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup spoutliner
 *
 * Middle-drag only edits the hierarchy. It is intentionally not a WM ID drag:
 * a drop outside this tree must never assign data or move objects between collections.
 */

#include <string>

#include "MEM_guardedalloc.h"

#include "DNA_collection_types.h"
#include "DNA_layer_types.h"
#include "DNA_object_types.h"
#include "DNA_outliner_types.h"
#include "DNA_scene_types.h"
#include "DNA_screen_types.h"
#include "DNA_space_types.h"

#include "BLI_listbase.hh"
#include "BLI_map.hh"
#include "BLI_set.hh"
#include "BLI_string.hh"
#include "BLI_utildefines.hh"
#include "BLI_vector.hh"

#include "BKE_context.hh"
#include "BKE_layer.hh"
#include "BKE_lib_id.hh"
#include "BKE_main.hh"
#include "BKE_report.hh"

#include "BLT_lang.hh"
#include "BLT_translation.hh"

#include "ED_screen.hh"
#include "UI_axismeld_dock.hh"
#include "UI_interface.hh"
#include "UI_view2d.hh"
#include "WM_api.hh"
#include "WM_types.hh"
#include "wm_event_types.hh"

#include "outliner_axismeld_parent.hh"
#include "outliner_axismeld_sort.hh"
#include "outliner_intern.hh"
#include "tree/tree_iterator.hh"

namespace blender::ed::outliner {
namespace {

enum class Drop { Invalid, Parent, Unparent, Before, After };

struct Intent {
  Drop action = Drop::Invalid;
  uint object = 0;
  uint parent = 0;
  uint collection = 0;

  bool operator==(const Intent &other) const = default;
};

/* Runtime identity only. Never retain a tree element, base or object between events. */
struct HierarchyDrag {
  uint scene = 0;
  std::string layer;
  const SpaceOutliner *origin = nullptr;
  uint from_collection = 0;
  uint from_object = 0;
  Map<uint, uint> selection;
  Set<uint> roots;
  bool can_clear = false;
  bool can_sort = false;
  Intent shown;
  bool initialized = false;
  int xy[2] = {};
  wmTimer *timer = nullptr;
};

static bool chinese()
{
  return BLT_translate_iface() && STRPREFIX(BLT_lang_get(), "zh");
}

static bool hierarchy_poll(bContext *C)
{
  SpaceOutliner *space = CTX_wm_space_outliner(C);
  wmWindow *win = CTX_wm_window(C);
  return win && space && space->runtime && CTX_wm_region(C) &&
         CTX_wm_region(C)->regiontype == RGN_TYPE_WINDOW &&
         space->outlinevis == SO_VIEW_LAYER && (space->flag & SO_SYNC_SELECT) &&
         !(space->filter & SO_FILTER_NO_CHILDREN) && screen_maya_view_interface(win) &&
         CTX_data_mode_enum(C) == CTX_MODE_OBJECT && CTX_data_scene(C) && CTX_data_view_layer(C);
}

static Object *real_object(ViewLayer *layer, TreeElement *te)
{
  if (!te || te->idcode != ID_OB || !te->directdata || (te->flag & TE_CHILD_NOT_IN_COLLECTION)) {
    return nullptr;
  }
  TreeStoreElem *store = TREESTORE(te);
  if (!store || store->type != TSE_SOME_ID || !store->id) {
    return nullptr;
  }
  Object *object = id_cast<Object *>(store->id);
  Base *base = BKE_view_layer_base_find(layer, object);
  return base && base == te->directdata ? object : nullptr;
}

static uint collection_uid(TreeElement *te)
{
  for (TreeElement *it = te->parent; it; it = it->parent) {
    if (Collection *collection = outliner_collection_from_tree_element(it)) {
      return TREESTORE(it)->type == TSE_VIEW_COLLECTION_BASE ? TREESTORE(it)->id->session_uid :
                                                             collection->id.session_uid;
    }
  }
  return 0;
}

static uint parent_uid(const Object *ob)
{
  return ob->parent ? ob->parent->id.session_uid : 0;
}

/* Read the *displayed* selection so a search never silently brings along filtered rows.
 * Descendants stay under the selected root even when they have another collection path. */
static bool collect(SpaceOutliner &space,
                    ViewLayer *layer,
                    HierarchyDrag &drag,
                    const bool begin,
                    Vector<Object *> &roots)
{
  Map<uint, Object *> selection;
  Set<uint> siblings;
  bool same_path = false;
  tree_iterator::all_open(space, [&](TreeElement *te) {
    Object *ob = real_object(layer, te);
    if (ob && (static_cast<Base *>(te->directdata)->flag & BASE_SELECTED)) {
      const uint uid = ob->id.session_uid;
      selection.add(uid, ob);
      if (collection_uid(te) == drag.from_collection) {
        same_path |= uid == drag.from_object;
        siblings.add(uid);
      }
    }
  });
  if (!same_path || selection.is_empty() || (!begin && selection.size() != drag.selection.size())) {
    return false;
  }
  bool can_sort = drag.from_collection != 0;
  for (const auto item : selection.items()) {
    Object *ob = item.value;
    if (begin) {
      drag.selection.add_new(item.key, parent_uid(ob));
    }
    else {
      const uint *old_parent = drag.selection.lookup_ptr(item.key);
      if (!old_parent || *old_parent != parent_uid(ob)) {
        return false;
      }
    }
    Object *parent = ob->parent;
    Set<Object *> seen;
    while (parent && !selection.contains(parent->id.session_uid)) {
      if (!seen.add(parent)) {
        return false;
      }
      parent = parent->parent;
    }
    if (!parent) {
      roots.append(ob);
      can_sort &= siblings.contains(item.key);
      if (begin) {
        drag.roots.add(item.key);
        drag.can_clear |= ob->parent != nullptr;
      }
      else if (!drag.roots.contains(item.key)) {
        return false;
      }
    }
  }
  if (begin) {
    drag.can_sort = can_sort;
  }
  return !roots.is_empty() && roots.size() == drag.roots.size() &&
         (begin || drag.can_sort == can_sort);
}

struct Row {
  TreeElement *te = nullptr;
  float y = 0.0f;
  bool below = false;
};

static Row at_position(SpaceOutliner &space, ARegion &region, int x, int y)
{
  if (x < 0 || x >= region.winx || y < 0 || y >= region.winy ||
      space.runtime->tree.is_empty())
  {
    return {};
  }
  float pos[2];
  ui::view2d_region_to_view(&region.v2d, x, y, &pos[0], &pos[1]);
  if (outliner_is_co_within_mode_column(&space, pos) ||
      pos[0] >= region.v2d.cur.xmax - outliner_right_columns_width(&space) ||
      pos[1] < region.v2d.cur.ymin + V2D_SCROLL_WIDTH)
  {
    return {};
  }
  TreeElement *te = outliner_find_item_at_y(&space, &space.runtime->tree, pos[1]);
  if (!te) {
    TreeElement *last = space.runtime->tree.last();
    while (TSELEM_OPEN(TREESTORE(last), &space) && !last->subtree.is_empty()) {
      last = last->subtree.last();
    }
    return {nullptr, pos[1], pos[1] < last->ys};
  }
  if (!(outliner_item_is_co_over_icon(te, pos[0]) || outliner_item_is_co_over_name(te, pos[0])) ||
      (TREESTORE(te)->flag & TSE_TEXTBUT))
  {
    return {};
  }
  bool over_icon = false;
  if (outliner_find_item_at_x_in_row(&space, te, pos[0], nullptr, &over_icon) != te) {
    return {};
  }
  return {te, pos[1], false};
}

static Intent drop_intent(SpaceOutliner &space,
                          ViewLayer *layer,
                          const HierarchyDrag &drag,
                          const Row &row)
{
  if (row.below || (row.te && TREESTORE(row.te)->type == TSE_VIEW_COLLECTION_BASE)) {
    return {drag.can_clear ? Drop::Unparent : Drop::Invalid};
  }
  Object *target = real_object(layer, row.te);
  if (!target) {
    return {};
  }
  Set<Object *> visited;
  for (Object *p = target; p; p = p->parent) {
    if (!visited.add(p) || drag.roots.contains(p->id.session_uid)) {
      return {};
    }
  }
  Intent intent{Drop::Parent, target->id.session_uid, parent_uid(target), collection_uid(row.te)};
  if (space.sort_method == SO_SORT_CUSTOM && !(space.filter & SO_FILTER_NO_COLLECTION)) {
    const float edge = UI_UNIT_Y * 0.21f;
    if (row.y < row.te->ys + edge || row.y > row.te->ys + UI_UNIT_Y - edge) {
      /* Never reinterpret a missed insertion as a parent change. */
      if (!drag.can_sort || !intent.collection || intent.collection != drag.from_collection ||
          !drag.roots.contains(drag.from_object) ||
          drag.selection.lookup(drag.from_object) != intent.parent)
      {
        return {};
      }
      intent.action = row.y < row.te->ys + edge ? Drop::After : Drop::Before;
    }
  }
  if (intent.action == Drop::Parent && drag.roots.size() == 1 &&
      drag.selection.lookup(*drag.roots.begin()) == intent.object)
  {
    return {};
  }
  return intent;
}

static void show_intent(bContext *C, HierarchyDrag &drag, const Intent &intent, TreeElement *te)
{
  SpaceOutliner *space = CTX_wm_space_outliner(C);
  outliner_flag_set(*space, TSE_HIGHLIGHTED_ANY | TSE_DRAG_ANY, false);
  const bool zh = chinese();
  const char *status;
  switch (intent.action) {
    case Drop::Before:
    case Drop::After:
      TREESTORE(te)->flag |= intent.action == Drop::After ? TSE_DRAG_AFTER : TSE_DRAG_BEFORE;
      status = zh ? "松开中键调整同级顺序    Esc 取消" :
                    "Release MMB to reorder siblings    Esc to cancel";
      break;
    case Drop::Parent:
      TREESTORE(te)->flag |= TSE_DRAG_INTO;
      status = zh ? "松开中键设为父级，保留位置    Esc 取消" :
                    "Release MMB to parent and keep transform    Esc to cancel";
      break;
    case Drop::Unparent:
      if (te) {
        TREESTORE(te)->flag |= TSE_DRAG_INTO;
      }
      status = zh ? "松开中键解除父级，保留位置    Esc 取消" :
                    "Release MMB to unparent and keep transform    Esc to cancel";
      break;
    default:
      status = zh ? "中拖至父对象，移至根行或列表下方解除父级    Esc 取消" :
                    "Drag onto a parent or to the root or below the list to unparent    Esc to cancel";
  }
  ED_workspace_status_text(C, status);
  WM_cursor_modal_set(CTX_wm_window(C),
                      intent.action == Drop::Invalid ? WM_CURSOR_STOP :
                      intent.action == Drop::Parent  ? WM_CURSOR_CROSS :
                                                       WM_CURSOR_MOVE);
  drag.shown = intent;
  drag.initialized = true;
  ED_region_tag_redraw_no_rebuild(CTX_wm_region(C));
}

static void hierarchy_cancel(bContext *C, wmOperator *op)
{
  auto *drag = static_cast<HierarchyDrag *>(op->customdata);
  if (!drag) {
    return;
  }
  wmWindow *win = CTX_wm_window(C);
  if (drag->timer) {
    WM_event_timer_remove(CTX_wm_manager(C), win, drag->timer);
  }
  SpaceOutliner *space = CTX_wm_space_outliner(C);
  if (space && space == drag->origin && space->runtime) {
    outliner_flag_set(*space, TSE_DRAG_ANY, false);
    if (ARegion *region = CTX_wm_region(C)) {
      ED_region_tag_redraw_no_rebuild(region);
    }
  }
  if (win && drag->initialized) {
    WM_cursor_modal_restore(win);
    ED_workspace_status_text(C, nullptr);
  }
  MEM_delete(drag);
  op->customdata = nullptr;
}

static wmOperatorStatus hierarchy_move(bContext *C,
                                       wmOperator *op,
                                       const bool scroll,
                                       const bool release)
{
  HierarchyDrag &drag = *static_cast<HierarchyDrag *>(op->customdata);
  SpaceOutliner *space = CTX_wm_space_outliner(C);
  ARegion *region = CTX_wm_region(C);
  ViewLayer *layer = CTX_data_view_layer(C);
  if (!hierarchy_poll(C) || space != drag.origin || CTX_data_scene(C)->id.session_uid != drag.scene ||
      drag.layer != layer->name || (layer->flag & VIEW_LAYER_OUT_OF_SYNC))
  {
    hierarchy_cancel(C, op);
    return OPERATOR_CANCELLED;
  }
  const int x = drag.xy[0] - region->winrct.xmin;
  const int y = drag.xy[1] - region->winrct.ymin;
  if (scroll) {
    if (x < 0 || x >= region->winx || y < 0 || y >= region->winy ||
        (y > UI_UNIT_Y && y < region->winy - UI_UNIT_Y))
    {
      return OPERATOR_RUNNING_MODAL;
    }
    const float before = region->v2d.cur.ymin;
    outliner_scroll_view(space, region, y < UI_UNIT_Y ? -int(UI_UNIT_Y) : int(UI_UNIT_Y));
    if (before == region->v2d.cur.ymin) {
      return OPERATOR_RUNNING_MODAL;
    }
    ED_region_tag_redraw_no_rebuild(region);
  }
  const Row row = at_position(*space, *region, x, y);
  Intent intent = drop_intent(*space, layer, drag, row);
  if (!release && drag.initialized && intent == drag.shown) {
    return OPERATOR_RUNNING_MODAL;
  }
  Vector<Object *> children;
  const bool sorting = ELEM(intent.action, Drop::Before, Drop::After);
  if (release || sorting) {
    if (!collect(*space, layer, drag, false, children)) {
      hierarchy_cancel(C, op);
      return OPERATOR_CANCELLED;
    }
    if (!release && !axismeld_sibling_drop(C, children, row.te, intent.action == Drop::After, false)) {
      intent = {};
    }
  }
  if (!release) {
    if (!drag.initialized || !(intent == drag.shown)) {
      show_intent(C, drag, intent, row.te);
    }
    return OPERATOR_RUNNING_MODAL;
  }

  /* A redraw or a filter change can put a new object under a stationary pointer.
   * Only commit the action and the row which were actually advertised. */
  const bool confirmed = drag.initialized && intent == drag.shown && intent.action != Drop::Invalid;
  hierarchy_cancel(C, op);
  if (!confirmed) {
    return OPERATOR_CANCELLED;
  }
  if (sorting) {
    return axismeld_sibling_drop(C, children, row.te, intent.action == Drop::After, true) ?
               OPERATOR_FINISHED :
               OPERATOR_CANCELLED;
  }
  Object *parent = intent.action == Drop::Parent ? real_object(layer, row.te) : nullptr;
  if (intent.action == Drop::Parent && !parent) {
    return OPERATOR_CANCELLED;
  }
  return axismeld_parent_apply(C, op->reports, children, parent) ? OPERATOR_FINISHED :
                                                                 OPERATOR_CANCELLED;
}

static wmOperatorStatus hierarchy_invoke(bContext *C, wmOperator *op, const wmEvent *event)
{
  if (event->type != MIDDLEMOUSE || event->val != KM_PRESS_DRAG ||
      event->prev_press_type != MIDDLEMOUSE || event->prev_press_modifier || event->modifier ||
      event->prev_press_keymodifier || event->keymodifier ||
      (op->flag & (OP_IS_REPEAT | OP_IS_REPEAT_LAST)))
  {
    return OPERATOR_PASS_THROUGH;
  }
  ViewLayer *layer = CTX_data_view_layer(C);
  if (layer->flag & VIEW_LAYER_OUT_OF_SYNC) {
    return OPERATOR_PASS_THROUGH;
  }
  SpaceOutliner *space = CTX_wm_space_outliner(C);
  ARegion *region = CTX_wm_region(C);
  int start[2];
  WM_event_drag_start_mval(event, region, start);
  const Row row = at_position(*space, *region, start[0], start[1]);
  Object *from = real_object(layer, row.te);
  if (!from || !(static_cast<Base *>(row.te->directdata)->flag & BASE_SELECTED)) {
    return OPERATOR_PASS_THROUGH;
  }

  auto *drag = MEM_new<HierarchyDrag>(__func__);
  drag->scene = CTX_data_scene(C)->id.session_uid;
  drag->layer = layer->name;
  drag->origin = space;
  drag->from_object = from->id.session_uid;
  drag->from_collection = collection_uid(row.te);
  Vector<Object *> children;
  if (!collect(*space, layer, *drag, true, children)) {
    MEM_delete(drag);
    return OPERATOR_PASS_THROUGH;
  }
  drag->xy[0] = event->xy[0];
  drag->xy[1] = event->xy[1];
  op->customdata = drag;
  if (!WM_event_add_modal_handler(C, op)) {
    hierarchy_cancel(C, op);
    return OPERATOR_CANCELLED;
  }
  drag->timer = WM_event_timer_add(CTX_wm_manager(C), CTX_wm_window(C), TIMER, 0.085);
  return hierarchy_move(C, op, false, false);
}

static wmOperatorStatus hierarchy_modal(bContext *C, wmOperator *op, const wmEvent *event)
{
  auto *drag = static_cast<HierarchyDrag *>(op->customdata);
  if (event->type == WINDEACTIVATE ||
      (ELEM(event->type, EVT_ESCKEY, RIGHTMOUSE, LEFTMOUSE) && event->val == KM_PRESS))
  {
    hierarchy_cancel(C, op);
    return OPERATOR_CANCELLED;
  }
  if (event->type == TIMER) {
    return drag->timer && event->customdata == drag->timer ? hierarchy_move(C, op, true, false) :
                                             OPERATOR_PASS_THROUGH;
  }
  const bool release = event->type == MIDDLEMOUSE && event->val == KM_RELEASE;
  if (event->type == MOUSEMOVE || release) {
    drag->xy[0] = event->xy[0];
    drag->xy[1] = event->xy[1];
    return hierarchy_move(C, op, false, release);
  }
  return OPERATOR_RUNNING_MODAL;
}

}  // namespace

void OUTLINER_OT_axismeld_hierarchy(wmOperatorType *ot)
{
  ot->name = "Middle Drag Hierarchy";
  ot->description = "Middle-drag selected objects onto a parent or below the tree to unparent";
  ot->idname = "OUTLINER_OT_axismeld_hierarchy";
  ot->poll = hierarchy_poll;
  ot->invoke = hierarchy_invoke;
  ot->modal = hierarchy_modal;
  ot->cancel = hierarchy_cancel;
  ot->flag = OPTYPE_INTERNAL | OPTYPE_BLOCKING | OPTYPE_UNDO;
}

}  // namespace blender::ed::outliner
