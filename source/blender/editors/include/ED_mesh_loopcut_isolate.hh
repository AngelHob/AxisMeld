/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

#include "BLI_vector.hh"

namespace blender {
struct BMEdge;
struct BMFace;
struct BMLoop;
struct BMesh;
struct EditMesh_PreSelEdgeRing;
namespace ed::mesh::isolate {
struct Mask;

namespace loopcut {

/** Ephemeral. All elements belong to the current, unmodified edit mesh. */
struct Ring {
  Vector<BMEdge *> edges;
  Vector<BMFace *> boundary_only_faces;
  Vector<BMLoop *> pairs;
};

enum class Result { Ready, Invalid };
Result gather(BMesh *bm, BMEdge *seed, const Mask &mask, Ring &ring);
Result preview(EditMesh_PreSelEdgeRing *psel, BMesh *bm, BMEdge *seed, const Mask &mask, int cuts);

}  // namespace loopcut
}  // namespace ed::mesh::isolate
}  // namespace blender
