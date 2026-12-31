"""Evidence-first visual retrieval. Similarity orders candidates, never certifies a match."""
from __future__ import annotations
from dataclasses import dataclass, field
from difflib import get_close_matches
from functools import lru_cache
from region_features import affinity, POSITIONS
import itertools
import re
import unicodedata
import numpy as np
from photo_features import COLOURS, SCENES

STRONG, POSSIBLE, NONE = "Strong evidence", "Possible match requiring review", "No reliable match"
RELATIONS = ('in front of','standing near','parked beside','to the left of','to the right of',
             'left of','right of','above','below','beside','near','between','behind','inside',
             'outside','holding','opposite')
ALIASES = {'stairs':'staircase','apartments':'apartment','grey':'gray','reddish':'red','automobile':'car','two wheeler':'scooter',
           'motorbike':'motorcycle','jcb':'excavator','digger':'excavator','next to':'beside',
           'water thank':'water tank','coco nut':'coconut','sign board':'signboard',
           'vacant plot':'empty plot','empty site':'empty plot','electricity pole':'electric pole',
           'on the left':'left','on the right':'right','left side':'left','right side':'right'}
ALIASES.update({
    'adjacent to':'beside', 'alongside':'beside', 'in the foreground':'bottom', 'in the background':'top',
    'on the top':'top', 'at the bottom':'bottom', 'center':'centre', 'turquoise':'teal', 'cyan':'teal',
    'greenish':'green', 'bluish':'blue', 'navy':'dark blue', 'charcoal':'dark gray', 'sky blue':'light blue',
    'fencing':'fence', 'netting':'mesh', 'net':'mesh', 'wire mesh':'mesh', 'barrier':'fence',
    'perimeter':'boundary', 'dirt':'soil', 'bare earth':'soil', 'vacant land':'empty plot',
    'vacant site':'empty plot', 'open land':'empty plot', 'empty land':'empty plot', 'vacant lot':'empty plot',
    'empty lot':'empty plot','automobiles':'cars','motor car':'car','lorry':'truck','bike':'motorcycle',
    'gaadi':'vehicle','gadi':'vehicle','neela':'blue','neeli':'blue','hara':'green','hari':'green',
    'नीली':'blue','नीला':'blue','हरी':'green','हरा':'green','कार':'car','गाड़ी':'vehicle','बाड़':'fence',
    'जमीन':'land','दिखाओ':'show','मुझे':'me','फोटो':'photo','के पास':'near','वाली':'with',
    'ನೀಲಿ':'blue','ಹಸಿರು':'green','ಕಾರು':'car','ಬೇಲಿ':'fence','ಫೋಟೋ':'photo','ತೋರಿಸಿ':'show',
})
SCENE_GROUPS = {
    'boundary': {'wall','compound wall','concrete wall','brick wall','mesh fence','wire fence','wooden fence','fence'},
    'fence': {'mesh fence','wire fence','wooden fence','fenced plot','fence'},
    'mesh': {'mesh fence','wire fence','mesh'}, 'mesh fence': {'mesh fence','wire fence'},
    'wall': {'compound wall','concrete wall','brick wall','wall'},
    'compound wall': {'concrete wall','brick wall','compound wall'},
    'building': {'house','apartment','building','independent house','unfinished building'},
    'house': {'house','independent house'}, 'soil': {'exposed soil','red soil','muddy ground','soil'},
    'pole': {'utility pole','electric pole','street light'}, 'construction': {'building site','construction site'},
}
VOCAB = set('scooter balloon motorcycle vehicle bicycle excavator signboard helicopter construction entrance'.split())
VOCAB.update(' '.join(SCENE_GROUPS).split() + list(COLOURS))
VOCAB.update(' '.join(itertools.chain.from_iterable(SCENES.values())).split())
GROUPS = {'vehicle':{'car','truck','bus','motorcycle','scooter','bicycle','van','tractor','rickshaw'},'animal':{'cat','dog','horse','cow','bird','sheep'}}
NEG = r'but without|and without|but no|and no|without|except|exclude|excluding|not|no'
FILL = r"it|them|out|colour|color|coloured|colored|parked|nearby|uploaded|surrounded|around|along|at|did|we|just|show|find|give|only|me|who|whose|which|was|is|client|associated|plots?|images?|ones?|linked|to|remember|recall|seeing|there|where|had|seen|could|look|up|pull|showing|shows|featuring|land|lot|by|can|you|i|saw|landmarks?|the|sites?|property|properties|all|that|has|containing|contains|photos?|photographs?|pictures?|of|a|an|in|for|my|please|having|visible|with|are|were|but"

@lru_cache(1024)
def normalize(text: str) -> str:
    text = unicodedata.normalize('NFKC',text).casefold()
    text = re.sub(r"""[?!.:"'–-]"""," ",text)
    for key, value in ALIASES.items():
        text = re.sub(r'(?<![\w\u0900-\u097f\u0c80-\u0cff])'+re.escape(key)+r'(?![\w\u0900-\u097f\u0c80-\u0cff])',value,text)
    return ' '.join(text.split())

def singular(word):
    return word[:-1] if word.endswith('s') and not word.endswith(('ss','us','is')) else word

@lru_cache(1024)
def phrase(s):
    s = re.sub(r'\bempty plot[s]?\b','emptyplot',s)
    s = re.sub(r'\b(?:'+FILL+r')\b',' ',s).replace('emptyplot','empty plot')
    words = []
    for word in s.split():
        word = singular(word)
        if len(word)>=6 and word.isascii() and word not in VOCAB:
            word = next(iter(get_close_matches(word,VOCAB,n=1,cutoff=.86)),word)
        words.append(word)
    return ' '.join(words).replace('mesh mesh','mesh')

@dataclass
class Plan:
    required: list[list[str]] = field(default_factory=list)
    excluded: list[str] = field(default_factory=list)
    relations: list[tuple[str,...]] = field(default_factory=list)

# A pronoun referring to the requested plot or image is not another object.
PLOT_REFERENCE = re.compile(
    r'\s+(?:(?:near|beside|behind|close to|in front of|alongside|opposite) '
    r'(?:it|them|the (?:plot|site|property))|(?:in|on) (?:it|them)|nearby)$'
)

IMAGE = r"(?:photos?|photographs?|images?|pictures?)"
UPLOAD_REFERENCE = re.compile(
    rf"\b(?:uploaded (?={IMAGE}\b)|(?P<image>{IMAGE}) "
    r"(?:(?:that|which) )?(?:(?:i|we)(?: have)? |was |were )?(?:just )?uploaded\b)"
)

def upload_query(text):
    """Separate the source of a photo from the things visible in it."""
    return UPLOAD_REFERENCE.subn(lambda m: m['image'] or '', normalize(text))

def describes_scene(text):
    q, _ = upload_query(text)
    subject = re.search(r'\b(?:plots?|sites?|propert(?:y|ies)|photos?|pictures?|images?|photographs?)\b', q)
    if not subject:
        return False
    tail = q[subject.end():].strip()
    clue = re.sub(r'^(?:(?:which|that) )?(?:had|has|have|with|showing|featuring|near|beside|close to) ', '', tail)
    if clue == tail:
        return False
    clue = PLOT_REFERENCE.sub('', clue)
    words = phrase(clue).split()
    if not words:
        return False
    return bool(PLOT_REFERENCE.search(tail) or
                len(words)>1 and words[0] in COLOURS or
                ' '.join(words) in {phrase(label) for group in SCENES.values() for label in group})

def client_scene(text):
    """Extract the scene separately from a request for the person who saw it."""
    q = normalize(text)
    subject = re.search(r'\b(?:plots?|sites?|propert(?:y|ies)|photos?|pictures?|images?|photographs?)\b',q)
    if not subject or not re.search(r'\b(?:who|whom|whose|clients?|customers?|buyers?)\b',q):
        return None
    if not re.search(r'\b(?:showed|showing|shown|show|visited|viewed|saw|who|whom|whose|which|name)\b',q):
        return None
    return re.sub(r'\s+(?:we showed|was shown|did we show)(?: to)?$', '', q[subject.start():])

def scene_clients(out, pool, state):
    """A reference, direct assignment and completed visit are different evidence."""
    people = {c['id']:c['name'] for c in state['clients']}
    shown = {r['id'] for r in out['photos']}
    photos = [p for p in pool if p['id'] in shown]
    sites = set(out.get('sites',[]))
    visits = {e.get('client') for e in state.get('meetings',[])
              if e.get('site') in sites and e.get('completed') and
              re.search(r'\b(?:visit|viewing|showing|walkthrough)\b',e.get('title',''),re.I)}
    assigned = {p.get('client') for p in photos}
    demo = {k for p in photos if p.get('demoReference') for k in p.get('referenceClients',[])}
    def names(keys):
        return ', '.join(name for k,name in people.items() if k in keys)
    out['clients'] = [k for k in people if k in visits or k in assigned]
    if names(visits):
        out['text'] += ' Completed visits for linked plots: '+names(visits)+'. Verify the photo match.'
    else:
        out['text'] += ' I cannot confirm who was shown the plot from these records.'
    if names(assigned-visits):
        out['text'] += ' Photo assignments only: '+names(assigned-visits)+'.'
    if not out['clients'] and names(demo):
        out['text'] += ' Demo references only (not evidence of a visit): '+names(demo)+'.'

def parse(text: str) -> Plan:
    plan = Plan()
    q, _ = upload_query(text)
    q = re.sub(r'\b(?:your|our) (?=(?:photos?|pictures?|images?|photographs?|sites?|plots?|properties|property)\b)', '', q)
    if describes_scene(q):
        q = PLOT_REFERENCE.sub("", q)
    q = re.sub(r'\b(?:that|which)?\s*(?:i |we )?(?:have )?uploaded\b', ' ', q)
    q = re.sub(r'\b(?:beside|behind|near|in front of|next to) (?:the )?(?:site|plot|property|it|them)\b', ' ', q)
    q = re.sub(r'\bempty plots?\b','emptyplot',q)
    q = re.sub(r'\b(?:with|containing|featuring|showing|surrounded by|having)\b', ' and ',q)
    q = re.sub(r'\bbetween (.+?) and ',r'between \1 & ',q)
    if re.search(r'\b(?:plot|property|site) opposite\b',q):
        plan.relations.append(('opposite','viewpoint','subject'))
    parts = re.split(r'\b(?:'+NEG+r')\b',q)
    for excluded,part in enumerate(parts):
        for clause in re.split(r'\band\b|,',part):
            options = []
            for item in re.split(r'\bor\b',clause):
                bits = re.split(r'\b('+'|'.join(RELATIONS)+r')\b',item)
                terms = [phrase(t) for t in bits[::2]]
                if len(bits)==3 and bits[1]=='between' and '&' in bits[2]:
                    terms = [terms[0], *map(phrase,bits[2].split('&',1))]
                if excluded:
                    plan.excluded.extend(t for t in terms if t)
                elif len(bits)>1 and all(terms):
                    plan.required.extend([[t] for t in terms])
                    for i,rel in enumerate(bits[1::2]):
                        plan.relations.append((rel.removeprefix('to the '),*terms[i:i+ (3 if rel=='between' else 2)]))
                else:
                    options.extend(t for t in terms if t)
            if options:
                plan.required.append(options)
    return plan

def geometry(rel: str, a, b, c=None) -> bool | None:
    """Normalized image plane only. Near/beside use the larger box extent as scale."""
    x,y,r,d = a
    u,v,s,t = b
    dx,dy = max(0,u-r,x-s),max(0,v-d,y-t)
    scale = max(r-x,d-y,s-u,t-v)
    if rel=='between' and c:
        return (r<=u and c[2]<=x) or (r<=c[0] and s<=x)
    return {'left of':r<=u, 'right of':s<=x, 'above':d<=v, 'below':t<=y,
            'inside':x>=u and y>=v and r<=s and d<=t, 'outside':dx>0 or dy>0,
            'near':np.hypot(dx,dy)<=scale,
            'beside':(r<=u or s<=x) and dy==0 and dx<=scale}.get(rel)

def ocr_hit(term, lines):
    parts = [w for w in term.split() if w not in ('number','board','sign','signboard','text','reading','saying')]
    if not parts:
        return None
    for line in lines:
        words = normalize(line['text']).split()
        if all(any(w==s or (not w.isdigit() and len(w)>=3 and (w in s or get_close_matches(w,[s],cutoff=.8)))
                   for s in words) for w in parts):
            return line['text']
    return None

def assess(meta, plan, notes=True, rarity=None):
    f = meta.get('features',{})
    objs = f.get('objects',[])
    tags = {singular(x.lower()) for x in meta.get('objects',[])}
    hints = f.get('hints',[])
    regions = f.get('regions',[])
    weights, contradictions = {}, set()
    note = phrase(normalize(meta.get('landmark',''))) if notes else ''
    hits, missing, boxes, direct = [], [], {}, set()
    blocked = False
    def evidence(term):
        words = term.split()
        colours = [w for w in words if w in COLOURS]
        side = next((w for w in words if w in POSITIONS),None)
        tone = next((w for w in words if w in ('dark','light') and colours), None)
        noun = ' '.join(w for w in words if w not in colours and w not in (side, tone))
        labels = GROUPS.get(noun,{noun})
        detected = [o for o in objs if o['label'] in labels]
        def located(o):
            return not side or side in (o.get('side'), o.get('band'))
        def colour_fit(o):
            if not colours:
                return 1.
            samples = o.get('colours') or [dict(name=o.get('colour'))]
            def fit(w, i, sample):
                strength = 1 if i==0 else .6 if sample.get('fraction',0) >= .2 else 0
                if tone and sample.get('tone') != tone:
                    strength *= .75
                return affinity(w,sample['name'])*strength
            return min(max(fit(w,i,d) for i,d in enumerate(samples)) for w in colours)
        boxes[term] = [o for o in detected if located(o) and colour_fit(o)>0]
        if boxes[term]:
            fit = max(map(colour_fit, boxes[term]))
            weights[term] = 1. + .45*fit if colours else 1.
            direct.add(term)
            if colours:
                missing.append(('Approximate shade or secondary colour: ' if fit < 1 else 'Estimated object colour: ')+term)
            return 'DETR region: '+term
        if detected and (side or colours):
            contradictions.add(term)
        text = ocr_hit(term,f.get('ocr',{}).get('lines',[]))
        if text:
            weights[term] = 1.1
            return 'Visible text candidate: '+text
        if note and all(w in {singular(t) for t in note.split()} for w in words):
            weights[term] = 1.1
            return 'Manual landmark: '+term
        if noun.split() and not side and not colours and noun.split()[-1] in {o['label'] for o in objs}:
            missing.append('Modifier: '+term)
            return 'Detected object: '+noun.split()[-1]
        if not colours and not side and (term in tags or noun in GROUPS and tags.intersection(labels)):
            weights[term] = .65
            return 'Image tag: '+term
        candidates = []
        for h in hints:
            label = phrase(normalize(h['label']))
            if label not in SCENE_GROUPS.get(noun, {noun}):
                continue
            idx = h.get('region')
            window = regions[idx] if isinstance(idx,int) and 0<=idx<len(regions) else {}
            if not located(window):
                continue
            if colours:
                samples = window.get('palette', [])
                match = min(max((affinity(c,d['name'])*min(1,d['fraction']/.15)
                                 for d in samples),default=0) for c in colours)
                if not match:
                    continue
                # Prefer a compact colour patch on the same side as the semantic crop.
                support = max((affinity(c,r.get('focus')) * (rarity or {}).get(r['focus'],1.)
                               for c in colours for r in regions
                               if r.get('kind')=='colour' and r['side']==window.get('side')),default=0)
                strength = .35 + .25*match + .35*support
                if h.get('group') == 'equipment' and (not support or window.get('kind') != 'colour'):
                    continue
            else:
                strength = .5
            candidates.append((strength, h['label'], window.get('side','')))
        if candidates:
            weight, label, where = max(candidates)
            weights[term] = round(weight, 4)
            if colours:
                missing.append('Region colour only. Verify it belongs to '+term)
            return ('Scene hypothesis: '+label+' '+where+' ('+term+')').strip()
        return None
    for group in plan.required:
        found = [evidence(term) for term in group]
        match = next((x for x in found if x),None)
        if match:
            hits.append(match)
        else:
            missing.append(' or '.join(group))
    for term in plan.excluded:
        found = evidence(term)
        if found:
            blocked = True
            missing.append('Conflicts with exclusion: '+found)
        else:
            missing.append('Cannot verify absence of '+term)
    for rel,*terms in plan.relations:
        label = terms[0]+' '+rel+' '+' and '.join(terms[1:])
        outcomes = [geometry(rel,*(o['rect'] for o in group))
                    for group in itertools.product(*(boxes.get(t,[]) for t in terms))
                    if len({id(o) for o in group})==len(group)]
        if any(outcomes):
            hits.append('2D geometry: '+label)
        else:
            if outcomes and all(v is not None for v in outcomes) and rel not in ('near','beside'):
                blocked=True
            missing.append('Unverified relation: '+label)
    areas=[(x2-x1)*(y2-y1) for term,group in boxes.items() if term in direct for obj in group
           for x1,y1,x2,y2 in [obj['rect']]]
    return dict(matched=hits,unverified=missing,conflict=blocked,regionArea=max(areas,default=0),
                relationshipVerified=bool(plan.relations) and not any('relation:' in x for x in missing),
                direct=bool(direct),calibrated=False,components=weights,contradictions=sorted(contradictions))

def rank(q, photos, use_notes=True):
    import vision
    _, uploads = upload_query(q)
    if not photos:
        return []
    if uploads:
        photos = [(m, v) for m, v in photos if not m.get('ref')]
        if not photos:
            return []
    plan = parse(q)
    terms = list(dict.fromkeys(t for g in plan.required for t in g))
    if len(terms)+len(plan.excluded)>16:
        raise ValueError('Use at most 16 visual constraints')
    if not terms and not plan.excluded:
        return [dict(id=m['id'],score=None) for m,v in photos]
    try:
        scores = vision.similarity(photos,terms) if terms else None
    except (OSError,RuntimeError):
        scores = None  # OCR, notes and detections remain searchable offline.
    # A single open-ended concept may have no corresponding detector class.
    # Require a development-set semantic floor AND agreement on the best image
    # between the complete frame and the multi-view ranking. Never a strong match.
    rarity = {}
    if len(photos)>=12:
        from collections import Counter
        counts = Counter(c for m,_ in photos for c in {r['focus'] for r in
                         m.get('features',{}).get('regions',[]) if r['kind']=='colour'})
        rarity = {c:min(3.,float(np.log((len(photos)+1)/(1+n)))) for c,n in counts.items()}
    semantic = {}
    neighbours = {}
    if scores is not None and len(photos)>1:
        frame = np.asarray([v for m,v in photos]) @ np.stack([vision.embed(t) for t in terms]).T
        # A padded crop can hide texture cues. Keep the original multi-view
        # comparison as an independent vote for open-vocabulary searches.
        classic = vision.similarity([(dict(regions=m.get('regions',[])[:4]),v) for m,v in photos],terms)
        for col,term in enumerate(terms):
            best = int(frame[:,col].argmax())
            if (classic[best,col]>=.18 and best==classic[:,col].argmax() and
                classic[best,col]>np.median(classic[:,col]) and
                not re.search(r'\b(?:number|text|left|right|\d+)\b',term)):
                semantic[term]=best
            best = int(scores[:,col].argmax())
            if (scores[best,col] >= .18 and best==frame[:,col].argmax()
                    and scores[best,col]>np.median(scores[:,col])
                    and not re.search(r'\b(?:number|text|left|right|\d+)\b',term)):
                semantic[term]=best
        # The best frame and best region often differ. Compare the complete
        # description against both views and require agreement near the top,
        # above the gallery background. Keep these results in the review tier.
        words = set(' '.join(terms).split())
        if (len(words)>=2 and not plan.excluded and not words.intersection(POSITIONS)
                and not any(w.isdigit() or w in ('text','number') for w in words)
                and all(len(group)==1 for group in plan.required)):
            description = ' and '.join(terms)
            whole = vision.similarity(photos,[description])[:,0] if len(terms)>1 else scores[:,0]
            classic_joint = classic.mean(1)
            ensemble = np.stack((whole, scores.mean(1), classic_joint))
            relative_joint = (ensemble-ensemble.mean(1,keepdims=True))/np.maximum(
                .007,ensemble.std(1,keepdims=True))
            # A single-term query gives duplicate columns, so count the context
            # crops as an independent vote and require both views.
            limit = min(6,max(1,int(np.sqrt(len(photos))/2)))
            order = (-ensemble).argsort(axis=1).argsort(axis=1)
            for i in range(len(photos)):
                if (whole[i]>=.175 and order[2,i]<limit and min(order[:2,i])<limit
                        and relative_joint[:,i].mean()>=1.05):
                    neighbours[i] = min(3.,float(relative_joint[:,i].mean()))
    if scores is not None:
        relative = np.clip((scores-scores.mean(0))/np.maximum(scores.std(0),.008), -2, 3)
    result = []
    for i,(meta,vec) in enumerate(photos):
        e = assess(meta,plan,use_notes,rarity)
        if scores is not None:
            clauses = [max(float(scores[i,terms.index(t)]) for t in group) for group in plan.required]
            similarity = (min(clauses),sum(clauses)/len(clauses))
        else:
            similarity = (0.,0.)
        agreement = 0.
        if scores is not None:
            agreement = sum(max(float(relative[i,terms.index(t)]) for t in group) for group in plan.required)
            e['similarities'] = {t:round(float(scores[i,j]),5) for j,t in enumerate(terms)}
        def plausible(t):
            colours = set(t.split()).intersection(COLOURS)
            windows = meta.get('features',{}).get('regions',[])
            if not colours or not windows:
                return True
            return all(any(affinity(c,d['name']) for w in windows for d in w['palette']) for c in colours)
        strengths = []
        for group in plan.required:
            label=' or '.join(group)
            if label not in e['unverified']:
                strengths.append(max(e['components'].get(term,.4) for term in group))
                continue
            aligned=next((t for t in group if semantic.get(t)==i and
                          t not in e['contradictions'] and plausible(t)),None)
            if aligned:
                e['matched'].append('CLIP visual similarity: '+aligned)
                e['components'][aligned] = .55
            strengths.append(.55 if aligned else 0.)
        matched = sum(v>0 for v in strengths)
        coverage = matched/max(1,len(strengths))
        supported = coverage==1 or (matched>=2 and coverage>=.5) or (e['direct'] and coverage>=.5)
        if i in neighbours and not e['contradictions'] and all(map(plausible,terms)):
            agreement += neighbours[i]
            if not supported:
                supported = True
                e['matched'].append('Similar overall scene in multiple CLIP views')
                e['unverified'].append('Individual details need visual review')
        category = NONE
        if supported and not e['conflict'] and e['matched']:
            if e['direct'] and e['regionArea'] < .02:
                e['unverified'].append('Small region: inspect the original image')
            category = STRONG if e['direct'] and not e['unverified'] and all(
                h.startswith(('DETR','2D')) for h in e['matched']) else POSSIBLE
        # Never interpret fusion weights or embedding similarities as probabilities.
        e['coverage'] = round(coverage, 4)
        fusion = (sum(strengths) + .24*agreement + .45*coverage + .2*e['relationshipVerified']
                  - .5*len(e['contradictions']) + 3*similarity[1] + similarity[0])
        key = (category==STRONG,category==POSSIBLE,not e['conflict'],fusion,e['regionArea'])
        result.append((key,dict(id=meta['id'],score=round(similarity[1],5),category=category,
                      accepted=category==STRONG,evidence=e,indexVersion=meta.get('indexVersion','legacy'))))
    return [r for _,r in sorted(result,key=lambda pair:pair[0],reverse=True)]

def response(ranked, clients=None):
    shown = [r for r in ranked if r.get('category')!=NONE][:12]
    rest = [r for r in ranked if r not in shown]
    message = "No matching photograph found."
    if shown:
        strong = sum(r.get('category')==STRONG for r in shown)
        possible = sum(r.get('category')==POSSIBLE for r in shown)
        message = f"{len(shown)} photograph{'s' if len(shown)!=1 else ''} to review."
        if possible:
            message += f" {strong} strong, {possible} possible. Check the evidence."

    return dict(kind='visual',text=message,photos=shown,morePhotos=rest,clients=clients or [],calibrated=False)

def followup(q,ctx,s,ranker):
    previous = ctx.get('visualIds')
    if not isinstance(previous,list) or not all(isinstance(i,str) for i in previous[:100]):
        return None
    allowed = set(previous[:100]) & {m['id'] for m in s['photos']}
    if not allowed:
        return None
    if re.search(r'\b(another|similar)\b',q) and re.search(r'\b(photos?|photographs?|images?|pictures?|ones?|results?)\b',q):
        from store import rows
        vectors = {m['id']:np.asarray(v) for m,v in rows()}
        ordinal = re.search(r'\b(first|second|third|fourth|fifth)\b',q)
        pos = ['first','second','third','fourth','fifth'].index(ordinal[1]) if ordinal else 0
        if pos>=len(previous) or previous[pos] not in allowed:
            return dict(kind='clarify',text='Select a photograph from the current results.')
        seed = vectors.get(previous[pos])
        if seed is None:
            return None
        neighbours = sorted(((float(seed@v),k) for k,v in vectors.items() if k!=previous[pos]),reverse=True)
        return dict(kind='visual',text=f'Similar to photo {pos+1} by image embedding only. No object match verified.',
                    photos=[dict(id=k,score=score,category=POSSIBLE,evidence=dict(
                        matched=['Visual similarity to the previous image'],unverified=['Specific details'])) for score,k in neighbours[:6]])
    if q.startswith(('only show','only the','exclude ','without ','just the')) and not re.search(r'\b(?:client|sale|meeting|appointment)s?\b',q):
        ranked = ranker(q,allowed,all_scores=True)
        if q.startswith(('exclude ','without ')):
            for r in ranked:
                if not r.get('evidence',{}).get('conflict'):
                    r['category']=POSSIBLE
        return response(ranked)
    return None
