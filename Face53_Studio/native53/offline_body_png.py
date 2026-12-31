"""Narrow, offline RGB8 PNG compatibility path for native BodyShadeBake.
Blender 5.3 stock embeds Python 3.13 but not Pillow. The two immutable native
assets are 4096² BodyTone and 2048² RibMask, RGB8, non-interlaced. Decode raw
channels using Blender's existing image decoder, exactly preserve the old
Pillow integer separable 2× bilinear interpolation, and write RGB8 without
applying a display transform. Reject unsupported image layouts explicitly.
This is not an alternate pigment/shader/geometry implementation.
"""
from pathlib import Path
import struct
import zlib
import numpy as np

PNG=b'\x89PNG\r\n\x1a\n'

def read_rgb8(path):
    import bpy
    path=Path(path)
    with path.open('rb') as f:
        h=f.read(29)
    if len(h)!=29 or h[:8]!=PNG or h[8:16]!=b'\x00\x00\x00\rIHDR':
        raise ValueError(f'Offline body bake needs a PNG IHDR: {path.name}')
    w,h,depth,kind,compression,filtering,interlace=struct.unpack('>IIBBBBB',h[16:29])
    if min(w,h)<=0 or max(w,h)>8192 or (depth,kind,compression,filtering,interlace)!=(8,2,0,0,0):
        raise ValueError(f'Offline body bake supports non-interlaced RGB8 native PNG only: {path.name}')
    # Always allocate a distinct image; never mutate or delete caller images.
    img=bpy.data.images.load(str(path.resolve()),check_existing=False)
    try:
        img.colorspace_settings.name='Non-Color'
        if tuple(img.size)!=(w,h) or len(img.pixels)!=w*h*4:
            raise ValueError(f'Unexpected Blender RGB8 decode dimensions: {path.name}')
        data=np.empty(w*h*4,dtype=np.float32)
        img.pixels.foreach_get(data)
        rgb=np.rint(data.reshape(h,w,4)[::-1,:,:3]*255.).astype(np.uint8)
        return rgb
    finally:
        bpy.data.images.remove(img)

def resize2x_rgb8(a,width,height):
    """2× Pillow-compatible resize; integer half-up per separable pass, edge
    clamped, exact source dimensions are enforced rather than silently change
    rounding or resample other native asset formats."""
    a=np.asarray(a)
    h,w,c=a.shape
    if c!=3 or a.dtype!=np.uint8 or (width,height)!=(2*w,2*h):
        raise ValueError('Offline body bake needs the original 2× RGB8 mask ratio')
    a=a.astype(np.uint16)
    horizontal=np.empty((h,width,3),dtype=np.uint16)
    horizontal[:,0]=a[:,0];horizontal[:,-1]=a[:,-1]
    horizontal[:,1:-1:2]=(3*a[:,:-1]+a[:,1:]+2)//4
    horizontal[:,2:-1:2]=(a[:,:-1]+3*a[:,1:]+2)//4
    del a
    out=np.empty((height,width,3),dtype=np.uint8)
    out[0]=horizontal[0];out[-1]=horizontal[-1]
    out[1:-1:2]=(3*horizontal[:-1]+horizontal[1:]+2)//4
    out[2:-1:2]=(horizontal[:-1]+3*horizontal[1:]+2)//4
    return out

def _chunk(f,name,data):
    f.write(struct.pack('>I',len(data)));f.write(name);f.write(data)
    f.write(struct.pack('>I',zlib.crc32(data,zlib.crc32(name))&0xffffffff))

def write_rgb8(path,rgb):
    """Standard lossless RGB8 PNG, raw channel bytes, no color transformations.
    The prior Pillow Image.fromarray(...).save() also writes no color profile."""
    a=np.asarray(rgb)
    if a.ndim!=3 or a.shape[2]!=3 or a.dtype!=np.uint8:
        raise ValueError('Offline body bake output must be RGB8')
    h,w,_=a.shape
    with Path(path).open('xb') as f:
        f.write(PNG);_chunk(f,b'IHDR',struct.pack('>IIBBBBB',w,h,8,2,0,0,0))
        enc=zlib.compressobj(level=6);row=np.empty(w*3,dtype=np.uint8)
        for y in range(h):
            v=a[y].reshape(-1)
            row[:3]=v[:3];np.subtract(v[3:],v[:-3],out=row[3:])
            out=enc.compress(b'\x01'+row.tobytes())
            if out:_chunk(f,b'IDAT',out)
        tail=enc.flush()
        if tail:_chunk(f,b'IDAT',tail)
        _chunk(f,b'IEND',b'')


def load_pair(source,mask_path):
    rgb=read_rgb8(source);h,w=rgb.shape[:2]
    mask=resize2x_rgb8(read_rgb8(mask_path),w,h)
    return rgb,mask,write_rgb8
