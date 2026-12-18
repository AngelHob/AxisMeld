/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

#include <string>

#include "BLI_map.hh"
#include "BLI_set.hh"
#include "BLI_span.hh"
#include "BLI_string_ref.hh"

namespace blender {
struct bContext;
struct Object;
struct ReportList;

namespace ed::mesh::set_data {

/** Only values survive the removal of the source objects. */
class Join {
  std::string snapshot_;
  Map<std::string, Set<int>> replaced_layers_;

 public:
  bool prepare(bContext *C,
               Span<Object *> objects,
               Span<int> verts,
               Span<int> edges,
               Span<int> faces,
               ReportList *reports);
  /** A user attribute of the same name on a different source still participates. */
  const Set<int> *replaced_sources(const StringRef name) const
  {
    return replaced_layers_.lookup_ptr_as(name);
  }
  void finish(bContext *C, Object *active, ReportList *reports);
};

}  // namespace ed::mesh::set_data
}  // namespace blender
