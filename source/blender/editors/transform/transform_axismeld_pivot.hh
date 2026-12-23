/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

namespace blender {
struct bContext;
struct wmOperator;
struct wmOperatorType;
}  // namespace blender

namespace blender::ed::transform {

/* Only populated during a D-origin translation. No borrowed mesh data. */
struct AxisMeldPivotStart {
  unsigned int scene;
  unsigned int object;
  unsigned int mesh;
  float origin[3];
  float linear[3][3];
  float local[3];
  bool reset;
};

void axismeld_pivot_begin(bContext *C, wmOperator *op, AxisMeldPivotStart &start);
void axismeld_pivot_finish(bContext *C, const AxisMeldPivotStart &start);
void TRANSFORM_OT_axismeld_reset_pivot(wmOperatorType *ot);

}  // namespace blender::ed::transform
