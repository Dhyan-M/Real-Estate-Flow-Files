"""Observable features only. OCR never receives the generated listing footer."""
from __future__ import annotations
import datetime as dt
import io
import json
import os
from pathlib import Path
import re
import subprocess
import numpy as np
from PIL import Image

VERSION = "flow-regions-4.2"
ROOT = Path(__file__).resolve().parent
from region_features import COLOURS, palette, position, windows, hypotheses
SCENES = {
    "surface": ("paved road","unpaved road","rocky terrain","muddy ground","red soil","grass","water body"),
    "vegetation": ("dense vegetation","sparse vegetation","coconut trees","bushes","open field"),
    "surroundings": ("construction site","unfinished building","apartments","independent house","fenced plot","empty plot"),
    "landmark": ("compound wall","gate","water tank","electric pole","transformer","shop signboard","streetlight",
                 "bus stop","intersection","scaffolding","excavator","sand pile","bricks","steel rods","foundation"),
}

def languages():
    return [x for x in ('eng','hin','kan') if x in os.getenv('FLOW_OCR_LANGS','eng').split(',')]

def ocr(image: Image.Image) -> dict:
    langs = languages()
    result = dict(engine="Tesseract.js 7", languages=langs, lines=[], status="disabled")
    if not langs:
        return result
    thumb = image.copy()
    thumb.thumbnail((1400, 1400))
    buf = io.BytesIO()
    thumb.save(buf, "PNG")
    try:
        env = {k:v for k,v in os.environ.items() if k.upper() in {'SYSTEMROOT','PATH','TEMP','TMP','WINDIR'}}
        raw = subprocess.run(["node", str(ROOT/"ocr/read.cjs"), *langs], input=buf.getvalue(),
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=25, check=True, env=env)
        for row in json.loads(raw.stdout):
            text = " ".join(row["text"].split())[:160]
            box = row["bbox"]
            # Reject likely date/GPS overlays and footer branding before persisting or matching.
            if (row["confidence"] < 55 or len(text)<2 or
                re.search(r"@|(?:\d[ \-()]*){8,}|flowfiles|gps|latitude|longitude|\d{1,4}[:/-]\d\d[:/-]\d{1,4}|\d{1,3}\.\d{4,}|\d\d?:\d\d",text,re.I)):
                continue
            result['lines'].append(dict(text=text, quality=round(row['confidence']),
                rect=[round(box[k]/dim,4) for k,dim in zip(('x0','y0','x1','y1'),thumb.size*2)]))
        result['status'] = "read"
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        result['status'] = "unavailable"
    return result

def colour(image, rect):
    choices = palette(image, rect, True)
    return choices[0]['name'] if choices else None

def scene_hints(vector):
    """Contrast descriptors against a generic view. Always tentative, never detections."""
    from vision import embed
    generic = max(float(vector @ embed(x)) for x in
                  ('an outdoor scene','an indoor scene','a portrait','an animal','a document','food and drinks'))
    hints = []
    for group, terms in SCENES.items():
        scores = [(float(vector @ embed(term)),term) for term in terms]
        best, name = max(scores)
        if best > generic and best > float(np.mean([s for s,_ in scores])+np.std([s for s,_ in scores])):
            hints.append(dict(group=group, label=name, source='CLIP hypothesis', score=round(best,4)))
    return hints

def describe(im, vector, detections, progress=lambda _:None):
    progress("Extracting object colours")
    objects = []
    for d in detections[:40]:
        x,y,w,h = d['box']
        rect = [max(0,x-w/2),max(0,y-h/2),min(1,x+w/2),min(1,y+h/2)]
        if rect[2]<=rect[0] or rect[3]<=rect[1]:
            continue
        side = 'left' if x<1/3 else 'right' if x>2/3 else 'centre'
        samples = palette(im, rect, True)
        objects.append(dict(label=d['label'], side=side, rect=rect, colours=samples,
                            colour=samples[0]['name'] if samples else None,
                            area=round((rect[2]-rect[0])*(rect[3]-rect[1]), 5),
                            band=position(rect)[1], clipped=min(*rect[:2],1-rect[2],1-rect[3]) < .01,
                            source='DETR', modelScore=d['confidence']))
    objects.sort(key=lambda d:-d['modelScore'])
    progress("Encoding scene and regions")
    vectors, regions = windows(im, objects)
    progress("Comparing regional scene features")
    hints = hypotheses(vectors, regions)
    features = summarize(objects, vector, im, progress, regional=hints)
    features['regions'] = regions
    features['patches'] = [dict(colour=r['focus'],side=r['side'],band=r['band'])
                           for r in regions if r['kind']=='colour']
    features['vectorOffset'] = 4
    features['relations'] = []
    for i, a in enumerate(objects[:12]):
        x, y, r, b = a['rect']
        for j, other in enumerate(objects[:i]):
            u, v, s, t = other['rect']
            relations = [k for k, ok in [('left of', r<=u), ('right of', x>=s),
                         ('above', b<=v), ('below', y>=t),
                         ('near in image', np.hypot(max(0,x-s,u-r),max(0,y-t,v-b)) <= max(r-x,b-y,s-u,t-v))]
                         if ok]
            if relations:
                features['relations'].append(dict(subject=i, reference=j, relations=relations))
    return features, vectors

def summarize(objects,vector,im=None,progress=lambda _:None,previous_ocr=None,regional=None):
    hints = regional if regional is not None else scene_hints(np.asarray(vector))
    names = list(dict.fromkeys(d['label'] for d in objects))
    summary = 'Detected: '+', '.join(names)+'.' if names else 'No clear object detections.'
    details = []
    for d in objects[:8]:
        x,y,r,b=d['rect']
        band='upper' if y+b<.67 else 'lower' if y+b>1.33 else 'middle'
        details.append(f"{d['label'].capitalize()} in the {band} {d['side']} of the image" +
                       (f" with {d['colour']} colour estimate" if d['colour'] else ''))
    if len(objects)>1:
        a,b=objects[:2]
        if a['rect'][2]<b['rect'][0] or b['rect'][2]<a['rect'][0]:
            left,right=sorted([a,b],key=lambda x:x['rect'][0])
            details.append(f"The {left['label']} lies left of the {right['label']} in the image")
    if hints:
        details.append("Possible scene features include "+', '.join(h['label'] for h in hints[:4]))
    if previous_ocr is None and languages(): progress('Reading visible text')
    return dict(version=VERSION, extracted=dt.datetime.now(dt.timezone.utc).isoformat(),
                summary=summary, detail=('. '.join(details)+'.') if details else summary, objects=objects, hints=hints,
                uncertainty="Colour samples include background. Depth, actions and absence are unverified.",
                ocr=previous_ocr if previous_ocr is not None else ocr(im))

def extract(im, progress=lambda _:None):
    import vision
    progress('Detecting objects')
    vec,tags,detections = vision.index_details(im)
    features, regions = describe(im,vec,detections,progress)
    # Preserve the trained centre-crop head and the original semantic agreement test.
    # The adaptive windows include a padded, edge-preserving full frame.
    regions = vision.regions(im) + regions
    if len(vec)!=512 or not np.isfinite([vec, *regions]).all():
        raise ValueError('Invalid visual embedding')
    return vec,dict(objects=tags,detections=detections,indexVersion=vision.INDEX_VERSION,
                    regions=regions,features=features)
