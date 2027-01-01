"""Validate raw MCP and HTTP arguments before transport coercion."""
FIELDS={
 'huixiang_lower_face':{'stamp','values','width_mm','replace','commit','include_mesh'},
 'hx_lower':{'stamp','values','width_mm','replace','commit'},
 'huixiang_face_review':{'stamp'},
 'huixiang_lash_source':{'stamp'},
 'hx_lash_source':{'stamp'},
 'hx_rim_target':{'stamp','side','target','values'},
 'huixiang_rim':{'stamp','side','edges','target','form','preset','lashes','reset_lashes','commit'},
 'huixiang_style':{'stamp','style','amount','commit'},
 'huixiang_finish':{'stamp','mode','commit'},
 'huixiang_export':{'stamp','purpose','name'},
 'hx_review':{'stamp'},
 'huixiang_preview':{'stamp','yaw','size','clay','parts','before','trial','socket','frame'},
 'hx_render':{'stamp','yaw','size','clay','parts','before','trial','socket'},
 'hx_export':{'stamp','purpose','name'},
 'hx_trial':{'stamp','before','values','lashes','closure','checkLashes'},
 'hx_finish':{'stamp','mode','commit'}
}
def validate(name,args):
    if name not in FIELDS:return
    if type(args)!=dict or set(args)-FIELDS[name]:
        raise ValueError('参数名有误。可用字段为 '+', '.join(sorted(FIELDS[name]))+'。')
    if name in ('huixiang_export','hx_export')and args.get('name')is not None:
        from .named_export import checkname
        checkname(args['name'])
    if type(args.get('stamp'))!=str or not args['stamp']:
        raise ValueError('请使用当前提交标记。')
    for key in ('commit','replace','include_mesh','trial','before','parts','clay','socket','reset_lashes','checkLashes'):
        if key in args and type(args[key])is not bool:
            raise ValueError(key+' 仅接受 JSON 布尔值。')
    if 'width_mm'in args and args['width_mm']is not None and (type(args['width_mm'])not in (int,float) or not 0.<args['width_mm']<130.):
        raise ValueError('唇宽必须为正的毫米数。')
    if name in ('huixiang_lower_face','hx_lower')and args.get('values')is not None and type(args['values'])is not dict:
        raise ValueError('请提供下庭参数字典。')
    if 'size' in args and (type(args['size'])is not int or not 128<=args['size']<=2048):
        raise ValueError('图像边长应为 128 至 2048 之间的整数。')
    if 'yaw' in args and (type(args['yaw'])not in (int,float) or not -180<=args['yaw']<=180):
        raise ValueError('角度必须是 ±180° 以内的数字。')
    if 'amount'in args and (type(args['amount'])not in (float,int) or not 0<=args['amount']<=1):
        raise ValueError('amount 仅接受 0 至 1 之间的数字。')
    if 'form'in args and args['form']is not None and (type(args['form'])not in (int,float) or not -1<=args['form']<=1):
        raise ValueError('四边特征必须是 −1 到 1 的数值。')
    for k in ('edges','lashes','target'):
        if k in args and args[k]is not None and type(args[k])is not dict:raise ValueError(k+' 应为字典。')
    for k in ('style','mode','purpose','side'):
        if k in args and type(args[k])is not str:raise ValueError('请使用已列出的选项。')
