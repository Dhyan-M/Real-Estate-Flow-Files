"""Local colour and layout observations. A colour patch is never an object detection."""
from functools import lru_cache

import numpy as np
from PIL import Image, ImageOps

COLOURS = ('red', 'orange', 'yellow', 'green', 'teal', 'blue', 'purple', 'pink',
           'brown', 'black', 'gray', 'white')
POSITIONS = ('left', 'right', 'centre', 'top', 'bottom')
FAMILIES = {'teal': ('green', 'blue'), 'brown': ('orange', 'red'), 'gray': ('white', 'black')}


def affinity(a, b):
    if a == b:
        return 1.0
    if a in FAMILIES.get(b, ()) or b in FAMILIES.get(a, ()):
        return .65
    return 0.


def position(rect):
    x, y, r, b = rect
    return ('left' if x+r < 2/3 else 'right' if x+r > 4/3 else 'centre',
            'top' if y+b < 2/3 else 'bottom' if y+b > 4/3 else 'middle')


def crop(image, rect):
    w, h = image.size
    x, y, r, b = rect
    return image.crop((int(x*w), int(y*h), min(w, int(np.ceil(r*w))), min(h, int(np.ceil(b*h)))))


def classify(image):
    h, s, v = np.asarray(image.convert('HSV'), dtype=np.float32).transpose(2, 0, 1)
    h *= 360/255
    s /= 255
    ids = np.digitize(h, [15, 43, 68, 157, 192, 252, 295, 345]) % 8
    ids[(h >= 9) & (h < 44) & (v < 188)] = 8
    neutral = (s < .19) | (s*v < 24)
    ids[neutral] = 10
    ids[neutral & (v >= 205)] = 11
    ids[(neutral & (v < 64)) | (v < 38)] = 9
    return ids, s, v


def palette(image, rect, object_box=False):
    """Downweight boundary spill. Keep significant chromatic clusters amid glass and shadows."""
    tile = crop(image, rect)
    if min(tile.size) < 3:
        return []
    tile.thumbnail((128, 128))
    ids, saturation, value = classify(tile)
    weights = np.ones_like(saturation)
    if object_box:
        y, x = np.indices(ids.shape)
        weights *= 1 - .65*np.maximum(abs((2*x+1)/tile.width-1), abs((2*y+1)/tile.height-1))
        weights *= 1 + 2.5*saturation*(ids < 9)
    counts = np.bincount(ids.ravel(), weights.ravel(), minlength=len(COLOURS))
    out = []
    for i in counts.argsort()[::-1][:3]:
        mask = ids == i
        fraction = float(mask.mean())
        if fraction < (.095 if object_box else .035):
            continue
        brightness = np.median(value[mask])
        out.append(dict(name=COLOURS[i], fraction=round(fraction, 4),
                        tone='dark' if brightness < 100 else 'light' if brightness > 195 else 'mid'))
    return out


def patch_boxes(image):
    # Choose connected, saturated patches on a coarse grid. Disconnected patches
    # of one hue get separate support. Bounds describe sampling windows only.
    n = 24
    ids, sat, _ = classify(image.resize((n*6, n*6)))
    grid = np.stack([((ids == i) & (sat > .36)).reshape(n, 6, n, 6).mean((1, 3))
                     for i in range(9)])
    candidates = []
    for i, plane in enumerate(grid):
        remaining = set(zip(*np.where(plane >= .24)))
        best = None
        while remaining:
            cells = [remaining.pop()]
            for y, x in cells:
                for cell in ((y+1, x), (y-1, x), (y, x+1), (y, x-1)):
                    if cell in remaining:
                        remaining.remove(cell)
                        cells.append(cell)
            mass = sum(float(plane[p]) for p in cells)
            if mass < 1.6 or mass > n*n*.42:
                continue
            y, x = zip(*cells)
            rect = [max(0., (min(x)-1)/n), max(0., (min(y)-1)/n),
                    min(1., (max(x)+2)/n), min(1., (max(y)+2)/n)]
            if not best or mass > best[0]:
                best = (mass, [round(float(z), 5) for z in rect], COLOURS[i])
        if best:
            candidates.append(best)
    return sorted(candidates, reverse=True)[:3]


def windows(image, objects):
    import vision
    specs = [('context', [x, y, x+.65, y+.65], '') for x in (0., .35) for y in (0., .35)]
    specs.append(('frame', [0., 0., 1., 1.], ''))
    specs += [('upper', [0., 0., 1., .55], ''), ('lower', [0., .45, 1., 1.], '')]
    for obj in objects[:4]:
        x, y, r, b = obj['rect']
        dx, dy = .12*(r-x), .12*(b-y)
        specs.append(('object', [max(0., x-dx), max(0., y-dy), min(1., r+dx), min(1., b+dy)], obj['label']))
    specs += [('colour', box, name) for _, box, name in patch_boxes(image)]
    vectors, regions = [], []
    for kind, rect, focus in specs:
        tile = crop(image, rect)
        # Preserve both ends of narrow structures and elongated objects.
        padded = ImageOps.pad(tile, (224, 224), color=(123, 117, 104))
        vectors.append(vision.vector(padded).round(6).tolist())
        side, band = position(rect)
        regions.append(dict(kind=kind, rect=rect, focus=focus, side=side, band=band,
                            palette=palette(image, rect)))
    return vectors, regions


@lru_cache(maxsize=1)
def concepts():
    from vision import embed
    groups = {
        'surface': ('exposed soil', 'grass', 'gravel', 'asphalt', 'concrete', 'sand', 'mud', 'standing water', 'rubble'),
        'structure': ('mesh fence', 'metal gate', 'brick wall', 'concrete wall', 'hedge', 'wooden fence', 'railing', 'wire fence'),
        'building': ('houses', 'apartments', 'balconies', 'shutters', 'shops', 'roof', 'windows', 'scaffolding'),
        'setting': ('vacant land', 'building site', 'garden', 'street', 'parking lot', 'indoor room', 'farmland'),
        'landmark': ('street light', 'utility pole', 'water tank', 'traffic sign', 'tree', 'transformer', 'bus stop', 'tower'),
        'equipment': ('excavator', 'tractor', 'crane', 'bicycle', 'rickshaw', 'truck', 'survey equipment', 'motorcycle'),
    }
    return [(family, names, np.stack([embed(name) for name in names]).T) for family, names in groups.items()]


def hypotheses(vectors, regions):
    """Independent regional hypotheses with within-family contrast, never bounding boxes."""
    matrix = np.asarray(vectors, dtype=np.float32)
    best = {}
    for family, names, prompts in concepts():
        scores = matrix @ prompts
        for idx, row in enumerate(scores):
            if regions[idx]['kind'] == 'object':
                continue
            col = int(row.argmax())
            value = float(row[col])
            contrast = value - float(row.mean())
            if value < .23 or contrast < max(.016, 1.25*float(row.std())):
                continue
            item = dict(label=names[col], group=family, source='Regional CLIP hypothesis',
                        score=round(value, 4), region=idx)
            if item['label'] not in best or best[item['label']]['score'] < value:
                best[item['label']] = item
    return sorted(best.values(), key=lambda h: -h['score'])
