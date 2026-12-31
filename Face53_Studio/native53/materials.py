"""Native Human53 material plan and Blender implementation.

Source: ManakaController.cs, StudioBuilder.cs, AkagiStudio.shader,
AkagiBody.shader, CustomizedBaseExporter.cs and BodyShadeBake.cs.
Pure plan, transfer functions, UV and normal/bake math require no Unity.
Preview material is an explicit Blender port of the original unlit NPR
equations (Cycles transparency approximation for the DstColor wash).
FBX export material is a separate standard shader with native atlas UVs.
"""
from __future__ import annotations
import colorsys
import hashlib
import json
import math
from pathlib import Path
import shutil
import numpy as np
from .state import SOURCE_ROOT, validate_preset, flat_values

# Fixed source assignment, independent of Blender's FBX auto-created PBR slots.
MODES={
    "AK_BodySkin":0, "AK_Skin":1, "AK_Complexion":1, "AK_IrisL":2, "AK_IrisR":2,
    "AK_Brow":3, "AK_Lashes":4, "AK_UnderEye":6, "AK_EarSkin":7, "AK_Ivory":8, "AK_Features":9
}
STATIC_TEXTURES={
    "AK_BodySkin":"Art/Paint/BodyTone.png","AK_Skin":"Art/Paint/HeadTone.png",
    "AK_Complexion":"Art/Paint/HeadTone.png","AK_Brow":"Art/Neutral/FaceBare.png",
    "AK_Lashes":"Art/Neutral/FaceBare.png","AK_Features":"Art/Neutral/FaceBare.png",
    "AK_UnderEye":"Art/ReferenceLocal/RefOption.png","AK_EarSkin":"Art/Paint/Auricle.png",
    "AK_Ivory":None
}
MASK="Art/Paint/RibMask.png"
ORIGINAL_IRIS="Art/Neutral/FaceBare.png"
CORE=("Body","Face","PointedEars")
FACE_PARTS=("Brows","Eye_L","Eye_R","Lashes","DarkCircle","Fangs")
WHITE=(1.0,1.0,1.0)
DEFAULT_SHADE=(.91,.82,.82)
# Unity native world +Z forward, +Y up, X left-hand; Blender canonical -Y
# forward, +Z up, X opposite Unity. Thus Unity (-.4,.67,.69)->B(+.4,-.69,.67).
B_LIGHT=np.array((.40,-.69,.67),dtype=float)
B_LIGHT/=np.linalg.norm(B_LIGHT)

def rgb255(r,g,b):
    return tuple(float(x)/255. for x in (r,g,b))

def shade_srgb(c,shift=0):
    h,s,v=colorsys.rgb_to_hsv(*c)
    ss=min(1.,s+min(s,.1));vv=min(1.,max(0.,v*.9))
    d=np.array(colorsys.hsv_to_rgb(h,ss,vv))
    alt=np.array(colorsys.hsv_to_rgb(0. if shift<0 else 160./255.,1.,vv))
    gain=min(1.,abs(float(shift))/100.)
    return tuple(d*(1.-gain)+alt*gain)

def material_plan(preset, source_root=None, *, basis=False, clay=False, shadow=None):
    p=validate_preset(preset); v=flat_values(p); root=Path(source_root or SOURCE_ROOT)
    ref=json.loads((root/"Art/ReferenceLocal/reference_materials.json").read_text(encoding="utf-8-sig"))
    if (len(ref["palette"]),len(ref["eyes"]),len(ref["emission"]))!=(19,50,50):
        raise ValueError("Native reference palette/iris map manifest is incomplete")
    pal=ref["palette"][v["CustomizeSkinColor"]]
    if v["CustomIsSkinColorFree"]:
        skin=rgb255(v["CustomizeSkinColorR"],v["CustomizeSkinColorG"],v["CustomizeSkinColorB"])
        skin_shade=shade_srgb(skin)
    else:
        skin=tuple(pal["base"]);skin_shade=tuple(pal["shade"])
    brow=rgb255(v["CustomizeEyeBlowColorR"],v["CustomizeEyeBlowColorG"],v["CustomizeEyeBlowColorB"])
    lash=rgb255(v["CustomizeEyeLashColorR"],v["CustomizeEyeLashColorG"],v["CustomizeEyeLashColorB"])
    integrated=v["CustomizeBoobs"]+2*v["CustomizeSuperBoobs"]+4*v["CustomizeHyperBoobs"]
    t=min(1.,max(0.,integrated/50.))
    native_shadow=t*t*(3.-2.*t)*(v["Bust.Shade"]/50.)
    if shadow is not None and not basis and abs(float(shadow)-native_shadow)>1e-6:
        raise ValueError("FoldMix mismatch between native geometry and material state")
    fold=0. if basis else native_shadow
    use_ref=not p["originalIris"] and not basis
    iris_ids={"AK_IrisL":v["CustomizeEyeLeftPattern"] if v["CustomizeOddEye"] else v["CustomizeEyePattern"],
              "AK_IrisR":v["CustomizeEyePattern"]}
    rows={}
    for name,mode in MODES.items():
        tint,sh=WHITE,DEFAULT_SHADE; path=STATIC_TEXTURES.get(name); emit=None; center=None; idx=None
        if mode in (0,1,6,7):tint,sh=skin,skin_shade
        elif mode==3:tint,sh=brow,shade_srgb(brow)
        elif mode==4:tint,sh=lash,shade_srgb(lash)
        elif mode==2:
            idx=iris_ids[name];center=.861 if name=="AK_IrisL" else .139
            path="Art/ReferenceLocal/"+ref["eyes"][idx]+".png" if use_ref else ORIGINAL_IRIS
            emit="Art/ReferenceLocal/"+ref["emission"][idx]+".png" if use_ref else None
        if basis:tint=sh=WHITE
        for rel in (path,emit):
            if rel and not (root/rel).is_file():raise FileNotFoundError(rel)
        rows[name]={"name":name,"mode":mode,"texture":path,"emission":emit,"tint_srgb":list(tint),
            "shade_srgb":list(sh),"iris_side":center,"iris_index":idx,"ref_eye":bool(mode==2 and use_ref),
            "emission_factor":.18 if emit else 0.,"fold_mix":fold if mode==0 else 0.,
            "rib_mask":MASK if mode==0 else None,"clay":bool(clay),"basis":bool(basis),
            # Linux-native FBX serialization explicitly uses this ivory tint.
            # Unity Editor's Standard export instead uses (.99,.97,.91); denote both.
            "export_tint_srgb":list((1.,.98,.87) if mode==8 else tint),
            "editor_export_tint_srgb":list((.99,.97,.91) if mode==8 else tint)}
    visible=list(CORE)+list(FACE_PARTS[:4])
    if not basis and v["CustomizeEyeDark"]:visible.append("DarkCircle")
    if not basis and v["CustomizeYaeba"]:visible.append("Fangs")
    return {"schema":"native53.material-plan/1","materials":rows,"visible":visible,
        "core_meshes":list(CORE),"rigid_parts":[n for n in FACE_PARTS if n in visible],
        "source_root":str(root.resolve()),"integrated_size":integrated,"contact_shadow":fold,
        "original_iris":bool(p["originalIris"]),"basis":bool(basis),"preview_differs":"original GPU shader math port; renderer interpolation, native normal import, transparency and color management require visual/numerical verification"}

def srgb_to_linear(c):
    x=np.asarray(c,dtype=np.float64)
    return np.where(x<=.04045,x/12.92,np.power(np.maximum(0.,(x+.055)/1.055),2.4))

def linear_to_srgb(c):
    x=np.maximum(0.,np.asarray(c,dtype=np.float64))
    return np.where(x<=.0031308,12.92*x,1.055*np.power(x,1./2.4)-.055)

def smoothstep(lo,hi,x):
    t=np.clip((x-lo)/(hi-lo),0.,1.);return t*t*(3.-2.*t)

def normalize(v):
    x=np.asarray(v,dtype=float)
    d=np.linalg.norm(x,axis=-1,keepdims=True)
    return x/np.maximum(d,1e-30)

def eye_uv(uv,center):
    """The original C# EyeUV method, normalized UV0 convention (origin bottom-left)."""
    a=np.asarray(uv,dtype=np.float64)
    local=(a-np.array((.3473,.6712)))/.0932
    inset=np.array((-.031 if center>.5 else .031,-.018))
    t=np.clip(1.-np.square(local).sum(axis=-1,keepdims=True),0.,1.)
    return np.array((center,.858))+local*np.array((.103,.111))+inset*t

def body_pigment(base_linear,mask_rgb,normal_blender,fold_mix):
    n=normalize(normal_blender);mask=np.asarray(mask_rgb,dtype=float)
    r,g,b=np.moveaxis(mask,-1,0)
    angle=smoothstep(.07-.12*b,.91-.11*b,-n[...,2])
    weight=r*angle*(.30+.70*g)*float(fold_mix)
    return np.asarray(base_linear,dtype=float)*np.exp2(-weight[...,None]*np.array((.13,.39,.34)))

def shade_pixel(row, tex_linear, normal_blender, camera_dir_blender, *, emit_linear=(0,0,0), mask_rgb=(0,0,0),alpha=1.):
    """CPU reference for a sampled fragment. Inputs linear texture samples;
    output is linear RGB after the original source's sRGB equations.
    UnderEye output is the multiply factor, not composited skin.
    """
    n=normalize(normal_blender);view=normalize(camera_dir_blender);mode=row["mode"]
    lambert=np.sum(n*B_LIGHT,axis=-1);light=smoothstep(-.55,.85,lambert)
    rim=(1.-np.clip(np.abs(np.sum(view*n,axis=-1)),0.,1.))**3
    c=linear_to_srgb(body_pigment(tex_linear,mask_rgb,n,row["fold_mix"]) if mode==0 else tex_linear)
    tint=np.array(row["shade_srgb"])+(np.array(row["tint_srgb"])-np.array(row["shade_srgb"]))*(.46+.54*light)[...,None]
    if mode==2:
        if row["ref_eye"]:c=c+.18*linear_to_srgb(emit_linear)
        return srgb_to_linear(np.clip(c,0.,1.))
    if mode in (3,4):
        lum=np.sum(c*np.array((.25,.55,.20)),axis=-1)
        c=tint*np.clip(lum*1.8+.26,.32,1.)[...,None]
    elif mode==6:
        c=1.-np.array((.084,.168,.150))*smoothstep(.025,.97,np.asarray(alpha))[...,None]
        return srgb_to_linear(c)
    elif mode==8:c=np.broadcast_to(np.array((1.,.98,.87)),c.shape)
    elif mode in (0,1,7):c=c*tint
    fac=np.array((.84,.82,.88))+(np.array((1.,.998,1.))-np.array((.84,.82,.88)))*light[...,None]
    c=c*fac+np.array((.063,.078,.09))*rim[...,None]
    if row["clay"] and mode not in (3,4,6):
        c=np.array((.28,.34,.41))+(np.array((.88,.87,.81))-np.array((.28,.34,.41)))*np.clip(.5+.49*lambert,0.,1.)[...,None]+.10*rim[...,None]
    return srgb_to_linear(np.clip(c,0.,1.))

def role_material_name(obj_name, imported_name):
    # Raw FBX Body has AK_Skin; StudioBuilder remaps only Body to BodySkin.
    name=imported_name.split(".")[0]
    if obj_name=="Body" and name=="AK_Skin":return "AK_BodySkin"
    if name not in MODES:raise ValueError("Unrecognized original material "+imported_name)
    return name

def remap_iris_uv_mesh(obj,plan):
    """Apply native export UV map by iris triangles only, on an owned/export mesh.
    Never use on the live preview source. Returns count. Idempotent through mesh flag."""
    if obj.type!="MESH":return 0
    mesh=obj.data
    if mesh.get("native53_iris_uv_baked"):raise ValueError("Refusing to remap already-exported iris UV twice")
    uv=mesh.uv_layers.active
    if uv is None:raise ValueError("Native mesh missing UV0")
    count=0
    for poly in mesh.polygons:
        mat=obj.material_slots[poly.material_index].material
        name=role_material_name(obj.name,mat.name) if not mat.get("native53_source_name") else mat["native53_source_name"]
        row=plan["materials"][name]
        if row["mode"]!=2 or not row["ref_eye"]:continue
        ids=np.asarray(poly.loop_indices,dtype=int)
        a=np.array([uv.data[int(i)].uv[:] for i in ids])
        out=eye_uv(a,row["iris_side"])
        for i,val in zip(ids,out):uv.data[int(i)].uv=tuple(val)
        count+=len(ids)
    if count:mesh["native53_iris_uv_baked"]=True
    return count

def _vec4(v):return dict(zip("xyzw",map(float,(*v,1.))))

def write_texture_sidecars(folder,plan,*,body_texture=None,include_optional=True):
    """Prepare a native Linux-style texture folder for an independent export.
    Returns original-shaped surfaces and texture slot names. Paths are relative
    file names and are suitable for the original FBX writer. Never mutates source.
    If body FoldMix>0 and no bake given, raises (do not silently skip native bake).
    """
    folder=Path(folder);td=folder/"Textures";td.mkdir(parents=True,exist_ok=True)
    root=Path(plan["source_root"])
    if plan["contact_shadow"]>0 and body_texture is None:
        raise ValueError("Native nonzero body FoldMix needs an actual BodyTone UV bake")
    active=list(plan["materials"].keys())
    if not include_optional:active=[n for n in active if n not in ("AK_UnderEye","AK_Ivory")]
    else:
        if "DarkCircle" not in plan["visible"]:active.remove("AK_UnderEye")
        if "Fangs" not in plan["visible"]:active.remove("AK_Ivory")
    surfaces=[];copied={}
    for n in active:
        row=plan["materials"][n];filename=""
        if row["texture"]:
            source=(Path(body_texture) if n=="AK_BodySkin" and body_texture is not None else root/row["texture"])
            filename=Path(row["texture"]).name
            out=td/filename
            if filename not in copied:
                if out.exists():
                    if source.resolve()!=out.resolve():raise FileExistsError(out)
                else:shutil.copyfile(source,out)
                copied[filename]=hashlib.sha256(out.read_bytes()).hexdigest()
        emission=""
        if row["emission"]:
            source=root/row["emission"];emission=source.name;out=td/emission
            if emission not in copied:
                if out.exists():raise FileExistsError(out)
                shutil.copyfile(source,out);copied[emission]=hashlib.sha256(out.read_bytes()).hexdigest()
        surfaces.append({"name":n,"texture":filename,"emission":emission,
            "tint":_vec4(row["tint_srgb"]),"shade":_vec4(row["shade_srgb"]),"mode":row["mode"]})
    return {"surfaces":surfaces,"textures_sha256":copied,"contactShadow":plan["contact_shadow"],
        "integratedSize":plan["integrated_size"],"visible":list(CORE),"parts":plan["rigid_parts"]}

def _minimal_rotation_apply(a,b,n):
    """Unity Quaternion.FromToRotation(a,b) applied to custom normal n."""
    a=normalize(a);b=normalize(b);n=normalize(n)
    v=np.cross(a,b);dot=np.sum(a*b,axis=-1)
    d=1.+dot
    vn=np.cross(v,n)
    out=n+vn+np.cross(v,vn)/np.maximum(d[:,None],1e-20)
    antipodal=np.flatnonzero(dot<-.999999)
    if len(antipodal):
        aa=a[antipodal];nn=n[antipodal]
        axis=np.eye(3)[np.argmin(abs(aa),axis=1)]
        axis=normalize(np.cross(aa,axis));out[antipodal]=2*axis*np.sum(axis*nn,axis=1)[:,None]-nn
    same=(dot>=.999995)|(np.linalg.norm(a,axis=1)<.7)|(np.linalg.norm(b,axis=1)<.7)
    out[same]=n[same]
    return normalize(out)

def body_surface_normals(rest,posed,triangles,custom_normals,corner_vertex_ids=None):
    """Port of SurfaceNormals remap, 2um duplicate positional smoothing and two
    local support blends. Accepts per-index normals or per-corner normals plus
    its vertex IDs. Rest/pose in source model local axes (+Z up, -Y front).
    The exact Unity split-vertex import matrix/order must be separately verified.
    """
    rest=np.asarray(rest,dtype=float);posed=np.asarray(posed,dtype=float);tri=np.asarray(triangles,dtype=int)
    if rest.shape!=posed.shape or rest.ndim!=2 or rest.shape[1]!=3:raise ValueError("body coordinate shape mismatch")
    _,inv=np.unique(np.rint(rest*500000.).astype(np.int64),axis=0,return_inverse=True)
    a=inv[tri]
    def accumulation(p):
        cross=np.cross(p[tri[:,1]]-p[tri[:,0]],p[tri[:,2]]-p[tri[:,0]])*10000.
        out=np.zeros((int(inv.max())+1,3))
        for k in range(3):np.add.at(out,a[:,k],cross)
        return normalize(out)[inv]
    original=accumulation(rest);deformed=accumulation(posed)
    vi=np.arange(len(rest)) if corner_vertex_ids is None else np.asarray(corner_vertex_ids,dtype=int)
    custom=np.asarray(custom_normals,dtype=float)
    if len(custom)!=len(vi):raise ValueError("Body custom normal/indices mismatch")
    out=_minimal_rotation_apply(original[vi],deformed[vi],custom);bb=deformed[vi]
    x,y,z=rest[vi].T
    def clip(a):return np.clip(a,0.,1.)
    blend1=np.minimum(clip((z-1.13)*15.),clip((1.36-z)*20.))*clip((.13-abs(x))*35.)*clip((-y-.01)*20.)
    blend2=np.minimum(clip((z-.856)*32.),clip((.965-z)*30.))*clip((.069-abs(x))*38.)*clip((.047-y)*35.)
    valid=np.linalg.norm(bb,axis=1)>.70710678
    for blend in (blend1,blend2):
        w=(blend*valid)[:,None];out=normalize(out*(1.-w)+bb*w)
    return out

def triangle_uv_normals(obj,normal_override=None):
    """Return triangle UVs and true loop/custom normals in world axes from a
    Blender mesh (or per-loop override derived by body_surface_normals)."""
    me=obj.data;me.calc_loop_triangles()
    ls=np.array([t.loops[:] for t in me.loop_triangles],dtype=int)
    uv=np.array([x.uv[:] for x in me.uv_layers.active.data],dtype=float)
    if normal_override is None:
        if hasattr(me,"corner_normals"):
            cn=np.array([x.vector[:] for x in me.corner_normals],dtype=float)
        else:
            me.calc_normals_split();cn=np.array([l.normal[:] for l in me.loops],dtype=float)
        rot=np.array(obj.matrix_world,dtype=float)[:3,:3]
        cn=normalize(cn@np.linalg.inv(rot))
    else:cn=np.asarray(normal_override,dtype=float)
    if cn.shape!=(len(me.loops),3):raise ValueError("Loop normal count mismatch")
    return uv[ls],cn[ls]

def bake_body_texture(source_root,tri_uv,tri_normals,fold_mix,output_path):
    """CPU reproduction of BodyShadeBake UV pigment, barycentric normal
    interpolation, bilinear linear-mask sampling. Exact source equations;
    native GPU raster edge rules, mip/PNG rounding and imported normals may differ.
    Uses existing texture only and preserves untouched background pixels.
    """
    source_root=Path(source_root);target=Path(output_path)
    if target.exists():raise FileExistsError(target)
    source=source_root/"Art/Paint/BodyTone.png"
    if abs(float(fold_mix))<1e-12:
        target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,target)
        return {"path":str(target),"changed_pixels":0,"contact_shadow":0.,"shader":"source bytes, no bake"}
    try:
        from PIL import Image
    except ModuleNotFoundError as e:
        if e.name!="PIL":raise
        from .offline_body_png import load_pair
        rgb,mask,write_rgb=load_pair(source,source_root/MASK)
        height,width=rgb.shape[:2]
    else:
        img=Image.open(source).convert("RGB");width,height=img.size
        rgb=np.asarray(img,dtype=np.uint8).copy()
        mask=np.asarray(Image.open(source_root/MASK).convert("RGB").resize((width,height),Image.Resampling.BILINEAR),dtype=np.uint8)
        def write_rgb(path,data):Image.fromarray(data,"RGB").save(path)
    shade=np.zeros((height,width),dtype=np.float32)
    uv=np.asarray(tri_uv,dtype=float).copy();norm=np.asarray(tri_normals,dtype=float)
    if uv.shape!=norm.shape[:2]+(2,) or norm.ndim!=3 or norm.shape[1:]!=(3,3):raise ValueError("Triangle UV/normal dimensions")
    uv[:,:,0]=uv[:,:,0]*width-.5;uv[:,:,1]=(1.-uv[:,:,1])*height-.5
    rasterized=0
    for p,n in zip(uv,norm):
        xmin,ymin=np.maximum(0,np.ceil(p.min(axis=0)).astype(int));xmax,ymax=np.minimum((width-1,height-1),np.floor(p.max(axis=0)).astype(int))
        if xmin>xmax or ymin>ymax:continue
        tile=mask[ymin:ymax+1,xmin:xmax+1]
        if not np.any(tile[:,:,0]):continue
        A=p[0];B=p[1]-A;C=p[2]-A
        det=B[0]*C[1]-B[1]*C[0]
        if abs(det)<1e-15:continue
        yy,xx=np.mgrid[ymin:ymax+1,xmin:xmax+1];dx=xx-A[0];dy=yy-A[1]
        wb=(dx*C[1]-dy*C[0])/det;wc=(B[0]*dy-B[1]*dx)/det;wa=1.-wb-wc
        use=(wa>=-1e-7)&(wb>=-1e-7)&(wc>=-1e-7)&(tile[:,:,0]>0)
        if not use.any():continue
        ni=normalize(wa[use,None]*n[0]+wb[use,None]*n[1]+wc[use,None]*n[2])
        rr,gg,bb=(tile[use].astype(float)/255.).T
        angle=smoothstep(.07-.12*bb,.91-.11*bb,-ni[:,2])
        shade[ymin:ymax+1,xmin:xmax+1][use]=rr*angle*(.30+.70*gg)*float(fold_mix)
        rasterized+=1
    hit=shade>1e-10
    orig=rgb[hit].copy()
    lin=srgb_to_linear(orig.astype(float)/255.)*np.exp2(-shade[hit,None].astype(float)*np.array((.13,.39,.34)))
    rgb[hit]=np.rint(np.clip(linear_to_srgb(lin),0.,1.)*255.).astype(np.uint8)
    changed=np.any(rgb[hit]!=orig,axis=1)
    target.parent.mkdir(parents=True,exist_ok=True);write_rgb(target,rgb)
    return {"path":str(target),"source_size":[width,height],"contact_shadow":float(fold_mix),"shader":"original pigment equation; CPU raster",
        "rasterized_mask_triangles":rasterized,"mask_pixels_evaluated":int(hit.sum()),"changed_pixels":int(changed.sum()),
        "max_shade":float(shade.max()),"sha256":hashlib.sha256(target.read_bytes()).hexdigest()}

class _Graph:
    """Small explicit numerical shader graph, operations act on raw scalars or
    three-channel vectors; sRGB is math, not guessed by Blender tint nodes."""
    def __init__(self,mat):
        mat.use_nodes=True;self.tree=mat.node_tree;self.N=self.tree.nodes;self.L=self.tree.links;self.N.clear()
        self.idx=0
    def node(self,typ,label=None):
        n=self.N.new(typ);self.idx+=1
        n.location=((self.idx//10)*220,-(self.idx%10)*155)
        if label:n.label=label
        return n
    def set(self,s,val):
        if val is None:return
        if hasattr(val,"is_output"):self.L.new(val,s)
        elif isinstance(val,(tuple,list,np.ndarray)):
            v=tuple(map(float,val))
            if getattr(s,"type","")=="RGBA" and len(v)==3:v=(*v,1.)
            s.default_value=v
        else:s.default_value=float(val)
    def scalar(self,op,a,b=None):
        n=self.node("ShaderNodeMath",op);n.operation=op;self.set(n.inputs[0],a)
        if b is not None:self.set(n.inputs[1],b)
        return n.outputs[0]
    def vec(self,op,a,b=None):
        n=self.node("ShaderNodeVectorMath",op);n.operation=op;self.set(n.inputs[0],a)
        if b is not None:self.set(n.inputs["Scale"] if op=="SCALE" else n.inputs[1],b)
        return n.outputs["Value"] if op in ("DOT_PRODUCT","DISTANCE","LENGTH") else n.outputs["Vector"]
    def sep(self,v):
        n=self.node("ShaderNodeSeparateXYZ");self.set(n.inputs[0],v);return [n.outputs[k] for k in "XYZ"]
    def combine(self,xyz):
        n=self.node("ShaderNodeCombineXYZ")
        for i,c in enumerate(xyz):self.set(n.inputs[i],c)
        return n.outputs[0]
    def clamp(self,a,lo=0.,hi=1.):return self.scalar("MINIMUM",self.scalar("MAXIMUM",a,lo),hi)
    def smooth(self,a,b,x):
        t=self.clamp(self.scalar("DIVIDE",self.scalar("SUBTRACT",x,a),self.scalar("SUBTRACT",b,a)))
        return self.scalar("MULTIPLY",self.scalar("MULTIPLY",t,t),self.scalar("SUBTRACT",3.,self.scalar("MULTIPLY",2.,t)))
    def mixv(self,a,b,t):
        return self.vec("ADD",a,self.vec("SCALE",self.vec("SUBTRACT",b,a),t))
    def mixs(self,a,b,t):
        return self.scalar("ADD",a,self.scalar("MULTIPLY",self.scalar("SUBTRACT",b,a),t))
    def to_srgb(self,v):
        out=[]
        for c in self.sep(v):
            c=self.scalar("MAXIMUM",0.,c)
            f=self.scalar("LESS_THAN",c,.0031308)
            lin=self.scalar("MULTIPLY",12.92,c)
            pow_=self.scalar("SUBTRACT",self.scalar("MULTIPLY",1.055,self.scalar("POWER",c,1./2.4)),.055)
            out.append(self.mixs(pow_,lin,f))
        return self.combine(out)
    def to_linear(self,v):
        out=[]
        for c in self.sep(v):
            c=self.clamp(c)
            f=self.scalar("LESS_THAN",c,.04045)
            lin=self.scalar("DIVIDE",c,12.92)
            p=self.scalar("POWER",self.scalar("DIVIDE",self.scalar("ADD",c,.055),1.055),2.4)
            out.append(self.mixs(p,lin,f))
        return self.combine(out)
    def image(self,path,uv=None,*,linear_mask=False):
        import bpy
        img=bpy.data.images.load(str(Path(path).resolve()),check_existing=True)
        img.colorspace_settings.name="Non-Color" if linear_mask else "sRGB"
        # Packed so a saved preview/export survives moving directories.
        if not img.packed_file:img.pack()
        n=self.node("ShaderNodeTexImage",Path(path).name);n.image=img;n.interpolation="Linear";n.extension="EXTEND"
        if uv is not None:self.set(n.inputs["Vector"],uv)
        return n
    def remap(self,uv,center):
        local=self.vec("SCALE",self.vec("SUBTRACT",uv,(.3473,.6712,0)),1./.0932)
        q=self.clamp(self.scalar("SUBTRACT",1.,self.vec("DOT_PRODUCT",local,local)))
        inset=(-.031 if center>.5 else .031,-.018,0.)
        return self.vec("ADD",self.vec("ADD",(center,.858,0.),self.vec("MULTIPLY",local,(.103,.111,0))),self.vec("SCALE",inset,q))

def create_preview_material(row,source_root):
    """Build unlit native-NPR mathematical shader in Blender.
    Multiplicative UnderEye wash uses transparent BSDF, whose Cycles throughput
    is a filter (the original Unity uses DstColor framebuffer blending).
    """
    import bpy
    mat=bpy.data.materials.new("N53_live_"+row["name"])
    mat["native53_source_name"]=row["name"]
    mat["native53_mode"]=row["mode"]
    mat["native53_preview_state"]=json.dumps(row,ensure_ascii=False)
    mat.diffuse_color=(*srgb_to_linear(row["tint_srgb"]),1.)
    G=_Graph(mat);out=G.node("ShaderNodeOutputMaterial","Native Studio output")
    geom=G.node("ShaderNodeNewGeometry");texcoord=G.node("ShaderNodeTexCoord")
    uv=texcoord.outputs["UV"]
    n=G.vec("NORMALIZE",geom.outputs["Normal"]);view=G.vec("NORMALIZE",geom.outputs["Incoming"])
    mode=row["mode"];root=Path(source_root)
    txuv=G.remap(uv,row["iris_side"]) if mode==2 and row["ref_eye"] else uv
    tex=G.image(root/row["texture"],txuv) if row["texture"] else None
    c=tex.outputs["Color"] if tex else (1.,1.,1.)
    if mode==6:
        wash=G.smooth(.025,.97,tex.outputs["Alpha"])
        factor=G.vec("SUBTRACT",(1.,1.,1.),G.vec("SCALE",(.084,.168,.150),wash))
        # Positive achromatic/color transmission; no extra solid cheek shell.
        tr=G.node("ShaderNodeBsdfTransparent","Native multiplicative cheek wash")
        G.set(tr.inputs["Color"],G.to_linear(factor));G.L.new(tr.outputs[0],out.inputs["Surface"])
        if hasattr(mat,"surface_render_method"):mat.surface_render_method="DITHERED"
        return mat
    if mode==0:
        mask=G.image(root/row["rib_mask"],uv,linear_mask=True)
        r,g,b=G.sep(mask.outputs["Color"]);z=G.sep(n)[2]
        a=G.smooth(G.scalar("SUBTRACT",.07,G.scalar("MULTIPLY",.12,b)),
                   G.scalar("SUBTRACT",.91,G.scalar("MULTIPLY",.11,b)),G.scalar("MULTIPLY",-1.,z))
        weight=G.scalar("MULTIPLY",G.scalar("MULTIPLY",G.scalar("MULTIPLY",r,a),
              G.scalar("ADD",.30,G.scalar("MULTIPLY",.70,g))),row["fold_mix"])
        pigment=G.combine([G.scalar("POWER",2.,G.scalar("MULTIPLY",-k,weight)) for k in (.13,.39,.34)])
        c=G.vec("MULTIPLY",c,pigment)
    c=G.to_srgb(c)
    if mode==2:
        if row["ref_eye"] and row["emission"]:
            e=G.image(root/row["emission"],txuv)
            c=G.vec("ADD",c,G.vec("SCALE",G.to_srgb(e.outputs["Color"]),.18))
    else:
        lambert=G.vec("DOT_PRODUCT",n,tuple(B_LIGHT))
        light=G.smooth(-.55,.85,lambert)
        rim=G.scalar("POWER",G.scalar("SUBTRACT",1.,G.clamp(G.scalar("ABSOLUTE",G.vec("DOT_PRODUCT",view,n)))),3.)
        tint=G.mixv(tuple(row["shade_srgb"]),tuple(row["tint_srgb"]),G.scalar("ADD",.46,G.scalar("MULTIPLY",.54,light)))
        if mode in (3,4):
            lum=G.vec("DOT_PRODUCT",c,(.25,.55,.20))
            c=G.vec("SCALE",tint,G.clamp(G.scalar("ADD",.26,G.scalar("MULTIPLY",1.8,lum)),.32,1.))
        elif mode==8:c=(1.,.98,.87)
        elif mode in (0,1,7):c=G.vec("MULTIPLY",c,tint)
        if row.get("skin_overlay") and row["name"]=="AK_Complexion":
            entry=row["skin_overlay"];paint=G.image(entry["path"],uv);a=G.scalar("MULTIPLY",paint.outputs["Alpha"],entry["strength"]);c=G.to_srgb(G.mixv(G.to_linear(c),paint.outputs["Color"],a))
        sg=G.mixv((.84,.82,.88),(1.,.998,1.),light)
        c=G.vec("ADD",G.vec("MULTIPLY",c,sg),G.vec("SCALE",(.063,.078,.09),rim))
        if row["clay"] and mode not in (3,4,6):
            c=G.vec("ADD",G.mixv((.28,.34,.41),(.88,.87,.81),G.clamp(G.scalar("ADD",.50,G.scalar("MULTIPLY",.49,lambert)))),
                    G.vec("SCALE",(1.,1.,1.),G.scalar("MULTIPLY",.10,rim)))
    em=G.node("ShaderNodeEmission","Original unlit Studio equations")
    G.set(em.inputs["Color"],G.to_linear(c));G.set(em.inputs["Strength"],1.)
    G.L.new(em.outputs[0],out.inputs["Surface"])
    return mat

def create_export_material(row, source_root, *, texture_folder=None):
    """Principled representation of native exported Standard/Phong material.
    Exact FBX tint and emission properties are also stored as custom metadata.
    A custom/native writer can use the sidecar surfaces instead of Blender
    flattening arbitrarily connected shader nodes. UnderEye multiplier preview
    is not equivalent to direct FBX diffuse rendering (nor is original FBX).
    """
    import bpy
    mat=bpy.data.materials.new(row["name"])
    mat["native53_source_name"]=row["name"];mat["native53_mode"]=row["mode"]
    mat["native53_export_tint_srgb"]=row["export_tint_srgb"]
    mat["native53_export_emission_factor"]=row["emission_factor"]
    mat.diffuse_color=(*srgb_to_linear(row["export_tint_srgb"]),1.)
    mat.use_nodes=True;nodes=mat.node_tree.nodes;links=mat.node_tree.links
    p=next(n for n in nodes if n.type=="BSDF_PRINCIPLED")
    p.inputs["Base Color"].default_value=mat.diffuse_color;p.inputs["Roughness"].default_value=.7
    p.inputs["Specular IOR Level"].default_value=.08
    uv=nodes.new("ShaderNodeTexCoord")
    G=_Graph.__new__(_Graph);G.tree=mat.node_tree;G.N=nodes;G.L=links;G.idx=0
    def path(rel):return Path(texture_folder)/Path(rel).name if texture_folder else Path(source_root)/rel
    if row["texture"]:
        tex=G.image(path(row["texture"]),uv.outputs["UV"]);links.new(tex.outputs["Color"],p.inputs["Base Color"])
    if row["emission"]:
        tex=G.image(path(row["emission"]),uv.outputs["UV"]);links.new(tex.outputs["Color"],p.inputs["Emission Color"])
        p.inputs["Emission Strength"].default_value=row["emission_factor"]
    return mat

def bind_blender_materials(objects,plan,*,preview=True,export_uv=False,texture_folder=None):
    """Assign shaders on caller-owned mesh objects. OBJECT-linked overrides avoid
    mutating any shared raw-source material array. Visibility applies only to
    optional native facial parts. Export UV remap requires owned mesh data.
    """
    if preview and export_uv:raise ValueError("Live Studio preview uses raw UV; export UVs use a different material")
    if not preview and plan["basis"]:raise ValueError("Native editor cannot export basis-only preview")
    if not preview and plan["contact_shadow"]>0 and texture_folder is None:
        raise ValueError("Native exported BodyTone needs UV-baked texture folder")
    if isinstance(objects,dict):objects=list(objects.values())
    rows=plan["materials"];cache={};report={"bound_objects":{},"iris_remapped_loops":{}}
    for obj in objects:
        if obj.type!="MESH":continue
        mesh_name=obj.name.split(".")[0]
        if mesh_name not in CORE+FACE_PARTS:continue
        labels=[]
        for slot in obj.material_slots:
            if slot.material is None:raise ValueError("Native source has an empty material")
            n=slot.material.get("native53_source_name") or role_material_name(mesh_name,slot.material.name)
            labels.append(n)
        hidden=mesh_name not in plan["visible"]
        if not preview and hidden:
            obj.hide_render=True
            try:obj.hide_set(True)
            except RuntimeError:pass
            report["bound_objects"][obj.name]={"materials":labels,"visible":False,"export_skipped":True}
            continue
        if export_uv:
            if obj.data.users>1:raise ValueError("Export iris UV requires independently owned mesh")
            report["iris_remapped_loops"][obj.name]=remap_iris_uv_mesh(obj,plan)
        for idx,n in enumerate(labels):
            if n not in cache:
                cache[n]=create_preview_material(rows[n],plan["source_root"]) if preview else create_export_material(rows[n],plan["source_root"],texture_folder=texture_folder)
            slot=obj.material_slots[idx]
            slot.link="OBJECT";slot.material=cache[n]
        hidden=mesh_name not in plan["visible"]
        obj.hide_render=hidden
        try:obj.hide_set(hidden)
        except RuntimeError:pass
        report["bound_objects"][obj.name]={"materials":labels,"visible":not hidden}
    report["distinct_materials"]=list(cache)
    return report
