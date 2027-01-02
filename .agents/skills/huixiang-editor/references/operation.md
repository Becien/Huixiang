# 从实际操作到验证过的交付

## 状态与文件不要互相代替

|对象|如何识别/使用|不证明什么|
|---|---|---|
|产品注册表|huixiang_catalog：nativeControls、controls、lowerFace.controls；rim4.lashes 另列。|注册了≠在此值、此门控下看得见。常用/全部重复计数是错的。|
|当前精确提交|huixiang_state：最新 stamp、实际 recipe、health，可选 include_mesh；几何处于已校验状态；不同会话的 stamp 不通用。|不是磁盘正式配方，也不等于已导出。|
|拖动/草稿|独立浏览器复用真实原生形态、骨变换、材质，加速高阶附件联动；高级 huixiang_draft 只接受面部 values，返回校正前预测，不写提交；它没有 native 参数。想预览原生体型用独立网页；只用 MCP 时先保存旧状态，用 huixiang_apply 提交并取得新 stamp，再比较。|即时预览不是 Blender 冷回读，后者可能限幅/拒绝。|
|手动恢复|独立页面按进程/文档备份底座＋草稿或未保存提交。提示继续/忽略；活动会话和已解决备份不提示。|不是命名配方，不应交给另一台机器当正式结果。|
|普通完整配方|外层 schema=huixiang.portrait/1、rigProfile=human89、版本、权重指纹、ordinary、values；可附 lashGuide 或受约束 lowerFace。ordinary 包含 native_preset 和完整 face53_v09。|没有任意路径/顶点/试戴网格。weights 是语义版本校验，不是用户可直接刷的蒙皮数组。|
|可携手动文件|huixiang.manual-file/1、rigProfile=human89、recipe；只读取完整文件，500000字节上限，拒绝重复键/NaN/错骨架/坏版本。不带标签的裸 recipe 不接收；老手动**明确标为89**的封套可识别其未带内层标签的老 recipe；相同面壳的旧模板名可更新，不改变保眼锚点或权重校验，也不证明骨架身份。|不能用一个原生 v2 preset、单独面部 JSON、导出目录或“猜它是89”冒充完整配方。|
|命名保存和导出|huixiang_save 将已提交的整套造型保存为新名 .hx.json；load 重建；手动页可保存可携副本。huixiang_export 另外生成模型、配方、导出报告等，以返回的 folder/fitId 为准。|自动应用、命名保存、模型导出、下游集成是四件事。|

开关按 JSON true/false 提供；数字用原生整数或面部规范化的有限数，不要发字符串。一个 stamp 被先前操作更新时重读状态并核对 recipe；不覆写别人的新调整。网页版独立启动默认体型，切体型/修脸用同一会话，最近值在停手后自动精确提交；保存/导出会等待；错误保留原提交，请修改或撤销。独立窗口用最后一个页的租约退出，live.py 和 start.py server/MCP 不跟最后一个标签退出。程序化连接用 `python -B -s -X utf8 start.py mcp`，BLENDER_BIN 指到可执行文件，用受支持的 Python、NumPy、MCP，并保证 Blender 的 Python 能找到 SciPy。不是把 stdio 日志当 MCP 请求。

## MCP 路线（18 项）

1. `huixiang_catalog` → `huixiang_start`（source=Base，可选 native）→ `huixiang_state`。导入改用 `huixiang_import`（完整 recipe）或 `huixiang_load`（库内名）。不要把普通层115个值直接塞进234个顶层字段中。**有 stamp 的后续操作只使用最新响应值。**
2. 草拟场 `huixiang_draft`、正式提交 `huixiang_apply`。例如传 `{"stamp":"<当前>","values":{"cheek.lowerSweep":0.15},"native":{"CustomizeShoulder":52}}`，MCP 下默认稀疏更新；单项0清除高级系数，replace=true 才替换整个高级集合。原生值是该项各自的数值，不用0普遍复位。精确提交必要时新建原生基座，表面校正、附属件跟随、写入再复开。几何不通过时保留上一份有效结果。
3. 量测与比较：`huixiang_body_profile` 量 T 姿前/侧轮廓而非腰胸臀周长；`huixiang_face_review` 看眶缘、口鼻颏实际毫米和形状变化，不是自动美术打分。`huixiang_preview` 回传真正提交或 before 基座的渲染。脸/全身可选任意许可 yaw；局部 half/torso/hands/feet/wrist/elbow/knee 仅0/40/90°；trial 和 socket 仅 face，分开使用，试戴用 parts=true、clay=false。
4. `huixiang_style` 的 amount 是0..1的预设强度，通过 commit 控制是否提交；`huixiang_blend` 在当前身体上混合一个普通配方或命名造型，name/recipe 二选一。`huixiang_rim` 决定四边、单眼、毫米目标、试戴款式，默认只预演。`huixiang_lash_source` 只导独立未绑定的已提交样式。
5. 需要定稿时用 `huixiang_finish`（先 commit=false，看 before/after/capped；想保留数值时不做 auto）。在保眼之前完成定稿；`restore` 只对仍符合该记录的当前值恢复，不能撤销后来的手动编辑。`huixiang_lower_face` 接受本层16项，默认预演；commit=true 后看 proof.protected、眼片/眼眶峰值与 anchor_sha。重改底脸先用新名字保存，之后 values={}、replace=true、commit=true 移除保眼，再进行普通定型；否则拒绝，不复制层或偷换锚点。
6. `huixiang_save` 保存已提交参数。要一模一样交付用 `huixiang_export` + purpose=exact（避免默认 auto 在部分新造型上自动增加胸型三项）。auto 在 pending_fit 时可定稿；character 允许对已有未标记设计做一次定稿；flat 保留平胸设计；exact 不改状态。已标记的自动定稿不重复乘。不要将 API 预演值、体型测量、预设强度或试戴视图当作已导出的模型。

联机工位以 `screen`、`synced` 和同号 `stamp`、`visibleStamp` 确认提交已经绘制。`hidden` 为真表示标签页在后台。失去同步时仅使用同工位的 open，请勿连续开页或重发已提交的滑块。保眼提交仍留在统一视窗，手调保护层使用专项入口。

## 导出与质量验收

- 本版输出 `Human89_Character.blend`，无旧文件名别名。按[骨名与发际边界](rig.md)核对开放后脑、发际环、站高与骨架版本。`Akagi_Combined.fbx` 是整身；`Akagi_Base.fbx` 与 `Akagi_FaceParts.fbx` 是拆分方案，不要双重导入。分开的面部件为静态件，试戴不会替换原装。导出中立形体保留骨架和真实蒙皮，造型已烘焙；未绑定形态动画、未验证游戏物理/表情或Unity效果。若有游戏侧工作需求要单独做验收。
- 同一 fitId 的 Character.json / export.json / geometry.json / Portrait.hx.json / Contour.report.json 一起读。按 rigProfile=human89、rigSchema、89个实际骨名及父链、rigData_sha256 核对 manifest，再重新打开 .blend / 重新导入 FBX 检查实际骨、权重及几何。产物内不应存在旧兼容字段 runtimeDrive 或 legacyBoneCount；不能只改文件名或信控制面板的描述。后续驱动骨必须在游戏侧另行建立与验证。
- 导出同时生成 `BodyLOD.blend`，只含本人 89 骨和 Field、Lite 的 Body。两档从主档已提交的身体直接取值，不对低档再套一次滑块或减面。核对 `export.json.bodyLOD` 的 fitId、拓扑版本、两档对应表和文件摘要。装配在穿鞋静置确定后按保留点与面角同步位置、UV、权重和法线。材质与五官由后续装配提供。早期导出可按原版读取，新分档单需要整套新导出。
- 回归颈部与法线时，将 `BLENDER_BIN` 设为 Blender 可执行文件，在绘相仓库运行 `python -B tools/test_export_normals.py`。测试在临时目录导出默认体型，重新打开 Blender 工程，对照颈部以外的逐面角法线、两套 UV、权重和骨架，再导入两份含身体的 FBX。该测试也冷开人体库，复核拓扑、原始面角、法线、关节变形与表面距离。可对单次导出执行 `blender -b --factory-startup --offline-mode --disable-autoexec --python-exit-code 4 -P tools/test_body_lod.py -- <导出目录>`。求解原网格的位置记录在 `huixiang_work_cage_positions`，导出后的实际位置记录在 `huixiang_positions`，颈部处理范围以 `huixiang_final_surface` 为准。未知索引属性仍须中断导出。
- 白模和线框检查拓扑，着色检查材质，去件时看裸眼眶，试戴只作为眼部轮廓参考。用同姿势、同相机/焦距/分辨率/尺度/配色，至少正/斜/侧，处理背部或枕骨再加背面；原图缺的视角标为推定。热图是相对普通基座的位移，不直接代表好坏。
- 高级提交看 cold_read、added 新增接触、精度、rim_max_mm、耳根误差、应变/法向、覆盖、拓扑/UV/权重/骨架不变；不能把“没有新增交叉”说成原模型所有接触都为0。保眼检查同一底脸下眼眶、眼片、眉睫、耳、颈口、Body 的哈希/逐点相等，不只比较截图。体型端点除几何外，看实际受影响骨、关节位置、局部圈权、蒙皮归一与最多4槽；以实测毫米/角度收尾。
- 不混为一谈：①字典接受了字段；②单轴在基座上产生预测响应；③组合精确提交且复开；④FBX冷重导/动画探针；⑤角色审美与Unity真实运行。下游没有做就如实写没有做。
