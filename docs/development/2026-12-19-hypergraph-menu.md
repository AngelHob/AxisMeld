# 超图层级与连接入口

保留 Windows → General Editors 下 hypergraph_hierarchy（HypergraphHierarchyWindow）与 hypergraph_connections（HypergraphDGWindow）两条固定原行。分别打开当前视图层的物体父子浏览、直接输入输出浏览。对象模式允许空选，从列表选择焦点；连接限已支持的修改器、约束与驱动。保留筛选、切焦点、返回及明确选择物体，不写节点或求值，不替换工作区。

顶栏和空格热盒复用 menubar_actions.OBJECT_WINDOWS 的 target、available、run 和来源保护。空选仍返回非空身份元组。顶栏正文和选项都带 editor_subject，热盒松键后核对原窗口与目标。两处原选项的 RTC 为空，只允许原父 ID 与 RTC、空 RTC 子行、严格对应的 .options ID 组合。选项独立打开本次方向和起始焦点选择，不新增菜单节点，不作为裸命令扩展到窗口菜单。C++ 复用固定正文及齿轮的配对检查。

集中手验时关注空选、切换焦点、点击前切活动物体、松键与齿轮打开时的来源，确认两种方向设置互不串用且不改原布局。
