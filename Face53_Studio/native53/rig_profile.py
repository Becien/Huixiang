"""Versioned production body rig. Logical IDs append; historical paths stay unchanged."""
from functools import lru_cache
from pathlib import Path
from . import rig_names
import hashlib,json

ASSET=Path(__file__).resolve().parents[1]/"assets/native_source/rig89"
def sha(b):return hashlib.sha256(b).hexdigest()
PROFILE="human89"
def selected(value=None):
    """The editor has one rig. Explicitly labelled different rigs are invalid."""
    if value is not None and value!=PROFILE:raise ValueError("绘相仅支持 Human89 骨架。")
    return PROFILE
@lru_cache(maxsize=1)
def donor_manifest():
    raw=(ASSET/"rig89.json").read_bytes()
    m=json.loads(raw);w=(ASSET/m["weightsFile"]).read_bytes()
    if sha(w)!=m["weights_sha256"] or m["baseCount"]!=89 or m["legacyCount"]!=53:raise ValueError("Rig89 asset checksum/scope mismatch")
    m["rigData_sha256"]=sha(raw+w)
    return m
@lru_cache(maxsize=1)
def manifest():
    # rigData_sha256 identifies the unmodified numerical binding library, also
    # used by the precomputed LOD and browser buffers. rigSchema identifies names.
    return rig_names.public(donor_manifest())
def preview_names(names):
    if list(names) not in (manifest()['names'],donor_manifest()['names']):
        raise ValueError('Preview geometry carries a foreign bone order')
    return list(manifest()['names'])
def matches_export(record):
    # Existing packages stay readable; the editor produces only schema 3.
    m=donor_manifest() if record.get('rigSchema')==rig_names.LEGACY else manifest()
    return (record.get('rigProfile')==PROFILE and record.get('rigSchema')==m['schema'] and
            record.get('boneNames')==m['names'] and record.get('boneParents')==m['parents'] and
            record.get('rigData_sha256')==m['rigData_sha256'])
def contract(profile=None):
    profile=selected(profile);m=manifest();names=list(m["names"])
    return dict(rigProfile=profile,rigSchema=m["schema"],
                boneNames=names,boneParents={n:m["parents"][n] for n in names},bones=len(names))
def identify(rig,scene=None):
    actual={b.name:b.parent.name if b.parent else None for b in rig.data.bones}
    p=PROFILE
    if len(actual)!=89 or actual!=contract(p)["boneParents"]:raise ValueError("Unsupported body bone names/hierarchy")
    if scene is not None:
        if scene.get("native53_rig_profile")!=p:raise ValueError("Body rig profile differs from actual bones")
        if "HX_BaseBones" in scene and json.loads(scene["HX_BaseBones"])!=contract(p)["boneNames"]:raise ValueError("Body rig logical IDs differ")
        if scene.get("native53_rig_data_sha256")!=manifest()["rigData_sha256"]:raise ValueError("Body rig asset identity differs")
    return p
def fit_hosts():
    """Drivers for secondary joints during rest-shape fitting, not an alternate rig."""
    m=manifest();keep=set(m["names"][:53]);out={}
    for n in m["names"][53:]:
        h=n
        while h not in keep:h=m["parents"][h]
        out[n]=h
    out.update(LeftFootArch="LeftToes",RightFootArch="RightToes")
    return out
def metadata(profile=PROFILE):
    return dict(contract(profile),rigData_sha256=manifest()["rigData_sha256"])
def activate_source(source,profile):
    """Read the authenticated donor, then install the single production binding."""
    import numpy as np
    m=manifest();c=contract(profile)
    if source["bone_names"]!=donor_manifest()["names"][:53]:raise ValueError("Native source logical 53 order changed")
    source.update(rig_profile=profile)
    source.update(bone_lengths=np.array([b.length for b in source["rig"].data.bones],float),
                  bone_deform=[b.use_deform for b in source["rig"].data.bones])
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
    for name,(ii,ww) in weights.items():
        mesh=source["meshes"][name]
        if ii.shape!=ww.shape or ii.shape!=(len(mesh["rest"]),4) or np.any(ii<0) or np.any(ii>=89) or np.any(ww<0) or not np.isfinite(ww).all() or np.max(abs(ww.sum(1)-1))>1e-8:raise ValueError("Invalid Rig89 "+name+" skin")
        mesh["bone_indices"]=ii;mesh["bone_weights"]=ww
    seam=np.asarray(m["neckSeamPairs"],int)
    for key in ("bone_indices","bone_weights"):
        if not np.array_equal(body[key][seam[:,0]],face[key][seam[:,1]]):raise ValueError("Rig89 native neck seam weight mismatch")
    source.update(bone_names=names,bone_index=index,parent_indices=P,bind_world=W,bind_local=L,bind_inv=np.linalg.inv(W),
                  bone_lengths=np.concatenate((source["bone_lengths"],np.asarray(m["boneLengths"][53:]))),bone_deform=source["bone_deform"]+[True]*36,
                  rig_data_sha256=m["rigData_sha256"])
    return source

def shape_host_pose(source,pose):
    """Each secondary joint starts with its fitting host's deformation.
    Body shape replay skins once against the actual 89-group binding.
    Subsequent fitting adjusts these secondary REST pivots, not the surface twice.
    """
    import numpy as np
    W=source["bind_world"]; idx=source["bone_index"]; out=pose["bone_matrices"].copy()
    for n,h in fit_hosts().items():
        i,j=idx[n],idx[h]
        out[i]=out[j]@np.linalg.solve(W[j],W[i])
    return {**pose,"bone_matrices":out}

def fit_extra_joints(source,pose,body_world=None,basis=False):
    """Secondary rest pivots follow the body evaluated with the full skin.
    Source axes are preserved; arm and torso heads use real segment-relative
    placement. Breast and toe pivots additionally track weighted surface motion.
    """
    import numpy as np
    W=source["bind_world"];idx=source["bone_index"];P=source["parent_indices"];N=source["bone_names"]
    base=pose["bone_matrices"]
    if basis:full=W.copy()
    else:
        full=base.copy()
        body=source["meshes"]["Body"]
        raw=body["rest"]@body["object_matrix"][:3,:3].T+body["object_matrix"][:3,3]
        for n,h in fit_hosts().items():
            i,j=idx[n],idx[h];T=base[j]@source["bind_inv"][j]
            end=None
            if "LowerArm" in n:end=n.split("LowerArm")[0]+"Hand"
            elif "UpperArm" in n:end=n.split("UpperArm")[0]+"LowerArm"
            elif n=="UpperChestAssist":end="Neck"
            elif n=="NeckAssist":end="Head"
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
    # Preserve the original distinction between root-local and model transforms.
    local[0]=pose["bone_local"][0]
    return {**pose,"bone_matrices":full,"bone_local":local}
