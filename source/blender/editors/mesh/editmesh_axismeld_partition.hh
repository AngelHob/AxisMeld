/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

#include <memory>

#include "BLI_span.hh"

namespace blender {
struct BMVert;
struct BMEdge;
struct BMFace;
struct BMesh;
struct Object;
struct bContext;
struct ReportList;

namespace ed::mesh::set_data {

/** Synchronous companion to Separate. Never retain an element beyond the operation. */
class Partition {
  struct Data;
  std::unique_ptr<Data> data_;

 public:
  Partition(bContext *C, Object *source, BMesh *bm);
  ~Partition();
  void copy_tagged(BMesh *source, BMesh *dest, Object *piece);
  void copied_arrays(Object *piece,
                     Span<BMVert *> verts,
                     Span<BMEdge *> edges,
                     Span<BMFace *> faces);
  void finish(bContext *C, BMesh *remaining, ReportList *reports);
};

}  // namespace ed::mesh::set_data
}  // namespace blender
