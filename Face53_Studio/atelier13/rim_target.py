"""Match a single edge in front projection, using the same columns as the sliders.
Corners are shared with neighbors, so at most ONE edge is constrained per call.
The signed bow is evaluated at the furthest sampled vertex, exactly as in details().
"""
import math
import numpy as np
from . import schema,fields13,rim_field
from .rim_design import TITLES,SIDES,pair,controls,details
METRICS=('length_mm','bow_mm','angle_deg')
PARAMS=('length','curve','angle')

def _validate(target):
    if (type(target)is not dict or type(target.get('edge'))is not str or target['edge']not in TITLES
        or set(target)-{'edge',*METRICS} or len(target)<2):
        raise ValueError('指定一条边和至少一个目标量，允许弦长、弧高和角度。')
    for name in METRICS:
        if name not in target:continue
        n=target[name]
        if type(n)not in (int,float) or not -180<=n<=180 or (name=='length_mm'and n<=0):
            raise ValueError('目标应为合理的毫米数或角度，弦长必须大于零。')

def _match(p,basis,start,target,label):
    a,b=p[0],p[-1];old=b-a
    # Positive X always runs from the nose to the outside of the face.
    length=target.get('length_mm',float(np.linalg.norm(old)))
    angle=math.radians(target['angle_deg']) if 'angle_deg'in target else math.atan2(old[1],old[0])
    wanted=length*np.array([math.cos(angle),math.sin(angle)])
    if length<1.e-5:raise ValueError('两个眼角不能重合。')
    arc=basis[-1]-basis[0]
    directions=arc[:,[0,2]]
    if np.max(np.abs(arc[:,1]))>1.e-7 or abs(np.linalg.det(directions))<1.e-7:
        raise ValueError('此眶形无法按尺寸微调，请先使用滑块。')
    delta=np.zeros(3)
    delta[[0,2]]=np.linalg.solve(directions,wanted-old)
    if max(abs((start+delta)[[0,2]]))>1.0000001:
        raise ValueError(label+'的弦长或角度已超出滑块范围。请靠近当前实测值，或先调整眶宽和开度。')
    if 'bow_mm'in target:
        normal=wanted[::-1]*[-1.,1.]/length
        if target['edge']in ('inner','bottom'):normal*=-1.
        moved=p+basis@delta
        bow=(moved-moved[0])@normal
        step=(basis[:,:,1]-basis[0,:,1])@normal
        options=[0.]
        # A given sample is a solution only when it is also the peak absolute
        # distance. On a reverse curve the dominant vertex can change.
        for i in range(1,len(p)-1):
            if abs(step[i])>1.e-8:options.append(float((target['bow_mm']-bow[i])/step[i]))
        for k in sorted(options,key=abs):
            test=bow+k*step
            if abs(start[1]+k)<=1.0000001 and abs(test[int(np.argmax(abs(test)))]-target['bow_mm'])<.00005:
                delta[1]=k;break
        else:raise ValueError(label+'达不到这个弧高。可先用弧度滑块改变弯曲方向，再微调。')
    return dict(zip(PARAMS,map(float,np.clip(start+delta,-1,1))))

def solve(session,stamp,values,side,target):
    _validate(target)
    if side not in SIDES:raise ValueError('请选择左眼、右眼或双眼。')
    with session.lock:
        stage=session._live(stamp)
        seed=stage['seed'];keys=seed['keys']
        result=schema.checked(values,keys)
        x=np.asarray([result.get(n,0.)for n in keys],dtype=float)
        q,jac=seed['evaluate'](x)
        edge=target['edge']
        cols=[keys.index('rim4.'+edge+'.'+n)for n in PARAMS]
        src=controls(result);active=[]
        for cycle in fields13.phys_rings(schema.params()):
            sign=1 if q[cycle,0].mean()>0 else -1
            which='right'if sign>0 else'left'
            if side not in ('both',which):continue
            active.append(which)
            ids=cycle[np.asarray(rim_field.EDGES[edge])]
            p=q[ids][:,[0,2]]*[sign,1.]
            basis=jac[ids][:,[0,2]][:,:,cols].copy()
            basis[:,0]*=sign
            old=np.asarray([src[which][edge][name]for name in PARAMS])
            new=_match(p,basis,old,target,('画面右眼'if sign>0 else'画面左眼')+TITLES[edge])
            pair(result,which,edge,new)
        if len(set(active))!=(2 if side=='both'else 1):raise ValueError('眼眶左右索引不符。')
        draft=session.draft(stamp,result,True);eyes=details(draft['xyz'])
        for which in active:
            got=eyes[which]['segments'][edge]
            for name in METRICS:
                if name in target and abs(got[name]-target[name])>.002:
                    raise ValueError('目标与当前眼眶不相容，已保留原参数。')
        return dict(stamp=stamp,values=draft['values'],target=target,boundaries=eyes,preview_only=True)
