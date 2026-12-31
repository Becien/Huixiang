"""Versioned production body rig. Logical IDs append; historical paths stay unchanged."""
from functools import lru_cache
from pathlib import Path
import hashlib,json,os

ASSET=Path(__file__).resolve().parents[1]/"assets/native_source/rig89"
def sha(b):return hashlib.sha256(b).hexdigest()
def selected(value=None):
    value=value if value is not None else os.getenv("HUIXIANG_RIG_PROFILE","human89")
    if value not in ("human53","human89"):raise ValueError("Unknown HUIXIANG_RIG_PROFILE: "+str(value))
    return value
@lru_cache(maxsize=1)
def manifest():
    raw=(ASSET/"rig89.json").read_bytes()
    m=json.loads(raw);w=(ASSET/m["weightsFile"]).read_bytes()
    if sha(w)!=m["weights_sha256"] or m["baseCount"]!=89 or m["legacyCount"]!=53:raise ValueError("Rig89 asset checksum/scope mismatch")
    m["rigData_sha256"]=sha(raw+w)
    return m
def contract(profile=None):
    profile=selected(profile);m=manifest();names=m["names"][:53 if profile=="human53" else 89]
    return dict(rigProfile=profile,rigSchema="huixiang.body-rig/1" if profile=="human53" else m["schema"],
                boneNames=names,boneParents={n:m["parents"][n] for n in names},bones=len(names))
def identify(rig,scene=None):
    actual={b.name:b.parent.name if b.parent else None for b in rig.data.bones}
    p={53:"human53",89:"human89"}.get(len(actual))
    if p is None or actual!=contract(p)["boneParents"]:raise ValueError("Unsupported body bone names/hierarchy")
    if scene is not None:
        if scene.get("native53_rig_profile",p)!=p:raise ValueError("Body rig profile differs from actual bones")
        if "HX_BaseBones" in scene and json.loads(scene["HX_BaseBones"])!=contract(p)["boneNames"]:raise ValueError("Body rig logical IDs differ")
        if p=="human89" and scene.get("native53_rig_data_sha256")!=manifest()["rigData_sha256"]:raise ValueError("Body rig asset identity differs")
    return p
def legacy_hosts():
    m=manifest();keep=set(m["names"][:53]);out={}
    for n in m["names"][53:]:
        h=n
        while h not in keep:h=m["parents"][h]
        out[n]=h
    out.update(LeftToeBase0="LeftToeBase",RightToes0="RightToeBase")
    return out
def runtime_drive():
    return dict(legacyFollow=legacy_hosts(),requiredLegacyToeFollowers={"LeftToeBase0":"LeftToeBase","RightToes0":"RightToeBase"},
                rule="P_extra = P_legacy_host @ inverse(B_legacy_host) @ B_extra; world matrices in the same bind coordinate space",
                extraActivation="Explicit twist/adjust, chest, toe and secondary torso animation/physics required. No automatic Unity driver installed.")
def metadata(profile):
    c=contract(profile)
    if profile=="human89":c.update(rigData_sha256=manifest()["rigData_sha256"],legacyBoneCount=53,runtimeDrive=runtime_drive())
    return c
def activate_source(source,profile):
    """Retain source 53 geometry evaluation while expanding the actual bind."""
    import numpy as np
    m=manifest();c=contract(profile)
    if source["bone_names"]!=m["names"][:53]:raise ValueError("Native source logical 53 order changed")
    source.update(rig_profile=profile,legacy_count=53)
    if 'rig' in source:
        source.update(bone_lengths=np.array([b.length for b in source["rig"].data.bones],float),
                      bone_deform=[b.use_deform for b in source["rig"].data.bones])
    else:
        # Browser uses the identical audited indexed cache and rig manifest;
        # rest bone lengths are irrelevant to CPU preview skinning.
        source.update(bone_lengths=np.asarray(m["boneLengths"][:53],float),bone_deform=[True]*53)
    if profile=="human53":return source
    if source["source_sha256"]!=m["sourceFBX_sha256"]:raise ValueError("Rig89 requires the verified source FBX")
    body=source["meshes"]["Body"]
    if len(body["rest"])!=m["bodyVertexCount"] or sha(np.ascontiguousarray(body["rest"],dtype="<f4").tobytes())!=m["bodyRestFloat32_sha256"]:raise ValueError("Rig89 source Body index/rest mismatch")
    W=np.asarray(m["bindWorld"],float)
    orig=source["bind_world"]
    if np.max(np.abs(W[:53,:,:]-orig))>2e-5:raise ValueError("Rig89 historical bind differs from actual imported 53")
    W[:53]=orig
    names=c["boneNames"];index={n:i for i,n in enumerate(names)}
    P=np.array([index[m["parents"][n]] if m["parents"][n] else -1 for n in names],np.int32)
    L=np.array([W[i] if p<0 else np.linalg.solve(W[p],W[i]) for i,p in enumerate(P)])
    face=source["meshes"]["Face"]
    if len(face["rest"])!=m["faceVertexCount"] or sha(np.ascontiguousarray(face["rest"],dtype="<f4").tobytes())!=m["faceRestFloat32_sha256"]:raise ValueError("Rig89 source Face index/rest mismatch")
    with np.load(ASSET/m["weightsFile"],allow_pickle=False) as data:
        weights={name:(np.asarray(data[pre+"indices"],np.int32),np.asarray(data[pre+"weights"],np.float64))
                 for name,pre in (("Body",""),("Face","face_"))}
    # Prove inverse folding to the actual 53 groups of every restored mesh,
    # including exact-coordinate-mapped Face neck weights.
    hosts=legacy_hosts();route=np.array([index[hosts.get(n,n)] for n in names])
    for name,(ii,ww) in weights.items():
        mesh=source["meshes"][name]
        if ii.shape!=ww.shape or ii.shape!=(len(mesh["rest"]),4) or np.any(ii<0) or np.any(ii>=89) or np.any(ww<0) or not np.isfinite(ww).all() or np.max(abs(ww.sum(1)-1))>1e-8:raise ValueError("Invalid Rig89 "+name+" skin")
        folded=np.zeros((len(ii),53));old=np.zeros_like(folded)
        for j in range(4):
            np.add.at(folded,(np.arange(len(ii)),route[ii[:,j]]),ww[:,j])
            np.add.at(old,(np.arange(len(ii)),mesh["bone_indices"][:,j]),mesh["bone_weights"][:,j])
        if np.abs(folded-old).max()>1e-6:raise ValueError("Rig89 "+name+" weights do not fold to source53")
        mesh["legacy_bone_indices"]=mesh["bone_indices"];mesh["legacy_bone_weights"]=mesh["bone_weights"]
        mesh["bone_indices"]=ii;mesh["bone_weights"]=ww
    seam=np.asarray(m["neckSeamPairs"],int)
    for key in ("bone_indices","bone_weights"):
        if not np.array_equal(body[key][seam[:,0]],face[key][seam[:,1]]):raise ValueError("Rig89 native neck seam weight mismatch")
    source.update(bone_names=names,bone_index=index,parent_indices=P,bind_world=W,bind_local=L,bind_inv=np.linalg.inv(W),
                  bone_lengths=np.concatenate((source["bone_lengths"],np.asarray(m["boneLengths"][53:]))),bone_deform=source["bone_deform"]+[True]*36,
                  rig_data_sha256=m["rigData_sha256"])
    return source

def legacy_world_pose(bind,pose,profile="human89"):
    """Numerical legacy action compatibility, NOT automatic Unity control."""
    import numpy as np
    c=contract(profile);N=c["boneNames"];index={n:i for i,n in enumerate(N)}
    result=np.array(bind,copy=True);result[:53]=pose[:53]
    for n,h in legacy_hosts().items():
        if n in index:
            i=index[n];j=index[h]
            result[i]=result[j]@np.linalg.solve(bind[j],bind[i])
    return result

def fit_extra_joints(source,pose,body_world=None,basis=False):
    """New rest pivots follow actual evaluated body without changing 53 math.
    Source axes are preserved; arm and torso heads use real segment-relative
    placement. Breast and toe pivots additionally track weighted surface motion.
    """
    import numpy as np
    W=source["bind_world"];idx=source["bone_index"];P=source["parent_indices"];N=source["bone_names"]
    base=pose["bone_matrices"][:53]
    if basis:full=W.copy()
    else:
        full=legacy_world_pose(W,base)
        body=source["meshes"]["Body"]
        raw=body["rest"]@body["object_matrix"][:3,:3].T+body["object_matrix"][:3,3]
        for n,h in legacy_hosts().items():
            i,j=idx[n],idx[h];T=base[j]@source["bind_inv"][j]
            end=None
            if "ForeArm" in n:end=n.split("ForeArm")[0]+"Hand"
            elif "Arm" in n:end=n.split("Arm")[0]+"ForeArm"
            elif n=="Spine2":end="Neck"
            elif n=="Neck1":end="Head"
            if end:
                k=idx[end];axis=W[k,:3,3]-W[j,:3,3]
                alpha=float((W[i,:3,3]-W[j,:3,3])@axis/max(axis@axis,1e-12))
                delta=(base[k,:3,3]-base[j,:3,3])-T[:3,:3]@axis
                full[i,:3,3]+=alpha*delta
            elif body_world is not None:
                influence=np.where(body["bone_indices"]==i,body["bone_weights"],0.).sum(1)
                if influence.sum()>1e-8:
                    residual=body_world[:17497]-(raw[:17497]@T[:3,:3].T+T[:3,3]);influence=influence[:17497]
                    full[i,:3,3]+=np.average(residual,axis=0,weights=influence)
    local=np.array([full[i] if p<0 else np.linalg.solve(full[p],full[i]) for i,p in enumerate(P)])
    # Preserve native 53 local/model distinction (root).
    local[:53]=pose["bone_local"][:53]
    return {**pose,"bone_matrices":full,"bone_local":local}
