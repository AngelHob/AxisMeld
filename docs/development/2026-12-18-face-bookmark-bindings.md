# M57 · 面书签来源清单和变更筛选

以 M51 的真实模拟三角网格和 M46 的目录编码器组装场景。直接调用 set_bindings.install 与 capture，保留真实成员解析、来源摘要、选择和拓扑过滤。用普通 Python 模拟 RNA、bpy.data 和临时 BMesh，不引入宿主，不执行旧测试类。

1. 将组件快选集、物体书签和面书签一起导入，允许面书签与快选集同名。旧 manifest.sets 只含 quickSets 和 isolateSets 的成员。核验独立 faceBookmarksVersion、faceBookmarks、来源角色、UUID、原名、摘要、所有者和锚点校验值。旧返回三元组保持，stats 只新增面书签计数。
2. 原清单可核实时，未改动不回写。分别检验显式改名、局部删除后保留源组、双物体选择缺一、新旧所有者范围，以及同批快速组和面组分别来自不同网格的证明并集。只对变更且允许写入的组携带拓扑。
3. 原导入没有清单或只有旧清单时，后加本地面书签不得推断为原生组。允许已协商空面目录的工程显式新增。校验伪造清单、批次和跨角色重复来源不能授予回写资格。
4. 真实宿主、保存重开和 Maya 对照由独立集成驱动承担。此处按相对目录加载合入版，开发阶段可用 --fixtures 指向仓库 tests/python，--core 指向 M46 stage、--members 指向 M51 stage、--exchange 指向 M50 的 exchange 目录。先用旧绑定器验证新增场景能检出缺失能力。
5. 无清单时按归属物体警告，不让旧工程为提示而解析面目录。有旧清单时能读取本地面书签名。分开检查两个分支的警告、选择范围和未写入状态。补充跨角色同名占用、已删除源名保护、批次内多组以及多次导入后的名称和归属。

```powershell
python -B -I -X utf8 $test --fixtures D:/source/AxisMeld-phase0/tests/python --core $core --members $members --exchange $exchange -v
```

旧绑定器配 M46、M51 的差异验证已触发预期失败。test_manifest 在 install 不接受 stats 时被拒，test_no_inventory 对旧工程相关面书签未报告 SOURCE_UNTRACKED。两者均在纯 Python 下验证。

## 正向验证

M50 set_bindings.py 为 735A4BA4…，direct.py 为 3C432912…，显式叠加 M51 set_members.py 83847F2A… 和 M46 面目录。首轮无清单测试误将物体名当作应显示的书签名。按实际旧版“不解析目录、只提示归属物体”约定区分后，12 项通过。随后加固无清单时禁止求值及旧清单中同名快选可单独回写的两项，单独复测均通过。

最小提示差异为无 quickSetManifest 的 OldPanelOwner 上存在名为 Panel 的面书签。导出该物体时只提示 SOURCE_UNTRACKED，不写面数据。原提示中 OldPanelOwner 容易理解成组名，建议写明物体上的面书签。没有发现同批三面组、双向名称占用、跨批次同 UUID、部分选择或拓扑证明合并导致的误写。以上不覆盖 Maya 原生文件或 Blender 真实宿主。
