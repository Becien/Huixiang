"""Reusable portrait setup and measurement in the delivered Huixiang basis.
These are control groups for drafting; no replacement heads or expression deltas."""
import math
import numpy as np
from . import schema,fields13
from native53 import state
from .finish import plan

EYES={
    'almond':("顺弧杏眼","上睑柔和抬起，内外眼角收窄。",
        {"orbit.width":0.1,"orbit.aperture":0.03,"orbit.tilt":0.04,"lid.upperFlat":-0.17,"lid.upperPeakU":0.06,"lid.outerOpen":0.03,"eye.depthSweep":0.18,"eye.growth":-0.02,"corner.inner.z":-0.04,"contour.almond":0.62,"contour.lowerSweep":0.29}),
    'lifted':("微挑长眼","横向舒展，外侧略挑，上眼睑盖住更多瞳仁。",
        {"orbit.width":0.21,"orbit.aperture":-0.18,"orbit.tilt":0.49,"lid.upperFlat":0.09,"lid.upperPeakU":0.21,"lid.innerOpen":-0.1,"lid.outerOpen":0.06,"corner.outer.z":0.1,"eye.depthSweep":0.24,"eye.fan":0.18,"eye.growth":-0.115,"lid.upperHeight":-0.045,"contour.almond":0.4,"contour.lowerSweep":0.43}),
    'down':("柔垂眼","从内侧起弧，外眼角轻轻向下收。",
        {"orbit.width":0.13,"orbit.aperture":0.055,"orbit.tilt":-0.41,"lid.upperFlat":-0.15,"lid.upperPeakU":-0.23,"lid.outerOpen":0.11,"corner.outer.z":-0.12,"curve.lower.62.z":-0.12,"eye.depthSweep":0.19,"eye.growth":-0.04,"contour.almond":0.48,"contour.lowerSweep":0.12}),
    'level':("平眸","上睑低平，眼尾与眼头接近等高。",
        {"orbit.width":0.2,"orbit.aperture":-0.22,"orbit.tilt":-0.06,"lid.upperFlat":0.37,"lid.upperHeight":-0.17,"lid.outerOpen":0.045,"lid.lowerHeight":0.07,"curve.lower.38.z":-0.08,"eye.depthSweep":0.16,"eye.growth":-0.082,"contour.almond":0.34,"contour.lowerSweep":0.22}),
    'wide':("开阔圆眼","中央开度较大，上睑高点稍靠近鼻侧。",
        {"orbit.width":0.01,"orbit.aperture":0.19,"orbit.tilt":0.03,"lid.upperFlat":-0.23,"lid.upperHeight":0.1,"lid.upperPeakU":-0.08,"lid.outerOpen":-0.045,"lid.innerOpen":-0.035,"lid.lowerHeight":-0.07,"eye.growth":0.032,"eye.depthSweep":0.12,"contour.almond":0.12,"contour.lowerSweep":0.2})
}
PROFILE={
    'balanced':("均衡短颏","适当缩短鼻下到下巴的距离，唇部整体略向前移。",
        {"face.height":-0.25,"face.midLowerSplit":-0.2,"jaw.chinLength":-0.28,"jaw.angleHeight":0.16,"jaw.chinRadius":0.29,"jaw.chinWidth":0.11,"jaw.cornerRound":0.29,"cheek.lowerSweep":0.16,"cheek.buccalDepth":0.12,"frame.undersideLift":0.15,"jaw.chinProjection":0.55,"nose.length":-0.16,"nose.tipDepth":-0.06,"nose.tipLift":0.08,"profile.mouthForward":0.76,"profile.mouthLift":0.32,"profile.subnasalInset":0.78,"profile.upperLip":0.58,"profile.lipChinFold":0.36,"profile.chinPad":0.63,"volume.tip.y":0.43,"volume.liptop.y":-0.86,"volume.liptop.z":0.65}),
    'soft':("柔和圆颊","收下巴，留出下颊的圆度，鼻尖稍收，唇峰更饱满。",
        {"face.height":-0.34,"face.midLowerSplit":-0.22,"jaw.chinLength":-0.35,"jaw.chinRadius":0.45,"jaw.chinWidth":0.23,"jaw.cornerRound":0.39,"cheek.lowerSweep":0.35,"cheek.buccalWidth":0.22,"cheek.buccalDepth":0.24,"jaw.angleHeight":0.11,"frame.undersideLift":0.12,"jaw.chinProjection":0.38,"nose.length":-0.21,"nose.tipLift":0.14,"nose.tipDepth":-0.42,"profile.mouthForward":0.73,"profile.mouthLift":0.49,"profile.subnasalInset":0.68,"profile.upperLip":0.71,"profile.lipChinFold":0.19,"profile.chinPad":0.6,"volume.tip.y":0.43,"volume.liptop.y":-0.76,"volume.liptop.z":0.52}),
    'defined':("清晰侧颜","保留中庭，鼻尖轻提，拉开鼻下、唇峰、颏前的转折。",
        {"face.height":-0.14,"face.midLowerSplit":-0.2,"jaw.chinLength":-0.21,"jaw.chinRadius":0.18,"jaw.chinWidth":0.08,"jaw.cornerRound":0.16,"cheek.buccalDepth":0.08,"frame.undersideLift":0.18,"jaw.chinProjection":0.69,"volume.subchin.z":0.14,"nose.length":-0.13,"nose.tipDepth":0.16,"nose.tipLift":0.1,"profile.mouthForward":0.72,"profile.mouthLift":0.31,"profile.subnasalInset":0.9,"profile.upperLip":0.68,"profile.lipChinFold":0.6,"profile.chinPad":0.58,"volume.tip.y":0.54,"volume.liptop.y":-0.9,"volume.liptop.z":0.65})
}
GROUPS={'eye':EYES,'profile':PROFILE}

def catalog():
    out=[]
    for family,group in GROUPS.items():
        managed=sorted({k for _,_,a in group.values()for k in a})
        for code,(title,help0,target)in group.items():
            out.append(dict(id=code,family=family,label=title,about=help0,managed=managed,values=target))
    return out

def blend(values,style,amount):
    item=next((v for v in catalog()if v['id']==style),None)
    if item is None:raise ValueError('请从眼型或侧颜列表中选择。')
    if type(amount)not in (int,float)or not 0<=amount<=1:raise ValueError('强度应为0至1。')
    current=dict(values)
    for k in item['managed']:
        v0=values.get(k,0.);v1=item['values'].get(k,0.)
        v=round((1.-amount)*v0+amount*v1,6)
        if abs(v)<1e-7:current.pop(k,None)
        else:current[k]=v
    return current

def width_at_eye(v,tri,z):
    points=v[tri];left=points;right=np.roll(points,-1,axis=1)
    on=(left[:,:,2]<z)!=(right[:,:,2]<z)
    a=left[on];b=right[on]
    if len(a)<2:raise ValueError('无法确定眼线切面。')
    return float(np.ptp(a[:,0]+(z-a[:,2])*(b[:,0]-a[:,0])/(b[:,2]-a[:,2])))

def iris_center(mesh,role):
    # Do not assume that the first connected component is the same on both sides.
    # The eye cap and the iris have different centres. The island sizes match optics.iris_indices.
    t=np.asarray(mesh['t_'+role],int)
    p=np.asarray(mesh[role]);nbr=[set()for _ in p]
    for i,j,k in t:
        nbr[i].update((j,k));nbr[j].update((k,i));nbr[k].update((i,j))
    seen=set();islands=[]
    for start in range(len(nbr)):
        if start in seen:continue
        seen.add(start);todo=[start];here=[]
        while todo:
            a=todo.pop();here.append(a)
            for i in nbr[a]-seen:
                seen.add(i);todo.append(i)
        islands.append(sorted(here))
    if sorted(map(len,islands))!=[21,65,114,114]:raise ValueError('虹膜与眼片拓扑不符合当前基座。')
    return p[next(i for i in islands if len(i)==21)].mean(0)

# Ordered skin points on the sagittal section. Keep the stroke/decal out of the contour.
LINE=(615,614,613,612,611,610,608,607,605,603,602,601,600,599,598,597,596,151,101,130,170,737,736,735,734,733,731,732,962,964)
def numbers(mesh,M):
    face=mesh['Face'];tri=mesh['t_Face']
    if face.shape!=(1351,3)or not np.array_equal(tri,M['full_tri']):raise ValueError('需要绘相原始面壳的顶点顺序。')
    c=np.mean([iris_center(mesh,x)for x in ('Eye_L','Eye_R')],axis=0)
    width=width_at_eye(face,M['used'][M['tri']],float(c[2]))
    nose=face[605];lips=face[[101,130]].mean(0);chin=face[964]
    def fix(v):return round(float(v),4)
    def vector(v):return [fix(x)for x in v]
    def profile(v):return [fix(c[1]-v[1]),fix(c[2]-v[2])]
    stats={'width':fix(width),'eyeToNose':fix(c[2]-nose[2]),'eyeToLips':fix(c[2]-lips[2]),
        'eyeToChin':fix(c[2]-chin[2]),'lipsToChin':fix(lips[2]-chin[2]),'noseLead':fix(lips[1]-nose[1]),
        'eyeChinPct':fix(100*(c[2]-chin[2])/width),'center':vector(c),
        'landmarks':[profile(x)for x in (nose,lips,chin)],'eyes':[],
        'noseLeadPct':fix((lips[1]-nose[1])*100/width),
        'section':[profile(face[i])for i in LINE],
        'sectionIds':list(LINE)}
    for k,r in enumerate(fields13.phys_rings(M)):
        p=face[r];dx=abs(p[14,0]-p[0,0]);dz=p[14,2]-p[0,2]
        lower=p[np.arange(15)];upper=p[np.r_[0,np.arange(25,13,-1)]]
        if upper[:,2].mean()<lower[:,2].mean():upper,lower=lower,upper
        def turns(x):
            t=np.diff(x[:,[0,2]],axis=0);t[:,0]*=np.sign(x[-1,0]-x[0,0])
            angles=np.degrees(np.unwrap(np.arctan2(t[:,1],t[:,0])))
            bend=np.abs(np.diff(angles))
            i=1+int(np.argmax(bend))
            return dict(turnDeg=fix(bend[i-1]),widthPct=fix(100*abs(x[i,0]-x[0,0])/max(dx,.01)),angles=vector(angles))
        stats['eyes'].append(dict(side='image_left' if p[:,0].mean()<0 else 'image_right',span=fix(dx),height=fix(np.ptp(p[:,2])),
           heightWidth=fix(np.ptp(p[:,2])/dx),innerToOuterDepth=fix(p[14,1]-p[0,1]),
           tilt=fix(math.degrees(math.atan2(dz,dx))),lower=turns(lower),upper=turns(upper),
           boundary=[[fix(abs(row[0]-p[0,0])),fix(row[2]-p[0,2])]for row in p]))
    stats['eyes'].sort(key=lambda eye:eye['side'])
    from .rim_design import details
    stats['rim4']=details(face,M)
    return stats
def review(s,stamp):
    with s.lock:
        q=s._live(stamp)
        s._check(q['stage']);s._check(q['seed'])
        M=schema.params()
        ordinary=numbers(q['seed']['mesh'],M);final=numbers(q['stage']['mesh'],M)
        from .rim_design import catalog as quad_catalog,controls as quad_controls
        return dict(rim4=quad_catalog(),sides=quad_controls(q['stage']['recipe']['values']),stamp=stamp,source=ordinary,applied=final,unit='mm',basis='站姿、双眼虹膜片中心的平均高度。原生眼眶开边，不包含个人睫毛或闭眼键。',changes={k:round(final[k]-ordinary[k],4)for k in final if isinstance(final[k],float)},
            finish=plan(q['ordinary']['native_preset'])[1],presets=catalog())
def prepare(s,stamp,style,amount=1.,commit=False,with_mesh=False):
    with s.lock:
        c=s._live(stamp)
        if type(commit)is not bool:raise ValueError('提交状态只能为布尔值。')
        values=blend(c['stage']['recipe']['values'],style,amount)
        if not commit:
            raw=dict(s.draft(stamp,values,True),style=style,amount=amount)
            proposal=dict(c['stage']['mesh'],Face=np.asarray(raw['xyz']).reshape(-1,3))
            raw['predicted']=numbers(proposal,schema.params())
            raw['predictedBasis']='仅预估头壳，尚未做附件跟随与几何检查。测量采用已提交眼片中心。'
            return raw
        if amount==0. or values==c['stage']['recipe']['values']:
            return s.status(mesh=with_mesh)
        s.apply(stamp,values,True)
        return s.status(mesh=with_mesh)
