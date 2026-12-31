"""Keep the pupil sheet and its highlight islands together, independent of eyelid shear.
The closed lid does not determine the apparent eccentricity of the pupil."""
import numpy as np
from numpy.linalg import norm
from . import transfer as tr,wrap,sheet13
EYES=('Eye_L','Eye_R')
def sub(t,group):return t[np.isin(t[:,0],group)]
def iris_indices(p,t):
    groups=tr.groups(p,t)
    if sorted(map(len,groups))!=[21,65,114,114]:raise ValueError('当前眼片组件不符合登记。')
    iris=next(a for a in groups if len(a)==21)
    cap=next(a for a in groups if len(a)==65)
    inner=np.setdiff1d(np.arange(len(p)),cap)
    return iris,cap,inner
def transport(old,current,eye,inner):
    P=old[eye][:,[0,2]];Q=current[eye][:,[0,2]]
    p=P.mean(0);q=Q.mean(0)
    A=np.linalg.lstsq(P-p,Q-q,rcond=None)[0]
    if np.linalg.det(A)<.2:raise ValueError('虹膜投影退化。')
    scale=np.sqrt(np.linalg.det(A))
    # Keep the optical centre and area. Rotate/unshear the image back onto
    # the native chart and follow the measured 3D tangent in depth.
    slope=np.linalg.lstsq(Q-q,current[eye,1]-current[eye,1].mean(),rcond=None)[0]
    dp=(current[inner][:,[0,2]]-q)@(np.linalg.inv(A)*scale-np.eye(2))
    return np.stack([dp[:,0],dp@slope,dp[:,1]],axis=1),A
def visibility(v,t,face,iris,cap):
    q=v[iris][:,[0,2]]
    x1,z1=q.min(0);x2,z2=q.max(0)
    cap_tree=tr.geo(v,sub(t,cap));ink=tr.geo(v,sub(t,iris))
    xx,zz=np.meshgrid(np.linspace(x1,x2,29),np.linspace(z1,z2,31))
    count=inside=seen=0
    for x,z in zip(xx.ravel(),zz.ravel()):
        loc=[x,0,z];val=tr.planar(ink,loc)
        if val is None:continue
        count+=1;skin=tr.planar(face,loc)
        if skin is not None and skin<val:continue
        inside+=1;sclera=tr.planar(cap_tree,loc)
        if sclera is None or sclera>val:seen+=1
    return seen/max(1,count),inside/max(1,count)
def align(old,staged,t):
    d={};m={}
    for k in EYES:
        i,c,u=iris_indices(old[k],t[k])
        delta,A=transport(old[k],staged[k],i,u)
        d[k]=(i,c,u,delta);m[k]=A.tolist()
    maximum=max(float(norm(a[3],axis=1).max())for a in d.values())
    if maximum<.016:return staged,dict(amount=0.,reason='native')
    target=tr.geo(staged['Face'],t['Face'])
    def prepare(k):
        i,c,u,delta=d[k]
        eye=staged[k];T=t[k]
        components=wrap.component_targets(k,old,staged,t,None,[('Face',None),(k,wrap.subtri(T,c)),('Lashes',None),('DarkCircle',None)])
        tiles=sub(T,u);main=tr.geo(old[k],tiles)
        existing=[(set(main.overlap(before)),after) for before,after in components]
        return existing,wrap.meshcheck(old[k],T),tiles,visibility(eye,T,target,i,c)
    controls={k:prepare(k)for k in EYES}
    for amount in (1.,.85,.70,.55,.40,.25,.12):
        corrections={}
        for k in EYES:
            i,c,u,delta=d[k]
            b=staged[k].copy();b[u]=tr.f32(b[u]+delta*amount)
            corrections[k]=b
        if any(not sheet13.valid(sheet13.stretch(old[k],corrections[k],t[k]))for k in EYES):continue
        for dy in wrap.shift_values((.02,.05,.09,.13,.18,.25,.33,.44,.56,.68,.8,.95,1.15,1.38,1.60,1.8,2.1)):
            accepted={};info={}
            for k in EYES:
                i,c,u,delta=d[k]
                model=corrections[k].copy()
                if dy:model[u]=tr.f32(model[u]+[0.,dy,0.])
                constraints,before,tiles,vis0=controls[k]
                tree=tr.geo(model,tiles)
                if any(set(tree.overlap(q))-previous for previous,q in constraints):break
                if wrap.meshcheck(model,t[k])-before:break
                if not sheet13.valid(sheet13.stretch(old[k],model,t[k])):break
                vis=visibility(model,t[k],target,i,c)
                if vis[0]<min(.65,vis0[0]*.81) or vis[0]<vis[1]*.94:break
                info[k]=dict(visible_fraction=vis[0],old_visible_fraction=vis0[0],in_opening=vis[1],projection_before=m[k])
                accepted[k]=model
            if len(accepted)==2:
                return dict(staged,**accepted),dict(amount=amount,depth_mm=dy,details=info)
    return staged,dict(amount=0.,reason='keep_valid_assembly')
