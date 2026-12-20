# R865 大纲样式的可写回调与 RNA 属性分离

RNA 生成通过后，编译器指出生成的属性符号 rna_Object_axismeld_outliner_editable 与静态回调重名。只将内部可写性回调改为 rna_Object_axismeld_outliner_style_editable，并同步注册字符串。保留现有 Python 属性名、读取回调、可编辑性判定以及样式写入与撤销逻辑。

本轮只复跑受影响的检查并保留首次失败记录。
