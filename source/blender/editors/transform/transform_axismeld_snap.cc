/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */

#include <cmath>

#include "BKE_context.hh"
#include "BLI_math_vector_c.hh"
#include "DNA_scene_types.h"
#include "DNA_view3d_types.h"
#include "ED_numinput.hh"
#include "UI_axismeld_dock.hh"
#include "transform_convert.hh"
#include "BLI_string.hh"
#include "DNA_object_types.h"
#include "DNA_userdef_types.h"
#include "ED_view3d.hh"
#include "RNA_access.hh"
#include "WM_api.hh"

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
  if (state.projected_center) {
    settings.mode = SCE_SNAP_TO_VOLUME;
  }
  if (!state.size && state.pinned()) {
    /* Inversion is live even when the view target was enabled before invocation.
     * Only a physical override key forces its own on/off behavior. */
    settings.enabled = !state.fallback_muted;
    settings.invert = state.base.invert;
  }
  apply_settings(t, settings);
}

/* Capture the viewport choice only at the start of an eligible modal operation. */
static void absolute_snap_init(TransInfo *t, const Object *object)
{
  const auto *view = static_cast<const View3D *>(t->view);
  if (!view || !(view->runtime.flag &
                 (V3D_RUNTIME_AXIS_ABSOLUTE_ROTATE | V3D_RUNTIME_AXIS_ABSOLUTE_SCALE)) ||
      !ELEM(t->mode, TFM_ROTATION, TFM_RESIZE) || !(t->flag & T_MODAL) ||
      (t->flag & (T_INPUT_IS_VALUES_FINAL | T_PROP_EDIT | T_ORIGIN)) ||
      (t->options & CTX_AUTOCONFIRM) || t->data_type != &TransConvertType_Object ||
      t->data_len_all != 1 || t->data_container_len != 1 || !t->settings ||
      t->settings->snap_mode != SCE_SNAP_TO_INCREMENT || !(t->settings->snap_flag & SCE_SNAP) ||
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
  const int affect = t->settings->snap_transform_mode_flag;
  t->axismeld_snap.absolute_rotate = t->mode == TFM_ROTATION &&
                                     (affect & SCE_SNAP_TRANSFORM_MODE_ROTATE) &&
                                     (view->runtime.flag & V3D_RUNTIME_AXIS_ABSOLUTE_ROTATE);
  t->axismeld_snap.absolute_scale = t->mode == TFM_RESIZE &&
                                    (affect & SCE_SNAP_TRANSFORM_MODE_SCALE) &&
                                    (view->runtime.flag & V3D_RUNTIME_AXIS_ABSOLUTE_SCALE);
}

bool axismeld_absolute_increment(const TransInfo *t, const float *rotation_axis, float *values)
{
  const bool rotate = rotation_axis != nullptr;
  if (!(rotate ? t->axismeld_snap.absolute_rotate : t->axismeld_snap.absolute_scale) ||
      t->axismeld_snap.size || t->axismeld_snap.mode_reset_pending ||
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
  const float step = transform_snap_increment_get(t);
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
                "AXISMELD_OT_shift_drag") ||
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
  if (STREQ(op->idname, "AXISMELD_OT_shift_drag")) {
    /* The dedicated invoke already consumed Shift to create the geometry. Leave
     * subsequent precision events to the modal keymap. Only inherit X/C/V targets,
     * not the move-only volume override below. */
    if (t->launch_event != LEFTMOUSE || !t->is_launch_event_drag || !(t->flag & T_RELEASE_CONFIRM) ||
        (op->flag & (OP_IS_REPEAT | OP_IS_REPEAT_LAST)))
    {
      return AxisMeldSnapKey::None;
    }
    return axismeld_view_snap_target(t->context);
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

void axismeld_transform_snap_init(TransInfo *t, wmOperator *op, const wmEvent *event)
{
  const Object *object = CTX_data_active_object(t->context);
  t->axismeld_snap.enabled = event && STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") &&
                            t->spacetype == SPACE_VIEW3D && t->region &&
                            t->region->regiontype == RGN_TYPE_WINDOW && supported_mode(t) &&
                            object &&
                            (object->mode == OB_MODE_OBJECT ||
                             (object->type == OB_MESH && object->mode == OB_MODE_EDIT)) &&
                            !(t->options & (CTX_CAMERA | CTX_CURSOR | CTX_TEXTURE_SPACE));
  if (!t->axismeld_snap.enabled || event->modifier & (KM_ALT | KM_OSKEY)) {
    return;
  }
  absolute_snap_init(t, object);
  if (t->mode == TFM_TRANSLATION && (t->flag & T_MODAL) &&
      !(t->modifiers & MOD_SNAP_FORCED) &&
      !((t->options & CTX_OBJECT) && (t->flag & T_PROP_EDIT)))
  {
    t->axismeld_snap.live_target = ED_view3d_axismeld_live_target(t->context);
  }
  AxisMeldSnapState &state = t->axismeld_snap;
  state.fallback = view_snap_target(t, op);
  if (state.pinned()) {
    state.base = current_settings(t);
  }
  const AxisMeldSnapKey key = snap_key(event->keymodifier);
  /* Shift+J is Maya relative snapping, not Blender precision increments. */
  const bool reserved = (key == AxisMeldSnapKey::Increment && (event->modifier & KM_SHIFT)) ||
                        (key == AxisMeldSnapKey::Curve && (event->modifier & (KM_CTRL | KM_SHIFT)));
  if (!reserved && state.press(key, current_settings(t))) {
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

bool axismeld_transform_snap_event(TransInfo *t, const wmEvent *event)
{
  AxisMeldSnapState &state = t->axismeld_snap;
  if (!state.enabled) {
    return false;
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
  if (event->type == EVT_MODAL_MAP && state.engaged()) {
    switch (event->val) {
      case TFM_MODAL_TRANSLATE:
      case TFM_MODAL_ROTATE:
      case TFM_MODAL_RESIZE:
      case TFM_MODAL_TRACKBALL:
      case TFM_MODAL_ROTATE_NORMALS:
      case TFM_MODAL_VERT_EDGE_SLIDE:
        /* Native mode changes initialize snapping again. Capture that new baseline afterward. */
        apply_settings(t, state.base);
        state.mode_reset_pending = true;
        break;
      case TFM_MODAL_EDIT_SNAP_SOURCE_ON:
        /* The native source picker owns a separate saved mode and can force snap. */
        if (state.pinned()) {
          axismeld_transform_snap_finish(t);
        }
        break;
      case TFM_MODAL_SNAP_INV_ON:
      case TFM_MODAL_SNAP_INV_OFF:
        state.base.invert = event->val == TFM_MODAL_SNAP_INV_ON;
        apply_temporary(t);
        return true;
      case TFM_MODAL_SNAP_TOGGLE:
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

  const wmEventType type = event->type == EVT_MODAL_MAP ? event->prev_type : event->type;
  const short value = event->type == EVT_MODAL_MAP ? event->prev_val : event->val;
  const AxisMeldSnapKey key = snap_key(type);
  if (key == AxisMeldSnapKey::None) {
    return false;
  }
  if (value == KM_RELEASE && state.release(key)) {
    apply_temporary(t);
    return true;
  }
  if (state.pinned() && hasNumInput(&t->num)) {
    return false;
  }
  /* Keep units such as "cm" available. An earlier C press still owns its release. */
  if (key == AxisMeldSnapKey::Curve && (hasNumInput(&t->num) || (event->modifier & KM_SHIFT))) {
    return false;
  }
  if (value != KM_PRESS || !supported_mode(t) ||
      (event->modifier & (KM_CTRL | KM_ALT | KM_OSKEY)) ||
      (key == AxisMeldSnapKey::Increment && (event->modifier & KM_SHIFT)))
  {
    return false;
  }
  if (state.press(key, current_settings(t))) {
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
      apply_temporary(t);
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
