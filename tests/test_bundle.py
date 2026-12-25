"""Offline tests for the optional authored-scene path. No editor install required."""
from contextlib import contextmanager
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from unittest.mock import patch
import copy
import json
import os
import subprocess
import sys
import tempfile
import types
import unittest

import numpy as np
from PIL import Image

SCRIPTS=Path(__file__).resolve().parents[1]/'scripts'
sys.path.insert(0,str(SCRIPTS))
from fit_shot_ev import fit_curve
from import_bundle import load_data,parse_frames,validate_lights,camera_continuity
from pan_shutter import kernel,lengths


def editor_checks():
    spec=spec_from_file_location('standalone_checks',SCRIPTS/'ue_scene.py')
    helpers=module_from_spec(spec)
    with patch.dict(sys.modules,{'unreal':types.SimpleNamespace()}):
        spec.loader.exec_module(helpers)
    return helpers


class MirrorScheduling(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec=spec_from_file_location('probes',SCRIPTS/'ue_reflection.py')
        cls.probes=module_from_spec(spec)
        ue=types.SimpleNamespace(MaterialEditingLibrary=None,EditorAssetLibrary=None,
                                 AssetToolsHelpers=types.SimpleNamespace(get_asset_tools=lambda:None))
        with patch.dict(sys.modules,{'unreal':ue,'ue_scene':editor_checks()}):
            spec.loader.exec_module(cls.probes)

    def test_seek_and_start(self):
        schedule=self.probes.capture_plan
        self.assertEqual(schedule([{},{}],0,None),([0,1],(0,0,0)))
        self.assertEqual(schedule([{},{}],1,51),([0,1],(0,0,1)))
        self.assertEqual(schedule([{},{}],17,10),([0,1],(15,16,17)))
        self.assertEqual(schedule([{},{}],18,17),([0,1],(18,)))

    def test_activation_ranges(self):
        schedule=self.probes.capture_plan
        planes=[dict(ranges=[[5,14]]),dict(ranges=[[7,9],[12,13]])]
        self.assertEqual(schedule(planes,4,None),([],()))
        self.assertEqual(schedule(planes,5,None),([0],(5,)))
        self.assertEqual(schedule(planes,7,6),([0,1],(5,6,7)))
        self.assertEqual(schedule(planes,9,8),([0,1],(9,)))
        self.assertEqual(schedule(planes,10,9),([0],(10,)))
        self.assertEqual(schedule(planes,12,11),([0,1],(10,11,12)))


@unittest.skipUnless(os.environ.get('BLENDER'), 'Set BLENDER for Blender assembly tests')
class Transfer(unittest.TestCase):
    def test_world_motion(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp).resolve()/'bundle'
            script=Path(__file__).with_name('blender_motion.py')
            result=subprocess.run([os.environ['BLENDER'],'-b','--factory-startup','--disable-autoexec',
                '--python-exit-code','1','--python',str(script),'--',str(out)], stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,timeout=90)
            self.assertEqual(result.returncode,0,result.stdout[-1800:])
            self.assertEqual(load_data(out)['parts'][0]['translation'][-1],[1.,-2.,.5])


class Package(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name).resolve()/'bundle'
        self.folder.mkdir()
        self.cam=dict(fps=30,width=1280,height=960,motion=[[[1,2,3],np.eye(3).tolist(),520.]])
        self.data=dict(version=1,parts=[dict(name='SM_0000_Wall',slots=['V2U_0000'],p=[1,2,3],size=[1,.1,1])],
                       camera=self.cam,materials={'V2U_0000':dict(label='Tile',rgb=[1.,1.,1.],tex=None,
                                                            rough=.2,metal=.5,alpha=1.,emit=0.,kind='solid')},
                       lighting=dict(planes=[dict(material='Tile',p=[0,1,0],normal=[0,-1,0])]))
        (self.folder/'assembly.fbx').touch()

    def load(self):
        (self.folder/'manifest.json').write_text(json.dumps(self.data),encoding='utf8')
        return load_data(self.folder)

    def test_tangent_normal_and_roughness(self):
        m = self.data['materials']['V2U_0000']
        m.update(normal_tex='CastNormal.png',rough_tex='CastRough.png')
        for name in (m['normal_tex'],m['rough_tex']):
            (self.folder/name).touch()
        self.assertEqual(self.load(),self.data)
        m['tex'] = m['normal_tex']
        with self.assertRaisesRegex(ValueError,'distinct names'):
            self.load()

    def test_mixed_map_formats(self):
        material = self.data['materials']['V2U_0000']
        material.update(tex='BlueAlbedo.png', normal_tex='Detail.bmp', rough_tex='Finish.jpg')
        for role in ('tex', 'normal_tex', 'rough_tex'):
            (self.folder/material[role]).touch()
        self.assertEqual(self.load(), self.data)

    def test_map_constraints(self):
        m = self.data['materials']['V2U_0000']
        m['normal_tex'] = 'norm.png'
        with self.assertRaisesRegex(ValueError,'Missing or non-local'):
            self.load()
        (self.folder/'norm.png').touch()
        m['kind'] = 'glass'
        with self.assertRaisesRegex(ValueError,'opaque solid'):
            self.load()

    def test_single_assembly(self):
        self.assertEqual(self.load(),self.data)
        self.assertEqual(parse_frames('0,3,1',4),[0,3,1])
        self.assertEqual(parse_frames('none',3),[])
        self.assertEqual(parse_frames('all',3),[0,1,2])
        for bad in ['2,2','-1','3']:
            with self.assertRaises(ValueError):
                parse_frames(bad,3)

    def test_continuity(self):
        self.cam["motion"].append([[1,2,3.5],[[0,-1,0],[1,0,0],[0,0,1]],520.])
        peak=camera_continuity(self.cam)
        self.assertEqual(peak['turn_degrees'],90)
        self.assertEqual(peak['step_m'],.5)
        with self.assertRaisesRegex(ValueError,"0 -> 1"):
            camera_continuity(self.cam,max_turn=10)
        with self.assertRaisesRegex(ValueError,"0 -> 1"):
            camera_continuity(self.cam,max_step=.2)

    def test_linear_motion(self):
        part=self.data["parts"][0]
        self.cam["motion"]*=2
        part["translation"]=[[0,0,0],[1.2,-3.4,0]]
        with self.assertRaises(ValueError):
            self.load()
        self.data["version"]=2
        self.assertEqual(self.load(),self.data)
        self.data["lighting"]["vertex"]={"scale":1}
        with self.assertRaises(ValueError):
            self.load()
        self.data["lighting"].pop("vertex")
        for bad in [None,[],[[0,0,0]],[[1,0,0],[2,0,0]],[[0,0,0],[0,float("nan"),3]],
                    [[0,0,0],[True,0,0]],[[0,0,0],[4,5]]]:
            part["translation"]=bad
            with self.assertRaises(ValueError):
                self.load()

    def test_haze_and_lighting(self):
        light=self.data["lighting"]
        light["haze"]={"density":.008,"start_m":10,"color":"8CA1BA"}
        light["lights"]=[dict(name="Sky",type="sun",power=4,p=[1,1,1],aim=[0,0,0],angle_deg=1.3)]
        self.assertEqual(self.load(),self.data)
        light["lights"][0]["angle_deg"]=-.1
        with self.assertRaises(ValueError):
            self.load()
        light["lights"]=[]
        for key,value in (("density",-.1),("color","008ZDE"),("start_m",-1),("falloff",0)):
            with patch.dict(light["haze"],{key:value}), self.assertRaises(ValueError):
                self.load()

    def test_alpha_texture(self):
        mat=self.data['materials']['V2U_0000']
        mat.update(kind="cutout")
        with self.assertRaises(ValueError):
            self.load()
        mat['tex']='leaves.png'
        Image.new('RGBA',(8,8),(0,64,0,255)).save(self.folder/mat['tex'])
        self.assertEqual(self.load(),self.data)
        mat['alpha']=.7
        with self.assertRaises(ValueError):
            self.load()

    def test_local_paths(self):
        (self.folder.parent/'outside.png').touch()
        self.data['materials']['V2U_0000']['tex']='../outside.png'
        with self.assertRaises(ValueError):
            self.load()
        self.data['materials']['V2U_0000']['tex']=None
        self.data['lighting']['environments']={'room':'../outside.png'}
        with self.assertRaises(ValueError):
            self.load()

    def test_conflicts_and_unbound_slots(self):
        self.data['parts']*=2
        with self.assertRaises(ValueError):
            self.load()
        self.data['parts'].pop()
        self.data['parts'][0]['slots']=['V2U_9999']
        with self.assertRaises(ValueError):
            self.load()

    def test_capture_and_plane_validation(self):
        for patch_values in [dict(normal=[0,0,0]),dict(ranges=[[0,3]]),dict(material='Missing')]:
            lights=copy.deepcopy(self.data['lighting'])
            lights['planes'][0].update(patch_values)
            with self.assertRaises(ValueError):
                validate_lights(lights,self.cam,self.data['materials'])
        with self.assertRaises(ValueError):
            validate_lights(dict(exposure=[1.,2.]),self.cam,self.data['materials'])
        self.cam['motion'][0][-1]=float('nan')
        with self.assertRaises(ValueError):
            self.load()

    def test_adjustment_has_no_holdout_leak(self):
        base=np.full(9,100.)
        y=np.array([110.,110.,255.,110.,110.,90.,90.,90.,90.])
        result=fit_curve(y,base,base+20,1.,skip=[2],breaks=[5])
        np.testing.assert_allclose(result,[.5]*5+[-.5]*4)
        with self.assertRaises(ValueError):
            fit_curve(y,base,base,1.)
        with self.assertRaises(ValueError):
            fit_curve(y,base,base+1.,1.,skip=[9])

    def test_motion(self):
        self.cam['motion']*=4
        np.testing.assert_allclose(lengths(self.cam['motion'],1280,.3),0.)
        self.assertIsNone(kernel([.0,0.],5))
        for v in [(3.,0.),(3.,3.),(0.,-5.),(21.,-7.)]:
            filt=kernel(v,12)
            self.assertAlmostEqual(float(filt.sum()),1.,places=5)
            np.testing.assert_allclose(filt,filt[::-1,::-1],atol=1e-6)

    def test_exported_size_and_end_marker(self):
        helpers=editor_checks()
        filename=self.folder/'frame.png'
        Image.new('RGB',(127,91)).save(filename)
        clean=filename.read_bytes()
        filename.write_bytes(clean+b'padding')
        helpers.check_png(filename,127,91)
        self.assertEqual(filename.read_bytes(),clean)
        with self.assertRaises(RuntimeError):
            helpers.check_png(filename,3840,2880)
        filename.write_bytes(clean[:-2])
        with self.assertRaises(RuntimeError):
            helpers.check_png(filename,127,91)

    def test_resizing_is_checked(self):
        helpers=editor_checks()
        stub=types.SimpleNamespace(width=2048,height=2048)
        stub.get_editor_property=lambda n:stub.width if n=='size_x' else stub.height
        def resize(t,w,h):
            t.width,t.height=w,h
        helpers.ue.RenderingLibrary=types.SimpleNamespace(resize_render_target2d=resize)
        helpers.check_target(stub,3840,2880)
        self.assertEqual((stub.width,stub.height),(3840,2880))
        helpers.ue.RenderingLibrary.resize_render_target2d=lambda *args:None
        with self.assertRaises(RuntimeError):
            helpers.check_target(stub,1920,1440)
