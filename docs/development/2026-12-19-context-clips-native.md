# 物体右键的 NLA 片段选择授权

沿用 context.component_menu → time_editor → select_clip → exclude_parent / include_parent → exact / all / any / none。只授权八个既有叶行与 context.object. 加相同后缀的精确组合。解析时检查该子树的菜单层级、列表形式和叶命令，防止将父菜单挪到其他入口来复用授权。无命令的灰项仍不执行。

沿用 component_menu_allows_command 进入现有快照、右键树与派发。八条均不属于宽泛选择或改变物体选择的命令，调用前仍经 source_context、component_selected_context 和 component_captured_base 复核。限当前物体模式捕获的已选活动可编辑网格，物体及数据身份、视层、选择或可见性改变时拒绝。继续由原有菜单释放路径调用 Python，不预选、不注册新键、不接入其他热盒全局命令集合。NLA 语义及中文由外层提供。

待验八行实际调用、错配父级及叶名、旧目标失效和非活动指针目标。未测试、编译或生成。
