/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

namespace blender {
struct bContext;
struct Curve;
struct Nurb;
}  // namespace blender

namespace blender::ed::transform {

struct TransDataContainer;
struct TransInfo;

/** Optional editing constraint. One instance per interactive curve transform. */
void axismeld_curve_length_begin(bContext *C,
                                 TransInfo &t,
                                 TransDataContainer &tc,
                                 const Curve &cu);
void axismeld_curve_length_update(TransInfo &t, TransDataContainer &tc, Nurb *nu);

}  // namespace blender::ed::transform
