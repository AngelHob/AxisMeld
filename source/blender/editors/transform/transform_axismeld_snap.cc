/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */

#include <cfloat>
#include <cmath>

#include "BKE_context.hh"
#include "BLI_listbase.hh"
#include "BLI_math_vector_c.hh"
#include "DNA_scene_types.h"
#include "DNA_view3d_types.h"
#include "DNA_windowmanager_types.h"
#include "ED_numinput.hh"
#include "UI_axismeld_dock.hh"
#include "transform_convert.hh"
#include "BLI_string.hh"
#include "DNA_object_types.h"
#include "DNA_userdef_types.h"
#include "ED_view3d.hh"
#include "RNA_access.hh"
#include "WM_api.hh"
#include "WM_keymap.hh"
#include "WM_types.hh"

#include "transform.hh"
#include "transform_snap.hh"

namespace blender::ed::transform {

static bool supported_mode(const TransInfo *t)
{
  return ELEM(t->mode, TFM_TRANSLATION, TFM_ROTATION, TFM_RESIZE);
}

static AxisMeldSnapKey snap_key(const wmEventType type)
{
  switch (type) {
    case EVT_XKEY:
      return AxisMeldSnapKey::Grid;
    case EVT_CKEY:
      return AxisMeldSnapKey::Curve;
    case EVT_VKEY:
      return AxisMeldSnapKey::Vertex;
    case EVT_JKEY:
      return AxisMeldSnapKey::Increment;
    default:
      return AxisMeldSnapKey::None;
  }
}

static AxisMeldSnapSettings current_settings(const TransInfo *t)
{
  return {int(t->tsnap.mode), bool(t->modifiers & MOD_SNAP), bool(t->modifiers & MOD_SNAP_INVERT)};
}

static void apply_settings(TransInfo *t, const AxisMeldSnapSettings settings)
{
  t->tsnap.mode = eSnapMode(settings.mode);
  SET_FLAG_FROM_TEST(t->modifiers, settings.enabled, MOD_SNAP);
  SET_FLAG_FROM_TEST(t->modifiers, settings.invert, MOD_SNAP_INVERT);
  transform_snap_flag_from_modifiers_set(t);
  /* A target acquired with a different snap mode must not survive this switch. */
  t->tsnap.status &= ~(SNAP_TARGET_FOUND | SNAP_SOURCE_FOUND);
  t->tsnap.source_type = SCE_SNAP_TO_NONE;
  t->tsnap.target_type = SCE_SNAP_TO_NONE;
  t->tsnap.last = 0.0;
  /* The key itself evaluates at the previous pointer location. The first motion may
   * arrive in the same event batch, inside the normal snapping throttle interval. */
  t->axismeld_snap.refresh_on_motion = true;
  t->redraw |= TREDRAW_HARD;
}

static void apply_temporary(TransInfo *t)
{
  const auto point = t->axismeld_snap.active() == AxisMeldSnapKey::Curve ? SCE_SNAP_TO_POINT :
                                                                          SCE_SNAP_TO_VERTEX;
  const AxisMeldSnapState &state = t->axismeld_snap;
  AxisMeldSnapSettings settings = state.effective(SCE_SNAP_TO_GRID, point, SCE_SNAP_TO_INCREMENT);
  if (state.projected_center && !state.size) {
    settings.mode = SCE_SNAP_TO_VOLUME;
  }
  else if (!state.size && state.step_pinned()) {
    settings.mode = SCE_SNAP_TO_INCREMENT;
  }
  else if (state.active() == AxisMeldSnapKey::Increment && state.step_mode) {
    /* For a configured tool, J toggles its own step, not the scene magnet. */
    settings.enabled = state.step_mode < 0 || (state.step_pinned() && state.fallback_muted);
  }
  if (!state.size && state.pinned()) {
    /* Inversion is live even when the view target was enabled before invocation.
     * Only a physical override key forces its own on/off behavior. */
    settings.enabled = !state.fallback_muted;
    settings.invert = state.base.invert;
  }
  apply_settings(t, settings);
}

/* A step is another modal fallback, lower in priority than an explicit point
 * target. Keep the native increment and ToolSettings intact for cancellation,
 * redo, mode transitions and numeric input. */
static void step_for_mode(TransInfo *t)
{
  auto &state = t->axismeld_snap;
  state.step_mode = 0;
  state.step_size = 0.0f;
  state.step_channel = false;
  if (!state.step_scope || !supported_mode(t)) {
    return;
  }
  const View3D *view = static_cast<const View3D *>(t->view);
  const int index = t->mode == TFM_TRANSLATION ? 0 : t->mode == TFM_ROTATION ? 1 : 2;
  const int preference = view->runtime.axismeld_step_mode[index];
  if (ELEM(preference, 1, 2, -1, -2)) {
    state.step_mode = preference;
    state.step_size = view->runtime.axismeld_step_size_get(index);
  }
}

static void step_snap_init(TransInfo *t, wmOperator *op)
{
  if (!t->view || !ED_view3d_axismeld_maya_panel(t->context) ||
      (t->options & CTX_OBMODE_XFORM_OBDATA))
  {
    return;
  }
  const View3D *view = static_cast<const View3D *>(t->view);
  auto &state = t->axismeld_snap;
  const auto &modes = view->runtime.axismeld_step_mode;
  state.step_scope = modes[0] || modes[1] || modes[2];
  if (!state.step_scope) {
    return;
  }
  const wmKeyMap *map = op->type->modalkeymap ?
                            WM_keymap_active(CTX_wm_manager(t->context), op->type->modalkeymap) :
                            nullptr;
  state.step_chord = map && !(map->flag & KEYMAP_USER_MODIFIED);
  step_for_mode(t);
}

int axismeld_transform_step_mode(const TransInfo *t)
{
  const auto &state = t->axismeld_snap;
  if (!state.step_mode || state.mode_reset_pending || state.surface || state.projected_center ||
      (state.size ? state.active() != AxisMeldSnapKey::Increment : !state.step_pinned()) ||
      !transform_snap_is_active(t) || t->tsnap.mode != SCE_SNAP_TO_INCREMENT ||
      (t->modifiers & (MOD_EDIT_SNAP_SOURCE | MOD_SNAP_FORCED)) ||
      (t->flag & (T_INPUT_IS_VALUES_FINAL | T_ORIGIN)) || validSnap(t) ||
      hasNumInput(&t->num) || ED_numinput_is_editing_expression(t->num))
  {
    return 0;
  }
  const int mode = std::abs(state.step_mode);
  return state.size && state.step_flip ? 3 - mode : mode;
}

float axismeld_transform_step_size(const TransInfo *t)
{
  const auto &state = t->axismeld_snap;
  const bool precision = (t->modifiers & MOD_PRECISION) &&
                         !(state.step_flip && state.active() == AxisMeldSnapKey::Increment);
  const float size = state.step_size * (precision ? t->increment_precision : 1.0f);
  return size > 0.0f && std::isfinite(size) ? size : state.step_size;
}

/* Capture the viewport choice only at the start of an eligible modal operation. */
static void absolute_snap_init(TransInfo *t, const Object *object)
{
  auto &state = t->axismeld_snap;
  state.absolute_rotate = state.absolute_scale = state.step_channel = false;
  const auto *view = static_cast<const View3D *>(t->view);
  const bool shared = view && t->settings && t->settings->snap_mode == SCE_SNAP_TO_INCREMENT &&
                      (t->settings->snap_flag & SCE_SNAP) &&
                      (view->runtime.flag &
                       (V3D_RUNTIME_AXIS_ABSOLUTE_ROTATE | V3D_RUNTIME_AXIS_ABSOLUTE_SCALE));
  if (!view || !t->settings || (!state.step_mode && !shared) ||
      !ELEM(t->mode, TFM_ROTATION, TFM_RESIZE) || !(t->flag & T_MODAL) ||
      (t->flag & (T_INPUT_IS_VALUES_FINAL | T_PROP_EDIT | T_ORIGIN)) ||
      (t->options & CTX_AUTOCONFIRM) || t->data_type != &TransConvertType_Object ||
      t->data_len_all != 1 || t->data_container_len != 1 ||
      (t->settings->transform_flag &
       (SCE_XFORM_DATA_ORIGIN | SCE_XFORM_AXIS_ALIGN | SCE_XFORM_SKIP_CHILDREN)) ||
      !object || object->mode != OB_MODE_OBJECT || object->id.lib || object->id.override_library ||
      object->parent || object->constraints.first() || object->adt || object->rigidbody_object ||
      object->rotmode != ROT_MODE_XYZ || !is_zero_v3(object->dloc) || !is_zero_v3(object->drot) ||
      !CTX_wm_window(t->context) || !screen_maya_layout(CTX_wm_window(t->context)))
  {
    return;
  }
  int selected = 0;
  CTX_DATA_BEGIN (t->context, Object *, item, selected_objects) {
    selected += item == object ? 1 : 2;
  }
  CTX_DATA_END;
  if (selected != 1 || !t->data_container[0].data_ext ||
      t->data_container[0].data[0].extra != object)
  {
    return;
  }
  state.step_channel = state.step_mode != 0;
  if (!shared) {
    return;
  }
  const int affect = t->settings->snap_transform_mode_flag;
  t->axismeld_snap.absolute_rotate = t->mode == TFM_ROTATION &&
                                     (affect & SCE_SNAP_TRANSFORM_MODE_ROTATE) &&
                                     (view->runtime.flag & V3D_RUNTIME_AXIS_ABSOLUTE_ROTATE);
  t->axismeld_snap.absolute_scale = t->mode == TFM_RESIZE &&
                                    (affect & SCE_SNAP_TRANSFORM_MODE_SCALE) &&
                                    (view->runtime.flag & V3D_RUNTIME_AXIS_ABSOLUTE_SCALE);
}

static bool absolute_increment(const TransInfo *t,
                               const float *rotation_axis,
                               float *values,
                               const bool custom)
{
  const bool rotate = rotation_axis != nullptr;
  const auto &state = t->axismeld_snap;
  const bool channel = custom ? state.step_channel :
                       rotate ? state.absolute_rotate :
                                state.absolute_scale;
  if (!channel || (!custom && state.size) || state.mode_reset_pending ||
      t->tsnap.mode != SCE_SNAP_TO_INCREMENT || (t->modifiers & (MOD_SNAP_FORCED | MOD_SNAP_INVERT)) ||
      !transform_snap_is_active(t) || validSnap(t) || hasNumInput(&t->num) ||
      (t->flag & (T_INPUT_IS_VALUES_FINAL | T_PROP_EDIT | T_ORIGIN)) ||
      !(t->con.mode & CON_APPLY) || t->orient[t->orient_curr].type != V3D_ORIENT_LOCAL ||
      t->data_len_all != 1 || t->data_container_len != 1 || !t->data_container[0].data_ext)
  {
    return false;
  }
  const int axes = t->con.mode & (CON_AXIS0 | CON_AXIS1 | CON_AXIS2);
  if (!ELEM(axes, CON_AXIS0, CON_AXIS1, CON_AXIS2)) {
    return false;
  }
  const int axis = axes == CON_AXIS0 ? 0 : (axes == CON_AXIS1 ? 1 : 2);
  const TransData &td = t->data_container[0].data[0];
  const TransDataExtension &ext = t->data_container[0].data_ext[0];
  if ((td.flag & TD_SKIP) || (td.protectflag & (rotate ? OB_LOCK_ROT : OB_LOCK_SCALE)) ||
      !equals_v3v3(t->center_global, td.center) || !ext.scale || !ext.rot)
  {
    return false;
  }
  for (int i = 0; i < 3; i++) {
    if (!std::isfinite(ext.iscale[i]) || ext.iscale[i] <= 1.0e-6f || ext.dscale[i] != 1.0f ||
        !std::isfinite(ext.irot[i]) || (rotate && i != axis && ext.irot[i] != 0.0f))
    {
      return false;
    }
  }
  /* Initial redraw before any displacement must not quantize the original channel. */
  if (rotate ? values[0] == 0.0f : values[axis] == 1.0f) {
    return false;
  }
  const float step = custom ? axismeld_transform_step_size(t) : transform_snap_increment_get(t);
  if (!(step > 0.0f) || !std::isfinite(step)) {
    return false;
  }
  if (rotate) {
    if (std::abs(rotation_axis[axis]) < 0.999999f) {
      return false;
    }
    const float sign = rotation_axis[axis] < 0.0f ? -1.0f : 1.0f;
    const float initial = ext.irot[axis];
    const float target = std::round((initial + sign * values[0]) / step) * step;
    if (!std::isfinite(target)) {
      return false;
    }
    values[0] = sign * (target - initial);
  }
  else {
    const float initial = ext.iscale[axis];
    const float raw = initial * values[axis];
    if (!(raw > 0.0f)) {
      return false;
    }
    const float snapped = std::round(raw / step) * step;
    const float factor = (snapped > 0.0f ? snapped : step) / initial;
    if (!std::isfinite(factor)) {
      return false;
    }
    copy_v3_fl(values, factor);
  }
  return true;
}

/* Relative scale steps are measured from identity. Rounding the ratio
 * itself would resize an untouched object whenever the step does not divide one. */
bool axismeld_channel_increment(const TransInfo *t, const float *rotation_axis, float *values)
{
  const int mode = axismeld_transform_step_mode(t);
  if (!mode) {
    return absolute_increment(t, rotation_axis, values, false);
  }
  if (mode == 2 && absolute_increment(t, rotation_axis, values, true)) {
    return true;
  }
  const float step = axismeld_transform_step_size(t);
  if (!(step > 0.0f) || !std::isfinite(step)) {
    return false;
  }
  const double neutral = rotation_axis ? 0.0 : 1.0;
  const int count = rotation_axis ? 1 : 3;
  float result[3];
  for (int i = 0; i < count; i++) {
    const double value = neutral + std::round((double(values[i]) - neutral) / step) * step;
    if (!std::isfinite(value) || std::abs(value) > FLT_MAX) {
      return false;
    }
    result[i] = float(value);
  }
  for (int i = 0; i < count; i++) {
    values[i] = result[i];
  }
  return true;
}

static AxisMeldSnapKey view_snap_target(TransInfo *t, wmOperator *op)
{
  /* A constrained gizmo drag may set orientation, axes and release_confirm. Only
   * value is a numeric input. Exclude specialized operators reusing transform RNA. */
  if (!op || op->opm || !(t->flag & T_MODAL) || (t->flag & (T_INPUT_IS_VALUES_FINAL | T_ORIGIN)) ||
      (t->options & CTX_AUTOCONFIRM) ||
      (t->modifiers & (MOD_SNAP_FORCED | MOD_EDIT_SNAP_SOURCE)) ||
      !ELEM(t->data_type, &TransConvertType_Object, &TransConvertType_Mesh) ||
      !STR_ELEM(op->idname,
                "TRANSFORM_OT_translate",
                "TRANSFORM_OT_rotate",
                "TRANSFORM_OT_resize",
                "TRANSFORM_OT_transform",
                "TRANSFORM_OT_axismeld_shift_drag") ||
      RNA_struct_property_is_set(op->ptr, "value"))
  {
    return AxisMeldSnapKey::None;
  }
  const bool origin = (t->options & CTX_OBMODE_XFORM_OBDATA) != 0;
  if (origin && !(t->mode == TFM_TRANSLATION && STREQ(op->idname, "TRANSFORM_OT_translate") &&
                  RNA_struct_property_is_set(op->ptr, "axismeld_pivot_owner") &&
                  RNA_int_get(op->ptr, "axismeld_pivot_owner") > 0))
  {
    return AxisMeldSnapKey::None;
  }
  if (STREQ(op->idname, "TRANSFORM_OT_axismeld_shift_drag")) {
    /* The dedicated invoke already consumed Shift to create the geometry. Leave
     * subsequent precision events to the modal keymap. Only inherit X/C/V targets,
     * not the move-only volume override below. */
    if (t->launch_event != LEFTMOUSE || !t->is_launch_event_drag || !(t->flag & T_RELEASE_CONFIRM) ||
        (op->flag & (OP_IS_REPEAT | OP_IS_REPEAT_LAST)))
    {
      return AxisMeldSnapKey::None;
    }
    step_snap_init(t, op);
    return axismeld_view_snap_target(t->context);
  }
  if (!origin) {
    step_snap_init(t, op);
  }
  const View3D *view = CTX_wm_view3d(t->context);
  if (!origin && t->mode == TFM_TRANSLATION && view &&
      view->runtime.axismeld_snap_target == V3D_AXIS_SNAP_CENTER &&
      CTX_wm_window(t->context) && screen_maya_view_interface(CTX_wm_window(t->context)))
  {
    t->axismeld_snap.projected_center = true;
    return AxisMeldSnapKey::None;
  }
  return axismeld_view_snap_target(t->context);
}

/* Live follows Move only. Switching to Rotate/Scale must not silence their own steps. */
static void refresh_live_target(TransInfo *t)
{
  t->axismeld_snap.live_target = 0;
  t->axismeld_snap.group_translate = false;
  if (t->mode == TFM_TRANSLATION && (t->flag & T_MODAL) &&
      !(t->modifiers & MOD_SNAP_FORCED) &&
      !((t->options & CTX_OBJECT) && (t->flag & T_PROP_EDIT)))
  {
    if (t->axismeld_snap.move_group.count) {
      t->axismeld_snap.group_translate = true;
    }
    else {
      t->axismeld_snap.live_target = ED_view3d_axismeld_live_target(t->context);
    }
  }
}

void axismeld_transform_snap_init(TransInfo *t, wmOperator *op, const wmEvent *event)
{
  if (t->data_type == &TransConvertType_MeshUV) {
    axismeld_uv_snap_init(t, op, event);
    return;
  }
  const Object *object = CTX_data_active_object(t->context);
  t->axismeld_snap.enabled = event && STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") &&
                            t->spacetype == SPACE_VIEW3D && t->region &&
                            t->region->regiontype == RGN_TYPE_WINDOW && supported_mode(t) &&
                            object &&
                            (object->mode == OB_MODE_OBJECT ||
                             (object->type == OB_MESH && object->mode == OB_MODE_EDIT)) &&
                            !(t->options & (CTX_CAMERA | CTX_CURSOR | CTX_TEXTURE_SPACE));
  /* Decide before initMouseInputMode. Only the ordinary modal operator owns
   * this cursor, never a macro, a custom operator or a numeric execution. */
  t->axismeld_snap.mesh_translate_cursor =
      t->axismeld_snap.enabled && t->mode == TFM_TRANSLATION &&
      t->data_type == &TransConvertType_Mesh && (t->flag & T_MODAL) &&
      !(t->flag & (T_INPUT_IS_VALUES_FINAL | T_ORIGIN)) && !(t->options & CTX_AUTOCONFIRM) &&
      !(t->modifiers & (MOD_SNAP_FORCED | MOD_EDIT_SNAP_SOURCE)) && op && !op->opm &&
      STR_ELEM(op->idname, "TRANSFORM_OT_translate", "TRANSFORM_OT_transform") &&
      !RNA_struct_property_is_set(op->ptr, "value") && ED_view3d_axismeld_maya_panel(t->context) &&
      !CTX_wm_window(t->context)->modalcursor;
  if (!t->axismeld_snap.enabled || event->modifier & (KM_ALT | KM_OSKEY)) {
    return;
  }
  refresh_live_target(t);
  AxisMeldSnapState &state = t->axismeld_snap;
  state.fallback = view_snap_target(t, op);
  absolute_snap_init(t, object);
  if (state.pinned()) {
    state.base = current_settings(t);
  }
  const AxisMeldSnapKey key = snap_key(event->keymodifier);
  /* Shift+J is Maya relative snapping, not Blender precision increments. */
  const bool flip = key == AxisMeldSnapKey::Increment && (event->modifier & KM_SHIFT);
  const bool reserved = (flip && (!state.step_mode || !state.step_chord ||
                                  (event->modifier & KM_CTRL))) ||
                        (key == AxisMeldSnapKey::Curve && (event->modifier & (KM_CTRL | KM_SHIFT)));
  if (!reserved && state.press(key, current_settings(t))) {
    state.step_flip = flip;
    apply_temporary(t);
  }
  else if (state.pinned()) {
    /* Arm the first evaluation without causing one merely by starting a drag.
     * Transform's first numeric key also depends on the original redraw state. */
    const auto redraw = t->redraw;
    apply_temporary(t);
    t->redraw = redraw;
  }
}

void axismeld_translate_cursor_update(const TransInfo *t)
{
  if (!t->axismeld_snap.mesh_translate_cursor || t->mode != TFM_TRANSLATION ||
      !(t->flag & T_MODAL_CURSOR_SET) || t->helpline != HLP_NONE)
  {
    return;
  }
  wmWindow *win = CTX_wm_window(t->context);
  if (!win || !ELEM(win->modalcursor, WM_CURSOR_DEFAULT, WM_CURSOR_EDIT)) {
    return;
  }
  /* Unlike validSnap alone, a live target excludes stored multi-snap points.
   * Reuse the translation solver, including its native sampling interval. */
  const bool hit = !(t->flag & T_INPUT_IS_VALUES_FINAL) && !hasNumInput(&t->num) &&
                   !(t->modifiers & (MOD_EDIT_SNAP_SOURCE | MOD_SNAP_FORCED)) &&
                   transform_snap_is_active(t) && (t->tsnap.status & SNAP_TARGET_FOUND) &&
                   (t->tsnap.target_type & SCE_SNAP_TO_GEOM) && validSnap(t);
  const int cursor = hit ? WM_CURSOR_EDIT : WM_CURSOR_DEFAULT;
  if (win->modalcursor != cursor) {
    WM_cursor_modal_set(win, cursor);
  }
}

/* A custom modal press or release owns the whole keystroke. Check individual items:
 * an unrelated change to the transform keymap must not disable temporary snapping. */
static bool custom_snap_binding(const wmKeyMap *map, const wmEventType type, const bool shift)
{
  if (map) {
    wmEvent test{};
    test.type = type;
    test.modifier = shift ? KM_SHIFT : wmEventModifierFlag(0);
    for (const wmKeyMapItem &item : map->items) {
      if (item.id >= 0 && !(item.flag & KMI_USER_MODIFIED)) {
        continue;
      }
      for (const short value : {KM_PRESS, KM_RELEASE}) {
        test.val = value;
        if (WM_event_match(&test, &item)) {
          return true;
        }
      }
    }
  }
  return false;
}

static bool snap_tap_action(const wmEventType key, const int action, const bool shift)
{
  if (shift) {
    return key == EVT_XKEY && action == TFM_MODAL_PLANE_X;
  }
  return (key == EVT_XKEY && action == TFM_MODAL_AXIS_X) ||
         (key == EVT_CKEY && action == TFM_MODAL_CONS_OFF);
}

/* WM remaps key presses before the transform sees them. A custom preset may assign
 * X to a different action without marking that item as a user override. */
static bool snap_hint_binding(const wmOperator *op,
                              const wmKeyMap *map,
                              const wmEventType key,
                              const bool shift)
{
  if (!map) {
    return true;
  }
  if (custom_snap_binding(map, key, shift)) {
    return false;
  }
  wmEvent test{};
  test.type = key;
  test.modifier = shift ? KM_SHIFT : wmEventModifierFlag(0);
  test.val = KM_PRESS;
  for (const wmKeyMapItem &item : map->items) {
    if (WM_event_match(&test, &item) &&
        (!map->poll_modal_item || map->poll_modal_item(op, item.propvalue)))
    {
      return snap_tap_action(key, item.propvalue, shift);
    }
  }
  return true;
}

bool axismeld_transform_snap_hint(const wmOperator *op,
                                  const wmKeyMap *map,
                                  const int key,
                                  const bool shift)
{
  const auto *t = static_cast<const TransInfo *>(op->customdata);
  return t && t->axismeld_snap.enabled && supported_mode(t) &&
         (!t->axismeld_snap.projected_center || key != EVT_JKEY) && !hasNumInput(&t->num) &&
         !ED_numinput_is_editing_expression(t->num) && !(t->modifiers & MOD_EDIT_SNAP_SOURCE) &&
         (key != EVT_JKEY || !(t->modifiers & MOD_SNAP_FORCED)) &&
         snap_hint_binding(op, map, wmEventType(key), shift);
}

static bool snap_pointer_dragged(const wmEvent *event, const int origin[2])
{
  /* The previous press is X or C. WM_event_drag_threshold would therefore
   * use the much larger keyboard threshold, swallowing short pointer drags. */
  const int pixels = WM_event_is_tablet(event) ? U.drag_threshold_tablet : U.drag_threshold_mouse;
  const int threshold = int(pixels * UI_SCALE_FAC);
  return std::abs(event->xy[0] - origin[0]) > threshold ||
         std::abs(event->xy[1] - origin[1]) > threshold;
}

bool axismeld_transform_snap_event(TransInfo *t,
                                   wmOperator *op,
                                   const wmEvent *event,
                                   short &r_tap_action)
{
  if (t->axismeld_uv_snap.enabled()) {
    return axismeld_uv_snap_event(t, event);
  }
  AxisMeldSnapState &state = t->axismeld_snap;
  if (!state.enabled) {
    return false;
  }
  const wmEventType type = event->type == EVT_MODAL_MAP ? event->prev_type : event->type;
  const short value = event->type == EVT_MODAL_MAP ? event->prev_val : event->val;
  /* Apply the same jitter tolerance as native click-drag gestures. Once a
   * drag starts, returning to its origin must not turn it back into a tap. */
  /* Shift is part of a plane tap. Releasing it before X must not change the
   * captured action or end a temporary grid drag. */
  const bool extra_modifier = event->modifier &&
                              !(state.tap_action == TFM_MODAL_PLANE_X && event->modifier == KM_SHIFT);
  if (state.tap_action &&
      (value == KM_PRESS || type == WINDEACTIVATE ||
       ((ELEM(type, MOUSEMOVE, INBETWEEN_MOUSEMOVE) || value == KM_RELEASE) &&
        (extra_modifier || snap_pointer_dragged(event, state.tap_xy)))))
  {
    state.tap_action = 0;
  }
  if (state.refresh_on_motion && event->type == MOUSEMOVE) {
    state.refresh_on_motion = false;
    t->tsnap.last = 0.0;
  }
  if (event->type == WINDEACTIVATE && state.engaged()) {
    axismeld_transform_snap_finish(t);
    t->state = TRANS_CANCEL;
    return true;
  }
  if (event->type == EVT_MODAL_MAP && (state.engaged() || state.step_scope)) {
    switch (event->val) {
      case TFM_MODAL_TRANSLATE:
      case TFM_MODAL_ROTATE:
      case TFM_MODAL_RESIZE:
      case TFM_MODAL_TRACKBALL:
      case TFM_MODAL_ROTATE_NORMALS:
      case TFM_MODAL_VERT_EDGE_SLIDE:
        /* Native mode changes initialize snapping again. Capture that new baseline afterward. */
        if (state.engaged()) {
          apply_settings(t, state.base);
        }
        state.mode_reset_pending = true;
        break;
      case TFM_MODAL_EDIT_SNAP_SOURCE_ON:
        /* The native source picker owns a separate saved mode and can force snap. */
        if (state.pinned() || state.step_scope) {
          axismeld_transform_snap_finish(t);
          state.clear();
        }
        break;
      case TFM_MODAL_SNAP_INV_ON:
      case TFM_MODAL_SNAP_INV_OFF:
        if (!state.engaged()) {
          break;
        }
        state.base.invert = event->val == TFM_MODAL_SNAP_INV_ON;
        apply_temporary(t);
        return true;
      case TFM_MODAL_SNAP_TOGGLE:
        if (!state.engaged()) {
          break;
        }
        if (state.pinned()) {
          /* Local for this gesture. Never write the view override to ToolSettings. */
          state.fallback_muted = !state.fallback_muted;
        }
        else {
          state.base.enabled = !state.base.enabled;
        }
        apply_temporary(t);
        return true;
      default:
        break;
    }
  }

  const AxisMeldSnapKey key = snap_key(type);
  if (key == AxisMeldSnapKey::None) {
    return false;
  }
  if (value == KM_RELEASE && state.release(key)) {
    if (state.tap_action && !state.size && !hasNumInput(&t->num) &&
        !ED_numinput_is_editing_expression(t->num))
    {
      r_tap_action = state.tap_action;
    }
    state.tap_action = 0;
    if (key == AxisMeldSnapKey::Increment) {
      state.step_flip = false;
    }
    apply_temporary(t);
    return true;
  }
  if (state.pinned() && hasNumInput(&t->num)) {
    return false;
  }
  /* Maya accepts both cases of X/C/V during a transform. Preserve numeric
   * input, custom actions and the native source picker. Releases run above. */
  const bool shift = event->modifier == KM_SHIFT;
  if (key != AxisMeldSnapKey::Increment &&
      ((event->modifier && !shift) || hasNumInput(&t->num) ||
       ED_numinput_is_editing_expression(t->num) || (t->modifiers & MOD_EDIT_SNAP_SOURCE)))
  {
    return false;
  }
  const bool increment = key == AxisMeldSnapKey::Increment;
  const bool flip = increment && (event->modifier & KM_SHIFT);
  if (value != KM_PRESS || !supported_mode(t) ||
      (event->modifier & (KM_CTRL | KM_ALT | KM_OSKEY)) ||
      (flip && (!state.step_mode || !state.step_chord || event->type == EVT_MODAL_MAP)) ||
      (increment && (hasNumInput(&t->num) || ED_numinput_is_editing_expression(t->num) ||
                     (t->modifiers & (MOD_SNAP_FORCED | MOD_EDIT_SNAP_SOURCE)))))
  {
    return false;
  }
  const wmKeyMap *map = op->type->modalkeymap ?
                            WM_keymap_active(CTX_wm_manager(t->context), op->type->modalkeymap) :
                            nullptr;
  if (custom_snap_binding(map, type, shift) ||
      (event->type == EVT_MODAL_MAP && !snap_tap_action(type, event->val, shift)))
  {
    return false;
  }
  if (state.press(key, current_settings(t))) {
    if (state.size == 1 && event->type == EVT_MODAL_MAP && !event->keymodifier &&
        !(event->flag & WM_EVENT_IS_REPEAT))
    {
      state.tap_action = event->val;
      state.tap_xy[0] = event->xy[0];
      state.tap_xy[1] = event->xy[1];
    }
    if (increment) {
      state.step_flip = flip;
    }
    apply_temporary(t);
  }
  /* Auto-repeat is owned, too: never let it become an X-axis constraint. */
  return true;
}

void axismeld_transform_snap_after_event(TransInfo *t)
{
  AxisMeldSnapState &state = t->axismeld_snap;
  if (state.mode_reset_pending) {
    state.mode_reset_pending = false;
    state.base = current_settings(t);
    if (supported_mode(t) && (!state.projected_center || t->mode == TFM_TRANSLATION)) {
      refresh_live_target(t);
      if (state.step_scope) {
        step_for_mode(t);
        absolute_snap_init(t, CTX_data_active_object(t->context));
      }
      if (state.engaged()) {
        apply_temporary(t);
      }
    }
    else {
      state.clear();
    }
  }
}

void axismeld_transform_snap_finish(TransInfo *t)
{
  if (t->axismeld_snap.engaged()) {
    apply_settings(t, t->axismeld_snap.base);
    t->axismeld_snap.clear();
  }
}

}  // namespace blender::ed::transform
