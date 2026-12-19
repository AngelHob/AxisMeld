/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup spview3d
 */

#include <climits>
#include <utility>

#include "BLI_listbase.hh"
#include "BLI_string.hh"
#include "BLI_utildefines.hh"
#include "BLI_vector.hh"

#include "BKE_context.hh"
#include "BKE_curve.hh"
#include "BKE_global.hh"
#include "BKE_lattice.hh"
#include "BKE_layer.hh"
#include "BKE_lib_id.hh"
#include "BKE_library.hh"
#include "BKE_wm_runtime.hh"

#include "DEG_depsgraph.hh"
#include "DNA_curve_types.h"
#include "DNA_lattice_types.h"
#include "DNA_layer_types.h"
#include "DNA_object_types.h"
#include "DNA_scene_types.h"
#include "DNA_screen_types.h"
#include "DNA_userdef_types.h"
#include "DNA_view3d_types.h"
#include "DNA_windowmanager_types.h"

#include "ED_screen.hh"
#include "ED_view3d.hh"
#include "RNA_access.hh"
#include "RNA_define.hh"
#include "WM_api.hh"
#include "WM_types.hh"

#include "view3d_axismeld.hh"

namespace blender {
namespace {

/* Signed one-based parameter axis. */
constexpr EnumPropertyItem directions[] = {
    {-1, "LEFT", 0, "Left", ""},
    {1, "RIGHT", 0, "Right", ""},
    {2, "UP", 0, "Up", ""},
    {-2, "DOWN", 0, "Down", ""},
    {3, "IN", 0, "In", ""},
    {-3, "OUT", 0, "Out", ""},
    {0, nullptr, 0, nullptr, nullptr},
};

static bool control_walk_poll(bContext *C)
{
  const View3D *view = CTX_wm_view3d(C);
  return view && CTX_wm_region(C) && CTX_wm_region(C)->regiontype == RGN_TYPE_WINDOW &&
         CTX_wm_region_view3d(C) && STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") &&
         ED_view3d_axismeld_maya_panel(C) &&
         ELEM(CTX_data_mode_enum(C),
              CTX_MODE_EDIT_CURVE,
              CTX_MODE_EDIT_SURFACE,
              CTX_MODE_EDIT_LATTICE);
}

static Object *walk_source(bContext *C)
{
  const View3D *view = CTX_wm_view3d(C);
  Object *ob = CTX_data_edit_object(C);
  const Base *base = CTX_data_active_base(C);
  if (!ob || !ob->data || !base || base->object != ob || !BASE_SELECTABLE(view, base) ||
      !ELEM(ob->type, OB_CURVES_LEGACY, OB_SURF, OB_LATTICE) || !(ob->mode & OB_MODE_EDIT) ||
      ob->data->us != 1 || ID_IS_LINKED(ob) || ID_IS_LINKED(ob->data) ||
      !ID_IS_EDITABLE(ob) || !ID_IS_EDITABLE(ob->data) || ID_IS_OVERRIDE_LIBRARY(ob) ||
      ID_IS_OVERRIDE_LIBRARY(ob->data) || (view->flag2 & V3D_HIDE_OVERLAYS) ||
      CTX_wm_manager(C)->runtime->is_interface_locked ||
      ED_screen_animation_playing(CTX_wm_manager(C)) ||
      ED_view3d_axismeld_camera_hidden(C, ob) ||
      ED_view3d_axismeld_controls_hidden(C, view, ob->type))
  {
    return nullptr;
  }
  const Vector<Object *> objects = BKE_view_layer_array_from_objects_in_edit_mode(
      *CTX_data_main(C), CTX_data_scene(C), CTX_data_view_layer(C), view);
  return objects.size() == 1 && objects[0] == ob ? ob : nullptr;
}

struct Step {
  int from, to;
  bool left, right;
};

/* Pointers only refer to the current edit data and never survive this exec. */
struct Grid {
  BPoint *points = nullptr;
  BezTriple *anchors = nullptr;
  int size[3] = {1, 1, 1};
  bool cyclic[3] = {};
  int active = -1;
  Vector<Step> steps;

  bool selected(const int index) const
  {
    return anchors ? (anchors[index].f2 & BEZT_FLAG_SELECT) != 0 : (points[index].f1 & SELECT) != 0;
  }

  bool hidden(const int index) const
  {
    return anchors ? anchors[index].hide != 0 : points[index].hide != 0;
  }

  bool collect()
  {
    if ((!points && !anchors) || size[0] < 1 || size[1] < 1 || size[2] < 1 ||
        size[0] > INT_MAX / size[1] / size[2])
    {
      return false;
    }
    const int count = size[0] * size[1] * size[2];
    for (int i = 0; i < count; i++) {
      if (!selected(i)) {
        if (anchors && BEZT_ISSEL_ANY(&anchors[i])) {
          return false;
        }
        continue;
      }
      if (hidden(i)) {
        return false;
      }
      steps.append(Step{i, -1, anchors && (anchors[i].f1 & BEZT_FLAG_SELECT),
                        anchors && (anchors[i].f3 & BEZT_FLAG_SELECT)});
    }
    return true;
  }

  void select(const int index, const Step *step)
  {
    if (anchors) {
      BezTriple &anchor = anchors[index];
      SET_FLAG_FROM_TEST(anchor.f1, step && step->left, BEZT_FLAG_SELECT);
      SET_FLAG_FROM_TEST(anchor.f2, step != nullptr, BEZT_FLAG_SELECT);
      SET_FLAG_FROM_TEST(anchor.f3, step && step->right, BEZT_FLAG_SELECT);
    }
    else {
      SET_FLAG_FROM_TEST(points[index].f1, step != nullptr, SELECT);
    }
  }
};

static Nurb *collect_curve(Curve &curve, Grid &grid)
{
  ListBaseT<Nurb> *rows = BKE_curve_editNurbs_get(&curve);
  if (!rows) {
    return nullptr;
  }
  Nurb *selected = nullptr;
  for (Nurb &row : *rows) {
    Grid candidate;
    candidate.size[0] = row.pntsu;
    candidate.size[1] = row.type == CU_BEZIER ? 1 : row.pntsv;
    candidate.cyclic[0] = (row.flagu & CU_NURB_CYCLIC) != 0;
    candidate.cyclic[1] = (row.flagv & CU_NURB_CYCLIC) != 0;
    if (row.type == CU_BEZIER) {
      candidate.anchors = row.bezt;
    }
    else {
      candidate.points = row.bp;
    }
    if (!candidate.collect()) {
      return nullptr;
    }
    if (candidate.steps.is_empty()) {
      continue;
    }
    if (selected || row.hide) {
      return nullptr;
    }
    selected = &row;
    grid = std::move(candidate);
  }
  if (selected && BKE_curve_nurb_active_get(&curve) == selected) {
    grid.active = curve.actvert;
  }
  return selected;
}

static wmOperatorStatus control_walk_exec(bContext *C, wmOperator *op)
{
  Object *ob = walk_source(C);
  if (!ob) {
    return OPERATOR_PASS_THROUGH;
  }
  const int direction = RNA_enum_get(op->ptr, "direction");
  const int axis = (direction > 0 ? direction : -direction) - 1;
  const int delta = direction > 0 ? 1 : -1;
  Grid grid;
  Lattice *lt = nullptr;
  Nurb *row = nullptr;
  if (ob->type == OB_LATTICE) {
    Lattice *data = id_cast<Lattice *>(ob->data);
    lt = data->editlatt ? data->editlatt->latt : nullptr;
    if (!lt) {
      return OPERATOR_PASS_THROUGH;
    }
    grid.size[0] = lt->pntsu;
    grid.size[1] = lt->pntsv;
    grid.size[2] = lt->pntsw;
    grid.points = lt->def;
    grid.active = lt->actbp;
    if (!grid.collect()) {
      return OPERATOR_PASS_THROUGH;
    }
  }
  else {
    row = collect_curve(*id_cast<Curve *>(ob->data), grid);
    if (!row || (ob->type == OB_SURF ? row->type != CU_NURBS : axis != 0)) {
      return OPERATOR_PASS_THROUGH;
    }
  }
  if (axis < 0 || axis > 2 || grid.size[axis] < 2 || grid.steps.is_empty()) {
    return OPERATOR_PASS_THROUGH;
  }

  int active = -1;
  bool changed = false;
  for (Step &step : grid.steps) {
    int uvw[3];
    if (lt) {
      BKE_lattice_index_to_uvw(lt, step.from, &uvw[0], &uvw[1], &uvw[2]);
    }
    else {
      uvw[0] = step.from % grid.size[0];
      uvw[1] = step.from / grid.size[0];
      uvw[2] = 0;
    }
    uvw[axis] += delta;
    if (uvw[axis] < 0 || uvw[axis] >= grid.size[axis]) {
      if (!grid.cyclic[axis]) {
        return OPERATOR_CANCELLED;
      }
      uvw[axis] = delta > 0 ? 0 : grid.size[axis] - 1;
    }
    step.to = lt ? BKE_lattice_index_from_uvw(lt, uvw[0], uvw[1], uvw[2]) :
                   uvw[1] * grid.size[0] + uvw[0];
    if (grid.hidden(step.to)) {
      return OPERATOR_CANCELLED;
    }
    changed |= !grid.selected(step.to);
    if (grid.active == step.from || grid.steps.size() == 1) {
      active = step.to;
    }
  }
  if (!changed) {
    return OPERATOR_CANCELLED;
  }

  /* The mapping is injective. Clear all sources before assigning overlapping destinations. */
  for (const Step &step : grid.steps) {
    grid.select(step.from, nullptr);
  }
  for (const Step &step : grid.steps) {
    grid.select(step.to, &step);
  }
  if (lt) {
    lt->actbp = active >= 0 ? active : LT_ACTBP_NONE;
  }
  else {
    const void *point = nullptr;
    if (active >= 0) {
      point = grid.anchors ? static_cast<void *>(&grid.anchors[active]) :
                             static_cast<void *>(&grid.points[active]);
    }
    BKE_curve_nurb_vert_active_set(id_cast<Curve *>(ob->data), row, point);
  }
  DEG_id_tag_update(ob->data, ID_RECALC_SELECT);
  WM_event_add_notifier(C, NC_GEOM | ND_SELECT, ob->data);
  return OPERATOR_FINISHED;
}

}  // namespace

void VIEW3D_OT_axismeld_control_walk(wmOperatorType *ot)
{
  ot->name = "Walk Control Points";
  ot->idname = "VIEW3D_OT_axismeld_control_walk";
  ot->description = "Move the selection one step along a curve, surface or lattice parameter axis";
  ot->poll = control_walk_poll;
  ot->exec = control_walk_exec;
  ot->flag = OPTYPE_INTERNAL;
  RNA_def_enum(ot->srna, "direction", directions, 1, "Direction", "");
}

}  // namespace blender
