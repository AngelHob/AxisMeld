/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

#include <cstdint>
#include <memory>

#include "BLI_bit_vector.hh"
#include "BLI_span.hh"

namespace blender {
struct BMesh;
struct BMWalkFilter;
struct Depsgraph;
struct Object;
struct UndoStep;
struct View3D;
struct bContext;
}  // namespace blender

namespace blender::ed::mesh::isolate {

enum class Status : uint8_t { Success, Empty, UnsafeMapping, MixedMode };

/**
 * Local, zero-based BM iteration order, as after BM_mesh_elem_index_ensure with no offset.
 * Dirty element headers must not be used as indices. Invalidate on reorder or topology change.
 * No mapping to evaluated geometry is implied. All arrays are empty unless Status::Success.
 */
struct Mask {
  BitVector<> faces;
  BitVector<> edges;
  BitVector<> verts;
};

/** Borrow the mask for one loop walk. The caller ensures current face and edge indices. */
BMWalkFilter walk_filter(const Mask *mask);

/** Use one ToolSettings.selectmode bit (SCE_SELECT_*), not a BM element type. */
[[nodiscard]] Status from_selection(const BMesh &bm, int select_mode, Mask &r_mask);

/** Face ordinals must come from this same, unchanged BMesh. Duplicates are harmless. */
[[nodiscard]] Status from_faces(const BMesh &bm, Span<int> faces, Mask &r_mask);

/** The session belongs to one editor, never to an object, mesh, scene, or plugin. */
struct Session;
Session *session_get(const View3D *view);
/** Fast rejection of discarded tool previews. Does not validate a new geometry change. */
int active_session(const View3D *view);

/** A single edit-mode whole-object duplicate leaves the edited mesh untouched. */
void mark_duplicate_step(UndoStep *step, bool direct);
/** Zero for an unrelated step, one for scope only, unique serial for a direct duplicate. */
uint64_t duplicate_step_id(const UndoStep *step);
struct DuplicateScope;
std::shared_ptr<DuplicateScope> capture_duplicate_scope(const bContext *C,
                                                         uint64_t step,
                                                         bool redo);
void restore_duplicate_scope(bContext *C, const DuplicateScope &scope);
/** Only for matching the same panel across a duplicate undo that released localvd. */
int retained_component_session(const View3D *view);
bool consume_duplicate_restore(View3D *view);

struct Counts {
  int visible_faces = 0;
  int total_faces = 0;
  int outside_verts = 0;
  int outside_edges = 0;
  int outside_faces = 0;
};

/** Last validated scope for the viewport label. Query current_mask before use outside drawing. */
const Counts *counts(const View3D *view);
bool window_enabled(const bContext *C);
/** Fast eligibility test for both menu and native operator. No allocation or scene scan. */
bool supported(const bContext *C, const View3D *view);
void session_set(View3D *view, std::shared_ptr<Session> session);
void begin(const bContext *C, const Depsgraph *depsgraph);
/** Resolve all members before allocating a local view or replacing an existing mask. */
std::shared_ptr<Session> prepare(const bContext *C,
                                 const Depsgraph *depsgraph,
                                 Span<int> faces = {});
bool restore_faces(bContext *C, View3D *view, Span<int> faces);
const Mask *current_mask(const bContext *C, const View3D *view);
const Mask *visible_mask(const View3D *view, const Object *object, const BMesh *bm);
const Mask *drawing_mask(const View3D *view, const Object *object, const Depsgraph *depsgraph);
int selection_cache_key(const View3D *view, const Depsgraph *depsgraph);

}  // namespace blender::ed::mesh::isolate
