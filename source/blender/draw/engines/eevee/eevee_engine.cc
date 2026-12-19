/* SPDX-FileCopyrightText: 2021 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup eevee
 */

#include "BLI_rect.hh"

#include "GPU_framebuffer.hh"

#include "ED_screen.hh"
#include "ED_view3d.hh"

#include "DRW_engine.hh"
#include "DRW_render.hh"

#include "RE_pipeline.h"

#include "eevee_engine.h" /* Own include. */

#include "draw_manager.hh"
#include "draw_view_data.hh"

#include "eevee_instance.hh"

namespace blender {

namespace eevee {

DrawEngine *Engine::create_instance()
{
  return new Instance();
}

DrawEngine *Engine::sync_selected_lights(const bool enabled)
{
  if (!instance || !instance->used) {
    return nullptr;
  }
  Instance &viewport = *static_cast<Instance *>(instance);
  if (!viewport.is_viewport() || viewport.is_image_render) {
    return nullptr;
  }
  /* Native selection changes already update the depsgraph. A view-only switch can
   * leave both the depsgraph and use_scene_lights() unchanged. */
  if (selected_lights_ != enabled) {
    selected_lights_ = enabled;
    viewport.sampling.reset();
  }
  return enabled ? instance : nullptr;
}

void Engine::free_static()
{
  ShaderModule::module_free();
}

}  // namespace eevee

bool DRW_viewport_material_stats(DRWViewportMaterialStats &r_stats)
{
  const DRWContext *ctx = DRW_context_get();
  if (!ctx || ctx->mode != DRWContext::VIEWPORT || !ctx->view_data_active) {
    return false;
  }
  const DRWViewData &view = *ctx->view_data_active;
  if (!view.manager || !view.eevee.instance || !view.eevee.instance->used) {
    return false;
  }
  const auto &engine = *static_cast<const eevee::Instance *>(view.eevee.instance);
  if (!engine.is_viewport() || engine.is_image_render || engine.is_viewport_image_render ||
      !engine.is_loaded(engine.needed_shaders) || !engine.film.is_valid_render_extent())
  {
    return false;
  }
  r_stats = {view.manager->deferred_texture_request_count(),
             engine.materials.queued_shaders_count,
             engine.materials.queued_optimize_shaders_count};
  return true;
}

using namespace blender::eevee;

static void eevee_render(RenderEngine *engine, Depsgraph *depsgraph)
{
  Instance *instance = nullptr;

  auto eevee_render_to_image = [&](RenderEngine *engine, RenderLayer *layer, const rcti /*rect*/) {
    Render *render = engine->re;
    Object *camera_original_ob = RE_GetCamera(engine->re);
    const char *viewname = RE_GetActiveRenderView(engine->re);
    int size[2] = {engine->resolution_x, engine->resolution_y};

    /* Avoid leaking in the case of multiview. (see #145743) */
    delete instance;
    /* WORKAROUND: Fails if created in the parent scope. Must be because of lack of active
     * `DRWContext`. To be revisited. */
    instance = new Instance();

    rctf view_rect;
    rcti rect;
    RE_GetViewPlane(render, &view_rect, &rect);
    rcti visible_rect = rect;

    instance->init(size, &rect, &visible_rect, engine, depsgraph, camera_original_ob, layer);
    instance->render_frame(engine, layer, viewname);
  };

  auto eevee_store_metadata = [&](RenderResult *render_result) {
    instance->store_metadata(render_result);
  };

  DRW_render_to_image(engine, depsgraph, eevee_render_to_image, eevee_store_metadata);

  delete instance;
}

static void eevee_render_update_passes(RenderEngine *engine, Scene *scene, ViewLayer *view_layer)
{
  Instance::update_passes(engine, scene, view_layer);
}

RenderEngineType DRW_engine_viewport_eevee_type = {
    /*next*/ nullptr,
    /*prev*/ nullptr,
    /*idname*/ "BLENDER_EEVEE",
    /*name*/ N_("EEVEE"),
    /*flag*/ RE_INTERNAL | RE_USE_PREVIEW | RE_USE_STEREO_VIEWPORT | RE_USE_GPU_CONTEXT,
    /*update*/ nullptr,
    /*render*/ &eevee_render,
    /*render_frame_finish*/ nullptr,
    /*draw*/ nullptr,
    /*bake*/ nullptr,
    /*view_update*/ nullptr,
    /*view_draw*/ nullptr,
    /*view_pause*/ nullptr,
    /*view_resume*/ nullptr,
    /*update_script_node*/ nullptr,
    /*update_render_passes*/ &eevee_render_update_passes,
    /*update_custom_camera*/ nullptr,
    /*draw_engine*/ nullptr,
    /*rna_ext*/
    {
        /*data*/ nullptr,
        /*srna*/ nullptr,
        /*call*/ nullptr,
    },
};

}  // namespace blender
