"""Independent native Human53 parameter state.

Source: assets/native_source/profile.json, Runtime/CharacterCustomizationData.cs,
CustomizationProfile.cs, PresetFiles.cs and CustomizePanel.cs. Does not run Unity.
Raw source stays immutable; four obsolete controls are retired and four new bone controls replace them.
The original inactive fields remain in the native preset payload, not new sliders.
"""
from __future__ import annotations
import copy
import json
import math
from pathlib import Path

SOURCE_ROOT = Path(__file__).resolve().parents[1] / 'assets' / 'native_source'
PROFILE = json.loads((SOURCE_ROOT / 'profile.json').read_text(encoding='utf-8-sig'))
# Immutable source profile stays available for validating historical recipe data.
SOURCE_FIELDS = {f['id']: f for f in PROFILE['fields']}
RETIRED_SHAPES = ('Bust.Height', 'Bust.Spacing', 'Bust.Upper', 'Bust.Breadth')
RETIRED_VOLUME = ('CustomizeSuperBoobs','CustomizeHyperBoobs')
RETIRED = RETIRED_SHAPES + RETIRED_VOLUME
WIDTH = 'Bust.OuterWidth'
CHEST_REVISION = 'huixiang_chest_revision'
CHEST_POSE_FIELDS = {
    'ChestPose.Angle': ('胸部角度','向下','向上'),
    'ChestPose.Spacing': ('胸部间距','靠拢','分开'),
    'ChestPose.Horizontal': ('胸部水平位置','向内','向外'),
    'ChestPose.Vertical': ('胸部垂直位置','向下','向上'),
}
FIELDS = {k:dict(f) for k,f in SOURCE_FIELDS.items() if k not in RETIRED}
FIELDS['CustomizeNipple'].update(initial=0, target='Detail_Big', low='0 mm', high='6 mm')
FIELDS['CustomizeBoobs'].update(max=150,high='150')
FIELDS[WIDTH]=dict(id=WIDTH,label='外扩程度',low='收窄',high='外扩',tab='胸型',group='形态',min=0,max=100,initial=50,toggle=False,target='Dedicated bilateral transverse geometry')
for k,(name,low,high) in CHEST_POSE_FIELDS.items():
    FIELDS[k] = dict(id=k, label=name, low=low, high=high, tab='胸型',group='胸骨调整（89骨）',
                     min=0,max=100,initial=50,toggle=False,target='Left/Right Inner/OuterBreast')
IDS = tuple(FIELDS)

FORMS = {f['name']: tuple(f['values']) for f in PROFILE['forms']}
FORM_AXES = ('Bust.Height', 'Bust.Spacing', 'Bust.Upper', 'Bust.Breadth', 'Bust.Depth')
_LABELS = {}
for _f in FIELDS.values():
    _LABELS.setdefault(_f['label'], []).append(_f['id'])
assert len(IDS)==71 and len(PROFILE['fields'])==72

# Defaults of the legacy-inactive CharacterCustomizationData fields, retained
# verbatim in saved native presets. They are deliberately excluded from FIELDS.
_INACTIVE_DEFAULTS = {
    'CustomizeInmou1': 0, 'CustomizeInmou2': 50,
    'CustomizeInmouColorR': 0, 'CustomizeInmouColorG': 0, 'CustomizeInmouColorB': 0,
    'CustomizeFutanariSaoSize': 0, 'CustomizeFutanariTamaSize': 50,
    'CustomizeFutanariStraight': 0, 'CustomizeFutanariKitouSize': 0,
    'CustomizeFutanariWidth': 0, 'CustomizeFutanariTamaVisible': True,
    'CustomizeEyeOpenness': 0, 'CurrentHair': 0, 'BodyPaintTypeDict': [],
    'HairCustomizeDataDict': [{'HairType': 0, 'TextureId': 0, 'R': 255, 'G': 255, 'B': 255, 'ShadeColor': 0}],
}
assert set(_INACTIVE_DEFAULTS) == set(PROFILE['inactive'])

def _slot(pid):
    if '.' in pid:
        group, key = pid.split('.', 1)
        return group.lower(), key
    return 'values', pid

def _set(doc, pid, value):
    group, key = _slot(pid)
    doc[group][key] = value

def _read(doc, pid):
    group, key = _slot(pid)
    return doc[group][key]

def default_preset():
    """Complete native v2 preset of C# field initializer values."""
    p = {'version': 2, 'profile': PROFILE['id'], 'revision': PROFILE['revision'],
         'values': copy.deepcopy(_INACTIVE_DEFAULTS), 'form': {}, 'bust': {}, 'limb': {},
         'originalIris': False, 'chestpose':{}, CHEST_REVISION:3}
    # Retain old v2 keys with neutral defaults as inert historical data.
    for key in RETIRED: _set(p,key,SOURCE_FIELDS[key]['initial'])
    for pid, f in FIELDS.items():
        initial = bool(f['initial']) if f['toggle'] else int(f['initial'])
        _set(p, pid, initial)
    return p

def _check_field(pid, raw, *, preset=False, historical=False):
    f = SOURCE_FIELDS.get(pid) if historical and pid in SOURCE_FIELDS else (FIELDS.get(pid) or SOURCE_FIELDS[pid])
    if f['toggle']:
        if type(raw) is bool:
            return raw
        if not preset and type(raw) is int and raw in (0, 1):
            return bool(raw)
        raise ValueError(f'{pid}: expected boolean' + ('' if preset else ' or integer 0/1'))
    if type(raw) is not int or not f['min'] <= raw <= f['max']:
        raise ValueError(f"{pid}: expected integer in [{f['min']},{f['max']}]")
    return raw

def validate_preset(preset):
    """Validate before touching state. Return independent normalized v2 copy.

    Mirrors native decoder: original v2 profile/revision exact, known fields use
    exact integer/boolean JSON types, missing limb object remains compatible at
    native default ArmLength=50. Original v1 is accepted with C# legacy form
    defaults and missing old nested form/bust fields. Extra JSON fields survive
    this offline port rather than being discarded; inactive keys are never
    interpreted as active controls.
    """
    if not isinstance(preset, dict):
        raise ValueError('Preset must be a JSON object')
    try:
        blob = json.dumps(preset, ensure_ascii=False, allow_nan=False)
    except (ValueError, TypeError) as e:
        raise ValueError('Preset contains non-JSON or nonfinite values') from e
    if len(blob) > 1024 * 1024:
        raise ValueError('Preset exceeds native JSON size limit')
    doc = copy.deepcopy(preset)
    ver = doc.get('version')
    legacy = type(ver) is int and ver == 1 and doc.get('profile') == 'akagi-manaka-v1'
    if not legacy and (type(ver) is not int or ver != 2 or doc.get('profile') != PROFILE['id'] or doc.get('revision') != PROFILE['revision']):
        raise ValueError('Original preset profile/revision mismatch')
    if not isinstance(doc.get('values'), dict):
        raise ValueError('Missing original preset values')
    rev=doc.get(CHEST_REVISION)
    if rev is not None and (type(rev) is not int or rev not in (2,3)):
        raise ValueError('不支持此胸部滑块版本。')
    p = default_preset()
    p.update({k: copy.deepcopy(v) for k, v in doc.items() if k not in ('values', 'form', 'bust', 'limb','chestpose', 'version', 'profile', 'revision', 'originalIris',CHEST_REVISION)})
    p['values'].update(doc['values'])
    if legacy and doc.get('form') is None:
        p['form'].update({'Round': 0, 'Width': 50, 'Height': 50, 'Jaw': 50, 'Back': 50})
    for group in ('form', 'bust', 'limb','chestpose'):
        raw = doc.get(group)
        if raw is not None and not isinstance(raw, dict):
            raise ValueError('Invalid preset ' + group)
        if isinstance(raw, dict):
            p[group].update(raw)
    raw_iris = doc.get('originalIris')
    if raw_iris is not None and type(raw_iris) is not bool:
        raise ValueError('originalIris must be boolean')
    p['originalIris'] = bool(raw_iris) if raw_iris is not None else False
    for pid in (*SOURCE_FIELDS,*CHEST_POSE_FIELDS,WIDTH):
        group, key = _slot(pid)
        if (pid in CHEST_POSE_FIELDS and rev is None) or (pid==WIDTH and rev!=3):continue
        if rev==3 and pid in RETIRED and (not isinstance(doc.get(group),dict) or key not in doc[group]):continue
        raw = doc.get(group)
        if group == 'limb' and raw is None:
            continue
        if legacy and group != 'values' and (raw is None or key not in raw or raw[key] is None):
            continue
        if not isinstance(raw, dict) or key not in raw:
            raise ValueError('Missing original preset field ' + pid)
        _set(p, pid, _check_field(pid, raw[key], preset=True,historical=rev!=3))
    if rev!=3:
        _set(p,WIDTH,50)
        # Old extra-volume knobs were additive, but their region/shape is now
        # the single authored native volume axis, capped at 150. Archive all
        # previous values; do not pretend out-of-range shapes were reproduced.
        v=p['values'];old_main=v['CustomizeBoobs'];extra=v['CustomizeSuperBoobs'];hyper=v['CustomizeHyperBoobs']
        integrated=old_main+2*extra+4*hyper
        old_local=v['CustomizeNipple'];old_pose=copy.deepcopy(p['chestpose'])
        if rev is None:
            p['legacy_chest_controls']={**{k:_read(p,k) for k in RETIRED_SHAPES},'CustomizeNipple':old_local}
            t=min(1,max(0,integrated/50));fraction=t*t*(2-t)
            length_mm=max(0,old_local-50)*.06*fraction*(v['CustomizeHeight']/160.)
            for key in CHEST_POSE_FIELDS:_set(p,key,50)
        else:
            length_mm=old_local*.1
            # Previous 0..100 -> 0..1; map to symmetric 0..100 -> -1..1.
            for key in ('Horizontal','Vertical'):p['chestpose'][key]=round(50+old_pose[key]/2)
        v['CustomizeBoobs']=min(150,integrated)
        v['CustomizeNipple']=min(100,round(length_mm*100/6))
        p['legacy_chest_v3_migration']={'from':rev or 1,'values':{'CustomizeBoobs':old_main,'CustomizeSuperBoobs':extra,'CustomizeHyperBoobs':hyper,'CustomizeNipple':old_local},'chestpose':old_pose,
              'oldIntegrated':integrated,'newVolume':v['CustomizeBoobs'],'volumeClipped':integrated>150,'oldLocalMm':length_mm,'localClipped':length_mm>6}
    return p

def flat_values(preset, *, validate=False):
    """Public 71-value mapping; native MCP reports switches as integer 0/1."""
    p = validate_preset(preset) if validate else preset
    return {pid: int(_read(p, pid)) for pid in IDS}

def active_control_specs(profile=None):
    from .rig_profile import selected
    legacy=selected(profile)=='human53'
    return [copy.deepcopy(f) for k,f in FIELDS.items() if not legacy or k not in CHEST_POSE_FIELDS]

def disabled_fields(preset):
    v = flat_values(preset)
    disabled = set()
    from .rig_profile import selected
    if selected()=='human53':disabled.update(CHEST_POSE_FIELDS)
    if v['CustomizeAdjustHeight']:
        disabled.update(('CustomizeHead', 'CustomizeLoliFace'))
    if not v['CustomizeOddEye']:
        disabled.add('CustomizeEyeLeftPattern')
    if preset['originalIris']:
        disabled.update(('CustomizeEyePattern', 'CustomizeEyeLeftPattern'))
    if v['CustomIsSkinColorFree']:
        disabled.add('CustomizeSkinColor')
    else:
        disabled.update(('CustomizeSkinColorR', 'CustomizeSkinColorG', 'CustomizeSkinColorB'))
    return [pid for pid in IDS if pid in disabled]

def active_form(preset):
    v = flat_values(preset)
    shape = tuple(50 if k in RETIRED else v[k] for k in FORM_AXES)
    return next((name for name, vals in FORMS.items() if vals == shape), None)

def _resolve(pid):
    if pid in FIELDS:
        return pid
    ids = _LABELS.get(pid, [])
    if len(ids) == 1:
        return ids[0]
    if ids:
        raise ValueError('Ambiguous original control label; use stable ID: ' + str(pid))
    raise ValueError('Unknown or inactive original control: ' + str(pid))

class NativeState:
    """Transactional, history-backed current 71-control state. No mesh engine
    runs here. get_state intentionally omits measured geometry and native render
    data; callers must compute them from actual evaluated geometry.
    """
    def __init__(self, preset=None):
        self._preset = default_preset() if preset is None else validate_preset(preset)
        self._undo = []
        self._redo = []
        self._name = 'Base'
        self._dirty = preset is not None
        self.basis = False
        self.clay = False
        self.parts = True
    @property
    def preset(self):
        return copy.deepcopy(self._preset)
    @property
    def can_undo(self):
        return bool(self._undo)
    @property
    def can_redo(self):
        return bool(self._redo)
    def _snapshot(self):
        return self.preset, self._name, self._dirty
    def _remember(self):
        self._undo.append(self._snapshot())
        del self._undo[:-64]
        self._redo.clear()
    def _commit(self, p, *, force=False, name=None, dirty=True):
        if p == self._preset and not self.basis and not force:
            return self.get_state()
        self._remember()
        self._preset = p
        self.basis = False
        if name is not None:
            self._name = name
        self._dirty = dirty
        return self.get_state()
    def set_controls(self, values):
        if not isinstance(values, dict) or not values:
            raise ValueError('set_controls requires a nonempty mapping')
        resolved = {}
        for label, value in values.items():
            pid = _resolve(label)
            if pid in resolved:
                raise ValueError('Duplicate original control alias: ' + pid)
            resolved[pid] = _check_field(pid, value)
            if pid in CHEST_POSE_FIELDS:
                from .rig_profile import selected
                if selected()=='human53' and value!=FIELDS[pid]['initial']:
                    raise ValueError('胸骨调节仅适用于89骨；旧53骨没有胸骨。')
        p = self.preset
        for pid, value in resolved.items():
            # Gate controls are stored even disabled; source evaluation determines
            # whether they affect actual geometry/appearance at current settings.
            _set(p, pid, value)
        return self._commit(p)
    def load_preset(self, preset, name=None):
        p = validate_preset(preset)
        return self._commit(p, force=True, name=name or self._name, dirty=name is None)
    import_preset = load_preset
    def read_preset(self):
        return self.preset
    def reset(self):
        self.clay = False
        self.parts = True
        return self._commit(default_preset(), force=True, name='Base', dirty=False)
    def reset_control(self, control):
        pid = _resolve(control)
        f = FIELDS[pid]
        return self.set_controls({pid: bool(f['initial']) if f['toggle'] else f['initial']})
    def original_head(self):
        p = self.preset
        p['form'].update({'Round': 0, 'Width': 50, 'Height': 50, 'Jaw': 50, 'Back': 50})
        return self._commit(p, force=True)
    def zero_volume(self):
        return self.set_controls({'CustomizeBoobs':0})
    def apply_form(self, name):
        if name not in FORMS:
            raise ValueError('Unknown original named chest form')
        p = self.preset
        for pid, value in zip(FORM_AXES, FORMS[name]):
            if pid in RETIRED and value!=50:raise ValueError('此旧胸型模板依赖已停用形态；请使用当前胸骨控件。')
            if pid not in RETIRED:_set(p, pid, value)
        return self._commit(p, force=True)
    def set_original_iris(self, enabled):
        if type(enabled) is not bool:
            raise ValueError('originalIris must be boolean')
        p = self.preset
        p['originalIris'] = enabled
        return self._commit(p)
    def set_basis(self, enabled):
        if type(enabled) is not bool:
            raise ValueError('basis must be boolean')
        self.basis = enabled
        return self.get_state()
    def _restore(self, source, dest):
        if source:
            dest.append(self._snapshot())
            self._preset, self._name, self._dirty = source.pop()
            self.basis = False
        return self.get_state()
    def undo(self):
        return self._restore(self._undo,self._redo)
    def redo(self):
        return self._restore(self._redo,self._undo)
    def edit(self, name, control=None):
        if name == 'reset_control':
            return self.reset_control(control)
        if name not in ('base','undo','redo','original_head','zero_volume'):
            raise ValueError('Unknown original edit action')
        return (self.reset if name=='base' else getattr(self,name))()
    def list_controls(self, tab=None):
        if tab is not None and tab not in ('体型','胸型','脸部','色彩'):
            raise ValueError('Unknown original tab')
        v = flat_values(self._preset)
        d = set(disabled_fields(self._preset))
        return [dict(copy.deepcopy(f), value=v[f['id']], disabled=f['id'] in d)
                for f in active_control_specs() if tab is None or f['tab']==tab]
    def get_state(self):
        # Import lazily to avoid module cycle; auxiliaries mathematically derived.
        from .shape_driver import evaluate
        result = evaluate(self._preset, basis=self.basis)
        return {'name': self._name, 'dirty': self._dirty,
                'values': flat_values(self._preset),
                'linkedOrDisabled': disabled_fields(self._preset),
                'form': active_form(self._preset) or '自定义',
                'volume': result['integrated'], 'shade': result['shadow'],
                'basis':self.basis, 'clay':self.clay, 'parts':self.parts,
                'originalIris': self._preset['originalIris'],
                'undo': self.can_undo, 'redo': self.can_redo,
                'implementation':'native53-offline-parameter-evaluator',
                'geometry_verified': False}
