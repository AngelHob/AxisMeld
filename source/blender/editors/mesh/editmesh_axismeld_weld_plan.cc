/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#include "editmesh_axismeld_weld_plan.hh"
#include "BLI_math_vector_c.hh"
#include "BLI_set.hh"
#include "bmesh.hh"

namespace blender::axismeld {
bool weld_visible(BMVert *v)
{
  if (!v || BM_elem_flag_test(v, BM_ELEM_HIDDEN)) {
    return false;
  }
  BMIter iter;
  BMEdge *edge;
  BM_ITER_ELEM (edge, &iter, v, BM_EDGES_OF_VERT) {
    if (BM_elem_flag_test(edge, BM_ELEM_HIDDEN)) {
      return false;
    }
  }
  BMFace *face;
  BM_ITER_ELEM (face, &iter, v, BM_FACES_OF_VERT) {
    if (BM_elem_flag_test(face, BM_ELEM_HIDDEN)) {
      return false;
    }
  }
  return true;
}

bool weld_vertex_pair(BMVert *source, BMVert *target)
{
  return source && target && source != target &&
         (BM_edge_exists(source, target) || !BM_vert_pair_share_face_check(source, target));
}

/* Collapsing a consecutive run is legal. Separated corners would make weld_verts split a
 * polygon diagonally. Only compare normals for faces that will survive the collapse. */
static bool weld_group_faces(WeldVertexPlan &plan)
{
  BMVert *target = plan.vertices.first();
  const auto member = [target](BMVert *v) {
    return v == target || BM_elem_flag_test(v, BM_ELEM_SELECT);
  };
  Set<BMFace *> visited;
  for (BMVert *v : plan.vertices) {
    BMIter iter;
    BMFace *face;
    BM_ITER_ELEM (face, &iter, v, BM_FACES_OF_VERT) {
      if (!visited.add(face)) {
        continue;
      }
      int runs = 0, remaining = face->len;
      float before[3]{}, after[3]{};
      BMLoop *l = BM_FACE_FIRST_LOOP(face);
      do {
        BMVert *a = l->v, *b = l->next->v;
        const bool in_a = member(a), in_b = member(b);
        add_newell_cross_v3_v3v3(before, a->co, b->co);
        if (in_a && in_b) {
          remaining--;
          continue;
        }
        if (in_a && ++runs > 1) {
          return false;
        }
        const float *ca = in_a ? &plan.destination[0] : a->co;
        const float *cb = in_b ? &plan.destination[0] : b->co;
        if (equals_v3v3(ca, cb)) {
          return false;
        }
        add_newell_cross_v3_v3v3(after, ca, cb);
      } while ((l = l->next) != BM_FACE_FIRST_LOOP(face));
      if (!is_finite_v3(before) || !(len_squared_v3(before) > 0.0f)) {
        return false;
      }
      if (remaining < 3) {
        plan.collapsed_faces++;
      }
      else if (!is_finite_v3(after) || !(dot_v3v3(before, after) > 0.0f)) {
        return false;
      }
    }
  }
  return true;
}

/* This plan lives only for the event. The first element must survive pointmerge. */
bool target_weld(BMesh *bm,
                 Span<WeldVertexSource> sources,
                 BMVert *target,
                 const bool center,
                 WeldVertexPlan &plan)
{
  if (!target || BM_elem_flag_test(target, BM_ELEM_SELECT) || !weld_visible(target) ||
      !is_finite_v3(target->co) || sources.size() != bm->totvertsel || sources.size() < 2)
  {
    return false;
  }
  BM_mesh_elem_table_ensure(bm, BM_VERT);
  plan = {};
  Set<int> checked;
  plan.vertices.reserve(sources.size() + 1);
  plan.vertices.append(target);
  double sum[3] = {target->co[0], target->co[1], target->co[2]};
  for (const WeldVertexSource &saved : sources) {
    if (saved.index < 0 || saved.index >= bm->totvert || !checked.add(saved.index)) {
      return false;
    }
    BMVert *v = BM_vert_at_index(bm, saved.index);
    if (!BM_elem_flag_test(v, BM_ELEM_SELECT) || !equals_v3v3(saved.co, v->co) ||
        !weld_visible(v) || !is_finite_v3(v->co))
    {
      return false;
    }
    plan.vertices.append(v);
    for (int i = 0; i < 3; i++) {
      sum[i] += v->co[i];
    }
  }
  for (int i = 0; i < 3; i++) {
    plan.destination[i] = center ? float(sum[i] / double(plan.vertices.size())) : target->co[i];
  }
  return weld_group_faces(plan);
}

}  // namespace blender::axismeld
