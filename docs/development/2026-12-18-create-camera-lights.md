# 热盒 Create 的相机与灯光

主菜单通过 workflows/rendering.py 的 CREATES、menubar_catalog.ACTION_BINDINGS 和 used_actions 已在原始位置提供相机及定向、点、聚光、区域灯。Maya 主热盒的参考行也带相同 RTC，但其目录没有取得这五个动作。保留主菜单、渲染器灯光入口、工具架和空白右键创建环现状。

仅在热盒 common.create 参考树转换期间同时匹配行 ID 与原始 RTC，复用 menubar_actions 的五个既有动作。Python 和 C++ 均要求行与动作一一对应，原 Options 保留禁用。不将其它创建动作、环境光、体积光或相机绑定开放为别名。不新增最近命令重放。

物体模式、可编辑场景、有效源窗口与 3D 视图 WINDOW 区域及原生 poll 均通过方可创建。热盒先关闭，再走已有 object.camera_add 或 object.light_add，沿用 Blender 添加位置、场景相机处理和默认参数，只有这一个原生撤销步骤。

整合核对：每个 ID 在 Create 主菜单和热盒各一项，分别为同键 action 和 command。保留原热盒指纹时仅将五个正文加入 dialog_leaves。调换灯光类型、把 Options 改成可执行命令均拒绝。物体模式检查相机和 SUN/POINT/SPOT/AREA，每次撤销仅移除刚创建的一个物体。编辑模式和来源失效时禁止添加。
