/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edmesh
 */

#pragma once

#include "BLI_vector.hh"

namespace blender {
struct BMesh;
struct BMEdge;
struct BMVert;

struct AxisMeldWeldPair {
  BMVert *source;
  BMVert *target;
};

/** Ordered by the source face winding, with no repeated closing pair. Empty on failure. */
bool axismeld_weld_path(BMesh *bm,
                        BMEdge *source,
                        BMEdge *target,
                        bool center,
                        Vector<AxisMeldWeldPair> &r_pairs);

}  // namespace blender
