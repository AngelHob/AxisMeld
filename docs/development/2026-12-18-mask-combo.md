# 位移副本与实体 X-Ray 的组合验证

## 路径和假设

以 masked-rollout-20261218/stage 为准。仅假设 view3d_axismeld_components.cc supported_view 去掉 V3D_SHADING_XRAY 拒绝，保留其他限制。isolate-xray-20261218/stage 只测编辑网格自身的面心与框选。原 masked_render_pick 只测普通实体。二者均不证明已生成副本在切换 X-Ray 后仍正确。

- draw_context.cc:887–913、1017–1029 将缺失局部位的副本限制在 DrawMasked，并检查原生可见及可选择条件。draw_axismeld_isolate.cc:179–225 对 VIEWPORT、DEPTH、SELECT_OBJECT、SELECT_OBJECT_MATERIAL 调用 copy_mask。view3d_axismeld_masked_copy.cc:368–420 需要当前会话、身份、拓扑、无栈和原件局部位。失败直接跳过副本。因此失效主要表现为副本漏绘，不能据此证明会退回完整物体。
- workbench_state.cc:78、113、168–178 跟踪透明度和 copy_revision，workbench_engine.cc:244–259、282 让同一批次提交透明着色与透明深度。若其中一个批次未过滤，可能看到排除面、重叠处叠色或错误遮挡。静态审查未找到直接绕过滤镜的 X-Ray 分支。既有实体顶视图未覆盖切换时的缓存。
- view3d_select.cc:2508–2528 的吸管在 X-Ray 走 PICK_ALL，经 :2374–2431 排序和 masked-copy Base 核对。view3d_view.cc:750–804 的优先线框分支需要 use_nearest，普通吸管不走此支。透明模式下不能仅以有对象命中推断槽位正确。左窗重叠位置只有一个有效副本槽；右窗保持实体模式用于确定原生前景。常规对象选择没有吸管的豁免，不能用此测试证明常规点击或吸附。

## 最小增量

对现有 tests/python/axismeld_masked_render_pick.py 增加 --xray 开关，默认入口保持原义。暂存同路径版本用于直接运行，附增量 diff。沿用 Ctrl+1、Ctrl+D、Y 移动 3、四个独立材质槽、真实吸管、截图和私有桌面监控。只有左窗按实际快捷键开关 X-Ray，等待 POST_PIXEL。绝不以直接修改 show_xray 代替。仅在透明阶段自行核对两视区投影，其他阶段继续走原夹具检查。

1. 左窗先在实体模式稳定显示副本，再打开 X-Ray。侧面与前面独占位置必须无像素、无 ID。露出的后面与重叠位置均必须命中实际副本，材质均为 MovedRear。右窗相同位置仍有前面、侧面与完整重叠，原件编辑状态与原选区不变。
2. 同一快捷键切回实体，左窗面集、会话和副本身份均未改变。再次采样重叠位置与排除面。最后退出独显，仅保留一次原生重叠对照。仅确认稳定绘制与实际取样，不宣称捕捉首帧、其他角度、实时拖动或其他后端表现。
3. 单独使用 --case material 与 --case object，不能和 --baseline 混用。缺少有效快捷键、投影改变、无真实绘制或采样不可用均记录失败。沿用主仓 tests/python 作为 --fixtures。

## 串行实测

~~~powershell
$probe = 'tests/python/axismeld_masked_render_pick.py'
$fixtures = 'tests/python'
python -I -B -X utf8 $probe --blender $exe --fixtures $fixtures --xray --case material --output $material
python -I -B -X utf8 $probe --blender $exe --fixtures $fixtures --xray --case object --output $object
~~~

两条命令使用不同的新目录。每次应有 11 个样本，前 8 个开启左侧透显，接着 2 个切回实体，最后 1 个退出独显。核对 result.json、diagnostics.jsonl 与 solid-before、isolated、solid-again、restored 四张截图。测试开关保持原键位与原有默认样本。离线核对了命令行、原样本预期不变、两组新样本期望和四个像素误判反例。开发程序已在私有窗口分别完成物体和材质两组验收，两个回执均通过逐项审计。
