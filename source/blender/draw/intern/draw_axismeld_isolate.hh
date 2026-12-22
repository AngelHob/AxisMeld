/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

#include <cstdint>

#include "BLI_span.hh"

namespace blender {
struct DRWContext;
struct Mesh;
struct Object;
namespace gpu {
class Batch;
}
namespace draw {

enum class IsolateElements { Triangles, Edges, Vertices, FaceDots, Loose };

bool axismeld_face_corners_active(const DRWContext &ctx);
int axismeld_isolate_session(const DRWContext &ctx);
uint64_t axismeld_isolate_copy_revision(const DRWContext &ctx);
bool axismeld_isolate_copy_candidate(const DRWContext &ctx, const Object &evaluated);
bool axismeld_isolate_copy_begin(DRWContext &ctx, const Object &evaluated);
void axismeld_isolate_copy_end(DRWContext &ctx);
void axismeld_isolate_begin(DRWContext &ctx);
void axismeld_isolate_finish(DRWContext &ctx);
void axismeld_isolate_release(DRWContext &ctx);

gpu::Batch *axismeld_isolate_batch(Mesh &mesh, gpu::Batch *source, IsolateElements kind);
Span<gpu::Batch *> axismeld_isolate_materials(Mesh &mesh, Span<gpu::Batch *> source);

}  // namespace draw
}  // namespace blender
