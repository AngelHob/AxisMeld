# 变形器权重入口的适配边界

## 处理决定

保留 maya.modeling.deform.export_weights 和 maya.modeling.deform.import_weights 的灰项。保留已有原生顶点组和场内权重传递入口。当前不新增读写协议、自动同步、专业绑定操作或格式转换。

## 依据

- Maya 2026 startup/defaultRunTimeCommands.mel 15105–15125 调用 performExportDeformerWeights 和 performImportDeformerWeights。others/performExportDeformerWeights.mel 378 起选择变形器及 XML 或 JSON，others/performImportDeformerWeights.mel 435 起选择目标变形器、映射方法、是否忽略名称，skinCluster 可额外归一化。即使选 JSON，也没有理由认为任意顶点组 JSON 可以互读。
- scripts/startup/bl_ui/properties_data_mesh.py 34–35 是当前组副本及复制到所选物体。source/blender/editors/object/object_vgroup.cc 3744–3786 的后者替换目标整套组，多物体可部分成功仍 FINISHED。scripts/startup/bl_ui/space_view3d.py 3830 的 object.data_transfer 是场内权重传递。上述路径均没有指定变形器文件往返语义。
- AxisMeld 的 modeling_gaps.py 将两项列为 M3-P-DEFORM-02。已有 transfer_attributes、skin_weight_ops 不能承担修改器文件导入导出。
- GitHub [Weight Sync Manager](https://github.com/evilmushroom/Weight_Sync_Manager/blob/main/Weight_Sync_Manager.py) 使用全网格顶点组 JSON，提供重新同步。[许可证](https://github.com/evilmushroom/Weight_Sync_Manager/blob/main/LICENSE) 为 GPL v3。其作用范围大于当前单个修改器的局部编辑，也没有确认 Maya deformerWeights 兼容性。未复制源码或部署插件。

## 需另行决定的范围

可考虑新增明确标为「修改器顶点组本地备份」的独立操作。限制到单用户本地静态网格，指定当前修改器直接引用的单一未锁定组，保留已有组的精确成员、零权重与缺席的差别，不改活动组或其他引用。仅凭组名或点数无法证明可恢复，重排顶点、删除重建同名组、撤销分支及其他修改器共用都会误写。还需处理新组可能被骨架或其他按名读取的数据自动识别的问题。没有可靠办法证明依赖独占和逐点身份之前，不自动向网格添加备份组或覆盖原组。若只需查看和调整权重，仍使用原生顶点组面板。
