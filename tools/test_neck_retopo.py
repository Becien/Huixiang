"""Original FBX-derived affine replay, topology/UV gates and matched-view evidence.

python tools/test_neck_retopo.py [--out NEW_OUTPUT_FOLDER]
With a Blender Python exposing mathutils.bvhtree, also check triangle contact
pairs on each inner side of the edited Face patch for every test shape.
Optional PNGs/JSON contain neutral technical verification, not a beauty render.
"""
from pathlib import Path
import argparse, json, sys
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'Face53_Studio'))
from native53 import state, shape_driver
from native53.geometry import skin_points, bone_driver, blend_positions
from native53.neck_retopo import refit_face,retile_face,AFFECTED_FACE_IDS,STRIP_START,STRIP_END
from PIL import Image,ImageDraw,ImageFont

# 10 visible grid intersections digitised from the 398x230 example; IDs found
# by registering its connected 2x5 triangular strip against the native collar.
LANDMARKS=(('Body',16407),('Face',1341),('Body',16406),('Face',1340),
           ('Face',973),('Face',582),('Body',16387),('Body',16386),
           ('Body',1106),('Body',5350))
PIX=np.array([(311,162),(311,120.5),(259.5,155.5),(257.5,110.5),(309.5,78),
              (244,65),(310,195),(259.5,188),(309.5,226),(259,219.5)])
CAM=(-158.4150125,17.7687670,6.57200671,283.05,152.00)

def raw_source():
    folder=ROOT/'Face53_Studio/assets/native_source'
    with np.load(folder/'preview_geometry.npz',allow_pickle=False) as z:
        s={k:z[k] for k in ('bind_world','bind_local','bind_inv','parent_indices')}
        ns=z['bone_names'].tolist()
        s.update(rig_profile='human53',bone_names=ns,bone_index={n:i for i,n in enumerate(ns)},profile=state.PROFILE)
        m={}
        for n in ('Face','Body'):
            a=n+'__'
            d={k:z[a+k] for k in ('rest','bone_indices','bone_weights','object_matrix','triangles','triangle_material')}
            d.update(name=n,deltas={k[len(a):]:z[k] for k in z.files if k.startswith(a+'CK_')})
            m[n]=d
    return s,m

def geometry(s,m,change):
    p=state.default_preset();p['values'].update(change)
    sk=shape_driver.evaluate(p)['mesh_weights'];pose=bone_driver(s,p)
    return {n:skin_points(s,v,blend_positions(v,sk[n]),pose)*1000 for n,v in m.items()}

def project(x,center,cam):
    az,el,sc,dx,dy=cam;az,el=np.deg2rad([az,el]);q=x-center
    u=q[:,0]*np.cos(az)+q[:,1]*np.sin(az)
    d=q[:,0]*np.sin(az)-q[:,1]*np.cos(az)
    return np.column_stack([sc*u+dx,sc*(d*np.sin(el)-q[:,2]*np.cos(el))+dy,d*np.cos(el)+q[:,2]*np.sin(el)])

def raster(x,t,w,h):
    tt=x[t]
    mask=(tt[:,:,0].max(1)>=0)&(tt[:,:,1].max(1)>=0)&(tt[:,:,0].min(1)<w)&(tt[:,:,1].min(1)<h)
    z=np.full((h,w),-np.inf);im=np.full((h,w,3),[240,242,240],dtype=np.uint8)
    for tri in tt[mask]:
        ax,ay,az=tri[0];bx,by,bz=tri[1];cx,cy,cz=tri[2]
        det=(bx-ax)*(cy-ay)-(by-ay)*(cx-ax)
        if abs(det)<1.e-8:continue
        x0,y0=np.maximum(np.floor(tri[:,:2].min(0)).astype(int),0)
        x1,y1=np.minimum(np.ceil(tri[:,:2].max(0)).astype(int)+1,[w,h])
        Y,X=np.mgrid[y0:y1,x0:x1]
        L=((cy-ay)*(X+.5-ax)-(cx-ax)*(Y+.5-ay))/det
        M=((bx-ax)*(Y+.5-ay)-(by-ay)*(X+.5-ax))/det
        N=1-L-M; zz=az*N+bz*L+cz*M; old=z[y0:y1,x0:x1]
        ok=(N>=0)&(L>=0)&(M>=0)&(zz>old);old[ok]=zz[ok]
        a=np.linalg.norm(np.roll(tri[:,:2],-1,axis=0)-tri[:,:2],axis=1)
        dist=np.minimum(np.minimum(N*abs(det)/a[1],L*abs(det)/a[2]),M*abs(det)/a[0])
        tex=(103+74*np.clip(dist-.22,0,1)).astype('uint8')
        im[y0:y1,x0:x1][ok]=tex[ok,None]
    return Image.fromarray(im)

def silhouette(x,t,rows):
    # Analytical outer boundary of the solid triangle union (not the drawn
    # wire pixels). Intersect each screen Y with projected triangle edges.
    p=x[t,:2];a=p;b=np.roll(p,-1,axis=1)
    out=[]
    for y in rows:
        hit=((a[:,:,1]<=y)&(y<b[:,:,1]))|((b[:,:,1]<=y)&(y<a[:,:,1]))
        A=a[hit];B=b[hit]
        out.append(np.min(A[:,0]+(B[:,0]-A[:,0])*(y-A[:,1])/(B[:,1]-A[:,1])))
    return np.array(out)

def compare(p,q,t,T):
    rows=np.arange(72,145);s=silhouette(p,t,rows);u=silhouette(q,T,rows)
    def err(v):
        start=np.flatnonzero(rows==80)[0];end=np.flatnonzero(rows==140)[0]
        at=np.flatnonzero(rows==105)[0]
        return {'notch_depth_px':round(float(v[at]-(v[start]+25/60*(v[end]-v[start]))),4),
                'max_local_turn_deg':round(float(np.max(np.abs(np.diff(np.rad2deg(np.arctan(np.diff(v)))))[5:64])),4)}
    return {'before':err(s),'after':err(u)}

def stable_edges(t):
    edges=np.sort(t[:,[[0,1],[1,2],[2,0]]].reshape(-1,2),axis=1)
    return np.unique(edges,axis=0,return_counts=True)

def intersects(f,t,body,tb):
    try:from mathutils.bvhtree import BVHTree
    except ImportError:return None
    affected=np.union1d(np.flatnonzero(np.isin(t,AFFECTED_FACE_IDS).any(1)),np.arange(STRIP_START,STRIP_END))
    local=BVHTree.FromPolygons(f.tolist(),t[affected].tolist(),all_triangles=True)
    allf=BVHTree.FromPolygons(f.tolist(),t.tolist(),all_triangles=True)
    allb=BVHTree.FromPolygons(body.tolist(),tb.tolist(),all_triangles=True)
    own=set()
    for l,j in local.overlap(allf):
        i=int(affected[l])
        if not set(t[i])&set(t[j]):own.add(tuple(sorted((i,j))))
    # Some shared neck-loop contacts are intended. Exclude matching actual
    # seam vertex IDs, but detect new geometric overlaps of any other faces.
    rim=dict(zip(range(1311,1331),range(16397,16417)))
    cross=set()
    for l,j in local.overlap(allb):
        i=int(affected[l])
        if not {rim[k] for k in t[i] if k in rim}&set(tb[j]):cross.add((i,j))
    return own,cross

def neck_skin_tests(s,m,neutral,ft,out,bt):
    """Move real weighted neck/head pivots (incl. independently keyed Neck1)."""
    from native53.rig_profile import ASSET, manifest
    spec=manifest();names=spec['names'];rest=np.asarray(spec['bindWorld'])
    old=neutral['Face'];new=refit_face(old);body=neutral['Body']
    changed=np.union1d(np.flatnonzero(np.isin(out,AFFECTED_FACE_IDS).any(1)),np.arange(STRIP_START,STRIP_END))
    ans=[]
    with np.load(ASSET/spec['weightsFile'],allow_pickle=False) as wz:
        for bones in (53,89):
            if bones==53:
                skin={k:(m[k]['bone_indices'],m[k]['bone_weights']) for k in ('Face','Body')}
            else:
                skin={k:(wz[a+'indices'],wz[a+'weights']) for k,a in (('Face','face_'),('Body',''))}
            # Neutral mesh coordinates are mm; bone origins are in metres.
            def xf(points,name,D):
                ii,ww=skin[name];h=np.column_stack((points,np.ones(len(points))))
                entries=D[ii,:,:];return (np.einsum('vkij,vj->vki',entries,h)*ww[:,:,None]).sum(1)[:,:3]
            for mode in ('turn left','look up','bend down right'):
                D={}
                for i,name in enumerate(names[:bones]):
                    parent=spec['parents'][name];inc=np.eye(4);up=D[parent] if parent is not None else np.eye(4)
                    angle={'turn left':{'Neck':(2,9),'Head':(2,28),'Neck1':(2,6)},
                           'look up':{'Neck':(0,-8),'Head':(0,-14),'Neck1':(0,-4)},
                           'bend down right':{'Neck':(1,8),'Head':(0,14),'Neck1':(1,5)}}[mode]
                    if name in angle:
                        axis,degrees=angle[name];theta=np.deg2rad(degrees);a=(axis+1)%3;b=(axis+2)%3
                        inc[a,a]=inc[b,b]=np.cos(theta);inc[a,b]=-np.sin(theta);inc[b,a]=np.sin(theta)
                        pivot=rest[i,:3,3]*1000
                        inc[:3,3]=pivot-inc[:3,:3]@pivot
                    D[name]=up@inc
                mat=np.stack([D[n] for n in names[:bones]])
                o=xf(old,'Face',mat);n=xf(new,'Face',mat);b=xf(body,'Body',mat)
                seam=float(np.linalg.norm(n[1311:1331]-b[16397:16417],axis=1).max())
                assert seam<.002
                ref=new[out[changed]];now=n[out[changed]]
                u=np.cross(ref[:,1]-ref[:,0],ref[:,2]-ref[:,0])
                v=np.cross(now[:,1]-now[:,0],now[:,2]-now[:,0])
                cos=(u*v).sum(1)/(np.linalg.norm(u,axis=1)*np.linalg.norm(v,axis=1))
                assert float(cos.min())>0,(bones,mode,'inverted triangle')
                oc=intersects(o,ft,b,bt);nc=intersects(n,out,b,bt)
                if oc is not None:
                    assert not nc[0]-oc[0] and not nc[1]-oc[1],(bones,mode,nc[0]-oc[0],nc[1]-oc[1])
                ans.append(dict(bones=bones,pose=mode,seam_gap_mm=seam,
                                orientation_cos_min=float(cos.min()),new_contacts=0 if oc is not None else None))
    return ans

def test(folder=None):
    s,m=raw_source();ft=m['Face']['triangles'];bt=m['Body']['triangles']
    out,src=retile_face(ft);changed=np.flatnonzero(np.any(out!=ft,axis=1))
    E,N=stable_edges(ft);F,M=stable_edges(out)
    assert out.shape==ft.shape and len(changed)==36 and len(E)==len(F)
    assert np.array_equal(E[N==1],F[M==1]) and np.array_equal(np.sort(N),np.sort(M))
    assert np.array_equal(out,ft.ravel()[src])
    strip=out[STRIP_START:STRIP_END]
    lower=(strip>=1331)&(strip<=1350)
    assert np.all(np.isin(lower.sum(1),[1,2])) # never all three corners on one ring
    # Mirror topology, not only positions, must be exact.
    from native53.neck_retopo import _MIRROR
    assert {tuple(sorted(_MIRROR[i] for i in row)) for row in strip[:18]}=={tuple(sorted(row)) for row in strip[18:]}
    atlas=json.loads((ROOT/'Face53_Studio/atelier13/viewport_uv.json').read_text())['Face']
    uv=np.asarray(atlas['uv']).reshape(-1,3,2)
    idx=np.asarray(atlas['indices']).reshape(-1,3)
    # All past versions use the same vertex UV for each half of the collar.
    # Reconstruct original corner ownership, retaining the atlas seam split.
    uv0=uv.copy()
    for start in (STRIP_START,STRIP_START+18):
        end=start+18
        ids=idx[start:end].ravel();values=uv[start:end].reshape(-1,2)
        for j,row in enumerate(ft[start:end],start):
            for k,v in enumerate(row):
                matches=values[ids==v]
                assert len(matches) and np.all(matches==matches[0])
                uv0[j,k]=matches[0]
    uv1=uv0.reshape(-1,2)[src]
    if np.array_equal(idx,out):assert np.array_equal(uv1,uv)
    def area(v):
        a=v[:,1]-v[:,0];b=v[:,2]-v[:,0];return a[:,0]*b[:,1]-a[:,1]*b[:,0]
    ass=area(uv0[changed]);after=area(uv1[changed])
    assert np.all(np.sign(after)==np.sign(ass[0])) and np.isclose(ass.sum(),after.sum(),atol=1.e-10)
    assert np.array_equal(uv0.reshape(-1,2)[src],uv1)
    assert len(set(np.array(atlas['material'])[changed]))==1
    cases=[{}, {'CustomizeNeck':0}, {'CustomizeNeck':100}, {'CustomizeNeckThick':0},
      {'CustomizeNeckThick':100}, {'CustomizeHead':0,'CustomizeAdjustHeight':False},
      {'CustomizeHead':100,'CustomizeAdjustHeight':False}, {'CustomizeHeight':180,'CustomizeNeck':70},
      {'CustomizeNeckThick':100,'CustomizeHead':0,'CustomizeAdjustHeight':False,'CustomizeNeck':0},
      {'CustomizeNeckThick':0,'CustomizeHead':100,'CustomizeAdjustHeight':False,'CustomizeNeck':100}]
    report={'changed_triangles':changed.tolist(),'moved_vertices':list(AFFECTED_FACE_IDS),'cases':[]}
    orig_t=np.r_[bt,ft+len(m['Body']['rest'])];new_t=np.r_[bt,out+len(m['Body']['rest'])]
    for n,c in enumerate(cases):
        pre=geometry(s,m,c);f=pre['Face'];b=pre['Body'];q=refit_face(f)
        d=np.linalg.norm(q-f,axis=1);assert set(np.flatnonzero(d>1.e-9))==set(AFFECTED_FACE_IDS)
        # Migrating morphs/other object space is affine, so displacements
        # commute: L(P+D) == L(P)+L(D). Check proper coordinate transforms too.
        X=np.array([[0,2,0],[-2,0,0],[0,0,2.]])
        assert np.allclose(refit_face(f@X+[7,-6,61]),q@X+[7,-6,61],atol=1.e-9)
        if n==0:neutral=f.copy();report['rig_pose_samples']=neck_skin_tests(s,m,pre,ft,out,bt)
        assert np.max(abs(refit_face(neutral)+refit_face(f-neutral)-q))<1.e-9
        seam=np.linalg.norm(q[1311:1331]-b[16397:16417],axis=1).max()
        assert np.max(np.abs(q[1311:1331]-f[1311:1331]))==0
        assert np.isfinite(q).all() and seam<=.002
        assert d.max()<10
        touch=np.union1d(np.flatnonzero(np.isin(ft,AFFECTED_FACE_IDS).any(1)|np.isin(out,AFFECTED_FACE_IDS).any(1)),changed)
        def normals(points,tri):
            P=points[tri];return np.cross(P[:,1]-P[:,0],P[:,2]-P[:,0])
        # Across an edge flip the two face IDs no longer label the same subtriangle.
        # Compare each new triangle to its own neutral counterpart; comparing a
        # changed face ordinal to the old triangle normal is not a winding test.
        neutral_new=normals(refit_face(neutral),out[touch]);newn=normals(q,out[touch])
        cosine=np.einsum('ij,ij->i',neutral_new,newn)/(np.linalg.norm(neutral_new,axis=1)*np.linalg.norm(newn,axis=1))
        assert np.min(cosine)>0,('flipped relative to neutral',c,cosine.min())
        # On either side of the patch, the radial component of the new collar
        # normal must face outwards in the native orientation. Test all four
        # swapped faces separately, not just the mean of a triangulated quad.
        origsign=normals(neutral,ft[changed])
        # Recenter the axis for this model scale/neck thickness.
        c0=(neutral[1311]+neutral[1321])*.5
        c1=(q[1311]+q[1321])*.5
        expected=(origsign[:,:2]*(neutral[ft[changed]].mean(1)-c0)[:,:2]).sum(1)
        observed=(normals(q,out[changed])[:,:2]*(q[out[changed]].mean(1)-c1)[:,:2]).sum(1)
        assert np.all(np.sign(observed)==np.sign((normals(refit_face(neutral),out[changed])[:,:2]*(refit_face(neutral)[out[changed]].mean(1)-c0)[:,:2]).sum(1)))
        oc=intersects(f,ft,b,bt);nc=intersects(q,out,b,bt)
        if oc is not None:
            assert not nc[0]-oc[0] and not nc[1]-oc[1],(c,nc[0]-oc[0],nc[1]-oc[1])
        report['cases'].append(dict(controls=c,peak_change_mm=float(d.max()),seam_gap_mm=float(seam),
                                    min_affected_orientation_cos=float(cosine.min()),tested_BVH=oc is not None,
                                    new_self_contacts=len(nc[0]-oc[0]) if oc is not None else None,
                                    new_body_contacts=len(nc[1]-oc[1]) if oc is not None else None))
        if n:continue
        ref=np.array([pre[k][i] for k,i in LANDMARKS]);center=ref.mean(0)
        repro=project(ref,center,CAM)[:,:2]
        report['camera_reprojection_RMS_px']=float(np.sqrt(np.mean(np.sum((repro-PIX)**2,axis=1))))
        P=np.r_[b,f];Q=np.r_[b,q];display=project(P,center,CAM);display2=project(Q,center,CAM)
        report['profile']=compare(display,display2,orig_t,new_t)
        assert report['camera_reprojection_RMS_px']<1
        assert report['profile']['after']['max_local_turn_deg']<.15*report['profile']['before']['max_local_turn_deg']
        if folder:
            # Three genuine orthographic mesh views; identical camera on each
            # before/after pair. Front intentionally includes the overlying jaw.
            panels=[]
            for k,ctr,cam in [('match',center,CAM),('side',np.array([0.,12.,1452.]),(90.,5.,3.,199.,116.)),
                              ('front',np.array([0.,14.,1452.]),(0.,0.,3.,199.,116.))]:
                aa=raster(project(P,ctr,cam),orig_t,398,230);bb=raster(project(Q,ctr,cam),new_t,398,230)
                panels.append((aa,bb))
                aa.save(folder/(k+'_before.png'));bb.save(folder/(k+'_after.png'))
            comparison=Image.new('RGB',(828,832),'#24272d');dc=ImageDraw.Draw(comparison)
            def font(size):
                for p in ('/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc','C:/Windows/Fonts/msyh.ttc'):
                    if Path(p).is_file():return ImageFont.truetype(p,size)
                return ImageFont.load_default()
            dc.text((14,6),'后颈局部边流  |  同模型、同机位、同倍率',font=font(19),fill='white')
            for i,(aa,bb) in enumerate(panels):
                top=42+i*260
                for k,img in enumerate((aa,bb)):
                    dx=10+410*k
                    dc.text((dx,top),('原网格','局部重拓扑')[k]+' · '+('匹配截图视角','侧面','正面')[i],font=font(15),fill=('white','#a8f2db')[k])
                    comparison.paste(img,(dx,top+25))
            comparison.save(folder/'neck_comparison.png')
    print(json.dumps(report,ensure_ascii=False,indent=2))
    if folder:(folder/'neck_validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    return report
if __name__=='__main__':
    args=(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else sys.argv[1:])
    pa=argparse.ArgumentParser();pa.add_argument('--out',type=Path);args=pa.parse_args(args)
    if args.out:args.out.mkdir(parents=True,exist_ok=True)
    test(args.out)
