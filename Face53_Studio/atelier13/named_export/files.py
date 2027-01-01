# SPDX-License-Identifier: GPL-3.0-or-later
"""Name-safe, relocatable character exports. No dependencies outside Python."""
import contextlib, hashlib, json, os, re, stat, shutil, unicodedata, uuid
from datetime import datetime
from pathlib import Path
HERE=Path(__file__).resolve().parent
APP=HERE.parents[2]
SCHEMA='huixiang.character/1'
ENTRY='Character.json'
_RESERVED={'CON','PRN','AUX','NUL','CLOCK$','CONIN$','CONOUT$'}|{x+i for x in ('COM','LPT') for i in '0123456789¹²³'}
def require(ok,msg):
    if not ok:raise ValueError(str(msg))
def checkname(value):
    require(type(value) is str and 0<len(value)<=64 and value==value.strip() and not value.startswith('.') and not value.endswith('.'),'角色名须为 1 至 64 个字符，不能以点或空白开头或结尾。')
    require(not set(value)&set('<>:"/\\|?*') and all(not unicodedata.category(c).startswith('C') for c in value),'角色名不能含路径、控制符或文件名禁用字符。')
    require(value.split('.')[0].strip().upper()not in _RESERVED and value.casefold() not in ('素体','历史版本','.hx-jobs'),'该名称为设备或输出目录保留名。')
    return value
def require_id(value):
    require(type(value)is str and re.fullmatch('[a-zA-Z0-9]{1,48}',value),'角色编号应为字母或数字。')
    return checkname(value)
def default_root():
    custom=os.environ.get('HUIXIANG_EXPORT_ROOT')
    if custom:
        p=Path(custom);require(p.is_absolute(),'HUIXIANG_EXPORT_ROOT 需要绝对路径。')
        return p
    work=os.environ.get('WHOLE53_WORK')
    if work and Path(work).resolve()!=(APP/'workspace').resolve():return Path(work).resolve()/'portraits'/'exports'
    if APP.parent.name=='脱离Unity的捏人工具':return APP.parent.parent/'绘相素体'
    return APP/'素体导出'
def nocross(p):
    if not p.exists() and not p.is_symlink():return
    flags=getattr(p.lstat(),'st_file_attributes',0)
    require(not p.is_symlink() and not flags&getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',0x400),'目录或文件包含重定向，已停止导出。')
def safechild(base,rel):
    require(type(rel)is str and rel and '\\'not in rel and ':' not in rel and not rel.startswith('/'),'无效的资源路径。')
    p=base
    for w in rel.split('/'):
        require(w not in ('','.','..')and w.strip()==w and not w.endswith('.'),'资源路径越界。')
        p=p/w;nocross(p)
    require(p.resolve().is_relative_to(base.resolve()),'资源不在角色目录中。')
    return p
def single(base,name):
    require(isinstance(name,str)and '/'not in name,'需要文件名。')
    return safechild(base,name)
def get(path):
    return json.loads(Path(path).read_text('utf-8-sig'))
def put(path,value):
    Path(path).write_bytes((json.dumps(value,ensure_ascii=False,allow_nan=False,indent=2)+'\n').encode('utf8'))
def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb')as f:
        for chunk in iter(lambda:f.read(1<<20),b''):h.update(chunk)
    return h.hexdigest()
def inventory(root):
    output={};caps=set()
    def scan(folder):
        for p in sorted(folder.iterdir(),key=lambda x:x.name):
            nocross(p)
            if p.is_dir():scan(p);continue
            require(p.is_file(),'无法收录特殊文件。')
            rel=p.relative_to(root).as_posix()
            if rel==ENTRY:continue
            require(rel.casefold()not in caps,'重名资产 '+rel)
            caps.add(rel.casefold())
            output[rel]={'bytes':p.stat().st_size,'sha256':sha(p)}
    scan(root);return output
def receipt(folder,doc,action,backup=None):
    result=dict(name=doc['name'],folder=str(folder),manifest=str(folder/ENTRY),kind=doc['kind'],action=action,
       fitId=doc.get('fitId'),verified=True,fileCount=len(doc['files'])+1,bytes=sum(s['bytes']for s in doc['files'].values())+(folder/ENTRY).stat().st_size)
    if 'runtime'in doc:result['runtime']=doc['runtime']
    if 'entry'in doc:result['entry']=str(folder/doc['entry'])
    if backup is not None:result['previous']=str(backup)
    return result
def verify(path,strict_name=False):
    folder=Path(path);nocross(folder)
    require(folder.is_dir(),'请选择包含 Character.json 的角色文件夹。')
    doc=get(single(folder,ENTRY))
    require(doc.get('schema')==SCHEMA,'不是绘相命名导出。')
    name=checkname(doc['name'])
    require(not strict_name or name==folder.name,'原有文件夹与角色名不符，已保留原件。')
    known=doc['files']
    actual=inventory(folder)
    require(isinstance(known,dict)and known and known==actual,'角色文件有缺失、变化或额外文件，请检查后再试。')
    require(doc.get('entry')in actual,'入口文件丢失。')
    require(doc.get('kind')=='base'and doc==native_card(folder,name),'需要完整的素体导出目录。')
    return receipt(folder,doc,'verified')
def native_card(path,name):
    result=get(path/'export.json')
    require(result.get('bones')==89 and result.get('fitId') and result['editable_blend_sha256']==sha(path/'Human89_Character.blend'),'素体或身份核验失败。')
    require(get(path/'Portrait.hx.json')['version']==result['portrait_version'],'配方版本不符。')
    # Keep pre-LOD named exports verifiable. New exports require the library in session.py.
    if 'bodyLOD' in result or (path/'BodyLOD.blend').exists():
        lod=result.get('bodyLOD',{})
        require(lod.get('schema')=='huixiang.body-lod/1' and lod.get('file')=='BodyLOD.blend'
                and lod.get('fitId')==result['fitId'] and lod.get('rigData_sha256')==result['rigData_sha256']
                and lod.get('surface')==result['surfaceRevision'] and set(lod.get('levels',{}))=={'Field','Lite'}
                and lod.get('sha256')==sha(single(path,'BodyLOD.blend')),'人体分档与素体来源不符。')
    card=dict(schema=SCHEMA,name=name,kind='base',fitId=result['fitId'],bones=result['bones'],
           entry='export.json',editable='Human89_Character.blend',recipe='Portrait.hx.json',files=inventory(path))
    from native53.rig_profile import metadata
    want=metadata('human89')
    require(all(result.get(k)==want[k] for k in ('rigProfile','rigSchema','boneNames','boneParents','rigData_sha256')),'89 bone contract does not match export')
    card.update(rigProfile=result['rigProfile'],rigSchema=result['rigSchema'],rigData_sha256=result['rigData_sha256'])
    return card
@contextlib.contextmanager
def workspace(parent,name):
    """Reserve a single name, and build on the destination volume, away from the final directory."""
    checkname(name)
    parent=Path(parent).absolute();nocross(parent)
    parent.mkdir(exist_ok=True,parents=True)
    parent=parent.resolve(strict=True)
    require(parent.is_dir(),'输出根目录无效。')
    target=single(parent,name)
    if target.exists():
        require(target.is_dir()and (target/ENTRY).is_file(),'已存在同名文件或非绘相文件夹，不会覆盖。请换一个名称或目录。')
        verify(target,True)
    ticket=parent/('.hx-'+hashlib.sha256(name.casefold().encode()).hexdigest()[:18]+'.lock')
    try:token=ticket.open('xb')
    except FileExistsError:raise ValueError('同名角色正在导出。若先前意外退出，请先检查导出任务及锁文件。') from None
    try:
        with token:token.write(str(os.getpid()).encode('ascii'))
        # Python 3.13+ uses a private Windows ACL for mkdtemp. A renamed
        # child would keep that ACL, so create the job under its real parent
        # with ordinary inheritance and a collision-resistant temporary name.
        tmp=parent/('.hx-build-'+uuid.uuid4().hex)
        tmp.mkdir(mode=0o755)
        try:yield tmp,target
        finally:
            nocross(tmp)
            if tmp.is_dir()and tmp.resolve().parent==parent and re.fullmatch(r'\.hx-build-[a-f0-9]{32}',tmp.name):
                shutil.rmtree(tmp)
    finally:
        if ticket.is_file()and not ticket.is_symlink()and ticket.read_bytes()==str(os.getpid()).encode('ascii'):ticket.unlink()
def install(tmp,target,card):
    """Publish only a verified staging folder. Preserve user-owned and modified folders."""
    payload=tmp/'data'
    require(payload.resolve().parent==tmp.resolve() and tmp.parent==target.parent,'导出暂存区无效。')
    require(target.name==card['name'],'角色名与输出位置不符。')
    put(payload/ENTRY,card)
    verify(payload)
    old=None
    nocross(target)
    if target.exists():
        verify(target,True)
        before=get(target/ENTRY)
        require(before['kind']==card['kind']and before.get('id')==card.get('id'),'同名目录属于其他角色或其他导出类型，未替换。')
        if before==card:return receipt(target,card,'unchanged')
        folder=single(target.parent,'历史版本')
        stamp=datetime.now().strftime('%Y%m%d-%H%M%S-%f')
        old=folder/stamp/target.name
        old.parent.mkdir(parents=True,exist_ok=False)
        require(old.resolve().is_relative_to(target.parent.resolve()) and not old.exists(),'无法备份原版。')
        target.rename(old)
    try:
        require(not target.exists()and not target.is_symlink(),'导出时出现同名文件。')
        payload.rename(target)
    except BaseException:
        if old and not target.exists():old.rename(target)
        raise
    return receipt(target,card,'updated'if old else 'created',old)
