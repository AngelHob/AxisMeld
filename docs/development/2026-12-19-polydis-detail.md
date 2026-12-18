# 多边形显示中的开洞面

本机 Maya 2026 的 defaultRunTimeCommands.mel 将 ToggleHoleFaces 送到 setPolygonDisplaySettings("invisibleFaces")。AxisMeld 的 mesh.subdiv_hole_copy 在副本网格保存布尔面属性，并在细分前按该层删除面，编辑模式则保留完整控制笼。新增 display.hole_faces 只标出这类编辑笼中的开洞面，不把几何裸边、普通隐藏或缺失面当作开洞标志。

ToggleCompIDs 对应 buildDisplayMenu.mel 的 Component IDs → UVs。现有 display.component_indices 已承接 ToggleVertIDs、ToggleEdgeIDs 和 ToggleFaceIDs，不能再拿同一开关表示纹理坐标编号。toggleMetadata 通过当前 stream、member、dataType 调用 showMetadata；现有属性表不提供等同视区标注。本次两行保留原状。

复用 polygon_guides 的 Maya 视区范围、对象身份、深度和透显规则、缓存、场景切换与撤销失效、Reset Polygon Display。仅单个完整开洞副本进入编辑模式后启用，不要求选面。复用 subdiv_hole._binding 的节点连接、修改器和属性名核对，另查实时 BMesh 的布尔面层。启用时没有可见标记则提示。显示只读三角化后的可见标记面，使用半透明色，避开隐藏面、局部视图和裁剪区域。退出编辑模式不显示，数据层失效不复用旧批次，原开关可关闭。只改变本视区会话状态，不改变几何、隐藏、选择、修改器、材质或渲染。

待统一实机观察。双视区在一个开洞副本上显示差异，隐藏与恢复、追加及移除标记、撤销重做、复位、同名无节点结构面层不可冒领。
