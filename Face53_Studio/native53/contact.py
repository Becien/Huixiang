"""Offline ports of original Human53 BrowContact.cs and SurfaceNormals.cs.

Source-space arrays use original FBX local x lateral, -y front, z up, metres.
BrowContact is intentionally prior to skinning; SurfaceNormals needs source
space rest/custom and posed vertices after shape and bone transformations.
Caller must supply actual triangle order/splits and normal data, not assume
raw Blender and Unity import topology are identical.
"""
from __future__ import annotations
import numpy as np
from dataclasses import dataclass
from typing import Mapping
_F=np.float32
_PARTS=('Face','Lashes','Brows')
_COUNT=13
_SENT=_F(-1000)

def _xyz(v,name,n=None):
    x=np.asarray(v,dtype=np.float32)
    if x.ndim!=2 or x.shape[1]!=3 or (n is not None and len(x)!=n) or not np.isfinite(x).all():raise ValueError(f'{name}: expected finite Nx3')
    return x
def _tri(v,n,name):
    t=np.asarray(v,dtype=np.int64)
    if t.size%3 or np.any(t<0) or np.any(t>=n):raise ValueError(name+': invalid triangles')
    return t.reshape(-1,3)
def _area_sum(x,t,smooth):
    a,b,c=x[t[:,0]],x[t[:,1]],x[t[:,2]]
    cross=np.cross(b-a,c-a)*_F(10000)
    sums=np.zeros_like(x)
    np.add.at(sums,smooth[t].reshape(-1),np.repeat(cross,3,axis=0))
    return sums
def _unit(x):
    l=np.linalg.norm(x,axis=-1);out=np.zeros_like(x)
    np.divide(x,l[...,None],out=out,where=l[...,None]>_F(1e-5))
    return out
def _rotate_fromto(a,b,v):
    cos=np.clip(np.einsum('ij,ij->i',a,b),-1,1); k=np.cross(a,b);out=v.copy()
    good=cos>_F(-1+1e-6); aa=k[good];vv=v[good]
    cr=np.cross(aa,vv);out[good]=vv+cr+np.cross(aa,cr)/(1+cos[good,None])
    # At 180 degrees Unity can choose an unspecified perpendicular axis.
    # Deterministic choice below is reported as an ambiguous case.
    if np.any(~good):
        axis=np.eye(3,dtype=np.float32)[np.argmin(np.abs(a[~good]),axis=1)]
        u=_unit(np.cross(a[~good],axis));old=v[~good]
        out[~good]=2*u*np.einsum('ij,ij->i',u,old)[:,None]-old
    return out,int((~good).sum())

@dataclass
class SurfaceNormals:
    """Original body normal-frame correction with reusable topology."""
    rest:np.ndarray
    custom:np.ndarray
    triangles:np.ndarray
    def __post_init__(self):
        self.rest=_xyz(self.rest,'rest').copy();self.custom=_xyz(self.custom,'custom',len(self.rest)).copy()
        self.triangles=_tri(self.triangles,len(self.rest),'triangles')
        coord=np.rint(self.rest*_F(500000)).astype(np.int64)
        _,first,inv=np.unique(coord,axis=0,return_index=True,return_inverse=True)
        self.smooth=first[inv]
        self.original=_unit(_area_sum(self.rest,self.triangles,self.smooth)[self.smooth])
    def _correct(self,a,b,p,custom,*,return_diagnostics=False):
        dot=np.einsum('ij,ij->i',a,b);has_b=np.einsum('ij,ij->i',b,b)>_F(.5)
        good=(dot<_F(.999995))&(np.einsum('ij,ij->i',a,a)>_F(.5))&has_b
        out=custom.copy();anti=0
        if np.any(good):out[good],anti=_rotate_fromto(a[good],b[good],out[good])
        x,y,z=p.T;clip=lambda v:np.clip(v,0,1).astype(np.float32,copy=False)
        r=(z>_F(1.13))&(z<_F(1.36))&(abs(x)<_F(.13))&(y<_F(-.01))&has_b
        if np.any(r):
            blend=np.minimum(clip((z[r]-_F(1.13))*15),clip((_F(1.36)-z[r])*20))
            blend*=clip((_F(.13)-abs(x[r]))*35)*clip((-y[r]-_F(.01))*20)
            out[r]=_unit(out[r]+(b[r]-out[r])*blend[:,None])
        s=(z>_F(.856))&(z<_F(.965))&(abs(x)<_F(.069))&(y<_F(.047))&has_b
        if np.any(s):
            blend=np.minimum(clip((z[s]-_F(.856))*32),clip((_F(.965)-z[s])*30))
            blend*=clip((_F(.069)-abs(x[s]))*38)*clip((_F(.047)-y[s])*35)
            out[s]=_unit(out[s]+(b[s]-out[s])*blend[:,None])
        if not return_diagnostics:return out
        return out,dict(samples=len(p),coincident_groups=int(len(np.unique(self.smooth))),rotated=int(good.sum()),rib_blend=int(r.sum()),medial_blend=int(s.sum()),antiparallel_ambiguous=anti)
    def evaluate(self,posed,*,return_diagnostics=False):
        q=_xyz(posed,'posed',len(self.rest))
        b=_unit(_area_sum(q,self.triangles,self.smooth)[self.smooth])
        return self._correct(self.original,b,self.rest,self.custom,return_diagnostics=return_diagnostics)
    def evaluate_corner_normals(self,posed,loop_vertices,corner_normals,*,return_diagnostics=False):
        """Preserve original corner-specific custom normals on raw FBX topology.
        Unity may split corners into vertices at import. Geometric smooth group
        and vector rotation use the same indexed source positions; each exported
        corner keeps its own imported custom normal rather than an arbitrary
        averaged vector. Exact parity also needs the same triangle tessellation.
        """
        q=_xyz(posed,'posed',len(self.rest));ix=np.asarray(loop_vertices,dtype=np.int64)
        if ix.ndim!=1 or np.any(ix<0) or np.any(ix>=len(q)):raise ValueError('Invalid source corner indices')
        c=_xyz(corner_normals,'corner normals',len(ix))
        b=_unit(_area_sum(q,self.triangles,self.smooth)[self.smooth])
        return self._correct(self.original[ix],b[ix],self.rest[ix],c,return_diagnostics=return_diagnostics)
def surface_normals(rest,custom,triangles,posed,*,return_diagnostics=False):
    return SurfaceNormals(rest,custom,triangles).evaluate(posed,return_diagnostics=return_diagnostics)
def _cross(a,b):return a[...,0]*b[...,2]-a[...,2]*b[...,0]
def _material_triangles(v,n,slot):
    items=v.items() if isinstance(v,Mapping) else v
    for key,t in items:yield str(key).replace(' (Instance)',''),_tri(t,n,slot+'/'+str(key))

class BrowContact:
    """Thirteen-rail sparse shape contact from native BrowContact.cs.
    Inputs are dictionaries keyed by Face/Lashes/Brows; rest and dense deltas
    are unskinned metres. Material triangles are ordered (name, indices).
    Source blendshape deltas all have authored 100% FullWeights.
    """
    names=tuple(f'BrowSeat{i:02d}' for i in range(_COUNT))
    def __init__(self,rest_by_mesh,triangles_by_mesh_and_material,deltas_by_mesh):
        part=[_xyz(rest_by_mesh[n],n) for n in _PARTS];self.rest=np.concatenate(part)*_F(1000)
        self.band=np.zeros(len(self.rest),dtype=np.int32);self.rings=[]
        skin=[];lash=[];brow=[];fields=[];start=0;self.slices={}
        for slot,base in zip(_PARTS,part):
            n=len(base);self.slices[slot]=slice(start,start+n)
            for key,t in _material_triangles(triangles_by_mesh_and_material[slot],n,slot):
                t=t+start
                if key=='AK_Lashes':lash.extend(t.tolist());continue
                if key=='AK_Brow':brow.extend(t.tolist());continue
                if key not in ('AK_Complexion','AK_Skin'):continue
                q=self.rest[t].sum(axis=1)/_F(3)
                use=(q[:,1]<=_F(-9))&(q[:,2]>=_F(1505))&(q[:,2]<=_F(1620));skin.extend(t[use].tolist())
            dsmap=deltas_by_mesh[slot]
            if slot=='Brows':
                for i,name in enumerate(self.names):
                    ds=_xyz(dsmap['CK_'+name],name,n);ring=np.flatnonzero(ds[:,1]<_F(-.0049))+start
                    if len(ring)<2:raise ValueError('Invalid native brow cross section '+str(i))
                    self.rings.append(ring);self.band[ring]=i
            active=np.zeros(n,dtype=bool)
            for tr in (skin,lash,brow):
                if len(tr):
                    x=np.asarray(tr).reshape(-1);active[x[(x>=start)&(x<start+n)]-start]=True
            for key,d in dsmap.items():
                if not key.startswith('CK_') or key.startswith('CK_BrowSeat'):continue
                ds=_xyz(d,slot+'/'+key,n)
                ids=np.flatnonzero(active&(np.einsum('ij,ij->i',ds,ds)>_F(1e-16)))
                if len(ids):fields.append((slot,key,ids+start,ds[ids]*_F(10)))
            start+=n
        self.skin=np.asarray(skin,dtype=np.int64).reshape(-1,3);self.brow=np.asarray(brow,dtype=np.int64).reshape(-1,3)
        self.lash=np.asarray(list(dict.fromkeys(np.asarray(lash,dtype=np.int64).reshape(-1).tolist())),dtype=np.int64)
        self.lash=self.lash[self.rest[self.lash,2]>_F(1522)];self.fields=fields
        if not len(self.skin) or not len(self.lash) or not len(self.brow):raise ValueError('Brow contact topology unavailable')
    @staticmethod
    def _depth(q,tris):
        a,b,c=tris[:,0],tris[:,1],tris[:,2];x,z=q[0],q[2]
        v=((np.minimum(np.minimum(a[:,0],b[:,0]),c[:,0])<=x)&(np.maximum(np.maximum(a[:,0],b[:,0]),c[:,0])>=x)&(np.minimum(np.minimum(a[:,2],b[:,2]),c[:,2])<=z)&(np.maximum(np.maximum(a[:,2],b[:,2]),c[:,2])>=z))
        a,b,c=a[v],b[v],c[v];b=b-a;c=c-a;vv=q-a
        den=_cross(b,c);ok=np.abs(den)>=_F(1e-6)
        if not np.any(ok):return _F(1000)
        a,b,c,vv,den=a[ok],b[ok],c[ok],vv[ok],den[ok]
        s=_cross(vv,c)/den;u=_cross(b,vv)/den
        ok=(s>=_F(-.0001))&(u>=_F(-.0001))&(s+u<=_F(1.0001))
        if not np.any(ok):return _F(1000)
        return min(_F(1000),np.min((a[:,1]+b[:,1]*s+c[:,1]*u)[ok]))
    @staticmethod
    def _inside(q,a,b,c):
        b=b-a;c=c-a;det=_cross(b,c)
        if abs(det)<_F(1e-7):return _SENT
        s=_cross(q-a,c)/det;t=_cross(b,q-a)/det
        ok=(s>=_F(-.00001))&(t>=_F(-.00001))&(s+t<=_F(1.00001))
        if not np.any(ok):return _SENT
        return max(_SENT,np.max((a[1]+s*b[1]+t*c[1]-q[:,1])[ok]))
    @staticmethod
    def _crossdepth(a,b,g,h):
        b=b-a;h=h-g;det=_cross(b,h);ok=np.abs(det)>=_F(1e-7)
        if not np.any(ok):return _SENT
        g,h,det=g[ok],h[ok],det[ok]
        x=_cross(g-a,h)/det;y=_cross(g-a,b)/det
        ok=(x>=_F(-.00001))&(x<=_F(1.00001))&(y>=_F(-.00001))&(y<=_F(1.00001))
        if not np.any(ok):return _SENT
        return max(_SENT,np.max((a[1]+x*b[1]-g[:,1]-y*h[:,1])[ok]))
    @classmethod
    def _deficit(cls,abc,skin):
        lo=abc.min(axis=0);hi=abc.max(axis=0);a,b,c=abc
        sl=skin.min(axis=1);sh=skin.max(axis=1)
        t=skin[(sh[:,0]>=lo[0])&(sl[:,0]<=hi[0])&(sh[:,2]>=lo[2])&(sl[:,2]<=hi[2])]
        worst=_SENT
        if len(t):
            g,h,j=t[:,0],t[:,1],t[:,2]
            worst=max(worst,cls._inside(g,a,b,c),cls._inside(h,a,b,c),cls._inside(j,a,b,c))
            for e,f in ((a,b),(b,c),(c,a)):
                for u,v in ((g,h),(h,j),(j,g)):worst=max(worst,cls._crossdepth(e,f,u,v))
        return _F(worst+_F(.18))
    def apply(self,mesh_weights,raw_height,*,return_diagnostics=False):
        p=self.rest.copy()
        for slot,key,ids,offset in self.fields:
            w=_F(mesh_weights.get(slot,{}).get(key,0.0))
            if w:p[ids]+=w*offset
        rail=np.concatenate(self.rings)
        delta=p[rail,None,2]-p[self.lash,2]
        delta+=np.abs(p[rail,None,0]-p[self.lash,0])*_F(.76)
        raise_mm=max(_F(0),np.max(_F(3.1)-delta));out={}
        if raise_mm>0:out['BrowHeight']=float(_F(raw_height)+raise_mm*(_F(100)/_F(4.75)))
        skin=p[self.skin];shift=np.zeros(_COUNT,dtype=np.float32)
        for i,ring in enumerate(self.rings):
            push=_F(-1000)
            for b in ring:
                q=p[b].copy();q[2]+=raise_mm;q[1]-=raise_mm*(_F(.80)/_F(4.75));p[b]=q
                depth=self._depth(q,skin)
                if depth<_F(900):push=max(push,q[1]-depth+_F(.38))
            shift[i]=_F(0) if push<_F(-900) else push
        rail_push=shift.copy();extra_count=0
        # Sequential by original ribbon triangles because updates affect later ones.
        for tri in self.brow:
            abc=p[tri].copy();bands=self.band[tri];abc[:,1]-=shift[bands]
            extra=self._deficit(abc,skin)
            if extra<=0:continue
            extra_count+=1
            for i in dict.fromkeys(bands.tolist()):shift[i]+=extra
        final=np.clip(shift,-6,9)*_F(20);out.update(zip(self.names,map(float,final)))
        if not return_diagnostics:return out
        return out,dict(raised_mm=float(raise_mm),skin_triangles=len(self.skin),lash_vertices=len(self.lash),ribbon_triangles=len(self.brow),ring_sizes=[len(r) for r in self.rings],field_count=len(self.fields),rail_push_mm=rail_push.tolist(),final_push_mm=shift.tolist(),extra_triangles=extra_count,clamped_rails=int(((shift<-6)|(shift>9)).sum()))

def apply_brow_contact(contact,shape_result):
    """Apply logical correction to all native per-mesh destinations in-place."""
    if shape_result.get('basis') or shape_result.get('brow_contact_applied'):
        return shape_result
    weights=shape_result['weights'];mesh_weights=shape_result['mesh_weights']
    raw=shape_result.get('raw_brow_height',weights.get('BrowHeight',0.0))
    overrides,diag=contact.apply(mesh_weights,raw,return_diagnostics=True)
    for key,value in overrides.items():
        weights[key]=value;ck='CK_'+key;found=False
        for mesh,row in mesh_weights.items():
            if ck in row:row[ck]=value;found=True
        if not found:raise ValueError('Unbound native contact correction '+ck)
    shape_result['brow_contact']=diag
    shape_result['brow_contact_applied']=True
    return shape_result
