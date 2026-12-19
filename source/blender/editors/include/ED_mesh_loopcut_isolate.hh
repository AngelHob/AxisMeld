/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

#include "BLI_math_constants.hh"
#include "BLI_math_vector_types.hh"
#include "BLI_span.hh"
#include "BLI_vector.hh"

namespace blender {
struct ARegion;
struct Object;
struct bContext;
struct wmEvent;
struct BMEdge;
struct BMFace;
struct BMLoop;
struct BMVert;
struct BMesh;
struct EditMesh_PreSelEdgeRing;
namespace ed::mesh::isolate {
struct Mask;

namespace loopcut {

struct Placement {
  /* Zero keeps the native loop-and-slide macro. */
  int mode = 0;
  int cuts = 1;
  bool flipped = false;
  float flow = 0.0f;
  bool auto_complete = true;
  bool offset = false;
  float offset_factor = 0.5f;
  bool set_smoothing = false;
  float smoothing_angle = DEG2RADF(180.0f);
};
Placement placement_settings(const bContext *C, const wmEvent *event = nullptr);
bool placement_factor(const ARegion *region,
                      const Object *ob,
                      BMEdge *seed,
                      Span<float3> vert_positions,
                      const int mval[2],
                      float &factor);
bool placement_supports_flow(const Object *ob, int session, Span<float3> vert_positions);

/** Ephemeral. All elements belong to the current, unmodified edit mesh. */
struct Ring {
  Vector<BMEdge *> edges;
  Vector<BMFace *> boundary_only_faces;
  Vector<BMLoop *> pairs;
  /** Single cut from each edge's v1 to v2, in edges order. Empty means midpoint. */
  Vector<float> factors;

  /** Cached by the pointer overload of gather for the lifetime of this unmodified strip. */
  BMEdge *seed = nullptr;
  Vector<bool> reversed;
  Vector<int2> pair_indices;

  /** Only valid across one immediate single-cut subdivision, without other mesh edits.
   * After splitting, never dereference the original loops or faces. */
  struct Endpoints {
    BMVert *first;
    BMVert *second;
  };
  int original_vert_count = 0;
  Vector<Endpoints> endpoints;
  Vector<float3> fitted;
};

enum class Result { Ready, Invalid };
Result gather(BMesh *bm, BMEdge *seed, const Mask &mask, Ring &ring);

/** Gather an orientable quad strip for positioning. Null mask admits all visible geometry. */
Result gather(BMesh *bm, BMEdge *seed, const Mask *mask, Ring &ring);
/** Ordered path in one unchanged edit mesh. Interior nulls separate independent segments.
 * Output indices address the compact Ring::edges array, never the null-separated input. */
Result partial(BMesh *bm, Span<BMEdge *> path, const Mask *mask, Ring &ring);
/** Factor on seed from v1 to v2. Flip switches distance origin only in equal-distance mode. */
Result position(BMEdge *seed, float factor, bool equal, bool flipped, Ring &ring);

/** Shared uncut-mesh calculations. The base is the actual linear hit at t along v1 to v2. */
bool flow_point(BMEdge *edge, float t, const float3 &base, float strength, float3 &result);
bool flow_quad(BMLoop *loop, const float3 &p, const float3 &q);
/** False leaves an ordinary linear cut. Fit before subdivision and apply immediately after. */
bool fit_flow(Ring &ring, float strength);
bool apply_flow(BMesh *bm, const Ring &ring);

/** Only pass new cut edges. Measures the final local face geometry, not cached normals. */
void set_cut_smoothing(Span<BMEdge *> edges, float angle);

/** One positioned cut or multiple uniform cuts. Optional coordinates indexed by BMVert. */
Result preview_position(EditMesh_PreSelEdgeRing *psel,
                        BMesh *bm,
                        const Ring &ring,
                        int cuts,
                        Span<float3> vert_positions);

Result preview(EditMesh_PreSelEdgeRing *psel, BMesh *bm, BMEdge *seed, const Mask &mask, int cuts);

}  // namespace loopcut
}  // namespace ed::mesh::isolate
}  // namespace blender
