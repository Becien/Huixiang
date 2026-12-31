"""Shared local HTTP adapters. The host already checks path, Origin and the per-process token."""
import base64
def dispatch(s,op,r):
    from .workshop_io import validate
    validate(op,r)
    if op=='hx_lower_state':
        from .lower_service import view
        return view(s)
    if op=='hx_lower':
        from .lower_service import edit
        return edit(s,r['stamp'],r.get('values'),width_mm=r.get('width_mm'),replace=r.get('replace',False),commit=r.get('commit',False),mesh=True)
    if op=='hx_state':return s.status(mesh=True)
    if op=='hx_start':s.start(r.get('source','Base'),r.get('native'))
    elif op=='hx_apply':s.apply(r['stamp'],r['values'],True,r.get('native'),r.get('lashes','keep'))
    elif op=='hx_load':s.load(r['name'])
    elif op=='hx_import':s.import_recipe(r['recipe'])
    elif op=='hx_blend':
        from .mix import blend
        blend(s,r['stamp'],r['amount'],name=r.get('name'),recipe=r.get('recipe'))
    elif op=='hx_draft':return s.draft(r['stamp'],r['values'])
    elif op=='hx_save':return s.save(r['stamp'],r['name'])
    elif op=='hx_rim_target':
        from .rim_target import solve
        return solve(s,r['stamp'],r['values'],r.get('side','both'),r['target'])
    elif op=='hx_lash_source':return s.lash_source(r['stamp'])
    elif op=='hx_trial':
        from .trial_bridge import for_web
        return for_web(s,r)
    elif op=='hx_review':
        from .design_review import review
        return review(s,r['stamp'])
    elif op=='hx_finish':
        from .finish import finish
        return finish(s,r['stamp'],r.get('mode','auto'),r.get('commit',False),True)
    elif op=='hx_export':
        from .finish import export
        return export(s,r['stamp'],r.get('purpose','auto'),r.get('name'))
    elif op=='hx_render':
        file=s.render(r['stamp'],r['yaw'],r.get('size',768),r.get('clay',False),r.get('parts',True),r.get('before',False),r.get('trial',False),r.get('socket',False))
        return dict(stamp=r['stamp'],image='data:image/png;base64,'+base64.b64encode(file.read_bytes()).decode('ascii'))
    else:raise ValueError('未知定型操作。')
    return s.status(mesh=True)
