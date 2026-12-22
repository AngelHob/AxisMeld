# CAD Mode · #16

在三维视口的模式下拉菜单中提供 CAD Mode。0.1.3 起 Windows 安装包与便携版[随程序交付](2026-12-22-cad-delivery.md)同一份 NURBS 工具及计算内核。用户无需另外下载或启用插件。

## 入口与状态

只在 Maya 面板的模式下拉中追加 CAD Mode。原生项继续由 object.mode_set 的动态枚举生成，兼容骨骼、绘制、只读对象和无活动物体。无活动对象时仍可进入 CAD。切换只改变该窗口内当前三维区域的工具入口，不调用原生切模、写入物体、修改选择、启用吸附或清空编辑缓存。模式选择器旁提供 CAD 工具菜单，即使上方菜单行隐藏仍可使用。正常 Blender 界面继续走原生选择器。

CAD 会话仅在当前窗口、屏幕、区域、三维空间和场景有效，面板回到同一空间可沿用。原生模式变化时退出，显式退出保留进入时的实际模式和未提交编辑。加载文件、卸载时清理会话，状态不写进工程。菜单操作绑定来源，拒绝移到其他区域的旧请求。

## 功能与验证

复用 Blender NURBS 曲线、圆、曲面、精确变换、吸附和测量。按当前模式提供可用项。进入 CAD 时按需注册内置工具菜单和侧栏，物体模式提供 STEP 和 IGES。普通插件列表不新增项目。若已启用兼容旧扩展，沿用已有注册，避免第二次加载。若出现缺包或冲突，显示原因，保留 Blender 自带工具。详细生命周期见[运行时](2026-12-22-cad-runtime.md)。

隔离实窗检查空选择、真实编辑、菜单与原生工具、重复进入退出、不同视口及 Blender 布局。分别验证内置包与已启用旧扩展，不写用户配置。

## 复验

工厂启动、隔离偏好下运行 tests/python/axismeld_cad_mode.py（后台，--python-exit-code 1）。实窗使用 tests/python/axismeld_cad_mode_events.py，开启 --enable-event-simulate 并设置 AXISMELD_TEST_ROOT、AXISMELD_TEST_ARTIFACTS。后者截取无活动对象、原生编辑候选、CAD 工具、退出和左右分屏。模式动作由操作器执行，截图不代表逐个菜单项均已点击。退出使用 Exit CAD Mode，选择实际不同的原生模式也会退出。

早期在 0.1.2 的隔离进程载入开发模块，验证空对象、编辑不丢修改、重复进出、过期来源拒绝、原生模式变更退出和原生界面隔离。随包功能以本次 0.1.3 记录为准。

## 下拉显示

实窗发现普通 Header 菜单是平面标题，会缩短 Object Mode 并缺少选择框与箭头。复用 interface_layout.cc 既有 Maya Header 选择器，仅追加 VIEW3D_MT_axismeld_modes，使用原生宽度和下拉图标。CAD Tools 等普通菜单保持原样。

开发版 testbin 后台再次通过 axismeld_cad_mode.py。ui_dev2/02-cad_mode_events 实窗脚本通过，后续修复后的 visual1/02-edge_style_events/object-on.png 中可见完整 Object Mode 及原生下拉箭头。此截图仅覆盖英文模式名和当前窗口尺寸。

## 内置版验证

在新的隔离配置用 `axismeld_nurbs_integration.py --builtin` 分别运行 events、workflow 和 canopy。实窗菜单与侧栏可用，STEP 放样实体往返、保存重开、导向线编辑、非平面罩体加厚通过。IGES 按默认单位毫米输出 5.3 实体，回读一个六面封闭实体，体积 1.800000027。旧写入器遇到第二个实体失败时，把 12 面覆盖成 6 面。修复后同样的失败发出诊断，文件字节及目录项保持不变。此项未覆盖所有外部 CAD 软件的格式兼容性。

## 原扩展实窗验证

复用 `axismeld_nurbs_integration.py --case events` 的隔离扩展目录、指纹校验及原有工作流。在临时配置中启用经过准备的 NURBS Proto 0.20.1，切入 CAD Mode，调出 CAD 工具菜单和扩展菜单，打开对应侧栏。确认退出后原生工具可用，禁用插件后入口自动消失。用户偏好、插件目录及发布包保持原样。
