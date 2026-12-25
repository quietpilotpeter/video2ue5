"""Preflight, project and receipt tests for the optional Windows UE 5.4 MRQ route."""
from pathlib import Path
import tempfile
import unittest
import sys
import json
import copy

from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from import_bundle import dynamic_lighting,enable_lumen,validate_glazing
from render_mrq import NEEDED,plan,verify,inspect_frames


class MoviePipeline(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder=f=Path(temp.name)
        self.project=f/'Studio/Studio.uproject'
        self.project.parent.mkdir()
        self.project.write_text('{"Plugins":[]}',encoding='utf8')
        self.job=dict(lumen=True,reuse=False,scene=dict(camera=dict(fps=24,width=128,height=96,motion=[0,1,2])))
        (f/'job.json').write_text(json.dumps(self.job),encoding='utf8')
        receipt=dict(lumen_project=True,static_diffuse=False,reloaded=True)
        (f/'ue.json').write_text(json.dumps(receipt),encoding='utf8')

    def test_export_range(self):
        cfg=plan(self.folder,'64x48',1,None,36)
        self.assertEqual((cfg['start'],cfg['stop']), (1,3))
        for kw in [('64x49',0,3,36),('64x48',2,2,36),('64x48',-1,None,36),(None,0,4,36)]:
            with self.assertRaises(ValueError):
                plan(self.folder,*kw)
        self.job['lumen']=False
        (self.folder/'job.json').write_text(json.dumps(self.job),encoding='utf8')
        with self.assertRaises(ValueError):
            plan(self.folder,None,0,None,36)

    def test_runtime_readback(self):
        cfg=plan(self.folder,'64x48',0,2,36)
        aa=dict(anti_aliasing_method='AAM_TEMPORAL_AA',render_warm_up_count=36,
                override_anti_aliasing=True,temporal_sample_count=1,spatial_sample_count=1,
                engine_warm_up_count=8,render_warm_up_frames=True)
        rows=[dict(index=i,size=[64,48],aa=dict(aa),cvars=dict(NEEDED)) for i in [0,1]]
        verify(cfg,rows)
        with self.assertRaises(ValueError):
            verify(cfg,rows[:1])
        for key in NEEDED:
            altered=copy.deepcopy(rows)
            altered[1]['cvars'][key]=99
            with self.assertRaises(ValueError):
                verify(cfg,altered)
        rows[1]['aa']['render_warm_up_count']=0
        with self.assertRaises(ValueError):
            verify(cfg,rows)

    def test_png_delivery(self):
        cfg=plan(self.folder,None,1,3,36)
        for i in (1,2):
            Image.new('RGB',(128,96)).save(self.folder/f'{i:04}.png')
        inspect_frames(self.folder,cfg)
        Image.new('RGB',(32,24)).save(self.folder/'0001.png')
        with self.assertRaises(ValueError):
            inspect_frames(self.folder,cfg)

    def test_project_isolation(self):
        ini=self.project.parent/'Config/DefaultEngine.ini'
        ini.parent.mkdir()
        ini.write_text('[/Script/Engine.RendererSettings]\nr.DefaultFeature.MotionBlur=False\nr.AntiAliasingMethod=1\n')
        enable_lumen(self.project)
        self.assertIn('MovieRenderPipeline',self.project.read_text())
        body=ini.read_text()
        for item in ['r.GenerateMeshDistanceFields=True','r.ReflectionMethod=1',
                     'r.DynamicGlobalIlluminationMethod=1','r.Shadow.Virtual.Enable=1','r.AllowStaticLighting=False']:
            self.assertIn(item,body)
        self.assertEqual(body.count('r.AntiAliasingMethod='),1)

    def test_no_baked_double_light(self):
        before={'vertex':{'dynamic':.01},'lights':[dict(power=5,dynamic=0.)],'bounce':.3}
        after=dynamic_lighting(before)
        self.assertNotIn('vertex',after)
        self.assertIn('vertex',before)
        self.assertEqual(after['lights'][0]['power'],5)
        self.assertEqual(after['bounce'],0.)
        self.assertTrue(after['cinematic'])

    def test_independent_panes(self):
        scene=dict(parts=[dict(name='glass1',slots=['slot'],part='bay'),dict(name='glass2',slots=['slot'])],
                   materials={'slot':dict(kind='glass',label='Clear')},
                   lighting=dict(pane_opacity={'bay':.25,'glass2':.39}))
        validate_glazing(scene)
        for q in ({'wrong':.5},{'bay':2}):
            with self.assertRaises(ValueError):
                validate_glazing(dict(scene,lighting={'pane_opacity':q}))
        scene['lighting']['planes']=[dict(material='Clear')]
        with self.assertRaises(ValueError):
            validate_glazing(scene)

    def test_invalid_tone(self):
        for item in (dict(film_slope=-1),dict(white_temp=500),dict(motion_blur=1.1)):
            with self.assertRaises(ValueError):
                dynamic_lighting(item)
