/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */
#pragma once

#include "BLI_string.hh"
#include "BLI_utildefines.hh"
#include "DNA_userdef_types.h"
#include "DNA_windowmanager_types.h"
#include "RNA_access.hh"
#include "WM_tool_handoff.hh"
#include "WM_types.hh"

namespace blender::ed {

/** Only called from an eligible Maya stroke after its own modal bindings have had priority. */
inline bool axismeld_point_redo_event(bContext *C, const wmEvent *event)
{
  if (event->val != KM_PRESS || (event->flag & WM_EVENT_IS_REPEAT) || event->keymodifier ||
      !((event->type == EVT_ZKEY && ELEM(event->modifier, KM_SHIFT, (KM_SHIFT | KM_CTRL))) ||
        (event->type == EVT_YKEY && event->modifier == KM_CTRL)) ||
      !STREQ(U.keyconfigstr, "AxisMeld_Maya_2026"))
  {
    return false;
  }
  const wmKeyMapItem *item = WM_modal_tool_keymap_item(C, event, "ED_OT_redo");
  if (!item) {
    return false;
  }
  if (STREQ(item->idname, "ED_OT_redo")) {
    return true;
  }
  return STREQ(item->idname, "WM_OT_axismeld_command") && item->ptr &&
         RNA_struct_find_property(item->ptr, "command") &&
         RNA_string_get(item->ptr, "command") == "edit.redo";
}

}  // namespace blender::ed
