/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edmesh
 */

#include <algorithm>

#include "DNA_mesh_types.h"
#include "DNA_object_types.h"
#include "DNA_scene_types.h"
#include "DNA_view3d_types.h"

#include "BLI_map.hh"
#include "BLI_math_vector.hh"
#include "BLI_math_vector_c.hh"
#include "BLI_set.hh"
#include "BLI_vector.hh"

#include "BKE_context.hh"
#include "BKE_editmesh.hh"
#include "BKE_layer.hh"
#include "BKE_library.hh"
#include "BKE_mesh_types.hh"
#include "BKE_report.hh"

#include "ED_axismeld_isolate.hh"
#include "ED_mesh.hh"
#include "ED_mesh_axismeld_connect.hh"
#include "ED_screen.hh"

#include "RNA_access.hh"
#include "RNA_define.hh"

#include "WM_api.hh"
#include "WM_types.hh"

#include "bmesh.hh"
#include "mesh_intern.hh"

namespace blender {
namespace {

static bool connect_context(const bContext *C)
{
  Object *ob = CTX_data_edit_object(C);
  if (!ob || ob->type != OB_MESH || !BKE_editmesh_from_object(ob) || !CTX_wm_region_view3d(C)) {
    return false;
  }
  View3D *view = CTX_wm_view3d(C);
  const Mesh *mesh = id_cast<Mesh *>(ob->data);
  const BMesh *bm = BKE_editmesh_bmesh_get(ob);
  const int mode = BKE_editmesh_from_object(ob)->selectmode;
  return view && !view->localvd && !ed::mesh::isolate::active_session(view) &&
         ((mode == SCE_SELECT_EDGE && bm->totedgesel >= 1 && !bm->totfacesel) ||
          (mode == SCE_SELECT_FACE && bm->totfacesel >= 2)) &&
         !mesh->key && !mesh->symmetry && mesh->id.us == 1 && ID_IS_EDITABLE(ob) &&
         ID_IS_EDITABLE(mesh) && !ID_IS_OVERRIDE_LIBRARY(ob) && !ID_IS_OVERRIDE_LIBRARY(mesh);
}

static bool connect_components_poll(bContext *C)
{
  /* The operator properties are available only at execution, where a single edge requires
   * explicit tool_strip. */
  return ED_operator_editmesh_region_view3d(C) && connect_context(C);
}

/* A shared selected side determines the transverse pair, including on an end quad. */
static bool transverse_edges(BMesh *bm, const bool by_face, Set<BMEdge *> &cuts)
{
  BMIter iter;
  if (!by_face) {
    BMEdge *e;
    BM_ITER_MESH (e, &iter, bm, BM_EDGES_OF_MESH) {
      if (BM_elem_flag_test(e, BM_ELEM_SELECT)) {
        cuts.add(e);
      }
    }
    return cuts.size() >= 2;
  }
  BMFace *f;
  BM_ITER_MESH (f, &iter, bm, BM_FACES_OF_MESH) {
    if (!BM_elem_flag_test(f, BM_ELEM_SELECT)) {
      continue;
    }
    if (f->len != 4) {
      return false;
    }
    BMLoop *first = BM_FACE_FIRST_LOOP(f), *axis = nullptr;
    BMLoop *l = first;
    do {
      if (BM_edge_is_boundary(l->e)) {
        continue;
      }
      if (!BM_edge_is_contiguous(l->e)) {
        return false;
      }
      if (BM_elem_flag_test(l->radial_next->f, BM_ELEM_SELECT)) {
        if (axis && axis->next->next != l) {
          return false;
        }
        axis = l;
      }
    } while ((l = l->next) != first);
    if (!axis) {
      return false;
    }
    cuts.add(axis->e);
    cuts.add(axis->next->next->e);
  }
  return !cuts.is_empty();
}

static bool connect_strip(BMesh *bm, bool by_face, Set<BMEdge *> &cuts, Set<BMFace *> &strip)
{
  Set<BMVert *> endpoints;
  Set<BMEdge *> visited;
  Vector<BMEdge *> pending;
  pending.append(*cuts.begin());
  while (!pending.is_empty()) {
    BMEdge *edge = pending.pop_last();
    if (!visited.add(edge)) {
      continue;
    }
    if (!BM_edge_is_boundary(edge) && !BM_edge_is_contiguous(edge)) {
      return false;
    }
    for (BMVert *v : {edge->v1, edge->v2}) {
      if (!BM_vert_is_manifold(v) || !endpoints.add(v)) {
        return false;
      }
    }
    BMIter iter;
    BMLoop *l;
    BM_ITER_ELEM (l, &iter, edge, BM_LOOPS_OF_EDGE) {
      BMFace *face = l->f;
      int n = 0;
      BMLoop *other = l->next;
      while (other != l) {
        n += int(cuts.contains(other->e));
        other = other->next;
      }
      if (n == 0) {
        continue; /* Only the rim of the unselected neighboring face is split. */
      }
      if (n != 1 || face->len != 4 || !cuts.contains(l->next->next->e) ||
          (by_face && !BM_elem_flag_test(face, BM_ELEM_SELECT)) || !(BM_face_calc_area(face) > 0))
      {
        return false;
      }
      for (BMLoop *corner : {l, l->next, l->next->next, l->prev}) {
        if (!BM_loop_is_convex(corner)) {
          return false;
        }
      }
      strip.add(face);
      pending.append(l->next->next->e);
    }
  }
  return visited.size() == cuts.size() && !strip.is_empty() &&
         (!by_face || strip.size() == bm->totfacesel);
}

/* One directed cross-section per selected edge. Indices here refer to our own arrays, never
 * to the mutable BMesh element indices. */
struct Section {
  BMEdge *edge;
  BMVert *start;
};

struct Crossing {
  BMFace *face;
  int a, b;
};

struct StripPlan {
  Vector<Section> sections;
  Vector<Crossing> crossings;
  Vector<float> factors;
};

static bool expand_single_edge(BMEdge *seed, Set<BMEdge *> &cuts)
{
  Vector<BMEdge *> pending;
  pending.append(seed);
  while (!pending.is_empty()) {
    BMEdge *edge = pending.pop_last();
    if (!BM_edge_is_boundary(edge) && !BM_edge_is_contiguous(edge)) {
      return false;
    }
    BMIter iter;
    BMLoop *loop;
    BM_ITER_ELEM (loop, &iter, edge, BM_LOOPS_OF_EDGE) {
      if (loop->f->len != 4) {
        continue;
      }
      BMEdge *opposite = loop->next->next->e;
      if (cuts.add(opposite)) {
        pending.append(opposite);
      }
    }
  }
  return cuts.size() >= 2;
}

static bool plan_strip(BMesh *bm,
                       const Set<BMEdge *> &cuts,
                       const Set<BMFace *> &strip,
                       BMEdge *seed,
                       const int steps,
                       const float slide,
                       const float pinch,
                       StripPlan &plan)
{
  if (!(steps >= 1 && steps <= 50 && slide >= 0.01f && slide <= 0.99f && pinch >= -0.99f &&
        pinch <= 10.0f))
  {
    return false;
  }
  /* Use the same order as indexing the mesh, even while the index cache is dirty. */
  BMIter iter;
  if (!seed) {
    BMEdge *edge;
    BM_ITER_MESH (edge, &iter, bm, BM_EDGES_OF_MESH) {
      if (cuts.contains(edge)) {
        seed = edge;
        break;
      }
    }
  }
  if (!seed) {
    return false;
  }
  BMVert *v;
  BM_ITER_MESH (v, &iter, bm, BM_VERTS_OF_MESH) {
    if (v == seed->v1 || v == seed->v2) {
      plan.sections.append({seed, v});
      break;
    }
  }
  Map<BMEdge *, int> index;
  index.add_new(seed, 0);
  Set<int2> connected;
  for (int i = 0; i < plan.sections.size(); i++) {
    const Section section = plan.sections[i];
    BMIter radial;
    BMLoop *loop;
    BM_ITER_ELEM (loop, &radial, section.edge, BM_LOOPS_OF_EDGE) {
      if (!strip.contains(loop->f)) {
        continue;
      }
      BMEdge *opposite = loop->next->next->e;
      BMVert *start = loop->v == section.start ? loop->prev->v : loop->next->next->v;
      const int j = index.lookup_or_add(opposite, int(plan.sections.size()));
      if (j == plan.sections.size()) {
        plan.sections.append({opposite, start});
      }
      else if (plan.sections[j].start != start) {
        return false;
      }
      if (i < j) {
        if (!connected.add(int2(i, j))) {
          return false;
        }
        plan.crossings.append({loop->f, i, j});
      }
    }
  }
  if (plan.sections.size() != cuts.size() || plan.crossings.size() != strip.size()) {
    return false;
  }

  const float radius = float(steps - 1) / (2.0f * (steps + 1));
  const float spread = pinch >= 0.0f ? radius / (1.0f + pinch) :
                                       radius - pinch * (0.5f - radius);
  const float width = 2 * std::min(slide, 1.0f - slide) * spread;
  for (int i = 0; i < steps; i++) {
    float factor = slide;
    if (steps > 1) {
      factor = (slide == 0.5f && pinch == 0.0f) ? float(i + 1) / (steps + 1) :
                                                 slide + width * (2.0f * i / (steps - 1) - 1);
    }
    if (!(factor > 0 && factor < 1) || (i && factor <= plan.factors.last())) {
      return false;
    }
    plan.factors.append(factor);
  }
  return true;
}

static bool prepare_strip(BMesh *bm,
                          const bool by_face,
                          const bool tool,
                          const int steps,
                          const float slide,
                          const float pinch,
                          Set<BMEdge *> &cuts,
                          Set<BMFace *> &strip,
                          StripPlan &plan)
{
  if (BM_mesh_elem_hflag_count_enabled(bm, BM_VERT | BM_EDGE | BM_FACE, BM_ELEM_HIDDEN, false)) {
    return false;
  }
  BMEdge *seed = nullptr;
  if (!transverse_edges(bm, by_face, cuts)) {
    if (!tool || by_face || cuts.size() != 1) {
      return false;
    }
    seed = *cuts.begin();
    if (!expand_single_edge(seed, cuts)) {
      return false;
    }
  }
  if (!connect_strip(bm, by_face, cuts, strip)) {
    return false;
  }
  /* Preserve the legacy equal-cuts command, including its selection scope. */
  if (!tool && slide == 0.5f && (steps == 1 || pinch == 0.0f)) {
    return true;
  }
  return plan_strip(bm, cuts, strip, seed, steps, slide, pinch, plan);
}

/* BM_edge_split keeps the remaining interval on the original edge and interpolates vertex
 * and loop data on each radial face separately. Reuse the exact same fractions for drawing. */
static float remaining_factor(const StripPlan &plan, const int i)
{
  const float previous = i == 0 ? 0.0f : plan.factors[i - 1];
  return (plan.factors[i] - previous) / (1.0f - previous);
}

static bool strip_points(const StripPlan &plan, Vector<float3> &points)
{
  Set<float3> used;
  for (const Section &section : plan.sections) {
    float3 co(section.start->co);
    const float3 end(BM_edge_other_vert(section.edge, section.start)->co);
    for (const int i : plan.factors.index_range()) {
      const float3 next = co + (end - co) * remaining_factor(plan, i);
      if (!is_finite_v3(next) || next == co || next == end || !used.add(next)) {
        return false;
      }
      points.append(next);
      co = next;
    }
  }
  return true;
}

static bool split_strip(BMesh *bm, const StripPlan &plan)
{
  const int steps = int(plan.factors.size());
  Vector<BMVert *> vertices;
  for (const Section &section : plan.sections) {
    BMVert *start = section.start;
    BMVert *end = BM_edge_other_vert(section.edge, start);
    for (int i = 0; i < steps; i++) {
      BMVert *next = BM_edge_split(bm, section.edge, start, nullptr, remaining_factor(plan, i));
      if (!next || !is_finite_v3(next->co) || equals_v3v3(next->co, start->co) ||
          equals_v3v3(next->co, end->co))
      {
        return false;
      }
      vertices.append(next);
      start = next;
    }
  }
  for (const Crossing &crossing : plan.crossings) {
    BMFace *face = crossing.face;
    for (int i = 0; i < steps; i++) {
      BMVert *a = vertices[crossing.a * steps + i];
      BMVert *b = vertices[crossing.b * steps + i];
      BMLoop *la = BM_face_vert_share_loop(face, a);
      BMLoop *lb = BM_face_vert_share_loop(face, b);
      if (!la || !lb || la == lb || BM_loop_is_adjacent(la, lb) || BM_edge_exists(a, b)) {
        return false;
      }
      BMLoop *split = nullptr;
      BMFace *other = BM_face_split(bm, face, la, lb, &split, nullptr, false);
      if (!other || !split) {
        return false;
      }
      BM_edge_select_set(bm, split->e, true);
      if (face->len == 4) {
        face = other;
      }
      else if (other->len != 4) {
        return false;
      }
    }
  }
  return true;
}

static wmOperatorStatus connect_components_exec(bContext *C, wmOperator *op)
{
  Object *ob = CTX_data_edit_object(C);
  const Vector<Object *> objects = BKE_view_layer_array_from_objects_in_edit_mode(
      *CTX_data_main(C), CTX_data_scene(C), CTX_data_view_layer(C), nullptr);
  if (objects.size() != 1 || objects.first() != ob) {
    return OPERATOR_CANCELLED;
  }
  BMEditMesh *em = BKE_editmesh_from_object(ob);
  BMesh *bm = BKE_editmesh_bmesh_get_for_write(ob);
  const bool by_face = em->selectmode == SCE_SELECT_FACE;
  Set<BMEdge *> cuts;
  Set<BMFace *> strip;
  const int steps = RNA_int_get(op->ptr, "cuts");
  const float slide = RNA_float_get(op->ptr, "slide");
  const float pinch = RNA_float_get(op->ptr, "pinch");
  const bool tool = RNA_boolean_get(op->ptr, "tool_strip");
  const bool equal = slide == 0.5f && (steps == 1 || pinch == 0.0f);
  StripPlan plan;
  if (!prepare_strip(bm, by_face, tool, steps, slide, pinch, cuts, strip, plan))
  {
    BKE_report(op->reports, RPT_INFO, "Select opposite edges or adjacent faces on one visible quad strip");
    return OPERATOR_CANCELLED;
  }
  const int n = int(strip.size());
  if (steps > 1 && int64_t(cuts.size()) * steps > 100000) {
    BKE_report(op->reports, RPT_WARNING, "Reduce the number of cuts or the strip length");
    return OPERATOR_CANCELLED;
  }
  if (!equal || tool) {
    Vector<float3> points;
    if (!strip_points(plan, points)) {
      BKE_report(op->reports, RPT_WARNING, "Connections overlap. Adjust the spacing or selection");
      return OPERATOR_CANCELLED;
    }
  }
  const int added_verts = int(cuts.size()) * steps;
  const int added_faces = n * steps;
  const int verts = bm->totvert + added_verts;
  const int edges = bm->totedge + added_verts + added_faces;
  const int faces = bm->totface + added_faces;
  BMBackup backup = EDBM_redo_state_store(bm);
  BM_select_history_clear(bm);
  EDBM_flag_disable_all(bm, BM_ELEM_SELECT);
  bool ok = true;
  if (equal) {
    for (BMEdge *e : cuts) {
      BM_edge_select_set(bm, e, true);
    }
    BM_mesh_esubdivide(bm,
                       BM_ELEM_SELECT,
                       0.0f,
                       SUBD_FALLOFF_LIN,
                       false,
                       0.0f,
                       0.0f,
                       steps,
                       SUBDIV_SELECT_LOOPCUT,
                       SUBD_CORNER_PATH,
                       false,
                       true,
                       true,
                       0);
  }
  else {
    ok = split_strip(bm, plan);
  }

  ok = ok && bm->totvert == verts && bm->totedge == edges && bm->totface == faces;
  int selected_edges = 0;
  Set<BMFace *> children;
  BMIter iter;
  BMEdge *e;
  BM_ITER_MESH (e, &iter, bm, BM_EDGES_OF_MESH) {
    if (BM_elem_flag_test(e, BM_ELEM_SELECT)) {
      if (!BM_edge_is_contiguous(e)) {
        ok = false;
        break;
      }
      selected_edges++;
      for (BMFace *f : {e->l->f, e->l->radial_next->f}) {
        /* Adjacent cuts have a common child quad. Count it once. */
        if (children.add(f) && (f->len != 4 || !(BM_face_calc_area(f) > 0))) {
          ok = false;
        }
      }
    }
  }
  ok = ok && selected_edges == added_faces && children.size() == (steps + 1) * n;
  if (ok) {
    if (by_face) {
      EDBM_flag_disable_all(bm, BM_ELEM_SELECT);
      for (BMFace *f : children) {
        BM_face_select_set(bm, f, true);
      }
    }
    EDBM_selectmode_flush(bm, em->selectmode);
    EDBM_redo_state_free(&backup);
  }
  else {
    EDBM_redo_state_restore_and_free(&backup, em, bm, false);
    BKE_report(op->reports, RPT_WARNING, "Could not connect the strip. Mesh restored");
  }
  EDBMUpdate_Params update{};
  update.calc_looptris = true;
  update.calc_normals = true;
  update.is_destructive = true;
  EDBM_update(id_cast<Mesh *>(ob->data), &update);
  return ok ? OPERATOR_FINISHED : OPERATOR_CANCELLED;
}

}  // namespace

bool ED_mesh_axismeld_connect_preview(const bContext *C,
                                      const int cuts,
                                      const float slide,
                                      const float pinch,
                                      Vector<float3> &r_lines)
{
  r_lines.clear();
  if (!connect_context(C)) {
    return false;
  }
  Object *ob = CTX_data_edit_object(C);
  const Vector<Object *> objects = BKE_view_layer_array_from_objects_in_edit_mode(
      *CTX_data_main(C), CTX_data_scene(C), CTX_data_view_layer(C), nullptr);
  if (objects.size() != 1 || objects.first() != ob) {
    return false;
  }
  /* BMesh iterators and flag counting take a mutable pointer. Planning does not modify
   * indices, selection, element flags or normals. */
  BMesh *bm = const_cast<BMesh *>(BKE_editmesh_bmesh_get(ob));
  const bool by_face = BKE_editmesh_from_object(ob)->selectmode == SCE_SELECT_FACE;
  Set<BMEdge *> edges;
  Set<BMFace *> strip;
  StripPlan plan;
  Vector<float3> points;
  if (!prepare_strip(bm, by_face, true, cuts, slide, pinch, edges, strip, plan) ||
      (cuts > 1 && edges.size() * cuts > 100000) || !strip_points(plan, points))
  {
    return false;
  }
  r_lines.reserve(2 * plan.crossings.size() * cuts);
  for (const Crossing &crossing : plan.crossings) {
    for (int i = 0; i < cuts; i++) {
      r_lines.append(points[crossing.a * cuts + i]);
      r_lines.append(points[crossing.b * cuts + i]);
    }
  }
  return !r_lines.is_empty();
}

void MESH_OT_axismeld_connect_components(wmOperatorType *ot)
{
  ot->name = "Connect Edge or Face Strip";
  ot->description = "Connect edge midpoints along one selected quad strip";
  ot->idname = "MESH_OT_axismeld_connect_components";
  ot->poll = connect_components_poll;
  ot->exec = connect_components_exec;
  ot->flag = OPTYPE_REGISTER | OPTYPE_UNDO;
  RNA_def_int(ot->srna, "cuts", 1, 1, 50, "Segments", "Number of connections", 1, 50);
  PropertyRNA *prop = RNA_def_boolean(
      ot->srna, "tool_strip", false, "Extend Single Edge", "Follow opposite edges across quads");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
  prop = RNA_def_float(
      ot->srna, "slide", 0.5f, 0.01f, 0.99f, "Slide", "Center along the strip", 0.01f, 0.99f);
  RNA_def_property_flag(prop, PROP_SKIP_SAVE);
  prop = RNA_def_float(
      ot->srna, "pinch", 0.0f, -0.99f, 10.0f, "Pinch", "Bring connections together", -0.99f, 10.0f);
  RNA_def_property_flag(prop, PROP_SKIP_SAVE);
}

}  // namespace blender
