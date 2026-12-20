/* SPDX-FileCopyrightText: 2026 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup spview3d
 */

#pragma once

#include "BLI_math_vector_types.hh"
#include "BLI_span.hh"

#include "ED_select_utils.hh"

namespace blender {

struct ViewContext;
namespace ed::uv {
class UVSyncSelectFromMesh;
}

/** Query once across edit objects before changing the selection. In depth mode the caller
 * must already have initialized the selection buffer context with the same select mode. */
bool axismeld_drag_seed_selected(const ViewContext &vc,
                                 int2 start,
                                 int radius,
                                 short select_mode,
                                 bool use_zbuf,
                                 bool visible_only);

/** Open stroke in region pixels, on one edit object. The caller handles SET pre-deselection,
 * projection matrices, BMesh mode, flushing, UV apply and notifications. */
bool axismeld_drag_select_through(const ViewContext *vc,
                                  Span<int2> points,
                                  int radius,
                                  short select_mode,
                                  eSelectOp sel_op,
                                  ed::uv::UVSyncSelectFromMesh *uv_selctx);

}  // namespace blender
