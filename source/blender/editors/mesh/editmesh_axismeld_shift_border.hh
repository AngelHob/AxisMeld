/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edmesh
 */

#pragma once

namespace blender {
struct BMesh;

/** Check the selected boundary chains and derive a local length tolerance. */
bool axismeld_shift_border_prepare(BMesh *bm, float &r_tolerance);

/** Compare an edge-only region extrusion with its pre-extrusion edit-mesh backup. */
bool axismeld_shift_border_valid(BMesh *bm, BMesh *before, float tolerance, bool transformed);

}  // namespace blender
