/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edmesh
 */

#pragma once

#include "BLI_math_vector_types.hh"
#include "BLI_span.hh"

namespace blender {

struct AxisMeldWeldLine {
  float3 from, to;
};

/** Local pairs. For a many-to-one center weld, repeat the resolved destination in every pair. */
void axismeld_weld_preview_draw(Span<AxisMeldWeldLine> lines,
                                const float world[4][4],
                                bool show_center);

}  // namespace blender
