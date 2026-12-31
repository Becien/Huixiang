"""Optical preservation of the native static upper lid fold (not main lashes).
Only repairs new source-relative penetration; never changes membrane during
neutral legacy export or an unaffected extended state. One original crease
component per eye is eligible. No new triangle, decal, material, or shape key.
"""
import numpy as np
from mathutils.bvhtree import BVHTree
from .upper_crease_anchor import bind
from .upper_crease_clearance import solve,measure
from .morph import _world,_stable_toposig
def surface(obj):
 m=obj.data;m.calc_loop_triangles()
 t=np.array([tuple(tr.vertices)for tr in m.loop_triangles],int)
 mats=[s.name for s in obj.material_slots];material=np.array([mats[tr.material_index] for tr in m.loop_triangles])
 return t,material
def register(lm,records):
 if len([1 for x in records if x[1]=='lash'])!=1:return
 o,_,a,M=next(row for row in records if row[1]=='face'); l,_,b,N=next(row for row in records if row[1]=='lash')
 from .jaw_radius_native import RAW_SIGNATURE
 if _stable_toposig(o.data)!=RAW_SIGNATURE:return # scope: raw-source native module only, not old export adapters.
 f=_world(a,M);q=_world(b,N);ft,mat=surface(o);lt,lmat=surface(l);sf=np.char.endswith(mat,'AK_Complexion');lmf=np.char.endswith(lmat,'AK_Features')
 key='_native_static_crease'
 try:
  dat=bind(f,ft,sf,q,lt,lmf,[e['upper'] for e in lm['eyes']])
  dat.update(ft=ft[sf],lt=lt,mask=lmf)
  dat['gaps']=measure(f[dat['ft']],q,lt[lmf])
  lm[key]=dat
 except ValueError as e:
  # Unknown support: do not accept a locally changing skin merely because the
  # separate graphic stayed still (the exact bug this attachment is guarding).
  eyepts=np.vstack([e['upper'] for e in lm['eyes']]);pad=max(.008,float(lm['W'])*.06)
  X=f[:,None,:]-eyepts[None,:,:];close=np.min(np.linalg.norm(X,axis=2),axis=1)<=pad*3.
  lm[key]={'error':str(e),'rest':f.copy(),'lash_rest':q.copy(),'unsafe_skin':np.flatnonzero(close)}
def reconcile(lm,proposals,values):
 dat=lm.get('_native_static_crease')
 if dat is None:return {'mode':'not_registered_non_native'}
 if not any(values.values()):return {'mode':'original_neutral'}
 _,_,a,M=next(row for row in proposals if row[1]=='face');o,_,b,N=next(row for row in proposals if row[1]=='lash');f=_world(a,M);q=_world(b,N)
 if 'error' in dat:
  region=dat.get('unsafe_skin',slice(None))
  if np.array_equal(dat['lash_rest'],q) and np.array_equal(dat['rest'][region],f[region]):return {'mode':'unchanged_source_eye_region'}
  raise ValueError("Native eyelid crease support unavailable: "+dat['error'])
 ids=dat['ids'];ti=dat['tri']
 if np.array_equal(f[ti],dat['rest'][ti]) and np.array_equal(q[ids],dat['lash_rest'][ids]):return {'mode':'unchanged_eye'}
 p,r=solve(dat,f,dat['ft'],dat['lt'],dat['mask'],q)
 if not r.get('active',False):return {'mode':'clear', 'minimum_clearance_mm':float(r.get('min_before',0))}
 # Re-run actual 3-D triangle intersection, independent of oriented chart clearance.
 # Refuse a new collision with eyebrows, main/wing/lower lashes, or either optical part.
 # Skin test also covers non-anterior facets omitted from the calculation chart.
 def bvh(t,q):return BVHTree.FromPolygons(q,t,all_triangles=True)
 ct=dat['lt'][dat['mask']];graphic0=bvh(ct,q);graphic1=bvh(ct,p);skin=bvh(dat['ft'],f)
 if graphic1.overlap(skin):raise ValueError("Native upper crease still intersects skin; rejected before commit")
 other=[bvh(dat['lt'][~dat['mask']],p)]
 for ob,role,aa,mm in proposals:
  if role in ('eye','brow'):
   me=ob.data;me.calc_loop_triangles();ot=np.array([tuple(v.vertices) for v in me.loop_triangles])
   other.append(bvh(ot,_world(aa,mm)))
 for obvh in other:
  if set(graphic1.overlap(obvh))-set(graphic0.overlap(obvh)):raise ValueError("New crease/accessory collision; rejected before commit")
 # Do not unintentionally modify the original x/z profile or other vertices through
 # repeated transform roundoff. Use a local delta at vertices that actually moved.
 d=p[ids]-q[ids];inv=np.linalg.inv(N[:3,:3]).T
 b[ids]=(b[ids].astype(float)+d@inv).astype(np.float32)
 return {'mode':'corrected','selected_vertices':len(ids),'max_world_displacement_mm':float(r['max_total_mm']),'before_min_mm':float(min(r['before'])),'after_min_mm':float(min(r['after']))}
