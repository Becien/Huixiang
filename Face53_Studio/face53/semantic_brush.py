"""Isolated semantic morph-weight authoring (not Blender armature weights).
Product-side adaptation of the shared shape_lab geodesic C2 brush.
Only suppress/restore the original verified cheek.buccalDepth scalar field.
No SciPy or target-character data; source graph Dijkstra is equivalent.
"""
from __future__ import annotations
import numpy as np,json,hashlib,heapq,math
PROP='face53_semantic_brush_v1_json'
REPORT='face53_semantic_brush_receipt_v1_json'
SCHEMA='face53.semantic-cheek-brush/1'
AXIS='cheek.buccalDepth'
RAW='f5c3bfd9bd9edf9ffc01a1f591048cef6ffa87092d79f208eeb564a8ecc37b50'
UNSET=object()
def sha(a):return hashlib.sha256(np.ascontiguousarray(a).tobytes()).hexdigest()
def c2(x):x=np.clip(x,0,1);return x*x*x*(x*(6*x-15)+10)
def _finite(x,lo,hi):
 if type(x)not in (int,float)or not math.isfinite(x)or not lo<=x<=hi:raise ValueError(f'Expected finite {lo}..{hi}')
 return float(x)
def stroke(x):
 if type(x)!=dict or set(x)!= {'triangle','bary','radius_mm','strength'} or type(x['triangle'])is not int:raise ValueError('Explicit original triangle ID, barycentric point, radius and signed strength required.')
 b=x['bary'];b=np.asarray([_finite(p,0,1)for p in b]) if type(b)==list and len(b)==3 else None
 if b is None or abs(b.sum()-1)>1e-6:raise ValueError('Barycentric weights must total 1.')
 # Normalize only numeric barycentric round-off, not requested user strength.
 return {'triangle':x['triangle'],'bary':b.tolist(),'radius_mm':_finite(x['radius_mm'],8,45),'strength':_finite(x['strength'],-1,1)}
def graph(q,t):
 p,ii,inv=np.unique(np.rint(q*1e6).astype(np.int64),axis=0,return_index=True,return_inverse=True);p=q[ii];T=inv[t];a=np.unique(np.sort(np.concatenate((T[:,[0,1]],T[:,[1,2]],T[:,[2,0]])),axis=1),axis=0);adj=[[]for _ in p]
 for i,j in a:
  if i==j:continue
  d=float(np.linalg.norm(p[i]-p[j]));adj[i].append((j,d));adj[j].append((i,d))
 return p,inv,T,adj
def distances(adj,seeds):
 # Multi-source weighted shortest path; initial point-to-corners distances
 # represent the exact barycentric hit inside the selected physical triangle.
 dist=np.full(len(adj),np.inf);heap=[]
 for i,d in seeds:
  if d<dist[i]:dist[i]=d;heapq.heappush(heap,(d,int(i)))
 while heap:
  d,i=heapq.heappop(heap)
  if d>dist[i]+1e-14:continue
  for j,h in adj[i]:
   e=d+h
   if e<dist[j]-1e-14:dist[j]=e;heapq.heappush(heap,(e,int(j)))
 return dist
def registration(lm,items):
 from . import morph
 o,r,a,M,ds=next(x for x in items if x[1]=='face');m=o.data;q=morph._world(a,M);m.calc_loop_triangles();t=np.array([p.vertices[:]for p in m.loop_triangles],int)
 if len(q)!=1351 or morph._stable_toposig(m)!=RAW:raise ValueError('This authorable field requires the exact known 1351-point original topology.')
 mat=np.array([m.materials[m.polygons[f.polygon_index].material_index].get('native53_source_name',m.materials[m.polygons[f.polygon_index].material_index].name)for f in m.loop_triangles]);skin=mat=='AK_Complexion'
 if skin.sum()!=1614:raise ValueError('Unknown native cheek skin chart.')
 p,iv,T,adj=graph(q,t[skin]);U=np.unique(T);used=np.zeros(len(p),bool);used[U]=1
 D=(p[U][:,None,:]*[-1,1,1]-p[U][None,:,:]);dd=np.linalg.norm(D,axis=2);j=dd.argmin(1);d=dd[np.arange(len(U)),j];mirror=np.full(len(p),-1,int);good=(d<=.0008)&(j[j]==np.arange(len(j)))
 mirror[U[good]]=U[j[good]]
 f0=np.linalg.norm(ds[AXIS]@M[:3,:3].T,axis=1);base=np.zeros(len(p));np.maximum.at(base,iv,f0)
 brow=next((morph._world(b,c)for _,role,b,c,_ in items if role=='brow'),None)
 if brow is None:raise ValueError('Cannot verify brow protection')
 near=lambda s:np.min(np.linalg.norm(q[:,None,:]-s[None,:,:],axis=2),axis=1)
 W=float(lm['W']);eyes=np.concatenate([e['points']for e in lm['eyes']])
 # Lock true authoring features, shared skin-material borders and all non-skin.
 # Protect margins in physical units, then fade influence geodesically.
 zones={
 'outside_actual_complexion':~np.isin(np.arange(len(q)),np.unique(t[skin])),
 'shared_with_noncomplexion':np.isin(np.arange(len(q)),np.unique(t[~skin])),
 'eye_rim_support':near(eyes)<.020*W,
 'mouth_nose_features':near(lm['p3_shell']['features'])<.025*W,
 'neck':near(lm['neck'])<.025*W,
 'ear_attachment':near(lm['p3_shell']['ear_root'])<.018*W,
 'brow_attachment':near(brow)<.026*W,
 'midline':abs(q[:,0])<.13*W,
 'outside_original_field':f0<1e-8}
 lock=np.zeros(len(p),bool);lock_reason={}
 for k,v in zones.items():lock[iv[v]]=1;lock_reason[k]=int(v.sum())
 lock|=~used|(mirror<0)|(base<1e-8)
 # Only mutual registered pairs may change; if one side is protected, both are.
 mirrorsafe=np.maximum(mirror,0);lock|=lock[mirrorsafe]
 gdist=distances(adj,[(i,0.)for i in np.flatnonzero(lock)]);safety=c2(gdist/.008);safety[lock]=0.;safety=np.minimum(safety,safety[mirrorsafe]);safety[lock]=0.
 S=np.flatnonzero(skin);tri_lookup={tuple(sorted(x)):int(j)for j,x in zip(S,T)}
 allowed=[]
 for idx,row in zip(S,T):
  mr=mirror[row];valid=np.all(mr>=0) and tuple(sorted(mr)) in tri_lookup
  if valid and safety[row].max()>.20:allowed.append(int(idx))
 return dict(o=o,q=q,t=t,iv=iv,p=p,adj=adj,mirror=mirror,lock=lock,safety=safety,allowed=set(allowed),tri_lookup=tri_lookup,base=base,source_field=f0,rest_sha256=sha(np.asarray(q,dtype='<f8')),topology=RAW,zones=lock_reason,mirror_count=int(good.sum()))
def replay(reg,strokes):
 t,iv,p,mirror,adj,safety,lock=(reg[k]for k in ('t','iv','p','mirror','adj','safety','lock'));gain=np.ones(len(p),np.float64);reports=[];valid=(mirror>=0)&(~lock)
 for x in strokes:
  s=stroke(x);i=s['triangle']
  if i not in reg['allowed']:raise ValueError('Brush pick is not a verified editable skin source triangle or has no mirrored counterpart.')
  k=iv[t[i]];mk=mirror[k];b=np.array(s['bary']);center=b@p[k];mcenter=b@p[mk]
  if b@safety[k]<.2 or b@safety[mk]<.2:raise ValueError('Picked point is in a protected source feature margin.')
  # Use actual corresponding barycentric position for both sides, not simply
  # subtract screen X. Reject unreliable local mirror registrations.
  match=float(np.linalg.norm(mcenter-center*[-1,1,1]))
  if match>.0008:raise ValueError('Mirror hit not physically registered.')
  d0=distances(adj,[(int(v),float(np.linalg.norm(p[v]-center)))for v in k]);dm=distances(adj,[(int(v),float(np.linalg.norm(p[v]-mcenter)))for v in mk])
  radius=s['radius_mm']/1000.;d=np.minimum(d0,dm)
  # Same C2 kernel/signed addition as shape_lab/brush_authoring.edit,
  # but use separate scalar retention from 1 and exact mirror pairing.
  w=c2(1-d/radius)*safety;valid=(mirror>=0)&(~lock)
  w[valid]=.5*(w[valid]+w[mirror[valid]]);w[~valid]=0.
  g=np.clip(gain+s['strength']*w,0,1);g[lock]=1.;g[valid]=.5*(g[valid]+g[mirror[valid]])
  reports.append({'triangle':i,'mirror_triangle':reg['tri_lookup'][tuple(sorted(mk))],'actual_source_hit_mm':(center*1000).tolist(),'mirror_source_hit_mm':(mcenter*1000).tolist(),'mirror_match_mm':match*1000,'strength':s['strength'],'radius_mm':s['radius_mm'],'changed_logical_points':int(np.sum(g!=gain))})
  gain=g
 assert np.array_equal(gain[lock],np.ones(lock.sum())) and np.array_equal(gain[valid],gain[mirror[valid]])
 return np.ascontiguousarray(gain[iv],dtype='<f8'),reports
def resolved(lm,items,strokes):
 if type(strokes)is not list or len(strokes)>512:raise ValueError('At most 512 explicit source brush samples')
 r=registration(lm,items);strokes=[stroke(x)for x in strokes];gain,proof=replay(r,strokes)
 doc={'schema':SCHEMA,'axis':AXIS,'topology':RAW,'rest_sha256':r['rest_sha256'],'strokes':strokes,'gain_sha256':sha(gain),'gain':gain.tolist()}
 rec={'mode':'original_axis_semantic_gain','source_signature':RAW,'actual_face_points':len(gain),'true_mirror_pairs':r['mirror_count'],'protected_reasons':r['zones'],'protected_logical_points':int(r['lock'].sum()),'painted_raw_points':int((gain!=1.).sum()),'minimum_gain':float(gain.min()),'max_symmetry_error':0.,'exact_default_gain_is_one':bool(np.all(gain==1)),'strokes':proof}
 return doc,gain,rec,r
def verify_doc(lm,items,doc):
 if type(doc)!=dict or set(doc)!= {'schema','axis','topology','rest_sha256','strokes','gain_sha256','gain'} or doc['schema']!=SCHEMA or doc['axis']!=AXIS or doc['topology']!=RAW:raise ValueError('Unknown explicit semantic brush document format.')
 expected,g,rec,r=resolved(lm,items,doc['strokes'])
 if doc!=expected:raise ValueError('Stored scalar mask/rest hash differs from exact regenerated brush. Explicitly re-author on changed native source.')
 return g,rec,r
def masked_items(items,lm,doc):
 """Copy ONLY the chosen field, never mutate cached authoring data."""
 if doc is None:return items,None,None
 g,rec,r=verify_doc(lm,items,doc);out=[]
 for o,role,a,m,ds in items:
  if role=='face' and not np.all(g==1.):
   dd=dict(ds);dd[AXIS]=ds[AXIS]*g[:,None];ds=dd
  out.append((o,role,a,m,ds))
 return out,rec,r
def validate_geometry(lm,items,outputs,doc,reg):
 from . import morph
 from mathutils.bvhtree import BVHTree
 if doc is None:return None
 g=np.asarray(doc['gain']);who=np.flatnonzero(g!=1.)
 if not len(who):return {'mode':'exact_default'}
 o,_,a,M,ds=next(row for row in items if row[1]=='face');q0=morph._world(a,M);q1=morph._world(next(out for x,out in outputs if x==o),M);Ts=reg['t'];touch=np.isin(Ts,who).any(1);tt=Ts[touch];nn=lambda q:np.cross(q[tt[:,1]]-q[tt[:,0]],q[tt[:,2]]-q[tt[:,0]])
 a0=nn(q0);a1=nn(q1);mag=np.linalg.norm(a0,axis=1);valid=mag>1.e-11;ratio=np.linalg.norm(a1,axis=1)[valid]/mag[valid];dot=(a0[valid]*a1[valid]).sum(1)/(mag[valid]*np.linalg.norm(a1[valid],axis=1))
 if not np.all(np.isfinite(ratio))or ratio.min()<.42 or ratio.max()>2.0 or dot.min()<.60:raise ValueError('Semantic brush caused local surface fold or excessive area change; reject.')
 def pairs(q):
  b=BVHTree.FromPolygons(q,Ts,all_triangles=True);return {(i,j)for i,j in b.overlap(b) if i<j and (touch[i]or touch[j]) and not np.any(Ts[i][:,None]==Ts[j][None,:])}
 if pairs(q1)-pairs(q0):raise ValueError('Semantic brush proposal caused a new non-adjacent local face crossing; reject.')
 return {'mode':'guard_verified_actual_float32','checked_triangles':int(touch.sum()),'min_area_ratio':float(ratio.min()),'max_area_ratio':float(ratio.max()),'min_normal_cos':float(dot.min()),'new_nonadjacent_local_skin_crossings':0}
def current(context):
 s=context.scene.get(PROP);return json.loads(s) if s else None
def commit(context,strokes):
 """Atomic committed document + current parameter replay, no bone group writes."""
 from . import morph,service
 lm,items=morph._read_bind(context);doc,g,rec,r=resolved(lm,items,strokes);old=current(context)
 active=doc if np.any(g!=1) else None
 if active is not None and service.read_smooth_mode(context)!='OFF':raise ValueError('Brush prototype requires explicit OFF combined-smoothing mode; do not silently change existing mode.')
 result=morph.apply_parameters(context,service.read_state(context),service.read_nose_method(context),service.read_smooth_mode(context),semantic_brush_doc=active)
 if active:context.scene[PROP]=json.dumps(active,ensure_ascii=False,separators=(',',':'),allow_nan=False)
 elif PROP in context.scene:del context.scene[PROP]
 if active:context.scene[REPORT]=json.dumps(result.get('semantic_brush_report'),ensure_ascii=False)
 elif REPORT in context.scene:del context.scene[REPORT]
 # Keep all existing current geometry diagnostic metadata coherent.
 for key,field in [('face53_last_nose_mode_report','nose_method_report'),('face53_combined_bending_report','combined_bending_report'),('face53_skin_regularity_report','skin_regularity'),('face53_mentolabial_projection_report','mentolabial_projection_report')]:context.scene[key]=json.dumps(result.get(field,{}),ensure_ascii=False)
 context.view_layer.update();return doc,result

PRESET_SCHEMA='face53.studio/preset-9-semantic-brush/1'
def preset(context):
 from . import common,service
 raw=common.document(service.read_state(context),service.read_nose_method(context),service.read_smooth_mode(context));mask=current(context)
 return {'schema':PRESET_SCHEMA,'face53_v09':raw,'semantic_brush_v1':mask} if mask is not None else raw
def _apply_preset(context,raw,mask):
 from . import common,morph,service
 values=common.decode(raw);method=common.decode_nose_method(raw);smooth=common.decode_smooth_mode(raw)
 if mask is not None:
  lm,items=morph._read_bind(context);verify_doc(lm,items,mask)
 result=morph.apply_parameters(context,values,method,smooth,semantic_brush_doc=mask)
 context.scene[service.VALUES_PROP]=json.dumps(common.document(values,method,smooth),ensure_ascii=False)
 for key,field in [('face53_last_nose_mode_report','nose_method_report'),('face53_combined_bending_report','combined_bending_report'),('face53_skin_regularity_report','skin_regularity'),('face53_mentolabial_projection_report','mentolabial_projection_report')]:context.scene[key]=json.dumps(result.get(field,{}),ensure_ascii=False)
 if mask is not None:context.scene[PROP]=json.dumps(mask,ensure_ascii=False,separators=(',',':'));context.scene[REPORT]=json.dumps(result['semantic_brush_report'],ensure_ascii=False)
 else:
  for k in (PROP,REPORT):
   if k in context.scene:del context.scene[k]
 context.view_layer.update()
 return values,result
def load_preset(context,d):
 if type(d)!=dict:raise ValueError('Preset must be a dict.')
 if d.get('schema')==PRESET_SCHEMA:
  if set(d)!= {'schema','face53_v09','semantic_brush_v1'} or d['semantic_brush_v1']is None:raise ValueError('Explicit semantic brush preset format.')
  return _apply_preset(context,d['face53_v09'],d['semantic_brush_v1'])
 if 'semantic_brush_v1' in d:raise ValueError('Legacy preset must not hide brush state.')
 return _apply_preset(context,d,None)
