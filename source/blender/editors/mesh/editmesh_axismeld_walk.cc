/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edmesh
 *
 * One directed pick-walk step in the current edit cage. Work with projected mesh
 * neighbors, then ask the native vertex selection buffer about the chosen endpoints.
 */

#include <algorithm>
#include <charconv>
#include <cmath>
#include <string>

#include "MEM_guardedalloc.h"

#include "BLI_bitmap.hh"
#include "BLI_map.hh"
#include "BLI_set.hh"
#include "BLI_string.hh"
#include "BLI_utildefines.hh"
#include "BLI_vector.hh"

#include "BKE_context.hh"
#include "BKE_editmesh.hh"
#include "BKE_global.hh"
#include "BKE_layer.hh"
#include "BKE_lib_id.hh"

#include "DNA_layer_types.h"
#include "DNA_mesh_types.h"
#include "DNA_object_types.h"
#include "DNA_scene_types.h"
#include "DNA_screen_types.h"
#include "DNA_userdef_types.h"
#include "DNA_view3d_types.h"

#include "DEG_depsgraph.hh"
#include "DRW_select_buffer.hh"

#include "ED_axismeld_isolate.hh"
#include "ED_mesh.hh"
#include "ED_screen.hh"
#include "ED_view3d.hh"
#include "RNA_access.hh"
#include "RNA_define.hh"
#include "RNA_types.hh"
#include "UI_axismeld_dock.hh"
#include "WM_api.hh"
#include "WM_types.hh"

#include "bmesh.hh"
#include "mesh_intern.hh"

namespace blender {
namespace {

enum WalkDirection { WalkLeft = 0, WalkRight, WalkUp, WalkDown };

struct WalkPoint {
  float x = 0.0f, y = 0.0f;
  bool projected = false;
  bool ambiguous = false;
};

using WalkProjection = Map<BMVert *, WalkPoint>;

static void project_vertex(void *user_data, BMVert *vert, const float co[2], int /*index*/)
{
  WalkPoint *point = static_cast<WalkProjection *>(user_data)->lookup_ptr(vert);
  if (!point) {
    return;
  }
  if (!std::isfinite(co[0]) || !std::isfinite(co[1]) ||
      (point->projected &&
       (std::abs(point->x - co[0]) > 0.01f || std::abs(point->y - co[1]) > 0.01f)))
  {
    /* Multiple visible copies of one original vertex have no unique screen direction. */
    point->ambiguous = true;
    return;
  }
  point->x = co[0];
  point->y = co[1];
  point->projected = true;
}

static bool inside(const ARegion &region, const WalkPoint &p)
{
  return p.projected && !p.ambiguous && p.x >= 0.0f && p.x < region.winx && p.y >= 0.0f &&
         p.y < region.winy;
}

static BMVert *walk_target(const ARegion &region,
                           const WalkProjection &points,
                           BMVert *source,
                           const int direction)
{
  const WalkPoint &start = points.lookup(source);
  if (!inside(region, start)) {
    return nullptr;
  }
  const bool horizontal = ELEM(direction, WalkLeft, WalkRight);
  const float sign = ELEM(direction, WalkLeft, WalkDown) ? -1.0f : 1.0f;
  float best = 2.0f, next = 2.0f;
  BMVert *target = nullptr;
  bool hidden = false;
  BMIter iter;
  BMEdge *edge;
  BM_ITER_ELEM (edge, &iter, source, BM_EDGES_OF_VERT) {
    BMVert *neighbor = BM_edge_other_vert(edge, source);
    const WalkPoint &end = points.lookup(neighbor);
    if (end.ambiguous) {
      return nullptr;
    }
    if (!end.projected) {
      continue;
    }
    const float dx = end.x - start.x, dy = end.y - start.y;
    const float forward = sign * (horizontal ? dx : dy);
    const float lateral = std::abs(horizontal ? dy : dx);
    if (forward <= 0.0f || lateral > forward) {
      continue;
    }
    const float slope = lateral / forward;
    if (slope < best) {
      next = best;
      best = slope;
      target = neighbor;
      hidden = BM_elem_flag_test(edge, BM_ELEM_HIDDEN) ||
               BM_elem_flag_test(neighbor, BM_ELEM_HIDDEN);
    }
    else {
      next = std::min(next, slope);
    }
  }
  if (!target || hidden || next - best <= 1.0e-5f) {
    return nullptr;
  }
  const WalkPoint &end = points.lookup(target);
  if (!inside(region, end)) {
    return nullptr;
  }
  const auto same_pixel = [&](const WalkPoint &p) {
    return inside(region, p) && int(p.x) == int(end.x) && int(p.y) == int(end.y);
  };
  if (same_pixel(start)) {
    return nullptr;
  }
  BM_ITER_ELEM (edge, &iter, source, BM_EDGES_OF_VERT) {
    BMVert *other = BM_edge_other_vert(edge, source);
    if (other != target && same_pixel(points.lookup(other))) {
      return nullptr;
    }
  }
  return target;
}

template<typename Test>
static bool walk_ids_visible(ViewContext &vc,
                             const Span<Base *> bases,
                             const short mode,
                             rcti rect,
                             const Test &test)
{
  const int pad = int(std::ceil(ED_view3d_select_dist_px()));
  rect.xmin = std::max(0, rect.xmin - pad);
  rect.ymin = std::max(0, rect.ymin - pad);
  rect.xmax = std::min(int(vc.region->winx) - 1, rect.xmax + pad);
  rect.ymax = std::min(int(vc.region->winy) - 1, rect.ymax + pad);

  DRW_select_buffer_context_create(vc.depsgraph, bases, mode);
  uint length = 0;
  BLI_bitmap *visible = DRW_select_buffer_bitmap_from_rect(
      vc.depsgraph, vc.region, vc.v3d, &rect, &length);
  if (!visible) {
    return false;
  }
  const uint offset = DRW_select_buffer_context_offset_for_object_elem(
      vc.depsgraph, vc.obedit, mode);
  const auto found = [&](const int index) {
    return offset > 0 && offset <= length && index >= 0 && uint(index) <= length - offset &&
           BLI_BITMAP_TEST_BOOL(visible, offset - 1 + uint(index));
  };
  const bool ok = test(found);
  MEM_delete(visible);
  return ok;
}

static bool endpoints_visible(ViewContext &vc,
                              const Span<Base *> bases,
                              const WalkProjection &points,
                              const Vector<BMVert *> &sources,
                              const Vector<BMVert *> &targets)
{
  /* One bounded read, even for a large box selection. Overlapping points must
   * match their original edit indices, not just a nearby visible vertex. */
  rcti rect = {vc.region->winx, 0, vc.region->winy, 0};
  for (const auto *list : {&sources, &targets}) {
    for (BMVert *v : *list) {
      const WalkPoint &p = points.lookup(v);
      rect.xmin = std::min(rect.xmin, int(p.x));
      rect.ymin = std::min(rect.ymin, int(p.y));
      rect.xmax = std::max(rect.xmax, int(p.x));
      rect.ymax = std::max(rect.ymax, int(p.y));
    }
  }
  return walk_ids_visible(vc, bases, SCE_SELECT_VERTEX, rect, [&](const auto &has_id) {
    const auto found = [&](BMVert *v) { return has_id(BM_elem_index_get(v)); };
    return std::all_of(sources.begin(), sources.end(), found) &&
           std::all_of(targets.begin(), targets.end(), found);
  });
}

static bool walk_poll(bContext *C, const short mode)
{
  if (!ED_operator_editmesh_region_view3d(C) || !CTX_wm_window(C) ||
      !STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") || !screen_maya_layout(CTX_wm_window(C)))
  {
    return false;
  }
  const View3D *view = CTX_wm_view3d(C);
  return view && !view->localvd && !ed::mesh::isolate::active_session(view) &&
         (view->runtime.flag & V3D_RUNTIME_AXIS_PICK_MASK) == V3D_AXIS_PICK_OFF &&
         CTX_data_edit_object(C) == CTX_data_active_object(C) &&
         CTX_data_scene(C)->toolsettings->selectmode == mode;
}

static bool walk_bases_valid(const ViewContext &vc, const Span<Base *> bases)
{
  Base *active = BKE_view_layer_active_base_get(vc.view_layer);
  if (!active || active->object != vc.obedit || !bases.contains(active)) {
    return false;
  }
  if (bases.size() == 1) {
    return true;
  }
  if (!(active->flag & BASE_SELECTABLE) || (vc.v3d->flag2 & V3D_HIDE_OVERLAYS) ||
      (vc.v3d->overlay.edit_flag & V3D_OVERLAY_EDIT_RETOPOLOGY))
  {
    return false;
  }
  /* Keep every editing base in the depth pass, including unselected occluders.
   * Never de-duplicate shared data or infer the active object from draw order. */
  for (const Base *base : bases) {
    const Object *ob = base->object;
    if (ob->type != OB_MESH || !ob->data || ob->data->us != 1 || ob->modifiers.first ||
        id_cast<const Mesh *>(ob->data)->key || ob->dt < OB_SOLID ||
        (ob->dtx & OB_DRAW_IN_FRONT) || (ob->transflag & OB_DUPLI) ||
        !BKE_base_is_visible(vc.v3d, base) || ED_view3d_axismeld_camera_hidden(vc.C, ob))
    {
      return false;
    }
    const BMesh *bm = BKE_editmesh_bmesh_get(ob);
    if (!bm || (base != active && (bm->totvertsel || bm->totedgesel || bm->totfacesel))) {
      return false;
    }
  }
  return true;
}

static bool walk_vertex_poll(bContext *C)
{
  return walk_poll(C, SCE_SELECT_VERTEX);
}

static bool walk_visible_poll(bContext *C)
{
  return walk_poll(C, SCE_SELECT_EDGE) || walk_poll(C, SCE_SELECT_FACE);
}

static bool walk_loop_indices(BMesh *bm, Vector<int> &indices)
{
  if (bm->totedgesel != 1 || indices.size() != 1) {
    return false;
  }
  BMEdge *seed = BM_edge_at_index(bm, indices.first());
  if (!BM_elem_flag_test(seed, BM_ELEM_SELECT) || !BM_edge_is_contiguous(seed)) {
    return false;
  }
  BMWalker walker;
  BMW_init(&walker,
           bm,
           BMW_EDGELOOP,
           BMW_MASK_NOP,
           BMW_MASK_NOP,
           BMW_MASK_NOP,
           BMW_FLAG_TEST_HIDDEN,
           BMW_NIL_LAY,
           BMWDelimitFlag(BMW_DELIMIT_EDGE_LOOP_OUTER_CORNERS | BMW_DELIMIT_EDGE_LOOP_NGONS));
  for (auto *edge = static_cast<BMEdge *>(BMW_begin(&walker, seed)); edge;
       edge = static_cast<BMEdge *>(BMW_step(&walker)))
  {
    if (edge != seed) {
      indices.append(BM_elem_index_get(edge));
    }
  }
  BMW_end(&walker);
  return indices.size() > 1;
}

static wmOperatorStatus walk_visible_exec(bContext *C, wmOperator *op)
{
  if (!walk_visible_poll(C) || !WM_draw_region_get_viewport(CTX_wm_region(C))) {
    return OPERATOR_CANCELLED;
  }
  ViewContext vc = em_setup_viewcontext(C);
  const Vector<Base *> bases = BKE_view_layer_array_from_bases_in_edit_mode(
      *vc.bmain, vc.scene, vc.view_layer, vc.v3d);
  if (!vc.em || !vc.rv3d || vc.region->winx <= 0 || vc.region->winy <= 0 ||
      bases.size() < 2 || !walk_bases_valid(vc, bases))
  {
    return OPERATOR_CANCELLED;
  }
  BMesh *bm = BKE_editmesh_bmesh_get_for_write(vc.obedit);
  const short mode = vc.scene->toolsettings->selectmode;
  if (!bm || bm->selectmode != mode || vc.em->selectmode != mode) {
    return OPERATOR_CANCELLED;
  }
  const bool edges = mode == SCE_SELECT_EDGE;
  const int count = edges ? bm->totedge : bm->totface;
  Vector<int> indices;
  const std::string list = RNA_string_get(op->ptr, "indices");
  const char *end = list.data() + list.size();
  for (const char *p = list.data(); p < end;) {
    int index;
    const auto result = std::from_chars(p, end, index);
    if (result.ec != std::errc() || index < 0 || index >= count ||
        (result.ptr != end && (*result.ptr != ',' || result.ptr + 1 == end)))
    {
      return OPERATOR_CANCELLED;
    }
    indices.append(index);
    if (result.ptr == end) {
      break;
    }
    p = result.ptr + 1;
  }
  if (indices.is_empty()) {
    return OPERATOR_CANCELLED;
  }
  const auto type = edges ? BM_EDGE : BM_FACE;
  BM_mesh_elem_index_ensure(bm, type);
  BM_mesh_elem_table_ensure(bm, type);
  if (RNA_boolean_get(op->ptr, "expand_loop") && (!edges || !walk_loop_indices(bm, indices))) {
    return OPERATOR_CANCELLED;
  }

  ED_view3d_init_mats_rv3d(vc.obedit, vc.rv3d);
  rcti rect = {vc.region->winx, 0, vc.region->winy, 0};
  const auto project = [&](const BMVert *v) {
    float co[2];
    if (BM_elem_flag_test(v, BM_ELEM_HIDDEN) ||
        ED_view3d_project_float_object(vc.region, v->co, co, V3D_PROJ_TEST_CLIP_DEFAULT |
                                                           V3D_PROJ_TEST_CLIP_FAR |
                                                           V3D_PROJ_TEST_CLIP_ZERO) != V3D_PROJ_RET_OK ||
        !std::isfinite(co[0]) || !std::isfinite(co[1]) ||
        co[0] < 0 || co[1] < 0 || co[0] >= vc.region->winx || co[1] >= vc.region->winy)
    {
      return false;
    }
    rect.xmin = std::min(rect.xmin, int(co[0]));
    rect.ymin = std::min(rect.ymin, int(co[1]));
    rect.xmax = std::max(rect.xmax, int(co[0]));
    rect.ymax = std::max(rect.ymax, int(co[1]));
    return true;
  };
  for (const int index : indices) {
    if (edges) {
      BMEdge *e = BM_edge_at_index(bm, index);
      if (BM_elem_flag_test(e, BM_ELEM_HIDDEN) || !project(e->v1) || !project(e->v2)) {
        return OPERATOR_CANCELLED;
      }
    }
    else {
      BMFace *f = BM_face_at_index(bm, index);
      if (BM_elem_flag_test(f, BM_ELEM_HIDDEN)) {
        return OPERATOR_CANCELLED;
      }
      BMLoop *loop;
      BMIter iter;
      BM_ITER_ELEM (loop, &iter, f, BM_LOOPS_OF_FACE) {
        if (BM_elem_flag_test(loop->e, BM_ELEM_HIDDEN) || !project(loop->v)) {
          return OPERATOR_CANCELLED;
        }
      }
    }
  }
  if (!XRAY_FLAG_ENABLED(vc.v3d)) {
    view3d_operator_needs_gpu(C);
    if (!walk_ids_visible(vc, bases, mode, rect, [&](const auto &found) {
          return std::all_of(indices.begin(), indices.end(), found);
        }))
    {
      return OPERATOR_CANCELLED;
    }
  }
  return OPERATOR_FINISHED;
}

static wmOperatorStatus walk_vertex_exec(bContext *C, wmOperator *op)
{
  if (!walk_vertex_poll(C) || !WM_draw_region_get_viewport(CTX_wm_region(C))) {
    return OPERATOR_CANCELLED;
  }
  ViewContext vc = em_setup_viewcontext(C);
  if (!vc.em || !vc.obedit || vc.em->selectmode != SCE_SELECT_VERTEX ||
      !vc.region || vc.region->winx <= 0 || vc.region->winy <= 0)
  {
    return OPERATOR_CANCELLED;
  }
  const Vector<Base *> bases = BKE_view_layer_array_from_bases_in_edit_mode(
      *vc.bmain, vc.scene, vc.view_layer, vc.v3d);
  if (!walk_bases_valid(vc, bases)) {
    return OPERATOR_CANCELLED;
  }
  BMesh *bm = BKE_editmesh_bmesh_get_for_write(vc.obedit);
  if (!bm || !bm->totvertsel || bm->selectmode != SCE_SELECT_VERTEX) {
    return OPERATOR_CANCELLED;
  }
  const int direction = RNA_enum_get(op->ptr, "direction");
  Vector<BMVert *> history, sources, targets;
  Set<BMVert *> ordered;
  for (const BMEditSelection &item : bm->selected) {
    if (item.htype == BM_VERT) {
      BMVert *v = reinterpret_cast<BMVert *>(item.ele);
      if (BM_elem_flag_test(v, BM_ELEM_SELECT) && ordered.add(v)) {
        history.append(v);
      }
    }
  }
  WalkProjection points;
  BMIter iter;
  BMVert *v;
  BM_ITER_MESH (v, &iter, bm, BM_VERTS_OF_MESH) {
    if (!BM_elem_flag_test(v, BM_ELEM_SELECT)) {
      continue;
    }
    if (BM_elem_flag_test(v, BM_ELEM_HIDDEN)) {
      return OPERATOR_CANCELLED;
    }
    if (!ordered.contains(v)) {
      sources.append(v);
    }
    points.lookup_or_add_default(v);
    BMIter incident;
    BMEdge *edge;
    BM_ITER_ELEM (edge, &incident, v, BM_EDGES_OF_VERT) {
      points.lookup_or_add_default(BM_edge_other_vert(edge, v));
    }
  }
  sources.extend(history);
  if (sources.size() != bm->totvertsel) {
    return OPERATOR_CANCELLED;
  }

  BM_mesh_elem_index_ensure(bm, BM_VERT);
  ED_view3d_init_mats_rv3d(vc.obedit, vc.rv3d);
  /* Keep off-screen positions for scoring. Never jump to a poorer direction
   * simply because the best edge leaves the window. */
  const eV3DProjTest clip = V3D_PROJ_TEST_CLIP_NEAR | V3D_PROJ_TEST_CLIP_FAR |
                            V3D_PROJ_TEST_CLIP_BB | V3D_PROJ_TEST_CLIP_ZERO;
  mesh_foreachScreenVert(&vc, project_vertex, &points, clip);
  /* The mapped iterator skips hidden vertices. Only use their undeformed
   * direction to block a step, never to choose a destination. */
  for (BMVert *neighbor : points.keys()) {
    if (BM_elem_flag_test(neighbor, BM_ELEM_HIDDEN)) {
      float co[2];
      if (ED_view3d_project_float_object(vc.region, neighbor->co, co, clip) == V3D_PROJ_RET_OK) {
        project_vertex(&points, neighbor, co, 0);
      }
    }
  }

  Set<BMVert *> destinations;
  bool changed = false;
  for (BMVert *source : sources) {
    BMVert *target = walk_target(*vc.region, points, source, direction);
    if (!target || !destinations.add(target)) {
      return OPERATOR_CANCELLED;
    }
    targets.append(target);
    changed |= !BM_elem_flag_test(target, BM_ELEM_SELECT);
  }
  if (!changed) {
    return OPERATOR_CANCELLED;
  }
  if (!XRAY_FLAG_ENABLED(vc.v3d)) {
    view3d_operator_needs_gpu(C);
    if (!endpoints_visible(vc, bases, points, sources, targets)) {
      return OPERATOR_CANCELLED;
    }
  }

  /* All visibility, topology and one-to-one checks precede the first selection
   * write. A point may be the destination of one step and the source of another. */
  BM_select_history_clear(bm);
  for (BMVert *source : sources) {
    if (!destinations.contains(source)) {
      BM_vert_select_set(bm, source, false);
    }
  }
  for (BMVert *target : targets) {
    BM_vert_select_set(bm, target, true);
    BM_select_history_store_notest(bm, target);
  }
  EDBM_selectmode_flush(bm, vc.em->selectmode);
  EDBM_uvselect_clear(bm);
  DEG_id_tag_update(vc.obedit->data, ID_RECALC_SELECT);
  WM_event_add_notifier(C, NC_GEOM | ND_SELECT, vc.obedit->data);
  return OPERATOR_FINISHED;
}

}  // namespace

void MESH_OT_axismeld_walk_visible(wmOperatorType *ot)
{
  ot->name = "Check Mesh Walk Visibility";
  ot->idname = "MESH_OT_axismeld_walk_visible";
  ot->poll = walk_visible_poll;
  ot->exec = walk_visible_exec;
  ot->flag = OPTYPE_INTERNAL;
  PropertyRNA *prop = RNA_def_string(ot->srna, "indices", "", 0, "Edit Indices", "");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
  prop = RNA_def_boolean(ot->srna, "expand_loop", false, "Include Edge Loop", "");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
}

void MESH_OT_axismeld_walk_vertex(wmOperatorType *ot)
{
  static const EnumPropertyItem directions[] = {
      {WalkLeft, "LEFT", 0, "Left", ""},
      {WalkRight, "RIGHT", 0, "Right", ""},
      {WalkUp, "UP", 0, "Up", ""},
      {WalkDown, "DOWN", 0, "Down", ""},
      {0, nullptr, 0, nullptr, nullptr},
  };
  ot->name = "Walk Selected Vertices";
  ot->idname = "MESH_OT_axismeld_walk_vertex";
  ot->description = "Move the vertex selection to adjacent visible points in the view direction";
  ot->poll = walk_vertex_poll;
  ot->exec = walk_vertex_exec;
  ot->flag = OPTYPE_INTERNAL | OPTYPE_UNDO;
  RNA_def_enum(ot->srna, "direction", directions, WalkRight, "Direction", "");
}

}  // namespace blender
