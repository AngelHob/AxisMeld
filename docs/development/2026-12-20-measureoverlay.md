# 当前视区的网格测量值

Show → Viewport → Dimensions 的参考行是 maya.pane.show.viewport.dimensions，空 RTC。Maya 的测量节点在 Blender 中没有同名对象类型。这里按实际功能标为“网格测量值（编辑模式）”，只在此行使用 display.viewport_dimensions。Playblast Display 的 Dimensions 保持原状。

现有 Mesh Display 分别控制边长、边夹角、面面积和面角，原生 space_view3d.py 的 Measurements 面板也可逐项设置。两个菜单共用 axismeld.viewport_filter 及读回状态，不代替四个原开关。任一原生项已开时勾选，点击保存当前四项组合后将其关闭。全关时恢复本视区刚收起的组合，无记录则先显示边长和面面积。用户重新通过原生面板开启任意组合时，以当前值为准。沿用 viewport_hud 的屏幕会话标识和视区地址，不保存活动 RNA 引用或新偏好。仅在显式收起时记录，恢复后移除。跨文件不承诺恢复，原生四项仍归 Blender 视区保存。

原生 overlay_instance.cc 要求叠加与文字可见，overlay_mesh.hh 通过 draw_manager_text.cc 按原生选区和单位绘制。仅在编辑网格且这两个父开关可见时开放，不擅自打开总开关。依照 view3d_axismeld_components.cc 的 supported_view，拒绝在面独显中打开测量；普通局部视图保留能力。只读对象和选择，不改索引、材质、单位、几何、过滤预设、拍屏设置或其它视区。更新失败时恢复原值，缓存只在成功后变化。
