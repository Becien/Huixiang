"""v3 independent lower lip-to-chin depth, physically protected lower contour belt.
Source-defined only. No target file or user-edited target coordinates.
"""
import numpy as np
def _sm(t):
 t=np.clip(t,0,1)
 return t*t*t*(10+t*(-15+6*t))
def ramp(x,a,b):return _sm((x-a)/(b-a))
def _register(lm,records):
 from face53.morph import _world
 ob,r,a,m=next(row for row in records if row[1]=='face')
 # This implementation consumes only current immutable original source Face.
 q=_world(a,m);f=lm['p0_features'];W=lm['W'];M=f['M'];mz=f['mouth_z'];my=f['mouth_y'];cz=lm['chin'];x,y,z=q.T
 if not .006<M<.040 or mz-cz<.015:raise ValueError('Unregistered mouth/chin anatomy')
 ob.data.calc_loop_triangles();t=np.array([tr.vertices[:]for tr in ob.data.loop_triangles if ob.data.materials[tr.material_index].get('native53_source_name',ob.data.materials[tr.material_index].name)=='AK_Complexion'],int);S=np.unique(t)
 if len(t)<100:raise ValueError('No source facial skin triangles')
 from mathutils import Vector
 from mathutils.bvhtree import BVHTree
 bvh=BVHTree.FromPolygons(q,t,all_triangles=True)
 hits=[bvh.find_nearest(Vector(p)) for p in f['nose_graphic']]
 if not all(h[0] is not None and h[3]<.0025 for h in hits):raise ValueError('Missing actual source nose pigment support')
 pigment_support=np.unique(t[np.array([h[2] for h in hits],int)].ravel())
 # Actual source B nose relief chart protection is identical in every mode.
 # This is a universal source mask, not a mode-dependent attenuation.
 from face53.nose_relief_b import _mark_island
 tris_all=np.asarray([tr.vertices[:] for tr in ob.data.loop_triangles],int)
 mat_all=np.array([ob.data.polygons[tr.polygon_index].material_index for tr in ob.data.loop_triangles])
 mm=q*1000.
 g,mark,bskin=_mark_island(ob.data,tris_all,mat_all,mm,lm)
 Wmm=W*1000.;Lmm=lm['lower']*1000.;ez=lm['eZ']*1000.;z0=lm['mouthZ']*1000.;c0=mm[int(f['nose_tip_idx'])]
 centroid=mm[bskin].mean(axis=1)
 bskin=bskin[(abs(centroid[:,0]-c0[0])<.25*Wmm)&(centroid[:,2]>z0-.05*Lmm)&(centroid[:,2]<ez+.25*Lmm)]
 bchart=np.unique(np.r_[g,bskin.ravel()])
 if not len(bchart):raise ValueError('Missing source B nasal chart protection')
 db=np.min(np.linalg.norm(q[:,None,:]-q[bchart][None,:,:],axis=2),axis=1)
 bprotect=ramp(db,.001*W,.030*W)
 v=(z-cz)/(mz-cz)
 # Lock every vertex of any real skin triangle whose entire area lies
 # in the lower outer chin belt; a C2 onset beyond the belt is defined
 # anatomically, not adjusted to any historical reference.
 tt=t[(v[t].max(1)<=.25)]
 belt=np.unique(tt)
 # Protect all features (incl. mouth line, oral seams and nose graphic),
 # exact eye rims, neck, separate ear anchors, and chin belt.
 points=np.concatenate([lm['p3_shell']['features'],np.concatenate([e['points']for e in lm['eyes']]),lm['p3_shell']['ear_root'],lm['neck'],q[belt],q[pigment_support],np.stack([f['nose_tip'],f['nose_root']])],axis=0)
 d=np.min(np.linalg.norm(q[:,None,:]-points[None,:,:],axis=2),axis=1)
 anchors=ramp(d,.004*W,.042*W)
 mask=ramp(v,.25,.45)*ramp(v,.88,.64)*ramp(abs(x),1.34*M,.42*M)*ramp(y,my+.22*W,my+.065*W)
 # Restrict exactly to actual complexion vertex members. Existing
 # disconnected feature/lining objects get zero local field.
 skin=np.zeros(len(q));skin[S]=1.
 field=np.zeros_like(q)
 field[:,1]=-.65*min(.030*W,.004)*mask*anchors*skin*bprotect
 lock=np.unique(np.r_[belt,bchart,np.where(d<1e-8)[0],np.where(v<=.25)[0]])
 if len(lock)==0 or not np.isfinite(field).all() or np.max(abs(field[lock]))>=1e-12:raise ValueError('Invalid mentolabial source lock / nonfinite field')
 lm['p7_mentolabial']=dict(field=field,q=q.copy(),lock=lock,source_belt_triangles=len(tt),explicit_symmetric_amplitude_factor=.65,static_B_locked_count=len(bchart),static_B_chart_ids=bchart.tolist(),pigment_support=pigment_support.tolist(),pigment_support_max_gap_mm=max(float(h[3])for h in hits)*1000,max_mm=float(abs(field).max()*1000),mouth_to_chin_mm=float((mz-cz)*1000),support_vertex_count=int(np.sum(abs(field[:,1])>1e-8)))
def register(lm,records):
 try:_register(lm,records)
 except (ValueError,KeyError,IndexError,RuntimeError) as ex:
  lm.setdefault('_disabled_parameters',{})['mouth.mentolabialProjection']='Source mentolabial registration unavailable: '+str(ex)

AXIS='mouth.mentolabialProjection'
DESCRIPTION='Positive projects the lower-lip/chin groove skin forward (world -Y), negative retracts it posterior (+Y); fixed oral strip, nasal pigment/support, upper face, and source lower contour belt.'
def extend(q,role,lm,deltas,backing=None):
 k='mouth.mentolabialProjection'
 if role!='face' or 'p7_mentolabial' not in lm:return
 s=lm['p7_mentolabial']
 if q.shape!=s['q'].shape or np.max(abs(q-s['q']))>1e-8:raise ValueError('Independent groove field must bind to same registered rest skin')
 deltas[k]+=s['field']

