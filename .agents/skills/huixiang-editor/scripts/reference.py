"""Compare the skill's searchable field tables with the production Python registries; no Blender, writes only on --write."""
from pathlib import Path
import sys, argparse, collections, re
HERE=Path(__file__).resolve().parents[1]
ROOT=HERE.parents[2]; sys.path.insert(0,str(ROOT/'Face53_Studio'))
from native53 import state
from face53 import common
from atelier13 import schema,lower_fields,rim_core,fields13
from collections import Counter
# Reviewed against native53/{shape_driver,geometry,materials,chest_weights,chest_width,chest_pose,body_topology,contact}.
NOTES = """
CustomizeHeight|厘米标尺，160 对应根缩放 1；绕足底平面等比缩放，四肢比例、颈长可再次改变总高；不是身高测量锁。
CustomizeAdjustHeight|开后由身高驱动头骨比例与下半脸软/成熟形态，手动头比、下半脸值保留但不参与。
CustomizeHead|关闭身高联动时，头骨局部比例 0.8→1.2；与身高根缩放相乘，小头会衰减粗颈形态。
CustomizeNeck|颈骨沿身体向上轴移动，FitNeck 补偿颈部过渡；并非单纯拉伸颈面。
CustomizeNeckThick|细/粗两个 CK 形态在 50 分界；小头＋粗颈时减轻宽度以避免挤压。
CustomizeShoulder|沿左右方向移动双上臂根并驱动 FitShoulder；窄肩侧受手臂粗度与胸廓宽度的缓冲。
CustomizeLegInterval|移动双大腿根并作内收/分开适配；腿靠拢时根据粗大腿、粗小腿额外修正。
CustomizeUpperBody|改变腰背躯干粗细；宽侧受腰围增量抑制，并按胸部体积插值躯干随动。
CustomizeUpperBody2|改变胸廓宽窄（不是胸部体积），联动肩宽补偿与胸廓随动。
CustomizeUpperBodyLength|伸缩腰椎段并补偿表皮；短端 −20%、长端 +40% 作用于登记骨段，不是全身百分比。
CustomizeUpperBodyLength2|伸缩上躯干胸段并补偿表皮；短端 −20%、长端 +40% 作用于登记骨段。
CustomizeWaist|由原腰围向外加宽，无负向；与宽躯干互相衰减，腰胸过渡按体积锚点插值。
CustomizeButt|臀部小/大形态；大于50还混入 Flatten 补偿，非整体等比缩放。
CustomizeArm|改双臂围度，不增减骨长；粗臂时会影响窄肩修正。
Limb.ArmLength|调整前臂、手的相对骨段长度倍率 0.8→1.2；FitArmLength 修正表皮，不改手指长度。
CustomizeThighs|改变大腿粗细；并腿时与 FitCloseThigh 联动。
CustomizeThighsLength|在髋膝段改变长度，影响髋高并联动 FitThigh；短/长端 −20%/+40%。
CustomizeLowerLeg|改变小腿粗细；并腿时与 FitCloseCalf 联动。
CustomizeLowerLegLength|改变踝膝段长度并用 FitShin 补偿；短/长端 −20%/+40%。
CustomizeBoobs|合并后的唯一体积轴，50 是原参考；驱动母形、廓面随动、阴影门控与角色实际胸骨蒙皮，不是 mL。不再加算两个废弃轴。
Bust.Depth|以50为中性，使廓面收压/前突；实际增益依基础体积，体积0时该形态系数为0。
Bust.Shade|改变 RibMask 的下缘着色强度，不改网格；输入0无此加深，体积低于50时随之衰减。
CustomizeNipple|材质极点沿成形的局部方向偏移，0..100 映射 0..6 mm，不再以50为中性；与体积无关，补偿身高，不是胸骨权重。
Form.FaceRound|给整脸母形加圆；被饱满脸颊和较方下颌衰减，还会削弱颏圆独立项。
Form.ChinRound|由原颏尖向圆钝增加，不是颏宽；整脸圆润越高附加增益越低。
Form.ChinWidth|以50为 CK 中性，收窄或向左右展开颏部，不直接拉长下巴。
CustomizeChinLength|切换短/长颏两侧 CK，与颏宽及整脸比例独立输入。
Form.Jaw|控制下颌角宽，不是颏尖宽；超过61的宽侧随整脸圆度、颊丰度衰减。
CustomizeCheekFat|50分界，低值偏削，高值填充脸颊；丰满端受整脸圆度和方颌抑制。
CustomizeLoliFace|长窄/短圆基础母形，不代表年龄；仅在关闭头部随身高联动时由此项直接驱动。
Form.Round|原颅顶到圆顺。颅高、侧宽、枕深的组合越极端，越会自动补圆，0不保证无补偿。
Form.Height|颅冠压低/抬高，改变颅形而非整个头的位置；大偏差参加颅顶圆顺补偿。
Form.Width|颅侧变窄/变宽，改变颅形而非全头等比；参与颅顶圆顺补偿。
Form.Back|浅/深枕部头型；侧视或后斜视判断，参与颅顶圆顺补偿。
CustomizeEarElf|逐渐增加尖耳形态；不是耳根间距、头侧宽度或独立耳骨旋转。
Form.NoseDepth|以50为中性推鼻尖向后/向前；不是抬高整个鼻体。
Form.MouthWidth|原生有符号 CK 收短/加宽口线；不同于保眼层按当前唇宽的比例换算。
Form.MouthHeight|以50为中性升降闭口位置；与鼻长、颏长分开。
Form.MouthArc|使中立嘴角下垂/上扬；静态五官，不是表情动画。
CustomizeYaeba|开关同时驱动左右虎牙 CK 且决定 Fangs 可见性；非左右独立开关。
CustomizeEyeSize|眼眶大小以50分大小形态；出厂默认30，不是虹膜大小。
CustomizeHitomiSize|单独调整虹膜，驱动 Pupil_Big/Small；与表达层输入合成的枢点为30，不是出厂默认50。
CustomizeTareme|使眼尾下垂/上挑，以50分两侧，不能取代四段眶缘局部编辑。
CustomizeEyeDist|原生两眼靠拢/拉开，区分全眼横移和单眼跨度。
CustomizeEyeHeight|下移/上移眼组的原生母形；出厂100不代表中性50。
CustomizeEyeDark|显示眼下阴影片并驱动 EyeDark 母形，非眼线/睫片或睫色。
Form.BrowHeight|原生眉条升降；真实表面 BrowContact 后续校正其位置及13条接触轨。
Form.BrowTilt|以50为中性，使眉尾下垂/抬高；眉附着另行校正。
CustomizeMayuThick|眉条两端细/粗母形，不改变眉毛 RGB。
CustomizeMayuDog|加重八字眉的轮廓；0表示不追加该形态，非眉尾倾斜的同义词。
CustomizeMatsugeThick|加薄/加厚原配睫毛几何；不编辑试戴 lashGuide。
CustomizeMatsugeLength|缩短/加长原配睫毛几何；不等同于试戴眼尾长度。
CustomizeEyePattern|50组纹样的索引，不是强度；异瞳关时双眼同图，开时此项为右眼；原虹膜模式忽略两图案。
CustomizeOddEye|开启后左眼使用单独索引；两侧索引相同或用原虹膜时开关可能无可见差别。
CustomizeEyeLeftPattern|左眼用的50组纹样索引；仅异瞳开且未用原虹膜时有可见效果。
CustomizeSkinColor|19色板索引（编号不表明由浅到深）；用预设基础色及阴影色，自定义肤色时此编号不生效。
CustomIsSkinColorFree|关用19色板，开用自选RGB并衍生阴影色；切换不抹掉闲置一侧数值。
Bust.OuterWidth|每侧绕自身峰点沿 X 横向压窄/摊宽；不是双侧整体平移、开胸角、胸廓宽或旧 Bust.Breadth 的 XYZ。
ChestPose.Angle|双侧 Inner 胸骨仰俯，Outer 保持相对关系；50中性，低/高请求各 −/+12°，极端组合可共同衰减。
ChestPose.Spacing|左右镜向偏航使两胸靠拢/分开，是角度不是距离；50中性，最大12°/侧，极端组合可被限幅。
ChestPose.Horizontal|各侧胸骨沿 X 向内/外平移；50中性，0/100 各请求 −/+15 mm/侧；与角度或横向展宽不同。
ChestPose.Vertical|胸骨整体下/上平移；50中性，0/100 各请求 −/+20 mm。
""".strip()
native_notes=dict(line.split('|',1) for line in NOTES.splitlines())
for prefix,obj in [('CustomizeSkinColor','皮肤（仅自定义模式）'),('CustomizeEyeBlowColor','原装眉毛'),('CustomizeEyeLashColor','原装睫毛')]:
    for ch,color in zip('RGB','红绿蓝'):
        native_notes[prefix+ch]=f'设置{obj}的{color}色分量；8位sRGB数值，和其余两色共同生成基础及阴影色，不改几何。'

def head(title,intro,columns):
    return [f'# {title}','',intro,'','| '+' | '.join(columns)+' |','|'+'|'.join('---' for _ in columns)+'|']
def row(*fields):return '| '+' | '.join(str(x).replace('|','／').replace('\n',' ') for x in fields)+' |'
def native():
    fs=state.active_control_specs()
    assert len(fs)==len({f['id'] for f in fs})==71 and sum(f['toggle'] for f in fs)==5
    assert {f['id'] for f in fs}==set(native_notes)
    lines=head('原生：71 个设置','每行是一个实际 native 控件。输入原生整数（非百分比，除非另注）；5 个开关在配方中是 JSON 布尔。表中默认是出厂值，不自动等于无形变位置。每个标签的工作区：体型＋胸型在体型·胸型；色彩的肌肤组在肤色，其余色彩在眼眉睫色；脸部在基础五官。传给 MCP 的位置为 native，不是 values。', ['ID / 名称','页 · 组','范围；默认','低→高','作用、单位、联动'])
    for f in fs:
        i=f['id']
        if f['toggle']:bounds='布尔；'+('true' if f['initial'] else 'false')
        else: bounds=f"{f['min']}..{f['max']}；{f['initial']}"
        lines.append(row(f"`{i}` {f['label']}",f"{f['tab']} · {f['group']}",bounds,f"{f['low']} → {f['high']}",native_notes[i]))
    return lines

NEG = """skull.breadth:顶骨内收;face.midLowerSplit:鼻底提高，下庭相对长;cheek.zygWidth:颧峰内收;cheek.buccalWidth:口角侧颊内收;cheek.buccalDepth:减薄前外颊;cheek.lowerSweep:下颊中段收窄; jaw.angleWidth:下颌角收窄;jaw.chinLength:颏底上收;jaw.chinRadius:独立尖化场;orbit.width:两端向眼中心收拢;orbit.aperture:上下缘中段靠拢;orbit.tilt:外角低、内角高;lid.upperPeakU:弧峰往鼻侧;lid.innerOpen:减小内段开度;lid.outerOpen:减小外段开度;nose.tipDepth:鼻尖后收;skull.height:压低冠顶;skull.backDepth:枕部变浅;skull.foreheadBulge:额头收平;face.breadth:面罩横向收窄;face.height:缩短面罩;jaw.angleHeight:下移转角;jaw.cornerRound:转角变锐;jaw.chinWidth:颏侧内收;jaw.chinProjection:颏尖后收;orbit.spacing:双眼靠近;orbit.height:眼眶下移;orbit.depth:眶周向前;lid.openBias:开度向下分配;lid.upperFlat:缩短平顶;eyePart.irisScale:虹膜缩小;brow.clearance:眉条下移;brow.tilt:眉外端降低;nose.length:鼻底上移;nose.rootDepth:山根后收;nose.tipLift:鼻尖下转;mouth.width:口裂变窄;mouth.height:口组下移;mouth.projection:口周后收;mouth.cornerY:嘴角下移;nose.vertical:鼻体下移，负侧饱和;midface.eyeBandHeight:眼带下移;jaw.submandibularLift:颌底后下侧下移;mouth.mentolabialProjection:收深唇颏沟"""
neg={k.strip():v for k,v in (x.split(':') for x in NEG.split(';'))}
for n in ('innerCanthus','outerCanthus'):
    for suffix,value in [('X','向鼻侧移'),('Z','降低眼角'),('Depth','向前凸')]:neg['orbit.'+n+suffix]=value
for n in ('upper','lower'):
    neg['lid.'+n+'Height']='睑弧中段降低';neg['lid.'+n+'Depth']='睑弧中段前凸'
neg['lid.lowerPeakU']='低位形态移向鼻侧'
for k in common.IDS:
    if k.startswith('rim.'):neg[k]={'lateral':'向鼻侧移','vertical':'下移','depth':'前凸'}[k.split('.')[-1]]
    if k.startswith('shell.'):neg[k]={'depth':'后收','width':'两侧内收'}[k.split('.')[-1]]
EXTRA_NEG = {
'eye.growth':'减少上下开度','eye.fan':'横向缩窄','eye.depthSweep':'外角后、内角前','eye.crestLean':'上缘向内、下缘向外','eye.capPitch':'上缘后、下缘前','frame.projection':'整组后移','frame.drop':'整组上提','frame.undersideForward':'颌底后收','frame.undersideLift':'颌底下降','seat.width':'耳根靠近','seat.forward':'耳根后移','seat.lift':'耳根下降','seat.flare':'上段内收、下段向外','profile.mouthForward':'口唇、口腔后移','profile.mouthLift':'口唇、口腔下移','profile.subnasalInset':'鼻下前推','profile.upperLip':'减弱上唇前弧','profile.lipChinFold':'唇颏沟变浅','profile.chinPad':'收平颏前','contour.almond':'弱化眼角尖收','contour.lowerSweep':'下缘尾弧放低','rim4.form':'更圆；负向强度仅0.32倍'}
SUGGEST={'eye.growth':'−.50..+.50','lid.lowerHeight':'−.75..+1','rim.lower.25.depth':'−1..+.75','curve.lower.88.z':'−1..+.50','corner.outer.y':'−.75..+1'}
def negative(k):
    if k in neg:return neg[k]
    if k in EXTRA_NEG:return EXTRA_NEG[k]
    if k.startswith(('curve.','corner.','volume.')):return {'x':'向内','y':'向后','z':'向下'}[k[-1]]
    if k.startswith('balance.'):return '对调下述画面左右方向' if k!='balance.center' else '双眼一起向画面左移'
    if k.startswith('rim4diff.'):return '画面左眼增加、右眼减弱本项'
    if k.startswith('rim4.'):
        e,p=k.split('.')[1:]
        if p=='length':return '沿弦缩短'
        if p=='curve':return {'top':'降低上弧','bottom':'抬高下弧','inner':'向耳侧收弧','outer':'向鼻侧收弧'}[e]
        return '外端降、内端升' if e in ('top','bottom') else '下端向鼻侧、上端向耳侧'
    raise KeyError(k)
def advanced():
    active=schema.catalog();assert len(active)==len({r['id'] for r in active})==234
    old={p['id']:p for p in common.PARAMS}
    lines=head('高级面部定型：234 个输入','本表每一行均为无量纲有限数 −1..+1，默认0，配方位于顶层 values。表中“类型”写明普通页/全部可搜索；常＝42项常用之一，差＝也在左右差页，四＝也可在四边专项通过公共值±差值调节。正视画面右是 +X，向前是 −Y，向上是 +Z。第四栏是本输入正负方向，不是每个顶点的硬约束。不同基座会重新绑定，组合经表面正则、附件跟随及保护，会改变幅度或被拒绝；不要把原始普通层的端点 mm/% 当本层测量。', ['ID / 名称','类型/分区','负值','正值（作用与定位）','约束/建议'])
    limits={'orbit.tilt':'绕眼中心，±10°名义角','nose.tipLift':'±10°名义角','seat.flare':'±10°名义角','jaw.chinRadius':'负侧专用场，不是正侧取负','jaw.submandibularLift':'负侧×.60','orbit.outerCanthusDepth':'正侧×.85','rim.lower.75.depth':'负侧×.75','lid.upperHeight':'正侧×.70','nose.vertical':'负侧 .59·tanh(x/.59)','rim4.form':'负侧×.32'}
    for r in active:
        k=r['id'];tab='全部·'+r['tab']+(' / 常' if r['primary'] else '')+(' / 差' if k.startswith('balance.') else '')+(' / 四' if k.startswith(('rim4.','rim4diff.')) else '')
        d=old[k]['positive_effect'] if k in old else r['description']
        if k=='cheek.buccalDepth':d='口侧颊前部沿 −Y 加厚；正视横宽不是此轴，同一截面宜同时检查45°与侧视。'
        if k.startswith('curve.'):d=d.rstrip('。')+'，正向'+schema.AXES[k[-1]]+'；不移动整个眼缘。'
        if k.startswith('corner.'):d=d.rstrip('。')+'正向'+schema.AXES[k[-1]]+'。'
        if k.startswith('shell.'):d=r['name']+'：'+d+'。'
        info=limits.get(k,'')
        if k in SUGGEST:info+=' 滑杆建议 '+SUGGEST[k]+'；数字框仍可全幅'
        if k.startswith('rim4diff.') or k.startswith('rim4.') and k!='rim4.form':info='同边同性质 |公共|＋|差|≤1'
        if k.startswith('volume.'):info='只动该局部场；口、眶缘、耳根和颈缝受保护'
        if k.startswith('balance.'):info='小幅不对称，不对原始脸强作镜像'
        lines.append(row(f"`{k}` {r['name']}",tab,negative(k),d,info or '组合需精确提交'))
    return lines

def hidden():
    assert len(common.IDS)==115
    keys=[k for k in common.IDS if k not in schema.names()]
    assert len(keys)==8
    lines=head('底层普通五官与高级层的边界','导入的完整 ordinary.face53_v09 保留115个值，范围−1..+1、默认0；这个容器不是再加115条侧栏滑杆。107个同名语义可参照 advanced.md；它们在 ordinary 和顶层 values 是不同形变阶段，不要重复施加。以下8个只能作为普通层字段随合规完整配方传入，不接受在顶层 values 中直接设置。普通底座要求 nose_height_method=A_Z_WARP、smooth_mode=OFF；不要把实验 B 或联合平滑说成当前主 UI 的开关。', ['仅普通层 ID / 名称','负值','正值'])
    for p in common.PARAMS:
        if p['id'] in keys:lines.append(row(f"`{p['id']}` {p['name_zh']}",negative(p['id']),p['positive_effect']))
    return lines
LOWNEG = dict(zip('lipWidth lipLift lipForward innerCheek outerCheek nosePoint chinLength chinRound underChin cheekWidth jawTurn chinReach chinFold noseLift noseBase cornerDepth'.split(),
  '最多收窄22%|降低口组|口组后收|减薄前颊|外颊向前|鼻尖收回、柔化鼻底折线|缩短唇下到颏底|减弱颏圆，趋尖|降低颏后颌底|收窄中下颊|上提颌侧转折及颏底|颏前回收|减轻唇颏沟|鼻体下移|内收鼻底支撑|嘴角趋平，负向只取35%'.split('|')))
def lower():
    assert set(LOWNEG)==set(lower_fields.CATALOG) and len(LOWNEG)==16
    lines=head('保眼修脸：16 个输入','单独在 lowerFace.values 写入，使用 huixiang_lower_face；每项都是相对同一已提交底脸的无量纲有限数 −1..+1，默认0，非相对上次结果累加。catalog 的 unit=毫米指测量/坐标，不是这16个系数的单位。口、牙、皮面按各自的场跟随，鼻描线随后投影，身体和眼眶等保护带不可动。', ['ID / UI名称','负值','正值 / 作用'])
    overrides={'noseBase':'鼻底至鼻尖邻域沿 −Y 向前支撑侧面，不是沿 Z 抬高；唇缘固定。','noseLift':'鼻体沿 +Z 上移，负向下移；这不是前后投影。双眼及唇缝保持。','jawTurn':'下移下颌侧转折的渐变区；该场直接作用于 Z，不是改变颏尖前突或全下庭比例。'}
    for k,(n,d) in lower_fields.CATALOG.items():lines.append(row(f'`{k}` {n}',LOWNEG[k],overrides.get(k,d)))
    lines+=['','口宽支持互斥输入：lipWidth 或 width_mm（二者同传拒绝）。正端×1.275，负端×0.78，基准是此底脸的实测口宽；例如起始40 mm，下限31.2、上限51 mm。corner_limit 只是当前固定边长的必要上限，不能代替接触、应变和复开守护。开宽再施大后绕最易触发拒绝。']
    return lines
def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--write',action='store_true');a=ap.parse_args()
    for name,data in [('native',native()),('advanced',advanced()),('ordinary-only',hidden()),('lower',lower())]:
        file=HERE/'references'/f'{name}.md';txt='\n'.join(data)+'\n'
        if a.write:file.write_text(txt,encoding='utf-8')
        elif file.read_text(encoding='utf-8')!=txt:raise SystemExit(f'{name} 与实际注册表不同；先复核语义及可见性，再使用 --write')
    print('核对通过：原生71（5开关）；高级234（107同名普通场+127新增）；保眼16；115普通层含8项非高级。')
if __name__=='__main__':main()
