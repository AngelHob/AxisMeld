/* SPDX-FileCopyrightText: 2001-2002 NaN Holding BV. All rights reserved.
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edtransform
 */

#include <cfloat>
#include <cmath>

#include "DNA_curve_types.h"
#include "DNA_object_types.h"
#include "DNA_scene_types.h"
#include "DNA_userdef_types.h"

#include "MEM_guardedalloc.h"

#include "BLI_listbase.hh"
#include "BLI_math_matrix_c.hh"
#include "BLI_math_vector.hh"
#include "BLI_math_vector_c.hh"
#include "BLI_string.hh"
#include "BLI_vector.hh"

#include "BKE_context.hh"
#include "BKE_curve.hh"
#include "BKE_lib_id.hh"
#include "BKE_library.hh"

#include "ED_object.hh"
#include "ED_view3d.hh"

#include "transform.hh"
#include "transform_axismeld_hull_lock.hh"
#include "transform_snap.hh"

/* Own include. */
#include "transform_convert.hh"
#include "transform_orientations.hh"

namespace blender::ed::transform {

/* -------------------------------------------------------------------- */
/** \name Curve/Surfaces Transform Creation
 * \{ */

/**
 * For the purpose of transform code we need to behave as if handles are selected,
 * even when they aren't (see special case below).
 */
static int bezt_select_to_transform_triple_flag(const BezTriple *bezt,
                                                const eNurbHandleTest_Mode handle_mode)
{
  int flag = BKE_nurb_bezt_handle_test_calc_flag(bezt, SELECT, handle_mode);

  /* Special case for auto & aligned handles:
   * When a center point is being moved without the handles,
   * leaving the handles stationary makes no sense and only causes strange behavior,
   * where one handle is arbitrarily anchored, the other one is aligned and lengthened
   * based on where the center point is moved. Also a bug when canceling, see: #52007.
   *
   * A more 'correct' solution could be to store handle locations in 'TransDataCurveHandleFlags'.
   * However that doesn't resolve odd behavior, so best transform the handles in this case.
   */
  if ((flag != ((1 << 0) | (1 << 1) | (1 << 2))) && (flag & (1 << 1))) {
    if (ELEM(bezt->h1, HD_AUTO, HD_ALIGN) && ELEM(bezt->h2, HD_AUTO, HD_ALIGN)) {
      flag = (1 << 0) | (1 << 1) | (1 << 2);
    }
  }

  return flag;
}

/* The opposite handle has no TransData when only one side is selected. Capture
 * it before BKE_nurb_handles_test and restore it after native alignment on cancel. */
struct EvenHandle {
  BezTriple *anchor;
  int side;
  float3 original;
  float3 opposite;
  float3 proposed;

  void restore() const
  {
    copy_v3_v3(anchor->vec[side], original);
    copy_v3_v3(anchor->vec[2 - side], opposite);
  }

  bool apply() const
  {
    if (proposed == original) {
      return false;
    }
    const double3 center = double3(float3(anchor->vec[1]));
    const double3 delta = double3(proposed) - center;
    const double3 ray = anchor->h1 == HD_ALIGN ? -delta : double3(opposite) - center;
    const double length = math::length(delta);
    const double previous = math::length(ray);
    if (!(length > 0.0 && previous > 0.0) || !std::isfinite(length) || !std::isfinite(previous)) {
      return false;
    }
    const double3 direction = ray / previous;
    const double3 result = center + direction * length;
    if (!(std::abs(result.x) <= FLT_MAX && std::abs(result.y) <= FLT_MAX &&
          std::abs(result.z) <= FLT_MAX))
    {
      return false;
    }
    /* Check the stored coordinates, especially for small handles far from local zero. */
    const float3 stored(result);
    const double3 actual = double3(stored) - center;
    const double actual_length = math::length(actual);
    if (!(actual_length > 0.0 && std::abs(actual_length - length) <= 1e-5 * length &&
          math::distance(actual / actual_length, direction) <= 1e-5))
    {
      return false;
    }
    copy_v3_v3(anchor->vec[side], proposed);
    copy_v3_v3(anchor->vec[2 - side], stored);
    return true;
  }
};

using EvenHandles = Vector<EvenHandle>;

static void even_handles_free(TransInfo *, TransDataContainer *, TransCustomData *custom)
{
  MEM_delete(static_cast<EvenHandles *>(custom->data));
  custom->data = nullptr;
}

static bool even_handles_mode(const eTfmMode mode)
{
  return ELEM(mode, TFM_TRANSLATION, TFM_ROTATION, TFM_RESIZE, TFM_TRACKBALL);
}

static bool even_handles_allowed(bContext *C,
                                 const TransInfo &t,
                                 const TransDataContainer &tc,
                                 const Curve &cu,
                                 const View3D *view)
{
  const Object *ob = tc.obedit;
  if (!C || !view || !even_handles_mode(t.mode) || (t.flag & T_PROP_EDIT) ||
      t.data_container_len != 1 || tc.custom.type.data || tc.custom.type.free_cb ||
      ob->type != OB_CURVES_LEGACY || (view->flag2 & V3D_HIDE_OVERLAYS) ||
      view->overlay.handle_display == CURVE_HANDLE_NONE ||
      !STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") || !ED_view3d_axismeld_maya_panel(C) ||
      !CTX_wm_region_view3d(C) || CTX_data_edit_object(C) != ob || CTX_data_active_object(C) != ob)
  {
    return false;
  }
  const auto local = [](const ID &id) {
    return !id.lib && !id.override_library && ID_IS_EDITABLE(&id);
  };
  const Scene *scene = CTX_data_scene(C);
  return scene && local(scene->id) && local(ob->id) && local(cu.id) && cu.id.us == 1 &&
         !cu.key && !cu.adt && !ob->adt && ob->modifiers.is_empty();
}

static void createTransCurveVerts(bContext *C, TransInfo *t)
{

#define SEL_F1 (1 << 0)
#define SEL_F2 (1 << 1)
#define SEL_F3 (1 << 2)

  t->data_len_all = 0;

  /* Count control points (one per #BezTriple) if any number of handles are selected.
   * Needed for #transform_around_single_fallback_ex. */
  int data_len_all_pt = 0;

  const bool is_prop_edit = (t->flag & T_PROP_EDIT) != 0;
  const bool is_prop_connected = (t->flag & T_PROP_CONNECTED) != 0;
  View3D *v3d = (t->spacetype == SPACE_VIEW3D) ? static_cast<View3D *>(t->view) : nullptr;
  short hide_handles = (v3d != nullptr) ? (v3d->overlay.handle_display == CURVE_HANDLE_NONE) :
                                          false;
  const eNurbHandleTest_Mode handle_mode = hide_handles ? NURB_HANDLE_TEST_KNOT_ONLY :
                                                          NURB_HANDLE_TEST_KNOT_OR_EACH;

  FOREACH_TRANS_DATA_CONTAINER (t, tc) {
    Curve *cu = id_cast<Curve *>(tc->obedit->data);
    BLI_assert(cu->editnurb != nullptr);
    BezTriple *bezt;
    BPoint *bp;
    int a;
    int count = 0, countsel = 0;
    int count_pt = 0, countsel_pt = 0;

    /* Avoid editing locked shapes. */
    if (t->mode != TFM_DUMMY && object::shape_key_report_if_locked(tc->obedit, t->reports)) {
      continue;
    }

    /* Count total of vertices, check identical as in 2nd loop for making transdata! */
    ListBaseT<Nurb> *nurbs = BKE_curve_editNurbs_get(cu);
    for (Nurb &nu : *nurbs) {
      if (nu.type == CU_BEZIER) {
        for (a = 0, bezt = nu.bezt; a < nu.pntsu; a++, bezt++) {
          if (bezt->hide == 0) {
            const int bezt_tx = bezt_select_to_transform_triple_flag(bezt, handle_mode);
            if (bezt_tx & (SEL_F1 | SEL_F2 | SEL_F3)) {
              if (bezt_tx & SEL_F1) {
                countsel++;
              }
              if (bezt_tx & SEL_F2) {
                countsel++;
              }
              if (bezt_tx & SEL_F3) {
                countsel++;
              }
              countsel_pt++;
            }
            if (is_prop_edit) {
              count += 3;
              count_pt++;
            }
          }
        }
      }
      else {
        for (a = nu.pntsu * nu.pntsv, bp = nu.bp; a > 0; a--, bp++) {
          if (bp->hide == 0) {
            if (bp->f1 & SELECT) {
              countsel++;
              countsel_pt++;
            }
            if (is_prop_edit) {
              count++;
              count_pt++;
            }
          }
        }
      }
    }

    /* Support other objects using proportional editing to adjust these, unless connected is
     * enabled. */
    if (((is_prop_edit && !is_prop_connected) ? count : countsel) == 0) {
      tc->data_len = 0;
      continue;
    }

    int data_len_pt = 0;

    if (is_prop_edit) {
      tc->data_len = count;
      data_len_pt = count_pt;
    }
    else {
      tc->data_len = countsel;
      data_len_pt = countsel_pt;
    }
    tc->data = MEM_new_array_zeroed<TransData>(tc->data_len, "TransObData(Curve EditMode)");

    t->data_len_all += tc->data_len;
    data_len_all_pt += data_len_pt;
  }

  transform_around_single_fallback_ex(t, data_len_all_pt);
  t->data_len_all = -1;

  FOREACH_TRANS_DATA_CONTAINER (t, tc) {
    if (tc->data_len == 0) {
      continue;
    }

    Curve *cu = id_cast<Curve *>(tc->obedit->data);
    BezTriple *bezt;
    BPoint *bp;
    int a;

    bool use_around_origins_for_handles_test = ((t->around == V3D_AROUND_LOCAL_ORIGINS) &&
                                                transform_mode_use_local_origins(t));
    float mtx[3][3], smtx[3][3];

    copy_m3_m4(mtx, tc->obedit->object_to_world().ptr());
    pseudoinverse_m3_m3(smtx, mtx, PSEUDOINVERSE_EPSILON);

    const bool use_even = even_handles_allowed(C, *t, *tc, *cu, v3d);
    EvenHandles *even = nullptr;
    TransData *td = tc->data;
    ListBaseT<Nurb> *nurbs = BKE_curve_editNurbs_get(cu);
    for (Nurb &nu : *nurbs) {
      TransData *head, *tail;
      head = tail = td;
      bool has_any_selected = false;
      if (nu.type == CU_BEZIER) {
        for (a = 0, bezt = nu.bezt; a < nu.pntsu; a++, bezt++) {
          if (bezt->hide == 0) {
            TransDataCurveHandleFlags *hdata = nullptr;
            float axismtx[3][3];

            if (t->around == V3D_AROUND_LOCAL_ORIGINS) {
              float normal[3], plane[3];

              BKE_nurb_bezt_calc_normal(&nu, bezt, normal);
              BKE_nurb_bezt_calc_plane(&nu, bezt, plane);

              createSpaceNormalTangent_or_fallback(axismtx, normal, plane);
            }

            /* Elements that will be transform (not always a match to selection). */
            const int bezt_tx = bezt_select_to_transform_triple_flag(bezt, handle_mode);
            if (use_even && (bezt->f2 & BEZT_FLAG_AXISMELD_EVEN) &&
                ELEM(bezt_tx, SEL_F1, SEL_F3) && bezt->h1 == bezt->h2 &&
                ELEM(bezt->h1, HD_FREE, HD_ALIGN) && !nu.hide && nu.pntsu >= 3 &&
                ((nu.flagu & CU_NURB_CYCLIC) || (a > 0 && a < nu.pntsu - 1)))
            {
              if (!even) {
                even = MEM_new<EvenHandles>(__func__);
                tc->custom.type.data = even;
                tc->custom.type.free_cb = even_handles_free;
              }
              const int side = bezt_tx == SEL_F1 ? 0 : 2;
              even->append(EvenHandle{bezt,
                                      side,
                                      float3(bezt->vec[side]),
                                      float3(bezt->vec[2 - side]),
                                      float3(0)});
            }
            has_any_selected |= bezt_tx != 0;

            if (is_prop_edit || bezt_tx & SEL_F1) {
              copy_v3_v3(td->iloc, bezt->vec[0]);
              td->loc = bezt->vec[0];
              copy_v3_v3(td->center,
                         bezt->vec[(hide_handles || (t->around == V3D_AROUND_LOCAL_ORIGINS) ||
                                    (bezt->f2 & SELECT)) ?
                                       1 :
                                       0]);
              if (hide_handles) {
                if (bezt->f2 & SELECT) {
                  td->flag = TD_SELECTED;
                }
                else {
                  td->flag = 0;
                }
              }
              else {
                if (bezt->f1 & SELECT) {
                  td->flag = TD_SELECTED;
                }
                else {
                  td->flag = 0;
                }
              }
              td->val = nullptr;

              hdata = initTransDataCurveHandles(td, bezt);

              copy_m3_m3(td->smtx, smtx);
              copy_m3_m3(td->mtx, mtx);
              if (t->around == V3D_AROUND_LOCAL_ORIGINS) {
                copy_m3_m3(td->axismtx, axismtx);
              }

              td++;
              tail++;
            }

            /* This is the Curve Point, the other two are handles. */
            if (is_prop_edit || bezt_tx & SEL_F2) {
              copy_v3_v3(td->iloc, bezt->vec[1]);
              td->loc = bezt->vec[1];
              copy_v3_v3(td->center, td->loc);
              if (bezt->f2 & SELECT) {
                td->flag = TD_SELECTED;
              }
              else {
                td->flag = 0;
              }

              /* TODO: make points scale. */
              if (t->mode == TFM_CURVE_SHRINKFATTEN /* `|| t->mode == TFM_RESIZE` */) {
                td->val = &(bezt->radius);
                td->ival = bezt->radius;
              }
              else if (t->mode == TFM_TILT) {
                td->val = &(bezt->tilt);
                td->ival = bezt->tilt;
              }
              else {
                td->val = nullptr;
              }

              copy_m3_m3(td->smtx, smtx);
              copy_m3_m3(td->mtx, mtx);
              if (t->around == V3D_AROUND_LOCAL_ORIGINS) {
                copy_m3_m3(td->axismtx, axismtx);
              }

              if ((bezt_tx & SEL_F1) == 0 && (bezt_tx & SEL_F3) == 0) {
                /* If the middle is selected but the sides aren't, this is needed. */
                if (hdata == nullptr) {
                  /* If the handle was not saved by the previous handle. */
                  hdata = initTransDataCurveHandles(td, bezt);
                }
              }

              td++;
              tail++;
            }
            if (is_prop_edit || bezt_tx & SEL_F3) {
              copy_v3_v3(td->iloc, bezt->vec[2]);
              td->loc = bezt->vec[2];
              copy_v3_v3(td->center,
                         bezt->vec[(hide_handles || (t->around == V3D_AROUND_LOCAL_ORIGINS) ||
                                    (bezt->f2 & SELECT)) ?
                                       1 :
                                       2]);
              if (hide_handles) {
                if (bezt->f2 & SELECT) {
                  td->flag = TD_SELECTED;
                }
                else {
                  td->flag = 0;
                }
              }
              else {
                if (bezt->f3 & SELECT) {
                  td->flag = TD_SELECTED;
                }
                else {
                  td->flag = 0;
                }
              }
              td->val = nullptr;

              if (hdata == nullptr) {
                /* If the handle was not saved by the previous handle. */
                hdata = initTransDataCurveHandles(td, bezt);
              }

              copy_m3_m3(td->smtx, smtx);
              copy_m3_m3(td->mtx, mtx);
              if (t->around == V3D_AROUND_LOCAL_ORIGINS) {
                copy_m3_m3(td->axismtx, axismtx);
              }

              td++;
              tail++;
            }

            (void)hdata; /* Quiet warning. */
          }
        }
      }
      else {
        for (a = nu.pntsu * nu.pntsv, bp = nu.bp; a > 0; a--, bp++) {
          if (bp->hide == 0) {
            if (is_prop_edit || (bp->f1 & SELECT)) {
              copy_v3_v3(td->iloc, bp->vec);
              td->loc = bp->vec;
              copy_v3_v3(td->center, td->loc);
              if (bp->f1 & SELECT) {
                td->flag = TD_SELECTED;
                has_any_selected |= true;
              }
              else {
                td->flag = 0;
              }

              if (ELEM(t->mode, TFM_CURVE_SHRINKFATTEN, TFM_RESIZE)) {
                td->val = &(bp->radius);
                td->ival = bp->radius;
              }
              else {
                td->val = &(bp->tilt);
                td->ival = bp->tilt;
              }

              copy_m3_m3(td->smtx, smtx);
              copy_m3_m3(td->mtx, mtx);

              if (t->around == V3D_AROUND_LOCAL_ORIGINS) {
                if (nu.pntsv == 1) {
                  float normal[3], plane[3];

                  BKE_nurb_bpoint_calc_normal(&nu, bp, normal);
                  BKE_nurb_bpoint_calc_plane(&nu, bp, plane);

                  createSpaceNormalTangent_or_fallback(td->axismtx, normal, plane);
                }
              }

              td++;
              tail++;
            }
          }
        }
      }
      if (is_prop_edit && head != tail) {
        tail -= 1;
        if (is_prop_connected && has_any_selected) {
          bool cyclic = (nu.flagu & CU_NURB_CYCLIC) != 0;
          calc_distanceCurveVerts(head, tail, cyclic);
        }
        else {
          for (td = head; td <= tail; td++) {
            td->dist = FLT_MAX;
          }
        }
      }

      /* TODO: in the case of tilt and radius we can also avoid allocating the
       * #initTransDataCurveHandles but for now just don't change handle types. */
      if ((nu.type == CU_BEZIER) &&
          ELEM(t->mode, TFM_CURVE_SHRINKFATTEN, TFM_TILT, TFM_DUMMY) == 0)
      {
        /* Sets the handles based on their selection,
         * do this after the data is copied to the #TransData. */
        BKE_nurb_handles_test(&nu, handle_mode, use_around_origins_for_handles_test);
      }
    }
    axismeld_curve_length_begin(C, *t, *tc, *cu);
  }
#undef SEL_F1
#undef SEL_F2
#undef SEL_F3
}

static void recalcData_curve(TransInfo *t)
{
  if (t->state != TRANS_CANCEL) {
    transform_snap_project_individual_apply(t);
  }

  FOREACH_TRANS_DATA_CONTAINER (t, tc) {
    Curve *cu = id_cast<Curve *>(tc->obedit->data);
    ListBaseT<Nurb> *nurbs = BKE_curve_editNurbs_get(cu);
    Nurb *nu = nurbs->first();
    EvenHandles *even = tc->custom.type.free_cb == even_handles_free ?
                            static_cast<EvenHandles *>(tc->custom.type.data) :
                            nullptr;

    DEG_id_tag_update(tc->obedit->data, ID_RECALC_GEOMETRY);

    if (t->state == TRANS_CANCEL) {
      axismeld_curve_length_update(*t, *tc, nu);
      while (nu) {
        /* Can't do testhandlesNurb here, it messes up the h1 and h2 flags. */
        BKE_nurb_handles_calc(nu);
        nu = nu->next;
      }
    }
    else {
      /* Apply clipping after so we never project past the clip plane #25423. */
      transform_convert_clip_mirror_modifier_apply(tc);

      if (t->mode == TFM_TRACKBALL) {
        for (Nurb &nu : *nurbs) {
          if (nu.type == CU_BEZIER) {
            BezTriple *bezt = nu.bezt;
            for (int i = 0; i < nu.pntsu; i++, bezt++) {
              if ((bezt->f1 & SELECT) && ELEM(bezt->h1, HD_AUTO, HD_AUTO_ANIM)) {
                bezt->h1 = HD_ALIGN;
              }
              if ((bezt->f3 & SELECT) && ELEM(bezt->h2, HD_AUTO, HD_AUTO_ANIM)) {
                bezt->h2 = HD_ALIGN;
              }
            }
          }
        }
      }

      if (even) {
        for (EvenHandle &handle : *even) {
          /* Capture the actual snapped proposal before alignment can feed the previous
           * frame's opposite length back into the selected side. */
          handle.proposed = float3(handle.anchor->vec[handle.side]);
          if (CU_IS_2D(cu)) {
            handle.proposed.z = 0.0f;
          }
        }
      }

      /* Normal updating. */
      BKE_curve_dimension_update(cu);
      axismeld_curve_length_update(*t, *tc, nu);
    }
    if (even) {
      for (const EvenHandle &handle : *even) {
        if (t->state == TRANS_CANCEL || !even_handles_mode(t->mode) || !handle.apply()) {
          handle.restore();
        }
      }
    }
  }
}

/** \} */

TransConvertTypeInfo TransConvertType_Curve = {
    /*flags*/ (T_EDIT | T_POINTS),
    /*create_trans_data*/ createTransCurveVerts,
    /*recalc_data*/ recalcData_curve,
    /*special_aftertrans_update*/ nullptr,
};

}  // namespace blender::ed::transform
