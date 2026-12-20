/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

#include "BLI_math_vector_types.hh"
#include "BLI_vector.hh"

namespace blender {

struct bContext;

/** Replace r_lines with pairs of object-local endpoints. No edit-mesh tags or indices are written. */
bool ED_mesh_axismeld_connect_preview(
    const bContext *C, int cuts, float slide, float pinch, Vector<float3> &r_lines);

}  // namespace blender
