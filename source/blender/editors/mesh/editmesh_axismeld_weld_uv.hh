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
struct BMesh;
struct BMVert;

struct AxisMeldWeldMove {
  BMVert *vertex;
  float3 destination;
};

/**
 * Before changing positions or topology, supply each moving vertex of bm once.
 * Failure leaves UVs unchanged. The caller owns rollback if a later weld fails.
 */
bool axismeld_weld_preserve_uv(BMesh *bm, Span<AxisMeldWeldMove> moves);

}  // namespace blender
