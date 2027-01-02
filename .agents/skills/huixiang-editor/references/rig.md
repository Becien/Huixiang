# Human89 骨名与开放头面

## 一副骨架，两种索引空间

新导出的 Blender 骨架对象与骨架数据块同名 `Human89Rig`，根关节名为 `Root`。`export.json` 用 `Human89 v3` 和 `rig=Human89Rig`。工作流仍可回读旧的 `Akagi_Human89`，原始供体和兼容传输文件名保持原样。

新骨名协议为 `huixiang.body-rig/3`。量体、预制身体库、可编辑工程与身体 FBX 保持同一逻辑顺序和父链。骨名由 `native53/rig_names.py` 在验证源绑定后一次投影，不能直接替换子串。权重索引、绑定矩阵和 20 对颈缝的位置与权重保持一致。

- 主链为 Root → Hips → Spine → Chest → UpperChest → Neck → Head。Root 是额外场景根。原始 LowerBack、Spine、Spine1 依次对应 Spine、Chest、UpperChest。原始 Spine2 是分支 UpperChestAssist，不能当作通往肩或颈的主链。
- 两侧按本人左右加 Left、Right。肩臂为 Shoulder、UpperArm、LowerArm、Hand。腿足为 UpperLeg、LowerLeg、Foot、Toes。原始手指 01 至 05 依次对应 Little、Ring、Middle、Index、Thumb，每指沿 Proximal、Intermediate、Distal。足弓、独立足趾、扭转、调整、颈胸辅助和胸骨保留在 89 骨内。
- 本体中 52 根使用 Unity HumanBodyBones 枚举拼写。Root 和 36 根扩展骨不映射为额外 Humanoid 槽。正式五官的 LeftEye、RightEye 由下游添加，仍是 Head 的两个子骨。模型节点名称与 Unity Avatar 的 humanName 字段分别按各自 API 处理。
- 历史命名归档只读。底层骨架数值资源摘要不因改名变化，新 fitId 同时包含逻辑骨名和实际开口几何。配方按 Human89 语义读取，不替换旧工程或重写旧回执。

## 量体与交件

求解笼保留原 1351 个点，后脑 231 个内部点只用于量体和兼容计算。视窗、材质视图和后台预览都不画补面。使用 measurements.height 或实际体型截面报告，不能从帽、发型或开放边的最高点推算身高。

原样导出先处理颈口，再按已登记拓扑移去补面的 244 个四边面。Face 实物 1120 点、2130 三角。公开点依次对应工作笼的半开区间 [0,1080) 与 [1311,1351)。`export.json.openHead.hairline` 和网格对象的 `HX_Hairline` 保留 28 个有序边界点。眼眶与嘴唇沿用原编号，颈口按映射查找。不要把工作笼直接当导出件。

开放区由独立发壳封接。制作中只检查额角、耳后、后颈的边环及肤面，保持用户的显示与动作。不可用头饰封口，不填回真实皮肤。未带发壳的制作件后脑开口属于交接约定。
