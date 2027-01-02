# SPDX-License-Identifier: GPL-3.0-or-later
"""Canonical output names. Never reorder the donor weights, parents or bind matrices."""
import hashlib
import json

# Blender object and Armature datablock have separate namespaces. Neither
# the donor's object label nor the FBX transport filename is a joint name.
ARMATURE = 'Human89Rig'
NATIVE_FORMAT = 'Human89 v3'


def label_armature(obj):
    """Only call for a generated Human89 rig inside an isolated export scene."""
    if obj.type != 'ARMATURE' or len(obj.data.bones) != 89:
        raise ValueError('Expected generated Human89 armature')
    obj.name = ARMATURE
    obj.data.name = ARMATURE
    if obj.name != ARMATURE or obj.data.name != ARMATURE:
        raise ValueError('Generated armature name collision: '+ARMATURE)


SCHEMA = 'huixiang.body-rig/3'
LEGACY = 'huixiang.body-rig/2'
# The first 53 logical slots include a non-Humanoid scene root. The relative
# positions of the five donor chains establish little finger -> thumb order.
FINGERS = ('Little', 'Ring', 'Middle', 'Index', 'Thumb')
PHALANGES = ('Proximal', 'Intermediate', 'Distal')


def aliases():
    rename = dict(Global='Root', LowerBack='Spine', Spine='Chest', Spine1='UpperChest',
                  Neck1='NeckAssist', Spine2='UpperChestAssist')
    for side in ('Left', 'Right'):
        for old, new in (
            ('UpLeg', 'UpperLeg'), ('Leg', 'LowerLeg'), ('ToeBase', 'Toes'),
            ('Arm', 'UpperArm'), ('ForeArm', 'LowerArm'),
            ('ToeBase0' if side == 'Left' else 'Toes0', 'FootArch'),
            ('BodyBigToe1', 'BigToeProximal'), ('BodyBigToe2', 'BigToeDistal'),
            ('BodyLongToe1', 'SecondToe'), ('BodyMiddleToe1', 'ThirdToe'),
            ('BodyRingToe1', 'FourthToe'), ('BodyPinkyToe1', 'LittleToe')
        ):
            rename[side+old] = side+new
        for old, new in (('Arm', 'UpperArm'), ('ForeArm', 'LowerArm')):
            for suffix in ('Adjust', 'Twist01', 'Twist02', 'Twist03'):
                rename[side+old+suffix] = side+new+suffix
        for i, finger in enumerate(FINGERS, 1):
            for j, phalanx in enumerate(PHALANGES, 1):
                rename[f'{side}HandFinger{i:02}_{j:02}'] = side+finger+phalanx
    return rename


def public(raw):
    table=aliases()
    names=raw['names']
    if raw['schema']!=LEGACY or len(names)!=89 or not set(table)<=set(names):
        raise ValueError('Unrecognized donor order or naming revision')
    # One simultaneous substitution. In particular, the old Spine and the
    # newly named Spine are different logical joints, never rename by substring.
    mapped=[table.get(n,n) for n in names]
    if len(set(mapped))!=len(names) or mapped[0]!='Root':
        raise ValueError('Non-bijective Human89 name table')
    parent={table.get(n,n):table.get(p,p) for n,p in raw['parents'].items()}
    if list(map(names.index,[raw['parents'][n] for n in names[1:]]))!=[
            mapped.index(parent[n]) for n in mapped[1:]]:
        raise ValueError('Binding hierarchy changed during name projection')
    return {**raw,'schema':SCHEMA,'names':mapped,'parents':parent}


def fingerprint(names):
    return hashlib.sha256(json.dumps([SCHEMA,names],separators=(',',':')).encode('ascii')).hexdigest()
