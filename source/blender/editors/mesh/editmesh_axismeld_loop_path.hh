/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

#include "ED_mesh_loopcut_isolate.hh"

namespace blender::ed::mesh::isolate::loopcut {

/** Extend the last segment by a unique shortest opposite-edge run or one explicit corner.
 * The input remains unchanged on failure. */
bool extend_path(BMesh *bm, BMEdge *target, const Mask *mask, Vector<BMEdge *> &path);

}  // namespace blender::ed::mesh::isolate::loopcut
