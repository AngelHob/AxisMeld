# Shift+右键组件菜单选项配对

view3d_axismeld_hotbox.cc 在生成预选快照之前递归检查整个径向菜单和伴随菜单。即使某格当前不可用，它仍是 command 节点。Python 新增的选项未全部登记会连同不相关的正文一起拒绝。对象伴随菜单的登记由独立补丁处理。

- 径向补点域 average、边和面域 extrude 共三格。边与面共用 mesh.extrude_region.options。对编辑网格的所有径向选项，校验域、相对行和命令，入口及释放复用。普通正文、对象命令仍走原有检查。
- 伴随补三域 connect_components、点域 apply_color、面域 extract 与 duplicate 共六格。连接选项统一为 mesh.connect_path.options。Python 将选项别名解析与登记复用同一函数，防止只生成子格却漏过域判断。
- 空选创建的 mesh.create_* 选项和 tool.empty_poly_build.options、普通右键 selection.similar.options、转换菜单 selection.contiguous_edges.options 已有匹配规则，不放宽许可。
- 保留 requires_explicit_selection 的双重保护。无选区时热盒能力快照禁用参数格，edit_preselection.execute_target 仍在选择写入前拒绝参数格。现有可预选正文不变。

在原生真实目录回归中递归核对三域选项和全部伴随命令，另查同域错误行和跨域错误转发。实窗按点、边、面各打开一次，再在无选择时核对参数格禁用、普通正文仍可预选。此阶段不执行测试。
