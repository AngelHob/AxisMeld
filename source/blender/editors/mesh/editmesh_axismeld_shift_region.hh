/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edmesh
 */

#pragma once

#include "BLI_map.hh"
#include "BLI_math_vector_types.hh"
#include "BLI_set.hh"

namespace blender {
struct BMesh;
struct BMFace;
struct BMVert;

/** Keys identify the freshly extruded cap. Only dereference elements obtained from the live mesh. */
struct AxisMeldShiftRegion {
  int faces = 0, edges = 0, verts = 0, boundary = 0;
  float eps = 0.0f;
  bool removed = false;
  Map<const BMVert *, float3> starts;
  Map<const BMFace *, float3> normals;
  Set<const BMFace *> sides;
};

bool axismeld_shift_region_prepare(BMesh *bm, AxisMeldShiftRegion &region);
bool axismeld_shift_region_capture(BMesh *bm, const BMesh *before, AxisMeldShiftRegion &region);
bool axismeld_shift_region_valid(BMesh *bm, const AxisMeldShiftRegion &region, bool allow_inset);
}  // namespace blender
