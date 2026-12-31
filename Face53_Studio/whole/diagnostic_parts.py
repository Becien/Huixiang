"""Preview-only semantic components, no geometry or preset mutation."""
PARTS=('Brows','Eyes','LashMain','UpperCrease','DarkCircle','Fangs')
def checked_hide_parts(value):
    if type(value) is not list or any(type(x) is not str or x not in PARTS for x in value):
        raise ValueError('Preview hide_parts must be a list of known semantic components: '+', '.join(PARTS))
    if len(value)!=len(set(value)):
        raise ValueError('Repeated preview diagnostic components')
    return [n for n in PARTS if n in value]
