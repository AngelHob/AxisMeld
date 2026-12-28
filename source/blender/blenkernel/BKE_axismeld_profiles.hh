/* SPDX-FileCopyrightText: 2026 AxisMeld contributors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

#include "BLI_path_utils.hh"

namespace blender::axismeld {

/** Only BLENDER_USER_CONFIG is routed. Script and extension search paths stay Blender-owned. */
struct ProfilePaths {
  char axis[FILE_MAX]{};
  char blender[FILE_MAX]{};
  char legacy[FILE_MAX]{};
  char personal[FILE_MAX]{};
  bool native = false;

  const char *active() const
  {
    return native ? blender : axis;
  }
};

/** Null until normal startup. Factory diagnostics keep their original resource lookup. */
ProfilePaths *profile_paths();
ProfilePaths *init_profile_paths();

}  // namespace blender::axismeld
