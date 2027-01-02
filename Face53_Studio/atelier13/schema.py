"""Portable recipes contain settings and identity only. Never read geometry from a preset."""
import json,hashlib,math,copy
from pathlib import Path
import numpy as np
from face53_cli import common
from contour12 import solver
from contour12.session import _normalize
from . import fields13,paired_field,profile_field,rim_core,lash_profiles
DIR=Path(__file__).resolve().parent
SCHEMA='huixiang.portrait/1'
VERSION='13.4'
PROFILE_VERSION='13.3'
PAIR_VERSION='13.2-preview'
BASE_VERSION='13.1'
def base_identity():
    h=hashlib.sha256()
    for name in ('fields13.py','relax13.py','sheet13.py','wrap.py','transfer.py','optics.py','partitions.npy'):
        h.update((DIR/name).read_bytes().replace(b'\r\n',b'\n') if name.endswith('py') else (DIR/name).read_bytes())
    h.update(solver.PATH.read_bytes())
    return h.hexdigest()
def identity():
    h=hashlib.sha256(base_identity().encode('ascii'))
    h.update((DIR/'paired_field.py').read_bytes().replace(b'\r\n',b'\n'))
    return h.hexdigest()
def profile_identity():
    h=hashlib.sha256(identity().encode('ascii'))
    for name in ('profile_field.py','profile_core.py'):
        h.update((DIR/name).read_bytes().replace(b'\r\n',b'\n'))
    return h.hexdigest()
def rim_identity():
    h=hashlib.sha256(profile_identity().encode('ascii'))
    for name in ('rim_field.py','rim_core.py'):
        h.update((DIR/name).read_bytes().replace(b'\r\n',b'\n'))
    return h.hexdigest()
def params():
    obj=solver.fields()
    parts=np.load(DIR/'partitions.npy',allow_pickle=False)
    if len(parts)!=len(obj['full_tri']):raise ValueError('面壳分区不符。')
    return dict(obj,groups=parts)
def checked(values,keys):
    if type(values)!=dict:raise ValueError('请传入定型滑块字典。')
    bad=set(values)-set(keys)
    if bad:raise ValueError('当前基座缺少控制 '+', '.join(sorted(map(str,bad)))[:240])
    data={}
    for k,x in values.items():
        if type(x) not in (int,float) or not -1<=x<=1 or not math.isfinite(x):
            raise ValueError('滑块必须为 −1 到 1 的有限数值 '+str(k))
        if x!=0:data[k]=float(x)
    return data
# The editor and the production face tool consume the same recipe contract.
LASH_STYLES=lash_profiles.LASH_STYLES
LASH_PARAMS=lash_profiles.LASH_PARAMS
lash_guide=lash_profiles.lash_guide
def document(ordinary,values,keys,lash=None):
    active=checked(values,keys)
    rim_core.paired(active)
    doc=dict(schema=SCHEMA,rigProfile='human89',ordinary=_normalize(ordinary),values=active)
    if lash is not None or set(active)&set(rim_core.CATALOG):
        doc.update(version=VERSION,weights=rim_identity())
        if lash is not None:doc['lashGuide']=lash_guide(lash)
    elif set(active)&set(profile_field.CATALOG):
        doc.update(version=PROFILE_VERSION,weights=profile_identity())
    elif set(active)&set(paired_field.NAMES):
        doc.update(version=PAIR_VERSION,weights=identity())
    else:doc.update(version=BASE_VERSION,weights=base_identity())
    return {k:doc[k]for k in ('schema','rigProfile','version','weights','ordinary','values','lashGuide')if k in doc}
dict_fields={'schema','rigProfile','version','weights','ordinary','values'}
def current_face_shell(doc):
    """Same registered face cage had an older label inside explicit Human89 recipes.
    The label identifies a face shell, never the skeleton. Do not infer a rig from it.
    """
    if type(doc) is not dict or doc.get('rigProfile')!='human89':return doc
    # Only the complete pre-arc eye snapshots may omit both new local axes.
    # Keep all other fields subject to the normal strict canonical comparison.
    guide=doc.get('lashGuide')
    eyes=guide.get('eyes') if type(guide) is dict else None
    if (type(eyes) is dict and set(eyes)=={'left','right'} and
            all(type(a) is dict and not {'arch','seat'}.intersection(a) for a in eyes.values())):
        doc={**doc,'lashGuide':{**guide,'eyes':{k:dict(a,arch=0.,seat=0.) for k,a in eyes.items()}}}
    ordinary=doc.get('ordinary')
    face=ordinary.get('face53_v09') if type(ordinary) is dict else None
    if type(face) is not dict or face.get('template')!='human53-neutral-v1':return doc
    return {**doc,'ordinary':{**ordinary,'face53_v09':{**face,'template':common.TEMPLATE}}}
def unpack(doc):
    doc=current_face_shell(doc)
    if type(doc)is dict and 'lowerFace'in doc:
        from .lower_core import separate
        doc,_=separate(doc)
    if type(doc)!=dict or doc.get('schema')!=SCHEMA or doc.get('rigProfile')!='human89' or set(doc)not in (dict_fields,dict_fields|{'lashGuide'}):
        raise ValueError('需要明确标记 human89 的完整绘相配方。')
    levels=(BASE_VERSION,PAIR_VERSION,PROFILE_VERSION,VERSION)
    if doc.get('version')not in levels:raise ValueError('不支持此定型版本。')
    level=levels.index(doc['version'])
    if doc['weights']!=(base_identity,identity,profile_identity,rim_identity)[level]():raise ValueError('定型权重或求解器版本不同。')
    if 'lashGuide'in doc:
        if level!=3 or doc['lashGuide']is None or lash_guide(doc['lashGuide'])!=doc['lashGuide']:
            raise ValueError('睫毛参数缺失或版本不符。')
    allow=set(names())
    for group in (paired_field.NAMES,profile_field.CATALOG,rim_core.CATALOG)[level:]:
        allow.difference_update(group)
    values=checked(doc['values'],allow)
    rim_core.paired(values)
    return _normalize(doc['ordinary']),values
def names():
    return [k for k in common.IDS if k not in fields13.ORAL_AXES and k not in ('eyePart.irisScale','brow.clearance','brow.tilt')]+list(added())
MAIN={
 'eye.growth':('眼眶整体开度','上眼睑向上、下眼睑向下，联动眶周和眼片。'),
 'eye.fan':('眼眶整体宽度','眼眶两端沿水平方向拉开。'),
 'eye.depthSweep':('内外眼角前后差','外眼角向前，内眼角向后。'),
 'eye.crestLean':('上下眼睑横向错位','上眼缘向外，下眼缘向内。'),
 'eye.capPitch':('眼睑前倾','上眼缘靠前，下眼缘靠后。'),
 'frame.projection':('面部整体前移','嘴和口内结构一起向前，眶周、鼻根及面颊渐变跟随。'),
 'frame.drop':('面部整体下移','下移五官和口内结构，保留额顶和颈部接缝。'),
 'frame.undersideForward':('下颌底前移','让颏下到颌底的曲面向前过渡。'),
 'frame.undersideLift':('下颌底上提','从侧面观察下颌下方收紧的弧线。'),
 'seat.width':('耳根间距','连同耳朵和周围头侧一起向外。'),
 'seat.forward':('耳根前移','两侧耳朵和接触区向前，保持耳廓形状。'),
 'seat.lift':('耳根高度','整体上移耳根，耳垂与头侧一起跟随。'),
 'seat.flare':('额角外展','上段向外转，下段向内收，耳廓整体旋转。')}
SITES={'tip':('颏尖','yz'),'subchin':('颏下','yz'),'jawline':('下颌前段','xyz'),'jawback':('下颌后段','xyz'),
 'corner':('下颌转角','xyz'),'buccal':('面颊','xyz'),'malar':('颧骨前侧','xyz'),'outer':('颧弓外侧','xyz'),
 'nasal':('鼻翼周围','xyz'),'liptop':('上唇附近','yz'),'liplow':('下唇附近','yz'),'bridge':('鼻梁','xy'),
 'forehead':('额头','yz'),'temple':('额角','xyz'),'side':('头侧','xyz'),'brow':('眉弓','xyz')}
AXES=dict(x='外展',y='前移',z='上移')
BALANCE={
 'center':('眼眶中心横移','正面看时双眼眶一起向画面右侧微移，保留间距'),
 'level':('眼眶高低差','画面右眼上移，左眼下移'),
 'front':('眼眶前后差','画面右眼向前，左眼向后'),
 'span':('眼眶宽度差','画面右眼的两个眼角拉开，左眼收窄'),
 'opening':('眼睑开度差','画面右眼睁大，左眼收小'),
 'slant':('眼角倾斜差','画面右眼外角上提、内角下沉，左眼反向'),
 'recede':('眼尾深浅差','画面右眼的外角后收、内角前移，左眼反向'),
 'pitch':('眼睑前倾差','画面右眼上眼缘前移、下眼缘后收，左眼反向'),
 'lean':('眼睑偏斜差','画面右眼上缘向外、下缘向内，左眼反向')}
def added():
    more=dict(MAIN)
    for uv,tag in [('lower','下眼缘'),('upper','上眼缘')]:
        for u in (12,38,62,88):
            for ax,term in AXES.items():
                more[f'curve.{uv}.{u}.{ax}']=(f'{tag} {u}% · {term}',f'从内眼角往外数，调节弧长 {u}% 附近的皮面。')
    for uv,tag in [('inner','内眼角'),('outer','外眼角')]:
        for ax,term in AXES.items():
            more[f'corner.{uv}.{ax}']=(f'{tag} · {term}','眼角转接段和上下弧线一起移动。')
    for key,(label,axes) in SITES.items():
        for a in axes:more[f'volume.{key}.{a}']=(f'{label} · {AXES[a]}',f'让{label}及周围曲面逐渐{AXES[a]}，两侧联动。')
    for k in paired_field.CODES:more['balance.'+k]=BALANCE[k]
    more.update(profile_field.CATALOG)
    more.update(rim_core.CATALOG)
    return more
def catalog(keys=None):
    registry={x['id']:x for x in common.PARAMS}
    extra=added();result=[]
    primary='face.breadth face.height face.midLowerSplit cheek.zygWidth cheek.buccalWidth cheek.buccalDepth cheek.lowerSweep jaw.angleWidth jaw.chinLength jaw.chinRadius jaw.cornerRound jaw.chinWidth jaw.chinProjection jaw.angleHeight orbit.width orbit.tilt orbit.spacing orbit.height nose.length nose.tipDepth nose.tipLift'.split()
    for k in (keys if keys is not None else names()):
        if k in registry:
            d=registry[k];name=d['name_zh'];desc=d['positive_effect'].split('；')[0].split('。')[0]
            tab=d['region']
            if k.startswith('shell.'):tab='分层轮廓'
            if k.startswith('rim.'):tab='眼缘局部'
            if k=='jaw.chinRadius':name='下巴圆钝度'
            if k=='jaw.cornerRound':name='下颌转角圆润度'
            if k=='face.midLowerSplit':name='面中与下庭长度分配'
        else:
            name,desc=extra[k]
            tab={'frame':'面部整体','seat':'耳根与头侧','eye':'眼眶整体','curve':'眼缘曲线','corner':'眼角转接','volume':'局部体积','balance':'左右眼微调','profile':'鼻唇与下巴','contour':'眼眶轮廓','rim4':'眼眶四边','rim4diff':'四边左右差'}[k.split('.')[0]]
        result.append(dict(id=k,name=name,tab=tab,description=desc.replace('；','，').rstrip('。')+'。',primary=k in primary or k in MAIN or k in profile_field.CATALOG,added=k in extra))
    return result
