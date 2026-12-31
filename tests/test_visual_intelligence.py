"""Image-independent checks for geometry, colour binding, scope and recovery."""
import datetime as dt
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw

from app_clock import IST
from region_features import palette, patch_boxes
from visual_intent import route
from visual_search import assess, rank, parse, NONE, POSSIBLE
from voice_queries import split_spoken_relation


def detection(label, hue, side):
    return dict(label=label, colour=hue, side=side, rect=[0,0,.2,.3])


def scene(key, *objects):
    return dict(id=key, features=dict(objects=list(objects),hints=[])), np.zeros(512)


class RegionTests(unittest.TestCase):
    def test_small_chromatic_region(self):
        image=Image.new('RGB',(500,280),'gray')
        ImageDraw.Draw(image).rectangle((72,55,130,71),fill='orange')
        self.assertEqual(palette(image,(.14,.19,.27,.27),True)[0]['name'],'orange')
        self.assertIn('orange',[hue for _,_,hue in patch_boxes(image)])

    def test_boxes_survive_central_occlusion(self):
        image=Image.new('RGB',(160,80),'red')
        ImageDraw.Draw(image).rectangle((26,10,125,70),fill='gray')
        self.assertEqual(palette(image,(0,0,1,1),True)[0]['name'],'red')

    @patch('vision.similarity',side_effect=RuntimeError)
    def test_binding_and_missing_evidence(self,_):
        a=scene('a',detection('truck','red','left'),detection('bus','yellow','right'))
        b=scene('b',detection('truck','yellow','left'),detection('bus','red','right'))
        ranked=rank('red truck with yellow bus and a windmill',[b,a])
        self.assertEqual(ranked[0]['id'],'a')
        self.assertEqual(ranked[0]['category'],POSSIBLE)
        self.assertIn('windmill',ranked[0]['evidence']['unverified'])
        self.assertEqual(ranked[1]['category'],NONE)
        self.assertEqual(rank('red truck without a bus',[a])[0]['category'],NONE)
        self.assertEqual(rank('red truck behind yellow bus',[a])[0]['category'],POSSIBLE)

    def test_colour_must_share_scene_window(self):
        m,_=scene('one')
        m['features'].update(hints=[dict(label='metal gate',region=0)],
          regions=[dict(side='left',palette=[dict(name='orange',fraction=.7)]),
                   dict(side='right',palette=[dict(name='purple',fraction=.8)])])
        self.assertFalse(assess(m,parse('purple metal gate'))['matched'])
        self.assertTrue(assess(m,parse('orange metal gate on the left'))['matched'])

    def test_normalization(self):
        self.assertEqual(parse('a navy truck near the site with a teal gate').required,
                         [['dark blue truck'],['teal gate']])
        self.assertEqual(parse('ಹಸಿರು ಬೇಲಿ ತೋರಿಸಿ').required,[['green fence']])
        self.assertEqual(parse('मुझे नीली गाड़ी दिखाओ').required,[['blue vehicle']])
        self.assertEqual(split_spoken_relation('truckbehind'),'truck behind')
        self.assertEqual(split_spoken_relation('carpet'),'carpet')

    @patch('geo_areas.areas', return_value=None)
    def test_spoken_layout(self, _):
        memory = SimpleNamespace(previous={}, pending={}, slots={}, awaiting=False)
        state = dict(photos=[dict(id='a', address='Near D Group Employees Layout'),
                             dict(id='b', address='Near B Group Layout')], clients=[], sites=[])
        def search(q, allowed, **kwargs):
            return [dict(id=k, score=None) for k in sorted(allowed)]
        def ask(q):
            return route(q, state, memory, {'voice': True}, search)
        for q in ['photos in DEGROUP layout', 'D group layout', 'show dee group layout photos',
                  'show plots in D group layout', 'images of D-group layout',
                  'photo near D group layout with blue car']:
            self.assertEqual([p['id'] for p in ask(q)['photos']], ['a'], q)
        self.assertFalse(ask('photos in Z group layout')['photos'])
        self.assertIsNone(ask('show sold plots in D group layout'))
        self.assertIsNone(ask('schedule a meeting in D group layout'))

    def test_scope(self):
        memory=SimpleNamespace(previous={},pending={},slots={},awaiting=False)
        yesterday=dt.datetime.now(IST)-dt.timedelta(days=1)
        state=dict(photos=[dict(id='a',site='pending',sites=[],client='one',address='Cedar Grove',
                                uploadedAt=yesterday.isoformat()),dict(id='b',site='pending',sites=[],client='two')],
                   clients=[dict(name='Example Person',id='one')],sites=[],meetings=[])
        def search(q,allowed,**kwargs):
            return [dict(id=k,score=None) for k in sorted(allowed)]
        def ask(q):
            return route(q,state,memory,{},search)
        for q in ['photos for Example Person with a red truck','truck I uploaded yesterday',
                  'plot in Cedar Grove with a red truck']:
            self.assertEqual([p['id'] for p in ask(q)['photos']],['a'])
        self.assertFalse(ask('truck I uploaded today')['photos'])
        self.assertFalse(ask('photos for Unknown Person with a red truck').get('photos'))
        self.assertIsNone(ask('book a meeting near a truck'))
        self.assertIsNone(ask('plots within 200 meters of a gate'))

    def test_rollback_keeps_previous_data(self):
        from scripts.reindex_photos import rollback
        with tempfile.TemporaryDirectory() as folder:
            base=Path(folder)
            (base/'active.json').write_text('new')
            (base/'first.previous').write_text('old')
            rollback(base)
            self.assertEqual((base/'active.json').read_text(),'old')
            self.assertEqual(next(base.glob('*.retired')).read_text(),'new')
            rollback(base)
            self.assertFalse((base/'active.json').exists())
