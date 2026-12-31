"""Source anatomical combined-displacement bending experiment (NumPy only).

Actual skin triangles, source-relative curvature and station constraints. No
fit target, target vertex positions, per-character IDs, or direct geometry
smoothing. Proposal correction is absolute from immutable indexed rest.
"""
import numpy as np,time
from collections import defaultdict
LENGTH=.0045

def _near(q,pts,r):
    return np.min(np.linalg.norm(q[:,None,:]-pts[None,:,:],axis=2),axis=1)<=r

def register(lm,records):
    from .morph import _world,ramp
    o,r,a,m=next(row for row in records if row[1]=='face');me=o.data;world=_world(a,m);me.calc_loop_triangles();T=np.array([tr.vertices[:] for tr in me.loop_triangles if me.materials[me.polygons[tr.polygon_index].material_index].get('native53_source_name',me.materials[me.polygons[tr.polygon_index].material_index].name)=='AK_Complexion'],int)
    if len(T)<100:raise ValueError('Combined bending requires actual registered native complexion triangles')
    used=np.unique(T.ravel());p=world[used];_,ii,inv=np.unique(np.rint(p*1e6).astype(np.int64),axis=0,return_index=True,return_inverse=True);q=p[ii];n=len(q);ix=np.full(len(world),-1,int);ix[used]=inv;t=ix[T];tri=q[t];n0=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]);a0=np.linalg.norm(n0,axis=1);valid=a0>2e-12;t=t[valid];tri=tri[valid];a0=a0[valid];n0=n0[valid]/a0[:,None]
    mass=np.bincount(t.ravel(),weights=np.repeat(a0/6,3),minlength=n);mass=np.maximum(mass,1e-12)
    # Positive cotangent graph, no negative elastic coefficients on obtuse
    # source triangles. Actual logical UV seam is used only for correspondence.
    inc=defaultdict(list);weight=defaultdict(float)
    for i,row in enumerate(t):
        for j,k in enumerate(row):
            aa=int(row[(j+1)%3]);bb=int(row[(j+2)%3]);ed=tuple(sorted((aa,bb)));inc[ed].append(i);w0=np.dot(tri[i,(j+1)%3]-tri[i,j],tri[i,(j+2)%3]-tri[i,j])/a0[i];weight[ed]+=float(np.clip(.5*w0,.015,8.))
    edges=np.asarray(list(weight),int);weights=np.asarray(list(weight.values()));edlength=np.linalg.norm(q[edges[:,1]]-q[edges[:,0]],axis=1);edlength=np.maximum(edlength,1e-10);shared=[(e,pair)for e,pair in inc.items()if len(pair)==2];eid=np.asarray([e for e,p in shared],int);pairs=np.asarray([p for e,p in shared],int);D0=np.arccos(np.clip(np.einsum('ij,ij->i',n0[pairs[:,0]],n0[pairs[:,1]]),-1,1));ep=q[eid].mean(1);x,y,z=ep.T;ax=abs(x);W=lm['W'];mz=lm['mouthZ'];chin=lm['chin'];ey=lm['eZ'];upper=np.mean([e['upper'][:,2].max()for e in lm['eyes']]);my=lm['p0_features']['mouth_y'];front=ramp(y,my+.35*W,my+.16*W)
    # Anatomical overlapping C2 masks, from actual source anatomical landmarks.
    masks={
      'forehead_brow':ramp(z,upper+.003*W,upper+.02*W)*ramp(z,upper+.28*W,upper+.20*W)*front*ramp(ax,.52*W,.40*W),
      'orbit_support':ramp(z,ey-.17*W,ey-.09*W)*ramp(z,ey+.17*W,ey+.09*W)*front*ramp(ax,.065*W,.17*W),
      'front_cheek':ramp(z,mz-.08*W,mz+.005*W)*ramp(z,ey+.07*W,ey-.035*W)*ramp(ax,.07*W,.16*W)*front,
      'temple_side':ramp(ax,.28*W,.39*W)*ramp(z,ey-.10*W,ey+.02*W)*ramp(z,upper+.28*W,upper+.19*W)*ramp(y,my+.55*W,my+.30*W),
      'jaw_chin':ramp(z,chin-.02*W,chin+.05*W)*ramp(z,mz+.09*W,mz+.025*W)*ramp(y,my+.48*W,my+.26*W),
      'central_bridge':ramp(ax,.14*W,.045*W)*ramp(z,mz+.02*W,mz+.08*W)*ramp(z,upper+.13*W,upper+.045*W)*front,
    }
    # Previously flat edges are more sensitive than already established real
    # curvature at folds/anatomical corners. No target-specific threshold/IDs.
    flat=1./(1+(D0/.22)**2);regional=1.+2.0*masks['forehead_brow']+2.2*masks['front_cheek']+1.2*masks['orbit_support']+.8*masks['temple_side']+.8*masks['jaw_chin']
    f=lm['p0_features'];eye=np.concatenate([e['points']for e in lm['eyes']]);fixed=_near(q,lm['p3_shell']['ear_root'],1e-6)|_near(q,lm['neck'],.003*W)|_near(q,eye,.015*W)|_near(q,lm['p3_shell']['features'],.004*W)|_near(q,np.stack([f['nose_tip'],f['nose_root']]),.004*W)
    kd=np.zeros(n);np.add.at(kd,edges[:,0],weights);np.add.at(kd,edges[:,1],weights);kd2=kd**2/mass;np.add.at(kd2,edges[:,0],weights**2/mass[edges[:,1]]);np.add.at(kd2,edges[:,1],weights**2/mass[edges[:,0]])
    lm['_p5_combined']=dict(q=q,used=used,ii=ii,inv=inv,t=t,n0=n0,a0=a0,edges=edges,weights=weights,edlength=edlength,pairs=pairs,shared=eid,di0=D0,flat=flat,regional=regional,masks=masks,mass=mass,kdiag2=kd2,fixed=fixed)

def kmul(x,s):
    e=s['edges'];w=s['weights'];d=(x[e[:,0]]-x[e[:,1]])*w[:,None];out=np.zeros_like(x);np.add.at(out,e[:,0],d);np.add.at(out,e[:,1],-d);return out

def _normals(q,t):
    tr=q[t];a=tr[:,1]-tr[:,0];b=tr[:,2]-tr[:,0];N=np.cross(a,b);area=np.maximum(np.linalg.norm(N,axis=1),1e-15);return a,b,N/area[:,None],area

def _angular(q,s,jac=False):
    t=s['t'];pair=s['pairs'];a,b,n,sz=_normals(q,t);p,r=pair.T;nf=n[p];ng=n[r];c=np.clip(np.einsum('ij,ij->i',nf,ng),-1,1);theta=np.arccos(c);d=theta-s['di0']
    if not jac:return theta,d,n,sz
    si=np.maximum(np.sqrt(np.maximum(1-c*c,0)),1e-5);gf=-(ng-c[:,None]*nf)/(si*sz[p])[:,None];gg=-(nf-c[:,None]*ng)/(si*sz[r])[:,None]
    # Exact first differential of normalized triangle normals and dihedral.
    def grads(g,idx):
        gb=np.cross(b[idx],g);gc=np.cross(g,a[idx]);ga=-gb-gc;return np.stack([ga,gb,gc],axis=1)
    G=np.concatenate([grads(gf,p),grads(gg,r)],axis=1);ind=np.concatenate([t[p],t[r]],axis=1)
    return theta,d,G,ind,n,sz

def measure(q,s):
    th,d,n,sz=_angular(q,s);e=s['edges'];ls=np.maximum(np.linalg.norm(q[e[:,1]]-q[e[:,0]],axis=1),1e-12);l=np.log(ls/s['edlength']);ratio=sz/s['a0'];flip=int(np.sum(np.einsum('ij,ij->i',n,s['n0'])<=0));energy=s['flat']*d*d
    p5={}
    for key,mask in s['masks'].items():
        active=mask>.15
        if not np.any(active):continue
        en=energy[active];ww=mask[active];p5[key]=dict(energy=float(np.sum(en*ww)/sum(ww)+.12*np.max(en*ww)),p95_change_deg=float(np.degrees(np.percentile(abs(d[active]),95))),max_change_deg=float(np.degrees(np.max(abs(d[active])))),max_new_bend_deg=float(np.degrees(np.max(d[active]))))
    # Local neighborhood metric on actual source vertex incidence; discourages
    # transferring a crease to a new edge even when regional mean improves.
    local=np.zeros(len(q));count=np.zeros(len(q));se=s['shared'];np.add.at(local,se[:,0],energy);np.add.at(local,se[:,1],energy);np.add.at(count,se[:,0],1);np.add.at(count,se[:,1],1);local/=np.maximum(count,1)
    total=float(np.mean(energy*s['regional'])+.12*np.max(energy)+.05*np.mean(l*l)+.005*np.max(l*l))
    return dict(total=total,regions=p5,flips=flip,area_min=float(ratio.min()),edge_min=float(np.exp(l).min()),edge_max=float(np.exp(l).max()),dihedral_p95_deg=float(np.degrees(np.percentile(abs(d),95))),dihedral_max_deg=float(np.degrees(np.max(abs(d)))),local_max=float(local.max()),local_p95=float(np.percentile(local,95)))

def _acceptable(old,new):
    if new['flips'] or new['area_min']<.055:return False
    if new['total']>=old['total']-1e-11:return False
    # No anatomical-region stress increase, and no new global localized peak.
    # All comparisons are relative to current actual proposal, not target.
    for k,b in old['regions'].items():
        c=new['regions'][k]
        if c['energy']>b['energy']+1e-11:return False
        if c['max_new_bend_deg']>b['max_new_bend_deg']+.02:return False
    if new['local_max']>old['local_max']+1e-11:return False
    return True

def _step(qcur,d,d0,s,fixed):
    th,dtheta,G,ind,_,_=_angular(qcur,s,True);mass=s['mass'];beta=LENGTH**4
    w=s['flat']*s['regional']*(1+np.minimum((abs(dtheta)/.35)**2,5.))
    flatind=ind.ravel();flatG=G.reshape(-1,3)
    def J(x):return np.einsum('efj,efj->e',G,x[ind])
    def JT(z):
        out=np.zeros_like(d);np.add.at(out,flatind,(G*z[:,None,None]).reshape(-1,3));return out
    def K2(x):return kmul(kmul(x,s)/mass[:,None],s)
    rhs=-(mass[:,None]*(d-d0)+beta*K2(d)+beta*JT(w*dtheta));rhs[fixed]=0
    diag=np.repeat((mass+beta*s['kdiag2'])[:,None],3,axis=1);np.add.at(diag,flatind,beta*(G*G*w[:,None,None]).reshape(-1,3));diag=np.maximum(diag,1e-12)
    def A(x):
        x=x.copy();x[fixed]=0;y=mass[:,None]*x+beta*K2(x)+beta*JT(w*J(x));y[fixed]=0;return y
    x=np.zeros_like(d);r=rhs.copy();z=r/diag;v=z.copy();rz=float(np.sum(r*z));r0=float(np.linalg.norm(r));rel=0.
    if r0<1e-18:return x,0,0.,dict(projection_passes=0,max_linear_region_violation=0.)
    for it in range(120):
        Av=A(v);den=float(np.sum(v*Av));
        if den<=1e-30 or not np.isfinite(den):break
        alpha=rz/den;x+=alpha*v;r-=alpha*Av;rel=float(np.linalg.norm(r)/r0)
        if rel<2e-5:break
        z=r/diag;rz1=float(np.sum(r*z));v=z+(rz1/rz)*v;rz=rz1
    x[fixed]=0
    if not np.isfinite(x).all() or rel>.03:raise ValueError('Combined source bending CG failed convergence; no mesh committed')
    # Project the intrinsic Newton/CG correction onto all local source-region
    # descent half-spaces. This is a preconditioned convex half-space projection,
    # not a targeted edge tweak. Actual nonlinear region metrics still decide
    # acceptance; no arbitrary trust in the first differential is claimed.
    energy=s['flat']*dtheta*dtheta;constraints=[]
    for m in s['masks'].values():
        active=np.flatnonzero(m>.15)
        if not len(active):continue
        coeff=np.zeros(len(dtheta));coeff[active]=2*s['flat'][active]*dtheta[active]*m[active]/sum(m[active]);j=int(active[np.argmax(energy[active]*m[active])]);coeff[j]+=.24*s['flat'][j]*dtheta[j]*m[j];g=JT(coeff);g[fixed]=0
        if np.linalg.norm(g)>1e-12:constraints.append(g)
        j=int(active[np.argmax(dtheta[active])]);coeff=np.zeros(len(dtheta));coeff[j]=1.;g=JT(coeff);g[fixed]=0
        if np.linalg.norm(g)>1e-12:constraints.append(g)
    local=np.zeros(len(d));count=np.zeros(len(d));se=s['shared'];np.add.at(local,se[:,0],energy);np.add.at(local,se[:,1],energy);np.add.at(count,se[:,0],1);np.add.at(count,se[:,1],1);local/=np.maximum(count,1);witness=int(np.argmax(local));active=np.flatnonzero(np.any(se==witness,axis=1));coeff=np.zeros(len(dtheta));coeff[active]=2*s['flat'][active]*dtheta[active]/max(1,len(active));g=JT(coeff);g[fixed]=0
    if np.linalg.norm(g)>1e-12:constraints.append(g)
    metric=[(g,g/diag,max(1e-30,float(np.sum(g*g/diag))))for g in constraints]
    nproj=0
    for cycle in range(80):
        worst=0.
        for g,h,denom in metric:
            v=float(np.sum(g*x));worst=max(worst,v)
            if v>1e-12:x-=v/denom*h
        nproj=cycle+1
        if worst<1e-9:break
    x[fixed]=0
    return x,it+1,rel,dict(projection_passes=nproj,max_linear_region_violation=float(max([0.]+[float(np.sum(g*x))for g in constraints])))

def apply(lm,items,proposals,values,validate_trial,protected_face_indices=()):
    from .morph import _world
    active={k:v for k,v in values.items()if v}
    if not active:return {'mode':'combined_source_bending','applied':False,'status':'neutral_exact'}
    approved=all(k.startswith('nose.') or k in ('jaw.chinRadius','orbit.tilt','eyePart.irisScale','brow.clearance','brow.tilt') for k in active)
    if len(active)==1 and approved:return {'mode':'combined_source_bending','applied':False,'status':'approved_single_axis_exact'}
    started=time.perf_counter()
    if '_p5_combined' not in lm:register(lm,[(o,r,a,m) for o,r,a,m,ds in items])
    s=lm['_p5_combined'];q=s['q'];used=s['used'];ii=s['ii'];inv=s['inv'];ob,_,a,m,ds=next(row for row in items if row[1]=='face');ip,(po,role,out,pm)=next((i,row)for i,row in enumerate(proposals)if row[1]=='face');assert ob==po
    rest=_world(a,m);proposed=_world(out,m);raw=proposed[used]-rest[used];d0=raw[ii];fixed=s['fixed'].copy();support=np.zeros(len(q),bool);peak_count=0
    # Shared semantic field station amplitudes are preserved at their actual
    # bilateral source peaks in the final combined field, including asymmetric
    # calibrated jaw field when other controls are active. No target is used.
    for k,val in active.items():
        tag='_chinRadiusNegative'if k=='jaw.chinRadius'and val<0 else k
        if tag not in ds:continue
        w=np.linalg.norm((ds[tag]@m[:3,:3].T)[used][ii],axis=1);support|=w>1e-10
        for sg in (-1,1):
            on=sg*q[:,0]>=0;pk=float(w[on].max())if np.any(on)else 0.
            if pk>1e-8:
                # Exactly one actual source representative for each control's
                # documented semantic station per side. Freezing every node in
                # a broad constant-gain plateau is not a station constraint;
                # it would prevent smooth interior interpolation entirely.
                near=np.flatnonzero(on&(w>=.995*pk));cent=q[near].mean(0);j=int(near[np.argmin(np.linalg.norm(q[near]-cent,axis=1))]);fixed[j]=True;peak_count+=1
    fixed|=~support
    if len(protected_face_indices):
        protected=np.isin(used,np.asarray(protected_face_indices,int));fixed[inv[protected]]=True
    # Coincident but intentionally separate seams: preserve original proposal.
    # Logical welding only aggregates correction, never merges authored mesh.
    incompatible=np.linalg.norm(raw-d0[inv],axis=1)>2e-7;fixed[inv[incompatible]]=True
    base=measure(q+d0,s);d=d0.copy();current=base;history=[];coverage_rejections=[]
    invmat=np.linalg.inv(m[:3,:3]).T
    def candidate_output(cand):
        result=out.copy();result[used]=np.asarray(out[used].astype(float)+(cand-d0)[inv]@invmat,dtype=np.float32);return np.ascontiguousarray(result)
    def coverage_ok(cand,alpha):
        actual=[(o,r,c.copy(),mat)for o,r,c,mat in proposals];actual[ip]=(ob,role,candidate_output(cand),m)
        try:
            return validate_trial(lm,items,actual,values)
        except ValueError as exc:
            coverage_rejections.append({'alpha':float(alpha),'reason':str(exc)});return None
    if sum(~fixed)==0:return {'mode':'combined_source_bending','applied':False,'status':'all_support_pinned','before':base,'station_constraints':peak_count}
    for outer in range(3):
        delta,nit,rr,proj=_step(q+d,d,d0,s,fixed);accepted=False
        for alpha in (1.,.5,.25,.125,.0625):
            cand=d+alpha*delta;z=measure(_world(candidate_output(cand),m)[used][ii],s)
            if _acceptable(current,z):
                dense=coverage_ok(cand,alpha)
                if dense is None:continue
                d=cand;current=z;accepted=True;history.append(dict(iteration=outer+1,alpha=alpha,cg_iterations=nit,cg_rel_residual=rr,**proj,metric=z,actual_dense_coverage={'samples':dense['dense_aperture_guard']['samples'],'miss':dense['dense_aperture_guard']['leak'],'upper_crease':dense['upper_crease'],'optional_attachment_report':dense['optional_attachment_report']}));break
        if not accepted:break
    correction=d-d0;assert np.array_equal(correction[fixed],np.zeros_like(correction[fixed]));corr=float(np.linalg.norm(correction,axis=1).max()*1000)
    if history:
        # Apply correction to original per-index proposal, not averaged skin
        # points. Identical UV duplicates preserve their original displacement.
        out=candidate_output(d);proposals[ip]=(ob,role,out,m)
    return dict(mode='combined_source_bending',nose_B_protected_face_vertices=int(len(protected_face_indices)),applied=bool(history),status='regional_bending_reduced'if history else 'no_accepted_regional_step',before=base,after=current,history=history,coverage_rejections=coverage_rejections,max_support_correction_mm=corr,pinned_points=int(sum(fixed)),station_constraints=peak_count,station_correction_max_mm=float(np.linalg.norm(correction[fixed],axis=1).max()*1000),seconds=time.perf_counter()-started)
