"""Match a single edge in front projection, using the same columns as the sliders.
Corners are shared with neighbors, so at most ONE edge is constrained per call.
The signed bow is evaluated at the furthest sampled vertex, exactly as in details().
"""
import math
import numpy as np
from . import schema,fields13,rim_field,rim_surface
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
    # A neighbouring span can share a correction at the requested corner.
    # Evaluate the entire physical ring before comparing the target edge.
    ids=rim_field.EDGES[target['edge']]
    first=rim_surface.convex(p)[ids]
    old=first[-1]-first[0]
    # Positive X always runs from the nose to the outside of the face.
    length=target.get('length_mm',float(np.linalg.norm(old)))
    angle=math.radians(target['angle_deg']) if 'angle_deg'in target else math.atan2(old[1],old[0])
    wanted=length*np.array([math.cos(angle),math.sin(angle)])
    if length<1.e-5:raise ValueError('两个眼角不能重合。')
    cols=[0,2]
    normal=wanted[::-1]*[-1.,1.]/length
    if target['edge'] in ('inner','bottom'):normal*=-1.
    if 'bow_mm' in target:
        if target['bow_mm']<=0:raise ValueError(label+'必须保持朝外弧度。')
        cols.append(1)
    def error(d):
        q=rim_surface.convex(p+basis@(d-start))[ids]
        r=q[-1]-q[0]-wanted
        if 'bow_mm' in target:
            r=np.r_[r,((q-q[0])@normal).max()-target['bow_mm']]
        return r
    d=start.copy()
    for _ in range(14):
        r=error(d)
        if np.max(abs(r))<.00004:return dict(zip(PARAMS,map(float,d)))
        jac=[]
        for i in cols:
            h=.0005 if d[i]<.9995 else -.0005
            step=d.copy();step[i]+=h
            jac.append((error(step)-r)/h)
        delta=np.linalg.lstsq(np.column_stack(jac),-r,rcond=1.e-7)[0]
        for weight in (1.,.5,.25,.125,.0625):
            trial=d.copy();trial[cols]=np.clip(d[cols]+weight*delta,-1.,1.)
            if np.linalg.norm(error(trial))<np.linalg.norm(r):
                d=trial
                break
        else:break
    raise ValueError(label+'在当前眶形及单向弧度限制下无法达到目标，请靠近实测值。')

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
            p=q[cycle][:,[0,2]]*[sign,1.]
            basis=jac[cycle][:,[0,2]][:,:,cols].copy()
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
