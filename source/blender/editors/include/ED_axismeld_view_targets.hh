/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

#include <cstdint>
#include <memory>
#include <string>

#include "BLI_set.hh"

namespace blender {

struct Object;
struct Scene;
struct View3D;
struct ViewLayer;
struct bContext;

/** Published as const. No borrowed scene data, layer is an identity cookie only. */
struct AxisMeldViewTargets {
  Set<unsigned int> hidden;
  uint64_t revision = 0;
  uint64_t generation = 0;
  unsigned int scene_uid = 0;
  uintptr_t layer = 0;
  std::string layer_name;
  int mask = 0;
};

using AxisMeldViewTargetsPtr = std::shared_ptr<const AxisMeldViewTargets>;

/** Main thread with original scene/layer. Draw callers gate workspace, mode and shading.
 * Keep the result alive for as long as parallel readers or off-screen copies use it. */
AxisMeldViewTargetsPtr ED_view3d_axismeld_targets(const View3D *view,
                                                 const Scene *scene,
                                                 const ViewLayer *layer,
                                                 bool playblast = false);

/** Immutable direct mesh IDs for the interactive Solid material-color preview. */
std::shared_ptr<const Set<unsigned int>> ED_view3d_axismeld_object_colors(const View3D *view,
                                                                        const Scene *scene);

bool ED_view3d_axismeld_target_hidden(const bContext *C, const Object *object);
bool ED_view3d_axismeld_set_targets(bContext *C,
                                    View3D *view,
                                    int mask,
                                    const char *ik,
                                    const char *bones,
                                    const char *textures,
                                    bool playblast);
void ED_view3d_axismeld_targets_invalidate();

}  // namespace blender
