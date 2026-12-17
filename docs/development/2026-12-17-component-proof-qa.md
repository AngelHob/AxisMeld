# 四孔板几何基线与合并继承验收

## 两个参照

保持原生产试验的 9 个用例、原字段和判定全部不变。合并中央公共边时，原几何参照检查边完整长度与面完整面积，要求 25 项未变且 11 项拒绝。只有该次严格回放在测试进程内临时令 component_merge.resolve 使用 inherit=False，仍由真实选择操作器执行。离开作用域后恢复原绑定。保留 cuts.json、merge.json 及 result.json 的原字段和九项严格断言，汇总仍是 313 次几何精确和 11 次保护。

独立加载无标记 control.blend，在编辑前用坐标提取每条原边的两个端点和各面实际环序。按资产构造中固定的两个端点精确合并到 (12.5, 5, 1)。仅消去相邻重叠点，面环只规范起点，不颠倒绕向。确认编辑后的无标记网格内每个后继唯一、两原点与公共边已消失。独立加载带集的 sets.blend 重演合并，用未经替换的产品默认操作器回选 36 组。每项核对选择模式、实际坐标、端点、面环与唯一性；拒绝时核对选择、隐藏、活动面和选择历史。两侧回到物体模式后再次比较几何、UV、材质、顶点组、形态键、修改器及用户属性。

独立结果为 25 项原样、8 项可验证后继和 3 项拒绝。八项后继必须正好是两条邻边和六张邻面，其中两张四边面缩为三角形；不可用总数代替成员核验。其余八个操作由两种统计共享相同的真实产品结果。36 次中央合并额外回放产生 360 次实际选择请求，两套统计各 324 项，不把两者相加。

## 相关测试审查

直接调用 component_merge.resolve 的单测只验证严格分支。保留原始相邻合并拒绝，检查其默认契约与产品默认入口的区别。另检查建模测试中的成员合并、替身后再合并及非目标岛合并。仅当实际输入含有可继承成员时才添加独立的第二种判定，不替换旧拒绝要求。验证在 cpu01 的独立复制件中运行，安装只替换隔离候选的三份脚本，不改源目录、原安装件或 stage。

## 安装副本结果

早期证据编号为 `work/topology/next/production`。candidate 是 cpu01 的独立物理复制，使用候选的 component_collapse、component_merge 与 component_sets。未通过 Python 模块搜索路径覆盖产品模块。验收程序 SHA-256 为 6f3ff16cb4a8428a5b3894fc0dc9872967c1bb923a47a3c9f262bbd39becbcc7，最终生产脚本为 b06f1a28eab54580937d4f9af6e92552d3e10137903043f5df55eabe89fc35bb。仅 CPU 离线后台，配置与临时文件均隔离。

- p02/result.json 的 stages.cuts.geometryBaseline 为 exact 313、rejected 11。逐一比对上一版 cpu01 的 next/baseline/cuts 下九个单项 JSON 与 cuts.json，十个解析结果与本轮全部相等，旧字段及验证均保留。
- stages.cuts.productMerge 为原样 25、继承 8、拒绝 3，changes 为空。p02/cuts/merge-product.json 保留每组原有面环或端点、由无标记网格核实的投影、默认选择操作器返回的实际结果。两份记录逐组核对，旧版 11 个拒绝项恰好是新版 8 个后继与 3 个拒绝项，且两次无集、带集的用户属性摘要均一致。
- 安装件的 axismeld_component_collapse.py 使用 p02 作为基线，不启用 --workspace，五次独立后台通过。详见 installed-collapse/result.json。
- 原样运行 axismeld_component_merge.py --production，merge01/reopen/events.log 显示远端 36、近处 25，符合严格 resolve 默认值。原样运行 axismeld_component_modeling.py --local，modeling01/console.log 通过。其 merge_member 旧版 V1 没有逆收缩所需的面来源，混合集中包含丢失点和塌缩边，共享边就是被收缩的边，仍应拒绝。原样运行 axismeld_component_adversarial.py，adversarial01/events.log 中 REVIEW 为空。替身合并不能还原原图，旧式异岛合并缺少来源，都没有合法的新增后继。这三个测试无需更改原断言。

## 复跑

将生产脚本与 axismeld_test_environment.py 放在同一测试目录。安装件需包含三个继承模块。使用不存在的新输出路径。

```powershell
# 仓库根目录。AXISMELD_EXE 指向解压或安装后的程序。
$exe = $env:AXISMELD_EXE
$out = Join-Path ([System.IO.Path]::GetTempPath()) ("production-" + [guid]::NewGuid().ToString("N"))
python -B tests/python/axismeld_component_production.py --blender $exe --output $out
python -B tests/python/axismeld_component_collapse.py --blender $exe --baseline $out --output "$out-collapse"
python -B tests/python/axismeld_component_merge.py --blender $exe --production "$out/sets.blend" --output "$out-merge"
python -B tests/python/axismeld_component_modeling.py --blender $exe --local --output "$out-modeling"
python -B tests/python/axismeld_component_adversarial.py --blender $exe --output "$out-adversarial"
```
