# 新建 Maya 场景时报告视图层外的组

基线 eb7fb56ff4f。native_scene.save 不勾仅选中时采集 view_layer.objects。把独占面书签的 A 所在集合排除，保留普通网格 B。set_members.capture 只把映射内网格的目录加入候选，导致面书签和组件快速集静默缺席。无可见标签的物体快速集同样缺席。整物体独立显示书签已有场景目录和 PARTIAL 报告。

仅在 set_bindings.capture 的新建 Maya 全视图层路径增加遗漏提示。保持几何、候选名冲突、来源检查和已有部分成员保护不变。仅检查当前 scene.objects 中未映射网格的系统格式目录，不读取外部场景目录或求解被排除物体的几何。按角色和令牌去重，已在可见候选中的组沿用原诊断。物体快速集复用已读场景目录，不尝试通过名字认领物体。按角色匿名汇总缺席组数量，损坏的系统目录单独给通用提示，不输出未导出名称、路径、令牌或原文。不可发现已无任何目录的组件组。显式选中、来源回写、Max 和按令牌筛选保持原逻辑。

离线三角形夹具比较全量、整组排除、部分排除、同名、跨场景、缺失、损坏和选择/回写/Max。独立后台脚本在工厂空白环境建立真实集合排除，调用 native_scene.save 并只替换 direct.write，核验交给外部写入器的节点和提示。无需 Maya，不读写用户工程，实际格式落盘及重开沿用原有验收。

## 复跑

从仓库根目录运行 `python -B -I -X utf8 tests/python/axismeld_excluded_sets_test.py --fixtures tests/python --members . -v`。基线 5 例中 4 例缺失提示，部分可见已有拦截。候选 5 例通过，原 axismeld_face_bookmark_bindings_test.py --members . 的 12 例通过。

真实宿主由私有桌面 amBg 提供独立 AXISMELD_TEST_ROOT、CONFIG、TEMP 和 AXISMELD_TEST_DESKTOP，使用已部署候选的程序，追加 `--background --factory-startup --offline-mode --disable-autoexec --python-exit-code 1 --python tests/python/axismeld_excluded_sets.py`。默认仅在临时场景内造两个真实三角形，先核对七组，再排除 A，计划应只包含 B、一个点组和一个面书签。三个匿名提示分别对应物体组、三个组件组、一个面书签。选择导出 B 时无提示。证据存为 plan.json。

可选追加 `-- --native ma` 或 `-- --native mb`，每次使用全新目录。仅对已通过计划核验的排除场景额外发起一次真实新建，写出 scope.ma 或 scope.mb 和 report.json，不做独立重开。独立重开由下一个脚本负责。


### 独立重开

对上述脚本生成的可信样例，用 `axismeld_excluded_sets_reopen.py --seed <本次输出目录> --mayapy <mayapy.exe> --output <全新目录>` 另起私有 Maya 后台进程，只打开校验过的副本。禁用脚本节点、引用和用户插件。按 Maya 原生节点、成员和角色核对唯一的三角形、顶点 2 及面 0，确保没有排除项。保留原件、复制件、版本及退出回执。

开发版将同一排除场景分别写成 .ma 和 .mb。两个新文件独立重开均通过，Maya 2026.2 只回选到 `|PublicMesh.vtx[2]` 和 `|PublicMesh.f[0]`，没有排除对象的组。导出报告按类别给出 1、3、1 个未传输组，未包含它们的名称。
