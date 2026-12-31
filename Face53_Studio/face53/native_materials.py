"""Preserve Human53 native material descriptors and respect direct-FBX albedo
tints in preview only. Does not alter original images, shader graph or source FBX.
Exact Unity shader color-space and shadow ramp are not inferred.
"""
import math,re

def _rgba(o):
    if not isinstance(o,dict):raise ValueError('Missing Native material color')
    values=[float(o[k]) for k in ('x','y','z','w')]
    if any(not math.isfinite(v) or not 0<=v<=1.00001 for v in values):
        raise ValueError('Unsupported native color range')
    return tuple(values)

def tag_imported_materials(materials,surfaces):
    """Cross-check sidecar tint against original FBX imported Base Color default.
    Multiple import materials may get numeric suffixes. Preserve exact names and
    raw RGBA metadata without silently replacing material defaults.
    Returns details on all verified bindings; raises if a recognized original
    texture-linked material is inconsistent or sidecar inventory unknown.
    """
    by={s['name']:s for s in surfaces}
    if len(by)!=len(surfaces):raise ValueError('Duplicate original surface names')
    result={}
    for mat in materials:
        if not mat.use_nodes: continue
        name=mat.name if mat.name in by else re.sub(r'\.\d{3}$','',mat.name)
        if name not in by:continue
        s=by[name];tint=_rgba(s['tint']);shade=_rgba(s['shade'])
        p=next((n for n in mat.node_tree.nodes if n.type=='BSDF_PRINCIPLED'),None)
        if not p:raise ValueError('Original shader is not direct FBX Principled: '+mat.name)
        sock=p.inputs['Base Color']
        raw=tuple(sock.default_value)
        if max(abs(i-j) for i,j in zip(raw,tint))>1e-5:
            raise ValueError('Native FBX color and sidecar disagree: '+mat.name)
        link=sock.links[0] if sock.is_linked else None
        direct=bool(link and link.from_node.type=='TEX_IMAGE' and link.from_socket.name=='Color')
        if sock.is_linked and not direct:
            raise ValueError('Unexpected already-mixed material; cannot infer exact one-time tint: '+mat.name)
        if direct and s.get('texture'):
            from pathlib import PurePosixPath
            im=link.from_node.image
            # Native Blender FBX may suffix duplicate images; filepath is canonical.
            got=im.filepath.replace('\\','/').rsplit('/',1)[-1]
            if got!=s['texture']:
                raise ValueError('Original texture path mismatch: '+mat.name)
        mat['human53_native_surface']=name
        mat['human53_native_tint']=tint
        mat['human53_native_shade']=shade
        mat['human53_native_mode']=int(s['mode'])
        mat['human53_preview_multiply_tint']=direct
        result[mat.name]={'source_surface':name,'native_tint':tint,'native_shade':shade,'direct_texture':direct,'multiply_tint_in_preview':direct and any(abs(v-1)>1e-6 for v in tint[:3])}
    if set(x['source_surface'] for x in result.values())!=set(by):
        raise ValueError('Sidecar surface inventory differs from imported materials')
    return result

def tinted_albedo_for_preview(mat,princ,nt):
    """Return the existing albedo output or a single tint mix in a temporary
    preview duplicate. Caller must use returned color as its albedo. No edits on
    source material. For unlinked base default return None and use default.
    """
    sock=princ.inputs['Base Color']
    if not sock.is_linked:return None
    raw=sock.links[0].from_socket
    if not mat.get('human53_preview_multiply_tint',False):return raw
    if raw.node.type!='TEX_IMAGE' or raw.name!='Color':
        raise ValueError('Expected direct imported texture to avoid double-tint')
    tint=tuple(mat['human53_native_tint'])
    if all(abs(v-1)<1e-6 for v in tint[:3]):return raw
    mix=nt.nodes.new('ShaderNodeMixRGB')
    mix.name='Huixiang material tint (preview once)'
    mix.label='Raw native diffuse × albedo'
    mix.blend_type='MULTIPLY'
    mix.inputs[0].default_value=1.0
    nt.links.new(raw,mix.inputs[1])
    mix.inputs[2].default_value=tint
    return mix.outputs['Color']
