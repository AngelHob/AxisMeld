/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** Temporary snaps for native UV tool, gizmo and middle-button drags. */

#include <cmath>

#include "BLI_listbase.hh"
#include "BLI_math_constants.hh"
#include "BLI_math_vector_c.hh"
#include "BLI_string.hh"

#include "DNA_userdef_types.h"
#include "DNA_windowmanager_types.h"

#include "BKE_context.hh"
#include "BKE_wm_runtime.hh"

#include "ED_numinput.hh"
#include "ED_view3d.hh"

#include "RNA_access.hh"

#include "WM_api.hh"
#include "WM_keymap.hh"
#include "WM_types.hh"

#include "transform.hh"
#include "transform_convert.hh"
#include "transform_snap.hh"

namespace blender::ed::transform {

static constexpr char hold_step_id[] = "UV_OT_axismeld_uv_hold_step";

static short uv_step_key(wmWindowManager *wm)
{
  const wmKeyMap *map = WM_keymap_find_all(wm, "UV Editor", SPACE_EMPTY, RGN_TYPE_WINDOW);
  if (map) {
    for (const wmKeyMapItem &item : map->items) {
      if (STREQ(item.idname, hold_step_id) && !(item.flag & KMI_INACTIVE) &&
          item.val == KM_PRESS && ISKEYBOARD(item.type) && !item.keymodifier && !item.shift &&
          !item.ctrl && !item.alt && !item.oskey && !item.hyper)
      {
        return item.type;
      }
    }
  }
  return 0;
}

static bool uv_key_reserved(const wmKeyMap *map, const short key, const bool addon)
{
  if (!map || !key) {
    return false;
  }
  for (const wmKeyMapItem &item : map->items) {
    if (item.type != key || item.keymodifier || STREQ(item.idname, hold_step_id) ||
        (addon ? bool(item.flag & KMI_INACTIVE) :
                 (item.id >= 0 && !(item.flag & KMI_USER_MODIFIED))))
    {
      continue;
    }
    if (item.shift != KM_MOD_HELD && item.ctrl != KM_MOD_HELD && item.alt != KM_MOD_HELD &&
        item.oskey != KM_MOD_HELD && item.hyper != KM_MOD_HELD)
    {
      return true;
    }
  }
  return false;
}

/* Resolve conflicts once at invocation. No Python callbacks or keymap walks on mouse motion. */
static void uv_filter_bindings(TransInfo *t, wmWindowManager *wm)
{
  AxisMeldUVSnapState &state = t->axismeld_uv_snap;
  const char *tool = t->mode == TFM_TRANSLATION ? "Image Editor Tool: Uv, Move" :
                     t->mode == TFM_ROTATION    ? "Image Editor Tool: Uv, Rotate" :
                                                  "Image Editor Tool: Uv, Scale";
  for (const char *name : {"UV Editor",
                           "Image",
                           "Image Generic",
                           "Frames",
                           "Screen",
                           "Screen Editing",
                           "Window",
                           "Transform Modal Map",
                           tool})
  {
    const wmKeyMap *user = WM_keymap_find_all_spaceid_or_empty(
        wm, name, SPACE_IMAGE, RGN_TYPE_WINDOW);
    const wmKeyMap *addon = wm->runtime->addonconf ? WM_keymap_list_find_spaceid_or_empty(
                                                         &wm->runtime->addonconf->keymaps,
                                                         name,
                                                         SPACE_IMAGE,
                                                         RGN_TYPE_WINDOW) :
                                                     nullptr;
    for (short *key : {&state.grid_key, &state.vertex_key, &state.step_key}) {
      if (*key && (uv_key_reserved(user, *key, false) || uv_key_reserved(addon, *key, true))) {
        *key = 0;
      }
    }
  }
}

void axismeld_uv_snap_init(TransInfo *t, wmOperator *op, const wmEvent *event)
{
  if (!event || !op || op->opm || t->spacetype != SPACE_IMAGE || !t->region ||
      t->region->regiontype != RGN_TYPE_WINDOW || !(t->flag & T_MODAL) ||
      (t->flag & T_INPUT_IS_VALUES_FINAL) || (t->options & (CTX_AUTOCONFIRM | CTX_CURSOR)) ||
      !ELEM(t->mode, TFM_TRANSLATION, TFM_ROTATION, TFM_RESIZE) ||
      !STR_ELEM(
          op->idname, "TRANSFORM_OT_translate", "TRANSFORM_OT_rotate", "TRANSFORM_OT_resize") ||
      (!ELEM(t->launch_event, LEFTMOUSE, MIDDLEMOUSE) && !(t->flag & T_RELEASE_CONFIRM)) ||
      (event->modifier & (KM_ALT | KM_OSKEY)) || !STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") ||
      (U.flag & USER_AXISMELD_BLENDER_UI) || !ED_view3d_axismeld_maya_panel(t->context))
  {
    return;
  }

  wmWindowManager *wm = CTX_wm_manager(t->context);
  PointerRNA manager = RNA_id_pointer_create(&wm->id);
  if (!RNA_struct_find_property(&manager, "axismeld_uv_fields")) {
    return;
  }
  PointerRNA fields = RNA_pointer_get(&manager, "axismeld_uv_fields");
  if (!fields.data || !RNA_boolean_get(&fields, "use_shortcuts")) {
    return;
  }
  AxisMeldUVSnapState &state = t->axismeld_uv_snap;
  state.move_step = RNA_float_get(&fields, "move_increment");
  state.angle_step = DEG2RADF(RNA_float_get(&fields, "angle_increment"));
  state.scale_step = RNA_float_get(&fields, "scale_increment");
  state.step_key = uv_step_key(wm);
  state.grid_key = state.step_key == EVT_XKEY ? 0 : EVT_XKEY;
  state.vertex_key = state.step_key == EVT_VKEY ? 0 : EVT_VKEY;
  uv_filter_bindings(t, wm);
}

static bool uv_snap_available(const TransInfo *t)
{
  return !hasNumInput(&t->num) && !ED_numinput_is_editing_expression(t->num) &&
         !(t->modifiers & (MOD_EDIT_SNAP_SOURCE | MOD_SNAP_FORCED)) &&
         !(t->flag & T_INPUT_IS_VALUES_FINAL);
}

short axismeld_uv_snap_binding(const wmOperator *op, const AxisMeldSnapKey key)
{
  if (!op || !op->customdata ||
      !STR_ELEM(
          op->idname, "TRANSFORM_OT_translate", "TRANSFORM_OT_rotate", "TRANSFORM_OT_resize"))
  {
    return 0;
  }
  const auto *t = static_cast<const TransInfo *>(op->customdata);
  if (!uv_snap_available(t) || !ELEM(t->mode, TFM_TRANSLATION, TFM_ROTATION, TFM_RESIZE)) {
    return 0;
  }
  const auto &state = t->axismeld_uv_snap;
  if (key == AxisMeldSnapKey::Increment) {
    return state.step_key;
  }
  if (t->mode == TFM_TRANSLATION) {
    return key == AxisMeldSnapKey::Grid ? state.grid_key : state.vertex_key;
  }
  return 0;
}

bool axismeld_uv_snap_active(const TransInfo *t)
{
  const auto key = t->axismeld_uv_snap.active();
  return key != AxisMeldSnapKey::None && uv_snap_available(t) &&
         (t->mode == TFM_TRANSLATION ||
          (key == AxisMeldSnapKey::Increment && ELEM(t->mode, TFM_ROTATION, TFM_RESIZE)));
}

bool axismeld_uv_snap_event(TransInfo *t, const wmEvent *event)
{
  AxisMeldUVSnapState &state = t->axismeld_uv_snap;
  if (event->type == WINDEACTIVATE) {
    state.size = 0;
    t->state = TRANS_CANCEL;
    return true;
  }
  const bool mapped = event->type == EVT_MODAL_MAP;
  const wmEventType type = mapped ? event->prev_type : event->type;
  const short value = mapped ? event->prev_val : event->val;
  if (!type || !ELEM(type, state.grid_key, state.vertex_key, state.step_key)) {
    return false;
  }
  const auto key = type == state.step_key ? AxisMeldSnapKey::Increment :
                   type == state.grid_key ? AxisMeldSnapKey::Grid :
                                            AxisMeldSnapKey::Vertex;
  if (value == KM_RELEASE) {
    if (!state.release(key)) {
      return false;
    }
  }
  else {
    if (value != KM_PRESS || event->modifier || !uv_snap_available(t) ||
        (t->mode != TFM_TRANSLATION && key != AxisMeldSnapKey::Increment) ||
        !ELEM(t->mode, TFM_TRANSLATION, TFM_ROTATION, TFM_RESIZE) ||
        (mapped && !(type == EVT_XKEY && event->val == TFM_MODAL_AXIS_X)))
    {
      return false;
    }
    if (event->flag & WM_EVENT_IS_REPEAT) {
      return state.held(key);
    }
    if (!state.press(key)) {
      return true;
    }
  }
  /* A toggle can happen without another mouse motion. Drop stale native targets,
   * including when the last key returns control to the original snap settings. */
  t->tsnap.status &= ~(SNAP_TARGET_FOUND | SNAP_SOURCE_FOUND);
  t->tsnap.target_type = t->tsnap.source_type = SCE_SNAP_TO_NONE;
  t->tsnap.last = 0.0;
  t->redraw |= TREDRAW_HARD;
  return true;
}

static float uv_step(const float value, const float step)
{
  if (!(step > 0.0f) || !std::isfinite(step)) {
    return value;
  }
  /* As in the Python precision tool, exact half steps use the even neighbour. */
  const float result = float(std::nearbyint(double(value) / step) * step);
  return std::isfinite(result) ? result : value;
}

bool axismeld_uv_snap_apply(TransInfo *t, float *values)
{
  if (!axismeld_uv_snap_active(t)) {
    return false;
  }
  const AxisMeldUVSnapState &state = t->axismeld_uv_snap;
  if (t->mode == TFM_ROTATION) {
    values[0] = uv_step(values[0], state.angle_step);
    return true;
  }
  if (t->mode == TFM_RESIZE) {
    const float factor = 1.0f + uv_step(values[0] - 1.0f, state.scale_step);
    /* Do not collapse a shell just because the chosen step rounds to zero. */
    if (factor != 0.0f) {
      copy_v3_fl(values, factor);
    }
    return true;
  }
  if (state.active() == AxisMeldSnapKey::Vertex) {
    float target[2];
    if (transform_snap_uv_vertex(t, true, target)) {
      sub_v2_v2v2(values, target, t->center_global);
    }
    return true;
  }
  /* Transform coordinates carry the image aspect. Quantize in UV space before
   * native constraints project the result back onto the dragged handle. */
  for (int i = 0; i < 2; i++) {
    if (!(t->aspect[i] > 0.0f)) {
      continue;
    }
    if (state.active() == AxisMeldSnapKey::Grid) {
      const float grid = t->snap_spatial[i];
      if (grid > 0.0f) {
        const float pivot = (t->center_global[i] + values[i]) / t->aspect[i];
        const float target = grid * roundf(pivot / grid) * t->aspect[i];
        if (std::isfinite(target)) {
          values[i] = target - t->center_global[i];
        }
      }
    }
    else {
      values[i] = uv_step(values[i] / t->aspect[i], state.move_step) * t->aspect[i];
    }
  }
  return true;
}

}  // namespace blender::ed::transform
