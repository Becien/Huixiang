"""Source-relative, visible-shape diagnostic; not a sculpt/smoothing operation.
Uses actual current native AK_Complexion triangles and immutable indexed rest.
Reports local changes for further human review, never replaces art acceptance.
"""
import numpy as np
from collections import defaultdict
def register(lm,items):
    from .morph import _world
    o,_,a,m,ds=next(row for row in items if row[1]=='face');p=_world(a,m)
    o.data.calc_loop_triangles()
    t=np.array([tr.vertices[:] for tr in o.data.loop_triangles
                if o.data.materials[tr.material_index].get('native53_source_name',o.data.materials[tr.material_index].name)=='AK_Complexion'],dtype=int)
    if len(t)<100:return {'unavailable':'Verified main-skin triangles not found'}
    n=np.cross(p[t[:,1]]-p[t[:,0]],p[t[:,2]]-p[t[:,0]]);s=np.linalg.norm(n,axis=1);good=s>1e-11
    t=t[good];s=s[good];n=n[good]/s[:,None]
    inc=defaultdict(list)
    for i,tri in enumerate(t):
        for a,b in zip(tri,np.roll(tri,-1)):inc[tuple(sorted((int(a),int(b))))].append(i)
    edge=np.array(list(inc),dtype=int);el=np.linalg.norm(p[edge[:,0]]-p[edge[:,1]],axis=1)
    shared=[(k,v) for k,v in inc.items() if len(v)==2];ee=np.array([k for k,v in shared],dtype=int);ii=np.array([v for k,v in shared],dtype=int)
    angle0=np.degrees(np.arccos(np.clip(np.sum(n[ii[:,0]]*n[ii[:,1]],axis=1),-1,1)))
    cent=p[ee].mean(axis=1);L=lm['lower'];W=lm['W'];eZ=lm['eZ'];chin=lm['chin'];mouth=lm['mouthZ']
    eY=np.mean([e['ymid'] for e in lm['eyes']]);x,y,z=cent.T
    anterior=y<eY+.14*W
    names=np.where(z>=eZ+.12*L,'眉额',np.where(z>=eZ-.15*L,'眼眶邻近',np.where(z>=mouth,'前颊',np.where(z>=chin+.22*L,'下颌','颏'))))
    region=np.where(anterior,names,'外侧/后壳')
    return {'p':p,'t':t,'area0':s,'n0':n,'edge':edge,'length0':el,'shared_edge':ee,'incidence':ii,'angle0':angle0,'region':region.tolist()}
def summary(a):
    return {'count':int(len(a)),'min':float(np.min(a)),'p05':float(np.percentile(a,5)),'p95':float(np.percentile(a,95)),'max':float(np.max(a))} if len(a) else {'count':0}
def measure(lm,items,outputs):
    from .morph import _world
    if '_skin_regularity' not in lm:lm['_skin_regularity']=register(lm,items)
    r=lm['_skin_regularity']
    if 'unavailable' in r:return {'status':'unavailable','reason':r['unavailable']}
    idx,rec=next((i,row) for i,row in enumerate(items) if row[1]=='face');q=_world(outputs[idx][1],rec[3]);p=r['p'];t=r['t']
    n=np.cross(q[t[:,1]]-q[t[:,0]],q[t[:,2]]-q[t[:,0]]);area=np.linalg.norm(n,axis=1);n=n/np.maximum(area[:,None],1e-15)
    ratio=area/r['area0'];ed=r['edge'];valid=r['length0']>1e-8
    stretch=np.linalg.norm(q[ed[:,0]]-q[ed[:,1]],axis=1)[valid]/r['length0'][valid]
    ii=r['incidence'];d1=np.degrees(np.arccos(np.clip(np.sum(n[ii[:,0]]*n[ii[:,1]],axis=1),-1,1)));delta=np.abs(d1-r['angle0'])
    names=np.asarray(r['region']);regions={}
    for label in sorted(set(names)):
        mask=names==label;regions[label]={'rest_dihedral_deg':summary(r['angle0'][mask]),'actual_dihedral_deg':summary(d1[mask]),'absolute_change_deg':summary(delta[mask])}
    suspects=[]
    # Do not present a broad height bin like 'front cheek' as an anatomical diagnosis.
    # All distances use the same mesh's semantic mouth centre, not a pose/camera origin.
    mid=lm.get('p0_features',{}).get('mouth_midline',[])
    mid=np.unique(np.asarray(mid,dtype=int))
    valid_mid=len(mid)>0 and np.all((mid>=0)&(mid<len(p)))
    if valid_mid: rest_mouth=p[mid].mean(axis=0);now_mouth=q[mid].mean(axis=0)
    for i in np.argsort(delta)[-8:][::-1]:
        if delta[i]<1e-5:continue
        v={'edge':r['shared_edge'][i].tolist(),'region':str(names[i]),'rest_deg':float(r['angle0'][i]),'actual_deg':float(d1[i]),'change_deg':float(delta[i]),'region_is_coarse_height_bin':True}
        e=r['shared_edge'][i]
        v['center_world_mm']=np.round(q[e].mean(axis=0)*1000,6).tolist()
        if valid_mid:
            v['from_mouth_mm_xyz']=np.round((q[e].mean(axis=0)-now_mouth)*1000,6).tolist()
            v['rest_from_mouth_mm_xyz']=np.round((p[e].mean(axis=0)-rest_mouth)*1000,6).tolist()
        suspects.append(v)
    # Review warnings, not new gate or arbitrary art acceptance. These broad
    # indicators are calibrated to observed real severe deformations; local
    # V-folds can still warrant review even when they do not trigger.
    warnings=[]
    if ratio.min()<.15 or np.percentile(ratio,5)<.45:warnings.append('皮肤三角面积局部压缩')
    if stretch.max()>2.5:warnings.append('局部边长强拉伸')
    if np.percentile(delta,95)>15 or delta.max()>50:warnings.append('新增局部二面角变化偏大')
    for label in ('眉额','前颊','下颌'):
        if label in regions and regions[label]['absolute_change_deg'].get('max',0)>20:warnings.append(label+'高度带内有局部角变化；请按原边号与口缝相对坐标定位，不等于该解剖部位')
    return {'status':'review_warning' if warnings else 'no_heuristic_warning_not_art_acceptance','recommendations':warnings,
            'main_skin_triangle_area_ratio':summary(ratio),'edge_stretch_ratio':summary(stretch),'adjacent_dihedral_abs_change_deg':summary(delta),
            'regions':regions,'strongest_changed_edges':suspects,'relative_origin':{'landmark':'registered centre of the closed mouth seam (arithmetic mean of its unique native vertex IDs)','registered_vertex_indices':mid.tolist() if valid_mid else [],'axes':'Blender world XYZ; Z up; distances in millimetres','coarse_region_names_are_not_anatomical_diagnoses':True},'source_relative_only':True,'art_acceptance':False}
