"""Core schema and preset I/O; pure Python. Never modifies Human53 presets."""
from pathlib import Path
import json, math, os, tempfile
PACKAGE = Path(__file__).resolve().parent
SCHEMA = "face53.studio/preset-9"
DEFAULT_SMOOTH_MODE="OFF"
SMOOTH_MODES={"OFF":{"name_zh":"原始直接扩展位移"},"COMBINED_SMOOTH":{"name_zh":"联合位移连续性校正（实验）","description":"按源脸皮肤拓扑校正组合位移。若无安全且局部不增加的可行步，明确保持直接结果；原始安全检查仍必须通过。"}}
def checked_smooth_mode(mode):
    if not isinstance(mode,str) or mode not in SMOOTH_MODES:raise ValueError("smooth_mode must be OFF or COMBINED_SMOOTH")
    return mode
DEFAULT_NOSE_METHOD = "A_Z_WARP"
NOSE_METHODS = {
    "A_Z_WARP": {"name_zh":"A · 鼻部实体纵向位移", "status":"verified_E", "description":"已有鼻部与邻域按权重沿Z移动；保留原Y前后深度。"},
    "B_RELIEF_RESAMPLE":{"name_zh":"B · 固定XZ重采样鼻部浮雕（实验）","status":"experimental","description":"只重新分配皮肤前后深度，鼻尖高度可能量化跳变，局部阴影/密度异常；不会退回A。"}
}
def checked_nose_method(method):
    if not isinstance(method,str) or method not in NOSE_METHODS:
        raise ValueError("nose_height_method must be exactly A_Z_WARP or B_RELIEF_RESAMPLE")
    return method
TEMPLATE = "huixiang.face-shell/neutral-1"
PARAMS = json.loads((PACKAGE/"parameters.json").read_text(encoding="utf8"))
IDS = tuple(e["id"] for e in PARAMS)
PREVIOUS_41_IDS=('skull.breadth', 'face.midLowerSplit', 'cheek.zygWidth', 'cheek.buccalWidth', 'cheek.buccalDepth', 'cheek.lowerSweep', 'jaw.angleWidth', 'jaw.chinLength', 'jaw.chinRadius', 'orbit.width', 'orbit.aperture', 'orbit.tilt', 'lid.upperPeakU', 'lid.innerOpen', 'lid.outerOpen', 'nose.tipDepth', 'skull.height', 'skull.backDepth', 'skull.foreheadBulge', 'face.breadth', 'face.height', 'jaw.angleHeight', 'jaw.cornerRound', 'jaw.chinWidth', 'jaw.chinProjection', 'orbit.spacing', 'orbit.height', 'orbit.depth', 'lid.openBias', 'lid.upperFlat', 'eyePart.irisScale', 'brow.clearance', 'brow.tilt', 'nose.length', 'nose.rootDepth', 'nose.tipLift', 'mouth.width', 'mouth.height', 'mouth.projection', 'mouth.cornerY', 'nose.vertical')
PREVIOUS_71_IDS=('skull.breadth', 'face.midLowerSplit', 'cheek.zygWidth', 'cheek.buccalWidth', 'cheek.buccalDepth', 'cheek.lowerSweep', 'jaw.angleWidth', 'jaw.chinLength', 'jaw.chinRadius', 'orbit.width', 'orbit.aperture', 'orbit.tilt', 'lid.upperPeakU', 'lid.innerOpen', 'lid.outerOpen', 'nose.tipDepth', 'skull.height', 'skull.backDepth', 'skull.foreheadBulge', 'face.breadth', 'face.height', 'jaw.angleHeight', 'jaw.cornerRound', 'jaw.chinWidth', 'jaw.chinProjection', 'orbit.spacing', 'orbit.height', 'orbit.depth', 'lid.openBias', 'lid.upperFlat', 'eyePart.irisScale', 'brow.clearance', 'brow.tilt', 'nose.length', 'nose.rootDepth', 'nose.tipLift', 'mouth.width', 'mouth.height', 'mouth.projection', 'mouth.cornerY', 'nose.vertical', 'midface.eyeBandHeight', 'orbit.innerCanthusX', 'orbit.outerCanthusX', 'orbit.innerCanthusZ', 'orbit.outerCanthusZ', 'orbit.innerCanthusDepth', 'orbit.outerCanthusDepth', 'lid.upperHeight', 'lid.lowerHeight', 'lid.lowerPeakU', 'lid.upperDepth', 'lid.lowerDepth', 'rim.upper.25.lateral', 'rim.upper.25.vertical', 'rim.upper.25.depth', 'rim.upper.50.lateral', 'rim.upper.50.vertical', 'rim.upper.50.depth', 'rim.upper.75.lateral', 'rim.upper.75.vertical', 'rim.upper.75.depth', 'rim.lower.25.lateral', 'rim.lower.25.vertical', 'rim.lower.25.depth', 'rim.lower.50.lateral', 'rim.lower.50.vertical', 'rim.lower.50.depth', 'rim.lower.75.lateral', 'rim.lower.75.vertical', 'rim.lower.75.depth')
PREVIOUS_114_IDS=tuple(k for k in IDS if k!="mouth.mentolabialProjection")
PREVIOUS_113_IDS=tuple(k for k in PREVIOUS_114_IDS if k!="jaw.submandibularLift")
assert set(PREVIOUS_41_IDS)<=set(PREVIOUS_71_IDS)<=set(PREVIOUS_113_IDS)<=set(PREVIOUS_114_IDS)<=set(IDS) and len(PREVIOUS_113_IDS)==113 and len(PREVIOUS_114_IDS)==114 and len(IDS)==115
def checked(values, partial=True):
    if not isinstance(values,dict):
        raise ValueError("Expected an object mapping parameter IDs to normalized values")
    unknown=set(values)-set(IDS)
    if unknown: raise ValueError("Unknown/unimplemented controls: "+", ".join(sorted(unknown)))
    if not partial and set(values)!=set(IDS):
        raise ValueError("Full preset must contain all enabled parameters")
    result={}
    for key,value in values.items():
        if isinstance(value,bool) or not isinstance(value,(float,int)) or not math.isfinite(value) or not -1<=value<=1:
            raise ValueError(f"{key}: expected a finite number in [-1,+1]")
        result[key]=float(value)
    return result

def document(values,nose_height_method=DEFAULT_NOSE_METHOD,smooth_mode=DEFAULT_SMOOTH_MODE):
    return {"schema":SCHEMA,"template":TEMPLATE,"values":checked(values,False),
            "options":{"nose_height_method":checked_nose_method(nose_height_method),"smooth_mode":checked_smooth_mode(smooth_mode)}}
def decode(obj):
    if not isinstance(obj,dict) or obj.get("schema")!=SCHEMA or obj.get("template")!=TEMPLATE:
        raise ValueError("Wrong preset schema or canonical template; Human53 legacy presets cannot be silently replayed.")
    decode_nose_method(obj);decode_smooth_mode(obj)
    return checked(obj.get("values"),False)
def decode_nose_method(obj):
    if not isinstance(obj,dict) or obj.get("schema")!=SCHEMA or obj.get("template")!=TEMPLATE:
        raise ValueError("Wrong preset schema or canonical template; explicitly migrate old files")
    options=obj.get("options")
    if not isinstance(options,dict) or set(options)!={"nose_height_method","smooth_mode"}:
        raise ValueError("Preset must explicitly persist a single nose_height_method and independent smooth_mode")
    return checked_nose_method(options["nose_height_method"])
def decode_smooth_mode(obj):
    decode_nose_method(obj)
    return checked_smooth_mode(obj["options"]["smooth_mode"])
def migrate_prior_to_v9(obj):
    """Explicit prior preset migration as a candidate for refitting; no numeric clipping.
    New real ear contact locks change displacement support near ear roots, so
    earlier coefficient sets are SEEDS, not promises of identical geometry.
    Earlier uncalibrated eye v4/v6/shell prototype require equivalent physical
    depth coefficients in the narrower selected directional ranges.
    """
    if not isinstance(obj,dict) or obj.get('template')!=TEMPLATE:raise ValueError('Expected explicit known Face53 template')
    schema=obj.get('schema')
    contracts={
        'face53.studio/preset-2':(PREVIOUS_41_IDS,False,True),
        'face53.studio/preset-3':(PREVIOUS_41_IDS,False,False),
        'face53.studio/preset-4':(PREVIOUS_71_IDS,True,False),
        'face53.studio/prototype-eye-cage-6':(PREVIOUS_71_IDS,True,False),
        'face53.studio/preset-4-dense-v7':(PREVIOUS_71_IDS,False,False),
        'face53.studio/prototype-shell-cage-7':(PREVIOUS_113_IDS,True,False),
        'face53.studio/prototype-shell-cage-contact-v9':(PREVIOUS_113_IDS,False,False),
        'face53.studio/preset-5':(PREVIOUS_113_IDS,False,False),
        'face53.studio/preset-6':(PREVIOUS_113_IDS,False,False),
        'face53.studio/preset-7':(PREVIOUS_114_IDS,False,False),
        'face53.studio/preset-8':(PREVIOUS_114_IDS,False,False)
    }
    if schema not in contracts:raise ValueError('Unknown explicit prior schema')
    keys,remap,oldA=contracts[schema]
    old=obj.get('values')
    if not isinstance(old,dict) or set(old)!=set(keys):raise ValueError('Prior schema parameter ID inventory mismatch')
    vals=zeros();vals.update(checked(old))
    smooth=DEFAULT_SMOOTH_MODE
    if schema=="face53.studio/preset-8":
        opts=obj.get("options")
        if not isinstance(opts,dict) or set(opts)!={"nose_height_method","smooth_mode"}:raise ValueError("Prior v0.8 requires both independent options")
        method=checked_nose_method(opts["nose_height_method"]);smooth=checked_smooth_mode(opts["smooth_mode"])
    elif oldA:method=DEFAULT_NOSE_METHOD
    else:
        opts=obj.get('options')
        if not isinstance(opts,dict) or set(opts)!={'nose_height_method'}:raise ValueError('Previous exclusive nose mode required')
        method=checked_nose_method(opts['nose_height_method'])
    if remap:
        if vals['orbit.outerCanthusDepth']>0:vals['orbit.outerCanthusDepth']/=.85
        if vals['rim.lower.75.depth']<0:vals['rim.lower.75.depth']/=.75
        if any(abs(x)>1 for x in vals.values()):raise ValueError('Prior physical deformation exceeds the new explicitly calibrated safe range; refit rather than silently clip.')
    result=document(vals,method,smooth)
    result["migration_notice"]=("v0.8真实原114值及鼻位/联合模式原样保留，新增局部唇颏沟场显式为0；需实际原生母版冷重算。" if schema=="face53.studio/preset-8" else "较早预设只提供重新预览/拟合初始数值；新形变场或真实皮肤附着条件改变几何，不能保证旧造型相同。")
    return result
def migrate_v2_to_a(obj):return migrate_prior_to_v9(obj)
def migrate_v3_to_v4(obj):return migrate_prior_to_v9(obj)
def migrate_verified_prototype_v6(obj):return migrate_prior_to_v9(obj)
def zeros(): return dict.fromkeys(IDS,0.0)
def atomic_json(path, value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    fd,f=tempfile.mkstemp(prefix=path.name+".",dir=str(path.parent))
    try:
        with os.fdopen(fd,"w",encoding="utf8") as out:
            json.dump(value,out,indent=2,ensure_ascii=False,allow_nan=False);out.write("\n")
        os.replace(f,path)
    finally:
        if os.path.exists(f): os.unlink(f)
