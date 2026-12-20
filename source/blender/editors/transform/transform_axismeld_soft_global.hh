/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

#include <cstdint>

#include "BLI_function_ref.hh"
#include "BLI_math_vector_types.hh"

namespace blender {
struct bContext;

namespace ed::transform {
struct TransInfo;
struct TransDataContainer;

/** Share the edited selection's KD tree for this call only. */
void axismeld_global_begin(TransInfo *t, FunctionRef<float(const float3 &)> distance);
void axismeld_global_apply(TransInfo *t, FunctionRef<void(TransDataContainer *)> apply);
/** Full active prefix count before sampling. */
int64_t axismeld_global_preview_count(const TransInfo *t);
/** Visit synchronous, borrowed batches. Stride is global across all targets and batches. */
void axismeld_global_foreach_preview(const TransInfo *t,
                                     FunctionRef<void(const TransDataContainer &)> visit,
                                     int64_t stride = 1);
bool axismeld_global_commit(bContext *C, TransInfo *t);
void axismeld_global_free(TransInfo *t);

/** The same function computes factors for native containers and staged vertices. */
void transdata_proportional_factors(TransInfo *t, TransDataContainer *tc);
}  // namespace ed::transform
}  // namespace blender
