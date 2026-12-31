"""Offline, resumable enrichment. Only modifies a separate database copy."""
import argparse
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import time
import uuid
import numpy as np
from PIL import Image, ImageOps

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
from photo_features import VERSION, extract, languages, summarize
from vision import INDEX_VERSION

def run(folder: Path, force=False):
    path = (folder/'flow.db').resolve(strict=True)
    if (BASE/'storage/flow.db').exists() and path.samefile(BASE/'storage/flow.db'):
        raise ValueError("Work on a separate copy")
    db = sqlite3.connect(path)
    ids = db.execute('SELECT id FROM photos ORDER BY rowid').fetchall()
    changed = failures = 0
    start = time.perf_counter()
    for (key,) in ids:
        raw, = db.execute('SELECT meta FROM photos WHERE id=?',(key,)).fetchone()
        meta = json.loads(raw)
        feature = meta.get('features',{})
        previous = feature.get('ocr',{})
        if not force and (feature.get('version') == VERSION and meta.get('indexVersion') == INDEX_VERSION
                          and previous.get('languages') == languages() and previous.get('status')!='unavailable'):
            continue
        try:
            if len(key)!=64 or any(c not in '0123456789abcdef' for c in key):
                raise ValueError('Invalid id')
            source = path.parent/key
            if hashlib.sha256(source.read_bytes()).hexdigest()!=key:
                raise ValueError("Checksum mismatch")
            if (not force and feature.get('version')=='flow-regions-4.1' and
                previous.get('languages')==languages() and previous.get('status')=='read'
                and meta.get('indexVersion')==INDEX_VERSION):
                from region_features import hypotheses
                vec=json.loads(db.execute('SELECT vec FROM photos WHERE id=?',(key,)).fetchone()[0])
                regions = feature['regions']
                hints = hypotheses(meta['regions'][feature['vectorOffset']:], regions)
                updated = summarize(feature['objects'],vec,previous_ocr=previous,regional=hints)
                updated['patches'] = [dict(colour=r['focus'],side=r['side'],band=r['band'])
                                      for r in regions if r['kind']=='colour']
                fields=dict(features={**feature, **updated})
            else:
                with Image.open(source) as pic:
                    im = ImageOps.exif_transpose(pic).convert("RGB")
                im.thumbnail((2000,2000))
                vec, fields = extract(im)
            if previous.get('status')=='read' and fields['features']['ocr']['status']=='unavailable':
                raise RuntimeError("OCR unavailable")
            with db:
                updated = db.execute('UPDATE photos SET meta=?,vec=? WHERE id=? AND meta=?',
                                     (json.dumps({**meta,**fields}),json.dumps(vec),key,raw))
                if not updated.rowcount:
                    raise RuntimeError('Concurrent edit')
            changed += 1
        except (OSError, ValueError, RuntimeError) as exc:
            failures += 1
            print('Unchanged:',type(exc).__name__)
        if changed%10==0:
            print('Indexed',changed,'elapsed',round(time.perf_counter()-start,2),flush=True)
    print('Updated',changed,'failures',failures,'total',len(ids),'seconds',round(time.perf_counter()-start,2))
    db.close()
    return failures

def validate(folder, source):
    """Check exact key coverage, original bytes, vectors and non-derived fields."""
    fields = {'features','objects','detections','regions','indexVersion'}
    records = {}
    def read(path):
        with sqlite3.connect((path/'flow.db').resolve().as_uri()+'?mode=ro',uri=True) as db:
            if db.execute('pragma integrity_check').fetchone()!=('ok',):
                raise ValueError('Database integrity failure')
            return {k:(json.loads(m),json.loads(v)) for k,m,v in db.execute('select id,meta,vec from photos')}
    base, updated = read(source), read(folder)
    if not base or base.keys()!=updated.keys():
        raise ValueError('Photo inventory changed')
    for key,(meta,vec) in updated.items():
        if len(key)!=64 or any(c not in '0123456789abcdef' for c in key):
            raise ValueError('Invalid photo key')
        for path in (folder,source):
            if hashlib.sha256((path/key).read_bytes()).hexdigest()!=key:
                raise ValueError('Original photo mismatch')
        old=base[key][0]
        if any(old.get(k)!=meta.get(k) for k in (old.keys()|meta.keys())-fields):
            raise ValueError('Photo metadata changed')
        f=meta['features']
        vectors=np.asarray([vec,*meta['regions']],dtype=float)
        if (f['version']!=VERSION or meta['indexVersion']!=INDEX_VERSION or
            vectors.shape!=(1+f['vectorOffset']+len(f['regions']),512) or
            not np.allclose(np.linalg.norm(vectors,axis=1),1,atol=.001)):
            raise ValueError('Invalid index or embedding')
        records[key]=dict(vec=vec,**{k:meta[k] for k in fields})
    return records


def publish(folder, target=BASE/'visual-index', source=BASE/'storage'):
    records=validate(folder,source)
    target.mkdir(exist_ok=True)
    name=uuid.uuid4().hex
    active=target/'active.json'
    temp=target/(name+'.part')
    temp.write_text(json.dumps(dict(version=VERSION,indexVersion=INDEX_VERSION,records=records)),
                    encoding='utf8')
    if active.exists():
        backup=target/(name+'.previous')
        backup.write_bytes(active.read_bytes())
        if backup.read_bytes()!=active.read_bytes():
            raise ValueError('Backup verification failed')
    temp.replace(active)


def rollback(target=BASE/'visual-index'):
    active=target/'active.json'
    if not active.is_file():
        raise ValueError('No active visual bundle')
    previous=sorted(target.glob('*.previous'),key=lambda p:p.stat().st_mtime_ns)
    saved=target/(uuid.uuid4().hex+'.retired')
    if previous:
        saved.write_bytes(active.read_bytes())
        previous[-1].replace(active)
    else:
        active.replace(saved)  # original store and legacy cache remain untouched


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('copy',type=Path,nargs='?')
    parser.add_argument('--rollback',action='store_true')
    parser.add_argument('--force',action='store_true')
    parser.add_argument('--publish-features',action='store_true')
    args=parser.parse_args()
    if args.rollback:
        rollback()
        sys.exit(0)
    if not args.copy:
        parser.error('Provide an isolated copy')
    if run(args.copy,args.force):
        sys.exit(1)
    if args.publish_features:
        publish(args.copy)
