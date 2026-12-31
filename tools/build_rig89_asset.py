"""Build the small Human89 rig extension from the verified historical 392-bone
body and current immutable 53-bone native FBX. Never writes either input.
Usage: python -B tools/build_rig89_asset.py PRE.fbx LEGACY.fbx HISTORY.json ROUTES.json OUT
The historical FBX and Blender audit remain in their existing research archive.
"""
from __future__ import annotations
import argparse,collections,hashlib,json,struct,zlib
from pathlib import Path
import numpy as np

NAMES89 = ["Global","Hips","LeftUpLeg","LeftLeg","LeftFoot","LeftToeBase","LowerBack","Spine","Spine1","LeftShoulder","LeftArm","LeftForeArm","LeftHand","LeftHandFinger01_01","LeftHandFinger01_02","LeftHandFinger01_03","LeftHandFinger02_01","LeftHandFinger02_02","LeftHandFinger02_03","LeftHandFinger03_01","LeftHandFinger03_02","LeftHandFinger03_03","LeftHandFinger04_01","LeftHandFinger04_02","LeftHandFinger04_03","LeftHandFinger05_01","LeftHandFinger05_02","LeftHandFinger05_03","Neck","Head","RightShoulder","RightArm","RightForeArm","RightHand","RightHandFinger01_01","RightHandFinger01_02","RightHandFinger01_03","RightHandFinger02_01","RightHandFinger02_02","RightHandFinger02_03","RightHandFinger03_01","RightHandFinger03_02","RightHandFinger03_03","RightHandFinger04_01","RightHandFinger04_02","RightHandFinger04_03","RightHandFinger05_01","RightHandFinger05_02","RightHandFinger05_03","RightUpLeg","RightLeg","RightFoot","RightToeBase","LeftInnerBreast","LeftOuterBreast","RightInnerBreast","RightOuterBreast","LeftToeBase0","RightToes0","LeftBodyBigToe1","LeftBodyBigToe2","RightBodyBigToe1","RightBodyBigToe2","LeftBodyLongToe1","LeftBodyMiddleToe1","LeftBodyPinkyToe1","LeftBodyRingToe1","RightBodyLongToe1","RightBodyMiddleToe1","RightBodyPinkyToe1","RightBodyRingToe1","LeftArmAdjust","LeftArmTwist01","LeftArmTwist02","LeftArmTwist03","LeftForeArmAdjust","LeftForeArmTwist01","LeftForeArmTwist02","LeftForeArmTwist03","RightArmAdjust","RightArmTwist01","RightArmTwist02","RightArmTwist03","RightForeArmAdjust","RightForeArmTwist01","RightForeArmTwist02","RightForeArmTwist03","Neck1","Spine2"]
PRE_SHA='e79b1ef67511078676da06352aaE00fe24b9287edea142ea11da77e56cb99547'.lower()
LEGACY_SHA='4857a463bf1de73d5d61cac4ab0edf0cd6292581366565f9eb88faa18469119a'
AUDIT_SHA='dfc24d3086067c33ef3da25ce50b0a620ca357501eb3a4a50ca6b53f13d03663'
EXPECTED_TOPO='e1d0e676598fde3a8ca8df74ce22c885754d8617e487f583eae1d9d7363b1a4e'

def sha(data):
    return hashlib.sha256(data).hexdigest()

def read_fbx(path,mesh_name="Body"):
    data=path.read_bytes()
    if not data.startswith(b'Kaydara FBX Binary'):raise ValueError('Not binary FBX')
    version=struct.unpack_from('<I',data,23)[0];fmt='<QQQB' if version>=7500 else '<IIIB';hs=struct.calcsize(fmt)
    def pr(j):
        t=chr(data[j]);j+=1
        if t in 'YCIFDL':
            q=dict(Y='h',C='?',I='i',F='f',D='d',L='q')[t]
            return struct.unpack_from('<'+q,data,j)[0],j+struct.calcsize(q)
        if t in 'SR':
            n=struct.unpack_from('<I',data,j)[0]
            return (data[j+4:j+4+n].decode('utf8','replace') if t=='S' else None),j+4+n
        if t in 'fdlibc':
            n,en,l=struct.unpack_from('<III',data,j)
            return (t,n,en,l,j+12),j+12+l
        raise ValueError('Unknown FBX property '+t)
    def nodes(i,end):
        result=[]
        while i+hs<=end:
            e,n,l,nl=struct.unpack_from(fmt,data,i)
            if not e:break
            name=data[i+hs:i+hs+nl].decode('utf8');j=i+hs+nl;p=[]
            for _ in range(n):
                q,j=pr(j);p.append(q)
            result.append((name,p,nodes(j,e) if j+hs<=e else []));i=e
        return result
    def arr(p):
        t,n,en,l,j=p;raw=data[j:j+l];raw=zlib.decompress(raw) if en else raw
        return np.frombuffer(raw,dtype=dict(i='<i4',l='<i8',d='<f8',f='<f4',b='?',c='i1')[t],count=n)
    roots=nodes(27,len(data))
    data_objs=next(c for n,p,c in roots if n=='Objects')
    conn=next(c for n,p,c in roots if n=='Connections')
    A={p[0]:(n,p,c) for n,p,c in data_objs if len(p)>2 and isinstance(p[0],int)}
    nm=lambda p:p[1].split('\x00')[0]
    models={i:nm(p) for i,(n,p,c) in A.items() if n=='Model'}
    limbs={i:nm(p) for i,(n,p,c) in A.items() if n=='Model' and p[2]=='LimbNode'}
    up=collections.defaultdict(list);down=collections.defaultdict(list)
    for n,p,c in conn:
        if p[0]=='OO':up[p[1]].append(p[2]);down[p[2]].append(p[1])
    parents={n:next((limbs[j] for j in up[i] if j in limbs),None) for i,n in limbs.items()}
    mesh={i:next((models[j] for j in up[i] if j in models),nm(p)) for i,(n,p,c) in A.items() if n=='Geometry' and p[2]=='Mesh'}
    body_id=next(i for i,g in mesh.items() if g==mesh_name)
    body=A[body_id];props={n:p[0] for n,p,c in body[2] if n in ['Vertices','PolygonVertexIndex']}
    verts=arr(props['Vertices']).reshape(-1,3)
    pi=arr(props['PolygonVertexIndex']).astype('<i4')
    groups={};mats={}
    for i,(n,p,c) in A.items():
        if n!='Deformer' or p[2]!='Cluster':continue
        bone=next((limbs[j] for j in down[i] if j in limbs),None)
        if not bone or not any(body_id in up[j] for j in up[i]):continue
        cc={n:p[0] for n,p,c in c if n in ['TransformLink','Indexes','Weights'] and p}
        ix=arr(cc['Indexes']) if 'Indexes' in cc else ();w=arr(cc['Weights']) if 'Weights' in cc else ()
        groups[bone]={int(j):float(x) for j,x in zip(ix,w) if x>0}
        if 'TransformLink' in cc:mats[bone]=arr(cc['TransformLink']).reshape(4,4).T
    return dict(groups=groups,parents=parents,vertices=verts,poly=pi,matrices=mats,sha=sha(data))

def build(pre,legacy,audit,route_file,out):
    A=read_fbx(pre);B=read_fbx(legacy)
    if A['sha']!=PRE_SHA or B['sha']!=LEGACY_SHA:raise ValueError('Source hash differs from reviewed archive')
    if sha(audit.read_bytes())!=AUDIT_SHA:raise ValueError('Historical Blender bone audit hash differs')
    if not np.array_equal(A['poly'],B['poly']) or sha(B['poly'].tobytes())!=EXPECTED_TOPO or not np.array_equal(A['vertices'],B['vertices']):
        raise ValueError('PreHuman53 and current Body vertex/polygon identity differs')
    n=len(B['vertices']);legacy_names=list(B['parents'])
    assert n==17497 and legacy_names==NAMES89[:53] and len(NAMES89)==89 and len(set(NAMES89))==89
    assert len(A['parents'])==392
    keep=set(NAMES89)
    assert all((A['parents'][x] is None or A['parents'][x] in keep) for x in keep)
    assert all(A['parents'][x]==B['parents'][x] for x in legacy_names)
    for i,x in enumerate(NAMES89):
        assert A['parents'][x] is None or NAMES89.index(A['parents'][x])<i
    routes=json.loads(route_file.read_text(encoding='utf-8'))
    def dest(b,retained):
        if b in retained:return b
        if b in ('LeftToeBase0','RightToes0') or any(x in b.lower() for x in ('cloth','bloth','hair','head','mesh_exp','weapon','vfx')):
            return routes[b]
        c=b
        while c and c not in retained:c=A['parents'].get(c)
        if not c:raise ValueError('Unroutable source weight '+b)
        return c
    def fold(order,data=A,count=n):
        selected=set(order);index={x:i for i,x in enumerate(order)}
        acc=[collections.defaultdict(float) for _ in range(count)]
        for b,values in data['groups'].items():
            if values:
                for j,w in values.items():acc[j][dest(b,selected)]+=w
        ids=np.zeros((count,4),dtype='<i2');weights=np.zeros((count,4),dtype='<f8')
        for i,values in enumerate(acc):
            pairs=sorted(((index[x],w) for x,w in values.items() if w>0),key=lambda p:(-p[1],p[0]))
            assert 0<len(pairs)<=4
            s=sum(w for _,w in pairs)
            for j,(idx,w) in enumerate(pairs):ids[i,j]=idx;weights[i,j]=w/s
        return ids,weights
    idx0,w0=fold(legacy_names);current=np.zeros((n,53))
    for name,values in B['groups'].items():
        for i,w in values.items():current[i,legacy_names.index(name)]=w
    folded=np.zeros_like(current)
    for j in range(4):folded[np.arange(n),idx0[:,j]]=np.maximum(folded[np.arange(n),idx0[:,j]],w0[:,j])
    legacy_error=float(np.abs(current-folded).max())
    assert legacy_error<1e-6
    ix,w=fold(NAMES89)
    assert np.max(abs(w.sum(1)-1))<1e-9
    # The production Face was reduced from 2207 to 1351 vertices in earlier
    # processing, unlike the exactly index-matched Body. Match each surviving
    # control point to a SINGLE exactly equal historical coordinate, no nearest
    # interpolation: all 1351 matches are exact and unique.
    FA=read_fbx(pre,'Face');FB=read_fbx(legacy,'Face')
    assert len(FA['vertices'])==2207 and len(FB['vertices'])==1351
    lookup_coords=collections.defaultdict(list)
    for i,pt in enumerate(FA['vertices']):lookup_coords[tuple(pt)].append(i)
    matches=[lookup_coords[tuple(pt)] for pt in FB['vertices']]
    assert all(len(x)==1 for x in matches)
    face_map=np.asarray([x[0] for x in matches],'<i4')
    assert len(np.unique(face_map))==len(face_map)
    fi,fw=fold(NAMES89,FA,len(FA['vertices']));fi=fi[face_map];fw=fw[face_map]
    oidx,ow=fold(legacy_names,FA,len(FA['vertices']))
    old_face=np.zeros((len(face_map),53));source_face=np.zeros_like(old_face)
    for j in range(4):np.add.at(old_face,(np.arange(len(face_map)),oidx[face_map,j]),ow[face_map,j])
    for b,vs in FB['groups'].items():
        for i,x in vs.items():source_face[i,legacy_names.index(b)]=x
    face_fold_error=float(abs(old_face-source_face).max());assert face_fold_error<1e-6
    # Source exporter rounded Body/Face copies independently; align only the
    # real, corresponding twenty duplicated neck-border points to identical
    # weights, preserving the historical source to within floating error.
    seam_face=np.arange(1311,1331);seam_body=np.arange(16397,16417)
    assert np.array_equal(FB['vertices'][seam_face],B['vertices'][seam_body])
    def dense(ids,ws):
        d=np.zeros((len(ids),89))
        for j in range(4):np.add.at(d,(np.arange(len(ids)),ids[:,j]),ws[:,j])
        return d
    seam_error=float(abs(dense(fi[seam_face],fw[seam_face])-dense(ix[seam_body],w[seam_body])).max())
    assert seam_error<1e-6
    fi[seam_face]=ix[seam_body];fw[seam_face]=w[seam_body]
    assert int(np.any((fi>=53)&(fw>0),axis=1).sum())==128
    hist=json.loads(audit.read_text(encoding='utf-8-sig'))
    hist=max(hist['rigs'].values(),key=len)
    lookup={x['name']:x for x in hist};assert len(lookup)==392
    C=np.array([[1.,0,0,0],[0,0,-1.,0],[0,1.,0,0],[0,0,0,1.]])
    world=[];lengths=[];errors=[]
    for name in NAMES89:
        # FBX GlobalSettings unit 100 m-compatible; converted +Y-up to Blender +Z-up.
        mat=C@A['matrices'][name];r=lookup[name];h=np.asarray(r['head_world'],float);t=np.asarray(r['tail_world'],float)
        err=float(np.linalg.norm(mat[:3,3]-h));assert err<1e-6;errors.append(err)
        L=float(np.linalg.norm(t-h));assert L>1e-5
        assert np.dot(mat[:3,1]/np.linalg.norm(mat[:3,1]),(t-h)/L)>1-1e-10
        if name in legacy_names:
            assert np.max(abs(A['matrices'][name]-B['matrices'][name]))<1e-6
        world.append(mat.tolist());lengths.append(L)
    if out.exists() and any(out.iterdir()):raise ValueError('Choose empty new extension output folder')
    out.mkdir(parents=True,exist_ok=True)
    weights_file=out/'body_skin89.npz'
    np.savez_compressed(weights_file,indices=ix,weights=w,face_indices=fi,face_weights=fw,face_source_vertex_map=face_map)
    provenance=dict(schema='huixiang.body-rig/2',rigProfile='human89',baseCount=89,legacyCount=53,
        names=NAMES89,parents={k:A['parents'][k] for k in NAMES89},bindWorld=world,boneLengths=lengths,
        sourceFBX_sha256=B['sha'],preHuman53_sha256=A['sha'],historical_blender_audit_sha256=sha(audit.read_bytes()),
        historical_routes_sha256=sha(route_file.read_bytes()),bodyVertexCount=n,bodyPolygonIndex_sha256=EXPECTED_TOPO,
        bodyRestFloat32_sha256=sha(np.ascontiguousarray(B['vertices'],dtype='<f4').tobytes()),
        faceVertexCount=len(face_map),faceSourceVertexCount=len(FA['vertices']),
        faceRestFloat32_sha256=sha(np.ascontiguousarray(FB['vertices'],dtype='<f4').tobytes()),
        facePolygonIndex_sha256=sha(FB['poly'].tobytes()),faceMaxLegacyFoldDifference=face_fold_error,
        faceWeightedNewVertices=int(np.any((fi>=53)&(fw>0),axis=1).sum()),
        faceSourceMap='exact and unique native position; no nearest estimation',
        neckSeamPairs=list(zip(seam_body.tolist(),seam_face.tolist())),
        neckSeamOriginalMaxWeightDifference=seam_error,
        neckSeamRule='20 exact shared coordinates, retain Body source and use same weights on Face to eliminate source exporter rounding',
        weightsFile='body_skin89.npz',weights_sha256=sha(weights_file.read_bytes()),maxLegacyFoldDifference=legacy_error,
        maxHistoricalHeadDifferenceM=max(errors),weightedVertices=int(np.count_nonzero(np.any((ix>=53)&(w>0),axis=1))),
        influenceHistogram={str(i):int(np.count_nonzero((w>0).sum(1)==i)) for i in range(1,5)},
        sourcePositivePairs=sum(len(x)for x in A['groups'].values()),
        notes='The immutable source FBX supplies 275 original shape bindings; the Single Human89 rig supplies all output skinning. Reconstructed from the verified exact preHuman53 Body and exact-position-matched Face, not inferred from merged 53 weights.')
    (out/'rig89.json').write_text(json.dumps(provenance,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print('89 asset',provenance['weightedVertices'],provenance['influenceHistogram'],provenance['maxLegacyFoldDifference'])

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for n in ('pre','legacy','audit','routes','out'):parser.add_argument(n,type=Path)
    a=parser.parse_args();build(a.pre,a.legacy,a.audit,a.routes,a.out)
