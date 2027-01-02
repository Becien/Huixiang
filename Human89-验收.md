# Human89 单骨架与参数 Skill：复核入口

**能操作的骨架只有一副。** 浏览器即时预览、Blender 精算、配方和原样导出均走 Human89。旧环境变量不再选择骨架，不为旧骨架或身份不明的裸配方生成兼容结果。不改 Git 历史；已明确标记为89的旧整人文件可读取原脸壳模板标签，绝不从脸壳名推断骨架。冻结资产清单中的说明记载原数据来历，不表示仍可输出旧骨架。原始 FBX 仍为提供 UV、法线、源坐标和 275 个形态绑定的美术输入；它不是另一份可选导出。游戏及工作流的引用未随这个仓库修改。

**产物**：从 `Character.json.editable` 打开 `Human89_Character.blend`；基础 FBX 为 `Akagi_Base.fbx`，整身 FBX 为 `Akagi_Combined.fbx`。角色配方仍完整含体型和面部。清理了旧的标识及自动跟随表，没有旧文件别名。

## 2027-01-02 新骨名与发际开口

- [命名与交付约定](.agents/skills/huixiang-editor/references/rig.md)随骨架版本 3 生效。52 根主骨采用 Unity HumanBodyBones 名称。额外根节点和 36 根辅助骨另计。源 FBX 的逻辑索引、父级与蒙皮数据保持不变。历史 89 骨版本 2 可核对原名归档。
- 改名前后的默认、长肢及短身三组造型各九件，逐顶点坐标摘要完全一致。四组真实导出覆盖中立、姿态与两端胸重参数。原生身体、组合 FBX 及各档人体库都由 Blender 重新打开核对。
- 旧代理 1351 点用于求解。网页实际显示 2130 个脸部三角形，UV、区域和索引同长，初始与调参后均无补面索引。公开脸壳 1120 点、2130 三角、28 边发际开口。实际站高与改版前一致。中立导出冷开逐点复核了两套 UV、保留权重、法线、面朝向和颈部接缝。
- 独立控制测试覆盖 71 个原生控件、234 个高级控件、16 个保眼控件和 5 个试戴轴。未变更游戏端，不能据此声称当前 Unity 已支持 Human89 角色。
- 复验可在下方命令之外运行 `python -B tools/test_native_preview.py` 和 `python -B tools/test_export_normals.py`。

## 历史验收 · 版本 2 的封闭头面

|检查|可复查的结果|
|---|---|
|注册表与 Skill|71 个原生设置（66 数值、5 开关）、234 个高级、16 个保眼均逐项有释义；另外 5 个试戴轴、4 种款式和仅存普通层的 8 个 ID 单独列出。详见[技能及逐项索引](.agents/skills/huixiang-editor/SKILL.md)。|
|单轴实际响应|两份新建并冷复开的 Human89 中性场景：71 项原生低/高端在必要的联动条件下改变几何、材质或可见性；234 个高级与 16 个保眼各测 ±0.5，保眼锁区无顶点漂移；5 试戴轴只改试戴件。不是对所有可能组合的承诺。|
|浏览器 / 配方|真实 Chromium 从默认体型页拖动、切换/晚到响应、下载整人 JSON、重新载入、重开页面再载入。另用真实 MCP 发送旧骨架和缺骨架标签的裸配方，均被拒绝，当前提交戳不变。|
|89 骨 FBX 冷重导|读回 89 个骨名与父链，分别驱动 36 个辅助骨。Body 17,567 点（最多4骨）、Face 1,351 点（最多3骨）；最大权重和误差 4.48×10⁻⁸ 以内。颈口20对顶点在中立、点头、扭转三组姿态的最大间隙均为 0。|
|原89造型不应改变|与上一版 e318487 的 89 骨结果用相同输入比较，3组造型、各9个部件，逐顶点最大差不到 0.000003 mm。胸骨再绑定的独立 Blender 摆姿与烘焙结果最大差 0.00025 mm 以内。|
|极端组合|胸骨与体型352组、126组触发安全限幅；单侧外扩42组、另加256组极端组合，未见有效蒙版外横移。检查的是几何、约束和权重，不是美术相似度。|

## 复测

在仓库根目录运行，临时输出目录须不存在。以下命令使用系统 Python、NumPy、Blender；浏览器测试需 Playwright 并设置 `HX_TEST_CHROME` 指向真实 Chromium。

```sh
python -B .agents/skills/huixiang-editor/scripts/check_controls.py
python -B .agents/skills/huixiang-editor/scripts/check_controls.py --geometry
python -B tools/test_manual_recipe.py
python -B tools/smoke_rig89_mcp.py . /tmp/hx89-new --chest --weights
blender -b --factory-startup -t 2 --python-exit-code 3 -P tools/verify_rig89.py -- "$PWD" /tmp/hx89-new /tmp/hx89-bones.json
blender -b --factory-startup -t 2 --python-exit-code 3 -P tools/verify_chest_pose_export.py -- /tmp/hx89-new /tmp/hx89-pose.json
blender -b --factory-startup -t 2 --python-exit-code 3 -P tools/verify_chest_weights_export.py -- /tmp/hx89-new /tmp/hx89-weights.json
```

在云端 Linux 验证。没有运行用户 Windows、Unity、既有下游工作流或对全部组合做美术验收。
