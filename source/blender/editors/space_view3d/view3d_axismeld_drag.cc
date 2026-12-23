/* SPDX-FileCopyrightText: 2026 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup spview3d
 */

#include <algorithm>

#include "MEM_guardedalloc.h"

#include "DNA_layer_types.h"
#include "DNA_object_types.h"
#include "DNA_screen_types.h"

#include "BLI_array.hh"
#include "BLI_math_geom_c.hh"
#include "BLI_math_vector.hh"
#include "BLI_math_vector_c.hh"
#include "BLI_vector.hh"

#include "BKE_editmesh.hh"
#include "BKE_layer.hh"

#include "DRW_select_buffer.hh"

#include "ED_uvedit.hh"
#include "ED_view3d.hh"

#include "view3d_axismeld_drag.hh"

namespace blender {
namespace {

/* Keep neighboring segments together. A miss skips a whole subtree in the flat array,
 * without allocating traversal storage for each projected component. */
class DragStroke {
  struct Node {
    float2 low, high;
    int64_t first, count, end;
  };

  Vector<float2> points_;
  Vector<Node> nodes_;
  float radius_;
  bool filled_;

  void build(const int64_t first, const int64_t count)
  {
    const int64_t index = nodes_.size();
    Node node{};
    nodes_.append(node);
    if (count <= 8) {
      node.first = first;
      node.count = count;
      node.low = node.high = points_[first];
      for (int64_t i = first + 1; i <= first + count; i++) {
        node.low = math::min(node.low, points_[i]);
        node.high = math::max(node.high, points_[i]);
      }
      node.low -= float2(radius_);
      node.high += float2(radius_);
    }
    else {
      const int64_t left_count = count / 2;
      build(first, left_count);
      const int64_t right = nodes_.size();
      build(first + left_count, count - left_count);
      node.low = math::min(nodes_[index + 1].low, nodes_[right].low);
      node.high = math::max(nodes_[index + 1].high, nodes_[right].high);
    }
    node.end = nodes_.size();
    nodes_[index] = node;
  }

  static bool crosses_ray(const float2 &a, const float2 &b, const float2 &p)
  {
    return (a.y > p.y) != (b.y > p.y) &&
           p.x < a.x + (b.x - a.x) * ((p.y - a.y) / (b.y - a.y));
  }

  /* Horizontal ray parity for a concave lasso. Reuse the stroke tree to skip
   * segments that cannot meet the ray. Boundary contact is tested separately. */
  bool contains(const float2 &p) const
  {
    bool inside = false;
    for (int64_t n = 0; n < nodes_.size();) {
      const Node &node = nodes_[n];
      if (p.x > node.high.x || p.y < node.low.y || p.y > node.high.y) {
        n = node.end;
        continue;
      }
      n++;
      for (int64_t i = node.first; i < node.first + node.count; i++) {
        const float2 &a = points_[i];
        const float2 &b = points_[i + 1];
        if (crosses_ray(a, b, p)) {
          inside = !inside;
        }
      }
    }
    return inside;
  }

 public:
  DragStroke(const Span<int2> points, const float radius, const bool filled)
      : radius_(radius), filled_(filled)
  {
    points_.reserve(points.size() + 1);
    for (const int2 &point : points) {
      points_.append(float2(point));
    }
    if (points_.size() == 1 || (filled_ && points_.first() != points_.last())) {
      points_.append(float2(points.first()));
    }
    build(0, points_.size() - 1);
  }

  bool hits(const float2 &a, const float2 &b) const
  {
    const float2 low = math::min(a, b);
    const float2 high = math::max(a, b);
    if (high.x < nodes_.first().low.x || low.x > nodes_.first().high.x ||
        high.y < nodes_.first().low.y || low.y > nodes_.first().high.y)
    {
      return false;
    }
    if (filled_ && contains(a)) {
      return true;
    }
    const float limit = radius_ * radius_;
    const bool point = a == b;
    for (int64_t n = 0; n < nodes_.size();) {
      const Node &node = nodes_[n];
      if (high.x < node.low.x || low.x > node.high.x || high.y < node.low.y ||
          low.y > node.high.y)
      {
        n = node.end;
        continue;
      }
      n++;
      for (int64_t i = node.first; i < node.first + node.count; i++) {
        const float2 &p = points_[i];
        const float2 &q = points_[i + 1];
        if (dist_squared_to_line_segment_v2(a, p, q) <= limit) {
          return true;
        }
        if (!point && (isect_seg_seg_v2(a, b, p, q) > 0 ||
                       dist_squared_to_line_segment_v2(b, p, q) <= limit ||
                       dist_squared_to_line_segment_v2(p, a, b) <= limit ||
                       dist_squared_to_line_segment_v2(q, a, b) <= limit))
        {
          return true;
        }
      }
    }
    return false;
  }

  /* Either a clipped triangle edge meets the region or the entire region
   * sits inside the polygon. A side-on face may project to a single line. */
  bool hits_face(const Span<float2> points) const
  {
    const float2 &p = points_.first();
    bool inside = false;
    float2 a = points.last();
    for (const float2 &b : points) {
      if (hits(a, b)) {
        return true;
      }
      if (crosses_ray(a, b, p)) {
        inside = !inside;
      }
      a = b;
    }
    return inside;
  }
};

/* Evaluated cages can map several screen segments to one edit edge. Apply XOR only once,
 * and never deselect an unprojected/hidden element for intersection. */
struct DragHits {
  enum State : uint8_t { Unseen, Outside, Inside };
  const DragStroke &stroke;
  Array<State> states;

  DragHits(const DragStroke &stroke, const int size) : stroke(stroke), states(size, Unseen) {}

  void record(const int index, const float a[2], const float b[2])
  {
    if (states[index] != Inside) {
      states[index] = stroke.hits(float2(a), float2(b)) ? Inside : Outside;
    }
  }

  template<typename Lookup, typename Write>
  bool apply(const eSelectOp op, Lookup lookup, Write write) const
  {
    bool changed = false;
    for (const int64_t i : states.index_range()) {
      if (states[i] == Unseen || (states[i] == Outside && !SEL_OP_USE_OUTSIDE(op))) {
        continue;
      }
      auto *elem = lookup(int(i));
      const bool selected = BM_elem_flag_test(elem, BM_ELEM_SELECT);
      const int action = ED_select_op_action_deselected(op, selected, states[i] == Inside);
      if (action != -1 && bool(action) != selected) {
        write(elem, bool(action));
        changed = true;
      }
    }
    return changed;
  }
};

/* One start cap, in the same integer region coordinates as the stroke bitmap. The caller
 * initialized the SelectID context and reuses it for the complete stroke. */
static bool drag_seed_depth(const ViewContext &vc,
                            const int2 start,
                            const int radius,
                            const short select_mode,
                            const bool visible_only)
{
  const int64_t r = std::max(1, radius);
  const rcti rect = {int(std::max<int64_t>(0, start.x - r)),
                     int(std::min<int64_t>(vc.region->winx, start.x + r + 1)),
                     int(std::max<int64_t>(0, start.y - r)),
                     int(std::min<int64_t>(vc.region->winy, start.y + r + 1))};
  if (rect.xmin >= rect.xmax || rect.ymin >= rect.ymax) {
    return false;
  }
  const uint *pixels = DRW_select_buffer_read(
      vc.depsgraph, vc.region, vc.v3d, &rect, nullptr, visible_only);
  if (!pixels) {
    return false;
  }

  int64_t best = r * r + 1;
  uint id = 0;
  const uint *pixel = pixels;
  for (int y = rect.ymin; y < rect.ymax; y++) {
    const int64_t dy = int64_t(y) - start.y;
    for (int x = rect.xmin; x < rect.xmax; x++, pixel++) {
      if (!*pixel) {
        continue;
      }
      const int64_t dx = int64_t(x) - start.x;
      const int64_t distance = dx * dx + dy * dy;
      if (distance < best) {
        best = distance;
        id = *pixel;
      }
    }
  }
  MEM_delete(pixels);

  uint elem, base;
  char type;
  if (!id || !DRW_select_buffer_elem_get(id, elem, base, type) || !(select_mode & type)) {
    return false;
  }
  const Vector<Base *> bases = BKE_view_layer_array_from_bases_in_edit_mode(
      *vc.bmain, vc.scene, vc.view_layer, vc.v3d);
  if (base >= bases.size() || bases[base]->object->type != OB_MESH) {
    return false;
  }
  /* As in the native click picker, find the one winning element without building tables. */
  BMesh *bm = BKE_editmesh_bmesh_get_for_write(bases[base]->object);
  const auto selected = [](const auto *item) {
    return item && !BM_elem_flag_test(item, BM_ELEM_HIDDEN) &&
           BM_elem_flag_test(item, BM_ELEM_SELECT);
  };
  switch (type) {
    case SCE_SELECT_VERTEX:
      return elem < uint(bm->totvert) && selected(BM_vert_at_index_find_or_table(bm, int(elem)));
    case SCE_SELECT_EDGE:
      return elem < uint(bm->totedge) && selected(BM_edge_at_index_find_or_table(bm, int(elem)));
    case SCE_SELECT_FACE:
      return elem < uint(bm->totface) && selected(BM_face_at_index_find_or_table(bm, int(elem)));
  }
  return false;
}

struct DragSeed {
  float2 start;
  float limit;
  bool found = false;
  bool selected = false;

  template<typename T> void consider(const T *item, const float distance_squared)
  {
    if (distance_squared < limit || (!found && distance_squared == limit)) {
      found = true;
      limit = distance_squared;
      selected = BM_elem_flag_test(item, BM_ELEM_SELECT);
    }
  }
};

}  // namespace

bool axismeld_drag_seed_selected(const ViewContext &vc,
                                 const int2 start,
                                 const int radius,
                                 const short select_mode,
                                 const bool use_zbuf,
                                 const bool visible_only)
{
  if (!vc.obedit || vc.obedit->type != OB_MESH || !vc.region || !vc.rv3d || radius < 0) {
    return false;
  }
  if (use_zbuf) {
    return drag_seed_depth(vc, start, radius, select_mode, visible_only);
  }

  /* Use exactly the through-stroke projections, including clipped and mapped edges. */
  DragSeed seed{float2(start), float(radius) * float(radius)};
  ViewContext local = vc;
  const Vector<Base *> bases = BKE_view_layer_array_from_bases_in_edit_mode(
      *vc.bmain, vc.scene, vc.view_layer, vc.v3d);
  for (Base *base : bases) {
    if (base->object->type != OB_MESH) {
      continue;
    }
    ED_view3d_viewcontext_init_object(&local, base->object);
    ED_view3d_init_mats_rv3d(local.obedit, local.rv3d);
    if (select_mode & SCE_SELECT_VERTEX) {
      mesh_foreachScreenVert(
          &local,
          [](void *data, BMVert *v, const float co[2], int /*index*/) {
            auto &nearest = *static_cast<DragSeed *>(data);
            nearest.consider(v, len_squared_v2v2(nearest.start, co));
          },
          &seed,
          V3D_PROJ_TEST_CLIP_DEFAULT);
    }
    if (select_mode & SCE_SELECT_EDGE) {
      mesh_foreachScreenEdge_clip_bb_segment(
          &local,
          [](void *data, BMEdge *e, const float a[2], const float b[2], int /*index*/) {
            auto &nearest = *static_cast<DragSeed *>(data);
            nearest.consider(e, dist_squared_to_line_segment_v2(nearest.start, a, b));
          },
          &seed,
          V3D_PROJ_TEST_CLIP_NEAR | V3D_PROJ_TEST_CLIP_BB | V3D_PROJ_TEST_CLIP_CONTENT_DEFAULT);
    }
    if (select_mode & SCE_SELECT_FACE) {
      mesh_foreachScreenFace(
          &local,
          [](void *data, BMFace *f, const float co[2], int /*index*/) {
            auto &nearest = *static_cast<DragSeed *>(data);
            nearest.consider(f, len_squared_v2v2(nearest.start, co));
          },
          &seed,
          V3D_PROJ_TEST_CLIP_DEFAULT);
    }
    if (seed.found && seed.limit == 0.0f) {
      break;
    }
  }
  ED_view3d_init_mats_rv3d(vc.obedit, vc.rv3d);
  return seed.selected;
}

bool axismeld_mesh_select_through(const ViewContext *vc,
                                  const AxisMeldGestureShape shape,
                                  const Span<int2> points,
                                  const float radius,
                                  const short select_mode,
                                  const eSelectOp sel_op,
                                  ed::uv::UVSyncSelectFromMesh *uv_selctx)
{
  if (points.is_empty() || radius < 0 || !vc->obedit || !vc->em) {
    return false;
  }
  BMesh *bm = BKE_editmesh_bmesh_get_for_write(vc->obedit);
  const DragStroke stroke(points, radius, shape == AxisMeldGestureShape::Polygon);
  bool changed = false;

  if (select_mode & SCE_SELECT_VERTEX) {
    DragHits hits(stroke, bm->totvert);
    mesh_foreachScreenVert(
        vc,
        [](void *data, BMVert *, const float co[2], int index) {
          static_cast<DragHits *>(data)->record(index, co, co);
        },
        &hits,
        V3D_PROJ_TEST_CLIP_DEFAULT);
    changed |= hits.apply(
        sel_op,
        [&](int i) { return BM_vert_at_index(bm, i); },
        [&](BMVert *v, bool select) {
          BM_vert_select_set(bm, v, select);
          if (uv_selctx) {
            uv_selctx->vert_select_set(v, select);
          }
        });
  }
  if (select_mode & SCE_SELECT_EDGE) {
    DragHits hits(stroke, bm->totedge);
    mesh_foreachScreenEdge_clip_bb_segment(
        vc,
        [](void *data, BMEdge *, const float a[2], const float b[2], int index) {
          static_cast<DragHits *>(data)->record(index, a, b);
        },
        &hits,
        V3D_PROJ_TEST_CLIP_NEAR | V3D_PROJ_TEST_CLIP_BB | V3D_PROJ_TEST_CLIP_CONTENT_DEFAULT);
    changed |= hits.apply(
        sel_op,
        [&](int i) { return BM_edge_at_index(bm, i); },
        [&](BMEdge *e, bool select) {
          BM_edge_select_set(bm, e, select);
          if (uv_selctx) {
            uv_selctx->edge_select_set(e, select);
          }
        });
  }
  if (select_mode & SCE_SELECT_FACE) {
    DragHits hits(stroke, bm->totface);
    if (shape == AxisMeldGestureShape::OpenStroke) {
      /* Tab's drag seed and its subsequent path both use face centers. */
      mesh_foreachScreenFace(
          vc,
          [](void *data, BMFace *, const float co[2], int index) {
            static_cast<DragHits *>(data)->record(index, co, co);
          },
          &hits,
          V3D_PROJ_TEST_CLIP_DEFAULT);
    }
    else {
      axismeld_foreach_screen_face(*vc, [&](int index, Span<float2> screen) {
        if (hits.states[index] != DragHits::Inside) {
          hits.states[index] = stroke.hits_face(screen) ? DragHits::Inside : DragHits::Outside;
        }
      });
    }
    changed |= hits.apply(
        sel_op,
        [&](int i) { return BM_face_at_index(bm, i); },
        [&](BMFace *f, bool select) {
          BM_face_select_set(bm, f, select);
          if (uv_selctx) {
            uv_selctx->face_select_set(f, select);
          }
        });
  }
  return changed;
}

}  // namespace blender
