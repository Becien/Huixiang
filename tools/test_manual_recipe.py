"""Full manual file validation: source-only, no Blender, no user workspace."""
import copy
import json
from pathlib import Path
import runpy
import sys
import unittest
ROOT=Path(__file__).resolve().parents[1]/'Face53_Studio'
sys.path.insert(0,str(ROOT))
runpy.run_path(str(ROOT/'runtime_source_bootstrap.py'))['install'](ROOT)
from atelier13 import schema, lower_core, manual_recipe
from contour12.session import _recipe
from native53.state import NativeState

class ManualRecipeTests(unittest.TestCase):
    def setUp(self):
        st=NativeState()
        st.set_controls({'CustomizeHeight':167,'CustomizeEyeSize':35,'CustomizeSkinColor':3})
        self.recipe=schema.document(_recipe(st.preset,{}),{'face.midLowerSplit':.2},schema.names())
    def test_exact_roundtrip_and_old_file(self):
        for profile in ('human89',):
            wrapped=manual_recipe.pack(self.recipe,profile)
            self.assertEqual(wrapped['rigProfile'],profile)
            self.assertEqual(manual_recipe.loads(json.dumps(wrapped),profile),self.recipe)
            self.assertEqual(manual_recipe.loads('\ufeff'+json.dumps(self.recipe),profile),self.recipe)
        self.assertEqual(self.recipe['rigProfile'],'human89')
        old=dict(self.recipe);del old['rigProfile']
        with self.assertRaises(ValueError):manual_recipe.unpack(old)
        self.assertEqual(manual_recipe.unpack({**wrapped,'recipe':old}),self.recipe)
    def test_registered_face_shell_label_is_not_a_rig(self):
        earlier=copy.deepcopy(self.recipe);earlier.pop('rigProfile')
        earlier['ordinary']['face53_v09']['template']='human53-neutral-v1'
        wrapped={'schema':manual_recipe.FILE_SCHEMA,'rigProfile':'human89','recipe':earlier}
        self.assertEqual(manual_recipe.unpack(wrapped),self.recipe)
        protected=lower_core.make({'recipe':earlier,'report':{'all_positions_sha':{'Face':'a'*64}}},{'lipWidth':.15})
        protected_now=lower_core.make({'recipe':self.recipe,'report':{'all_positions_sha':{'Face':'a'*64}}},{'lipWidth':.15})
        self.assertEqual(manual_recipe.unpack({**wrapped,'recipe':protected}),protected_now)
        self.assertEqual(earlier['ordinary']['face53_v09']['template'],'human53-neutral-v1')
        for bad in (earlier, {**wrapped,'rigProfile':'human53'},
                    {**wrapped,'recipe':{**earlier,'rigProfile':'human53'}}):
            with self.assertRaises(ValueError):manual_recipe.unpack(bad)
        mystery=copy.deepcopy(wrapped);mystery['recipe']['ordinary']['face53_v09']['template']='unknown'
        with self.assertRaises(ValueError):manual_recipe.unpack(mystery)
    def test_copy(self):
        p=manual_recipe.pack(self.recipe)
        self.assertIsNot(p['recipe'],self.recipe)
        p['recipe']['values']['face.midLowerSplit']=.7
        self.assertEqual(self.recipe['values']['face.midLowerSplit'],.2)
    def test_partial_invalid_format(self):
        for bad in ({},None,self.recipe['ordinary']['native_preset'],self.recipe['ordinary']['face53_v09']):
            with self.assertRaises(ValueError):manual_recipe.unpack(bad)
        for key in ('ordinary','values','weights'):
            bad=copy.deepcopy(self.recipe);bad.pop(key)
            with self.assertRaises(ValueError):manual_recipe.unpack(bad)
        bad=copy.deepcopy(self.recipe);bad['ordinary']['native_preset']['values'].pop('CustomizeHeight')
        with self.assertRaises(ValueError):manual_recipe.unpack(bad)
        bad=copy.deepcopy(self.recipe);bad['ordinary']['face53_v09']['unknown_future_field']=True
        with self.assertRaises(ValueError):manual_recipe.unpack(bad)
        bad=copy.deepcopy(self.recipe);bad['weights']='bad'
        with self.assertRaises(ValueError):manual_recipe.unpack(bad)
    def test_json_errors(self):
        for bad in ('', '{', '{"a":1,"a":2}', '{"a":1e999}', '{"a":NaN}', '{"a":Infinity}', ' '*500001):
            with self.assertRaises(ValueError):manual_recipe.loads(bad)
    def test_layer_preserved_and_mismatch(self):
        protected=lower_core.make({'recipe':self.recipe,'report':{'all_positions_sha':{'Face':'a'*64}}},{'lipWidth':.15})
        f=manual_recipe.pack(protected,'human89')
        self.assertEqual(manual_recipe.unpack(f,'human89'),protected)
        with self.assertRaises(ValueError):manual_recipe.unpack({**f,'rigProfile':'human53'})
        # Structural validation doesn't claim to authenticate the geometry hash.
        invalid=copy.deepcopy(f);invalid['recipe']['lowerFace']['anchor']='x'
        with self.assertRaises(ValueError):manual_recipe.unpack(invalid,'human89')
if __name__=='__main__':unittest.main()