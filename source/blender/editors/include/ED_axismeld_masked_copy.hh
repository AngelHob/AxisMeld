/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

#include <cstdint>

namespace blender {
struct bContext;
struct Depsgraph;
struct Mesh;
struct Object;
struct View3D;
}  // namespace blender

namespace blender::ed::mesh::isolate {
struct Mask;

/**
 * Only for a successful independent edit-mode DuplicateObjectLink after load, identity cleanup
 * and Base exclusions. Never discover links by name/shape. No mutation of Base, ID or file data.
 * Restoring a new Session drops all links. Redo would need the original duplicate step's UID
 * pairs, revalidated against the same panel lineage and geometry, before registering again.
 */
bool register_masked_copy(const bContext *C, Object *source, Object *copy);

/** Main thread. Fast UID prefilter only, for original or evaluated direct Objects. */
bool copy_candidate(const View3D *view, const Object *object);

/** An explicit native local-view membership assignment supersedes a temporary copy.
 * Return true when the panel needs a redraw even if the native bit was already clear. */
bool forget_masked_copy(const View3D *view, const Object *object);

/**
 * For one synchronous dispatch after drawing_mask has validated the original in this graph.
 * Check ordinary visibility, direct object iteration and supported engine/pass in the caller.
 * Pass the actual evaluated mesh. Null means no exception to native Local View exclusion.
 * A cut invalidating the source mask must never project new face numbers onto old copies.
 * The borrowed result expires at the next state change. Never retain it in an engine cache.
 */
const Mask *copy_mask(const View3D *view,
                      const Object *evaluated,
                      const Mesh *mesh,
                      const Depsgraph *depsgraph,
                      const Mask *source_mask);

/** Read after validation. Combine with active_session(view), not a substitute for it. */
uint64_t copy_revision(const View3D *view);
}  // namespace blender::ed::mesh::isolate
