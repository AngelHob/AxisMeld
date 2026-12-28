/* SPDX-FileCopyrightText: 2026 AxisMeld contributors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup wm
 *
 * Import a portable profile once. Never write into the installation or a separately
 * installed Blender. Both profiles continue to use the normal Blender CONFIG APIs.
 */

#include <cstdio>

#include "BLI_fileops.hh"
#include "BLI_path_utils.hh"
#include "BLI_string.hh"
#include "BLI_system.hh"
#include BLI_SYSTEM_PID_H

#include "BKE_appdir.hh"
#include "BKE_axismeld_profiles.hh"
#include "BKE_blender.hh"
#include "BKE_blendfile.hh"

#include "DNA_userdef_types.h"

#include "MEM_guardedalloc.h"

#include "wm_files.hh"

namespace blender {
namespace {

constexpr const char *profile_marker = ".axismeld-profile";

bool is_link(const char *path)
{
  return BLI_file_attributes(path) &
         (FILE_ATTR_ALIAS | FILE_ATTR_SYMLINK | FILE_ATTR_JUNCTION_POINT | FILE_ATTR_MOUNT_POINT);
}

bool import_file(const char *from, const char *to, const char *name)
{
  char src[FILE_MAX], dst[FILE_MAX], stage[FILE_MAX];
  BLI_path_join(src, FILE_MAX, from, name);
  BLI_path_join(dst, FILE_MAX, to, name);
  if (BLI_exists(dst) || !BLI_exists(src)) {
    return true;
  }
  if (!BLI_is_file(src) || is_link(src)) {
    fprintf(stderr, "AxisMeld: skipping linked or non-file profile entry '%s'\n", src);
    return true;
  }
  SNPRINTF(stage, "%s.migrating-%d", dst, int(getpid()));
  if (BLI_exists(stage) || !BLI_file_ensure_parent_dir_exists(dst)) {
    return false;
  }
  /* A second process may finish the import while the copy is running. Never replace it. */
  if (BLI_copy(src, stage) == 0 && BLI_file_size(src) == BLI_file_size(stage) &&
      BLI_rename(stage, dst) == 0)
  {
    return true;
  }
  if (BLI_exists(stage) && BLI_delete(stage, false, false) != 0) {
    fprintf(stderr, "AxisMeld: cannot remove incomplete copy '%s'\n", stage);
  }
  return BLI_is_file(dst);
}

bool import_preferences(const char *from, const char *to)
{
  if (!from[0] || !BLI_is_dir(from) || is_link(from) || BLI_path_cmp_normalized(from, to) == 0) {
    return true;
  }
  return import_file(from, to, BLENDER_USERPREF_FILE) &&
         import_file(from, to, BLENDER_STARTUP_FILE) &&
         import_file(from, to, BLENDER_RECENTS_FILE) &&
         import_file(from, to, BLENDER_HISTORY_FILE) &&
         import_file(from, to, BLENDER_RECENT_SEARCHES_FILE);
}

bool import_axis(const axismeld::ProfilePaths &paths)
{
  if (!paths.legacy[0] || !BLI_is_dir(paths.legacy) || is_link(paths.legacy) ||
      BLI_path_cmp_normalized(paths.legacy, paths.axis) == 0)
  {
    return true;
  }
  if (!paths.native && !import_preferences(paths.legacy, paths.axis)) {
    return false;
  }
  char from[FILE_MAX], to[FILE_MAX];
  BLI_path_join(from, FILE_MAX, paths.legacy, "axismeld");
  BLI_path_join(to, FILE_MAX, paths.axis, "axismeld");
  if (!BLI_is_dir(from) || is_link(from)) {
    return true;
  }
  if (BLI_exists(to) && is_link(to)) {
    return false;
  }
  for (const char *name : {"studio.json",
                           "user.json",
                           "hotbox_studio.json",
                           "hotbox_user.json",
                           "shelf-view.json",
                           "shelves.json",
                           "workspaces.json",
                           "workspaces.json.bak",
                           "channel_types.json",
                           "viewport_presets.json"})
  {
    if (!import_file(from, to, name)) {
      return false;
    }
  }
  return true;
}

bool previous_native_mode(const char *folder)
{
  char path[FILE_MAX];
  BLI_path_join(path, FILE_MAX, folder, BLENDER_USERPREF_FILE);
  if (!BLI_is_file(path) || is_link(path)) {
    return false;
  }
  UserDef *previous = BKE_blendfile_userdef_read(path, nullptr);
  if (!previous) {
    fprintf(stderr, "AxisMeld: unreadable previous preferences '%s'\n", path);
    return false;
  }
  const bool native = previous->flag & USER_AXISMELD_BLENDER_UI;
  BKE_blender_userdef_data_free(previous, false);
  MEM_delete(previous);
  return native;
}

}  // namespace

bool wm_axismeld_profile_remember(const bool initial)
{
  const axismeld::ProfilePaths *paths = axismeld::profile_paths();
  if (!paths) {
    return false;
  }
  char marker[FILE_MAX], stage[FILE_MAX];
  BLI_path_join(marker, FILE_MAX, paths->axis, profile_marker);
  SNPRINTF(stage, "%s.tmp-%d", marker, int(getpid()));
  if (BLI_exists(stage) || !BLI_file_ensure_parent_dir_exists(marker)) {
    return false;
  }
  FILE *fp = BLI_fopen(stage, "wb");
  if (!fp) {
    return false;
  }
  const bool written = fputc(paths->native ? 'B' : 'A', fp) != EOF;
  if (fclose(fp) == 0 && written &&
      (initial ? BLI_rename(stage, marker) : BLI_rename_overwrite(stage, marker)) == 0)
  {
    return true;
  }
  if (BLI_delete(stage, false, false) != 0) {
    fprintf(stderr, "AxisMeld: cannot remove incomplete marker '%s'\n", stage);
  }
  return false;
}

void wm_axismeld_profiles_init()
{
  axismeld::ProfilePaths *paths = axismeld::init_profile_paths();
  if (!paths) {
    return;
  }
  char marker[FILE_MAX];
  BLI_path_join(marker, FILE_MAX, paths->axis, profile_marker);
  if (BLI_exists(marker)) {
    if (FILE *fp = BLI_fopen(marker, "rb")) {
      const int mode = fgetc(fp);
      fclose(fp);
      if (mode == 'A' || mode == 'B') {
        paths->native = mode == 'B';
        return;
      }
    }
    fprintf(stderr, "AxisMeld: invalid interface marker '%s', using AxisMeld\n", marker);
    return;
  }

  /* Classify a legacy preference file before copying it. A portable profile that
   * already selected Blender must not seed AxisMeld's keymap with Blender edits. */
  char userpref[FILE_MAX];
  BLI_path_join(userpref, FILE_MAX, paths->axis, BLENDER_USERPREF_FILE);
  const char *previous = BLI_exists(userpref) ? paths->axis : paths->legacy;
  paths->native = previous[0] && BLI_is_dir(previous) && !is_link(previous) &&
                  previous_native_mode(previous);
  if (!import_axis(*paths)) {
    fprintf(stderr, "AxisMeld: profile migration incomplete, retrying next launch\n");
    return;
  }

  if (!import_preferences(paths->native ? previous : paths->personal, paths->blender) ||
      !wm_axismeld_profile_remember(true))
  {
    fprintf(stderr, "AxisMeld: could not finish profile initialization in '%s'\n", paths->axis);
  }
}

}  // namespace blender
