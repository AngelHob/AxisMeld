/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

#include "ED_mesh_loopcut_isolate.hh"

namespace blender::ed::mesh::isolate::loopcut {

/** Return the ordered center loop, without a repeated edge at closure. */
Result offset_path(BMesh *bm, BMEdge *seed, const Mask *mask, Vector<BMEdge *> &path);

/** Extend only the final segment. Interior nulls delimit omissions. No mutation on failure. */
bool extend_offset(BMesh *bm, BMEdge *target, const Mask *mask, Vector<BMEdge *> &path);

/** Map each center edge to two transverse pairs, in l, radial_next order.
 * Reversed means v2 is on the center line. Ring::seed is a transverse edge. */
Result offset_strip(BMesh *bm,
                    BMEdge *seed,
                    Span<BMEdge *> path,
                    const Mask *mask,
                    Ring &ring);

}  // namespace blender::ed::mesh::isolate::loopcut
