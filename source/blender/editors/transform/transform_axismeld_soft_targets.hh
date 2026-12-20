/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edtransform
 */

#pragma once

#include "BLI_vector.hh"

namespace blender {
struct Object;
struct View3D;
struct bContext;
}  // namespace blender

namespace blender::ed::transform {

/** Original object-mode targets, in view-layer order. Recollect before committing changes. */
Vector<Object *> axismeld_soft_targets(const bContext *C, const View3D *view);

/** For native undoable edit-mesh operators that tag each changed external mesh ID. */
bool axismeld_global_undo_ready(const bContext *C);

}  // namespace blender::ed::transform
