/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

#include <cstdint>

namespace blender::axismeld_crash {

/* Page-file backed, one writer on the UI thread. The observer reads only after
 * process termination. Keep the layout in sync with axismeld/crash_report.py. */
struct Journal {
  uint32_t magic;
  uint32_t fault;
  uint32_t online;
  uint32_t count;
  uint32_t operations[64];
};

inline volatile Journal *journal = nullptr;

inline void note(const char *idname, const bool online)
{
  if (!journal || !idname) {
    return;
  }
  /* No operator properties, key events or strings cross the process boundary.
   * Only hashes that match a built-in allowlist are decoded by the observer. */
  uint32_t hash = 2166136261u;
  for (const char *p = idname; *p; ++p) {
    hash = (hash ^ uint32_t(uint8_t(*p))) * 16777619u;
  }
  journal->online = online;
  const uint32_t count = journal->count;
  journal->operations[count % 64] = hash;
  journal->count = count + 1;
}

}  // namespace blender::axismeld_crash
