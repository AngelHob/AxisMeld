/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

#include "ED_mesh_loopcut_isolate.hh"

namespace blender::ed::mesh::isolate::loopcut {

/** Region-local mouse coordinates. Non-empty cage coordinates require current BMVert indices. */
bool offset_factor(const ARegion *region,
                   const Object *ob,
                   BMEdge *center,
                   const Ring &ring,
                   Span<float3> vert_positions,
                   const int press_mval[2],
                   const int mval[2],
                   float &factor);

/** Convert the outward fraction to per-edge factors in the native v1-to-v2 order. */
bool offset_position(Ring &ring, float factor, bool equal);

}  // namespace blender::ed::mesh::isolate::loopcut
