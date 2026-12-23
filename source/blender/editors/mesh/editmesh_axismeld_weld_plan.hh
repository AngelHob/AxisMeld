/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

#include "BLI_math_vector_types.hh"
#include "BLI_vector.hh"

namespace blender {
struct BMVert;
struct BMesh;

namespace axismeld {
struct WeldVertexSource {
  int index;
  float3 co;
};

struct WeldVertexPlan {
  Vector<BMVert *> vertices;
  float3 destination;
  int collapsed_faces = 0;
};

bool weld_visible(BMVert *v);
bool weld_vertex_pair(BMVert *source, BMVert *target);
/** Build a plan for the current event only. Discard it on failure or after any topology change. */
bool target_weld(
    BMesh *bm, Span<WeldVertexSource> sources, BMVert *target, bool center, WeldVertexPlan &plan);
}  // namespace axismeld
}  // namespace blender
