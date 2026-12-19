/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

#include "BLI_span.hh"

namespace blender {

struct BMesh;
struct BMEdge;
struct Object;

/**
 * Process the positive side of complete slice paths on an unrestricted edit mesh.
 * Pass only live, actual cut edges of bm, before the ordinary Knife post-update.
 * A false result leaves the cut intact. On success discard old element references.
 */
bool axismeld_slice_side(BMesh *bm,
                         const Object *ob,
                         Span<BMEdge *> cuts,
                         const float world_point[3],
                         const float world_normal[3],
                         bool extract,
                         const float world_offset[3]);

}  // namespace blender
