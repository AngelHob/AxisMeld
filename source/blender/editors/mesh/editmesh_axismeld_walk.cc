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
#include <string_view>

#include "MEM_guardedalloc.h"

#include "BLI_bitmap.hh"
#include "BLI_listbase_iterator.hh"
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

struct WalkIDs {
  Object *object = nullptr;
  Vector<int> indices;
};

static bool walk_ids_visible(ViewContext &vc,
                             const Span<Base *> bases,
                             const short mode,
                             rcti rect,
                             const Span<WalkIDs> checks)
{
  if (checks.is_empty()) {
    return false;
  }
  if (XRAY_FLAG_ENABLED(vc.v3d)) {
    return true;
  }

  /* One read across all editing bases. Each object has its own ID range. */
  view3d_operator_needs_gpu(vc.C);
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
  const bool ok = std::all_of(checks.begin(), checks.end(), [&](const WalkIDs &check) {
    const uint offset = DRW_select_buffer_context_offset_for_object_elem(
        vc.depsgraph, check.object, mode);
    const auto found = [&](const int index) {
      return index >= 0 && uint(index) <= length - offset &&
             BLI_BITMAP_TEST_BOOL(visible, offset - 1 + uint(index));
    };
    return offset > 0 && offset <= length && !check.indices.is_empty() &&
           std::all_of(check.indices.begin(), check.indices.end(), found);
  });
  MEM_delete(visible);
  return ok;
}

static bool walk_has_selection(const BMesh *bm)
{
  return bm->totvertsel || bm->totedgesel || bm->totfacesel;
}

static bool walk_poll(bContext *C, const short mode)
{
  if (!ED_operator_editmesh_region_view3d(C) || !CTX_wm_window(C) ||
      !STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") ||
      !screen_maya_view_interface(CTX_wm_window(C)))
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
    if (ob->type != OB_MESH || !ob->data || ob->data->us != 1 || !ob->modifiers.is_empty() ||
        id_cast<const Mesh *>(ob->data)->key || ob->dt < OB_SOLID ||
        (ob->dtx & OB_DRAW_IN_FRONT) || (ob->transflag & OB_DUPLI) ||
        !BKE_base_is_visible(vc.v3d, base) || ED_view3d_axismeld_camera_hidden(vc.C, ob))
    {
      return false;
    }
    const BMesh *bm = BKE_editmesh_bmesh_get(ob);
    if (!bm || (walk_has_selection(bm) &&
                (!(base->flag & BASE_SELECTABLE) || !BKE_id_is_editable(vc.bmain, &ob->id) ||
                 !BKE_id_is_editable(vc.bmain, ob->data) ||
                 bm->selectmode != vc.scene->toolsettings->selectmode)))
    {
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

static bool walk_parse_batch(std::string_view batch, Map<uint, std::string_view> &requests)
{
  while (!batch.empty()) {
    const size_t separator = batch.find(';');
    const std::string_view entry = batch.substr(0, separator);
    const size_t colon = entry.find(':');
    if (colon == std::string_view::npos || colon + 1 == entry.size()) {
      return false;
    }
    uint uid;
    const char *end = entry.data() + colon;
    const auto parsed = std::from_chars(entry.data(), end, uid);
    if (parsed.ec != std::errc() || parsed.ptr != end || !uid ||
        !requests.add(uid, entry.substr(colon + 1)))
    {
      return false;
    }
    if (separator == std::string_view::npos) {
      return true;
    }
    batch.remove_prefix(separator + 1);
  }
  return false;
}

static bool walk_project_indices(ViewContext &vc,
                                 WalkIDs &check,
                                 const short mode,
                                 const bool expand,
                                 const std::string_view list,
                                 rcti &rect)
{
  Object *ob = check.object;
  BMesh *bm = BKE_editmesh_bmesh_get_for_write(ob);
  if (!bm || bm->selectmode != mode) {
    return false;
  }
  Vector<int> &indices = check.indices;
  const bool edges = mode == SCE_SELECT_EDGE;
  const int count = edges ? bm->totedge : bm->totface;
  const char *end = list.data() + list.size();
  for (const char *p = list.data(); p < end;) {
    int index;
    const auto result = std::from_chars(p, end, index);
    if (result.ec != std::errc() || index < 0 || index >= count ||
        (result.ptr != end && (*result.ptr != ',' || result.ptr + 1 == end)))
    {
      return false;
    }
    indices.append(index);
    if (result.ptr == end) {
      break;
    }
    p = result.ptr + 1;
  }
  if (indices.is_empty()) {
    return false;
  }
  const auto type = edges ? BM_EDGE : BM_FACE;
  BM_mesh_elem_index_ensure(bm, type);
  BM_mesh_elem_table_ensure(bm, type);
  if (expand && (!edges || !walk_loop_indices(bm, indices))) {
    return false;
  }

  ED_view3d_init_mats_rv3d(ob, vc.rv3d);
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
        return false;
      }
    }
    else {
      BMFace *f = BM_face_at_index(bm, index);
      if (BM_elem_flag_test(f, BM_ELEM_HIDDEN)) {
        return false;
      }
      BMLoop *loop;
      BMIter iter;
      BM_ITER_ELEM (loop, &iter, f, BM_LOOPS_OF_FACE) {
        if (BM_elem_flag_test(loop->e, BM_ELEM_HIDDEN) || !project(loop->v)) {
          return false;
        }
      }
    }
  }
  return true;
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
  const short mode = vc.scene->toolsettings->selectmode;
  const std::string list = RNA_string_get(op->ptr, "indices");
  const std::string batch = RNA_string_get(op->ptr, "batch");
  const bool expand = RNA_boolean_get(op->ptr, "expand_loop");
  Map<uint, std::string_view> requests;
  if (vc.em->selectmode != mode || list.empty() == batch.empty() ||
      (!batch.empty() && !walk_parse_batch(batch, requests)))
  {
    return OPERATOR_CANCELLED;
  }

  rcti rect = {vc.region->winx, 0, vc.region->winy, 0};
  Vector<WalkIDs> checks;
  for (Base *base : bases) {
    Object *ob = base->object;
    const BMesh *bm = BKE_editmesh_bmesh_get(ob);
    std::string_view indices = list;
    if (batch.empty()) {
      if (ob != vc.obedit) {
        if (walk_has_selection(bm)) {
          return OPERATOR_CANCELLED;
        }
        continue;
      }
    }
    else {
      if (!walk_has_selection(bm)) {
        continue;
      }
      const std::string_view *request = requests.lookup_ptr(ob->id.session_uid);
      if (!request || !(mode == SCE_SELECT_EDGE ? bm->totedgesel : bm->totfacesel)) {
        return OPERATOR_CANCELLED;
      }
      indices = *request;
    }

    checks.append(WalkIDs{});
    checks.last().object = ob;
    const bool projected = walk_project_indices(vc, checks.last(), mode, expand, indices, rect);
    if (ob != vc.obedit) {
      ED_view3d_init_mats_rv3d(vc.obedit, vc.rv3d);
    }
    if (!projected) {
      return OPERATOR_CANCELLED;
    }
  }
  if ((!batch.empty() && checks.size() != requests.size()) ||
      !walk_ids_visible(vc, bases, mode, rect, checks))
  {
    return OPERATOR_CANCELLED;
  }
  return OPERATOR_FINISHED;
}

struct WalkVertexStep {
  BMesh *bm = nullptr;
  Vector<BMVert *> sources;
  Vector<BMVert *> targets;
  Set<BMVert *> destinations;
};

static bool walk_vertex_plan(ViewContext vc,
                             const int direction,
                             WalkVertexStep &step,
                             WalkIDs &check,
                             rcti &rect)
{
  ED_view3d_viewcontext_init_object(&vc, check.object);
  if (!vc.em || vc.em->selectmode != SCE_SELECT_VERTEX) {
    return false;
  }
  BMesh *bm = BKE_editmesh_bmesh_get_for_write(vc.obedit);
  if (!bm || !bm->totvertsel || bm->selectmode != SCE_SELECT_VERTEX) {
    return false;
  }
  step.bm = bm;
  Vector<BMVert *> &sources = step.sources;
  Vector<BMVert *> &targets = step.targets;
  Vector<BMVert *> history;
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
      return false;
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
    return false;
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

  Set<BMVert *> &destinations = step.destinations;
  bool changed = false;
  for (BMVert *source : sources) {
    BMVert *target = walk_target(*vc.region, points, source, direction);
    if (!target || !destinations.add(target)) {
      return false;
    }
    targets.append(target);
    changed |= !BM_elem_flag_test(target, BM_ELEM_SELECT);
  }
  if (!changed) {
    return false;
  }
  for (const auto *list : {&sources, &targets}) {
    for (BMVert *v : *list) {
      check.indices.append(BM_elem_index_get(v));
      const WalkPoint &p = points.lookup(v);
      rect.xmin = std::min(rect.xmin, int(p.x));
      rect.ymin = std::min(rect.ymin, int(p.y));
      rect.xmax = std::max(rect.xmax, int(p.x));
      rect.ymax = std::max(rect.ymax, int(p.y));
    }
  }
  return true;
}

static wmOperatorStatus walk_vertex_exec(bContext *C, wmOperator *op)
{
  if (!walk_vertex_poll(C) || !WM_draw_region_get_viewport(CTX_wm_region(C))) {
    return OPERATOR_CANCELLED;
  }
  ViewContext vc = em_setup_viewcontext(C);
  if (!vc.em || !vc.rv3d || !vc.obedit || vc.em->selectmode != SCE_SELECT_VERTEX ||
      !vc.region || vc.region->winx <= 0 || vc.region->winy <= 0)
  {
    return OPERATOR_CANCELLED;
  }
  const Vector<Base *> bases = BKE_view_layer_array_from_bases_in_edit_mode(
      *vc.bmain, vc.scene, vc.view_layer, vc.v3d);
  if (!walk_bases_valid(vc, bases)) {
    return OPERATOR_CANCELLED;
  }
  const int direction = RNA_enum_get(op->ptr, "direction");
  Vector<WalkVertexStep> steps;
  Vector<WalkIDs> checks;
  rcti rect = {vc.region->winx, 0, vc.region->winy, 0};
  for (Base *base : bases) {
    const BMesh *bm = BKE_editmesh_bmesh_get(base->object);
    if (!bm) {
      return OPERATOR_CANCELLED;
    }
    if (!walk_has_selection(bm)) {
      continue;
    }
    steps.append(WalkVertexStep{});
    checks.append(WalkIDs{});
    checks.last().object = base->object;
    const bool planned = walk_vertex_plan(vc, direction, steps.last(), checks.last(), rect);
    /* ViewContext is local, but all projections share the region's object matrices. */
    if (base->object != vc.obedit) {
      ED_view3d_init_mats_rv3d(vc.obedit, vc.rv3d);
    }
    if (!planned) {
      return OPERATOR_CANCELLED;
    }
  }
  if (!walk_ids_visible(vc, bases, SCE_SELECT_VERTEX, rect, checks)) {
    return OPERATOR_CANCELLED;
  }

  /* No selection writes until every mesh has passed. Retain each mesh's own history order. */
  for (const int64_t i : steps.index_range()) {
    const WalkVertexStep &step = steps[i];
    BMesh *bm = step.bm;
    BM_select_history_clear(bm);
    for (BMVert *source : step.sources) {
      if (!step.destinations.contains(source)) {
        BM_vert_select_set(bm, source, false);
      }
    }
    for (BMVert *target : step.targets) {
      BM_vert_select_set(bm, target, true);
      BM_select_history_store_notest(bm, target);
    }
    EDBM_selectmode_flush(bm, vc.em->selectmode);
    EDBM_uvselect_clear(bm);
    DEG_id_tag_update(checks[i].object->data, ID_RECALC_SELECT);
    WM_event_add_notifier(C, NC_GEOM | ND_SELECT, checks[i].object->data);
  }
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
  PropertyRNA *prop = RNA_def_string(ot->srna, "indices", nullptr, 0, "Edit Indices", "");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
  prop = RNA_def_string(ot->srna, "batch", nullptr, 0, "Edit Indices by Object", "");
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
