"""Disambiguate visual recall from inventory and map requests before pronoun resolution."""
import datetime as dt
import re

from app_clock import IST, today
from geo_core import distance
from nlp_entities import fold
from visual_search import COLOURS, normalize, response, scene_clients

MEDIA = r'photos?|photographs?|pictures?|images?'
PROPERTY = r'plots?|sites?|properties|property|land|lots?'
CLUE = (r'cars?|vehicles?|motorcycles?|scooters?|trucks?|bicycles?|buses|excavators?|'
        r'boundary|mesh|fences?|walls?|netting|soil|grass|gravel|mud|bricks?|tanks?|trees?|poles?|'
        r'houses?|buildings?|signboards?|shutters?|balconies|tractors?|gates?|rickshaws?')
EXTERNAL = (r'book|create|add|delete|schedule|move|reschedule|update|cancel|change|confirm|'
            r'meetings?|appointments?|calendar|calls?|price|budget|dimensions?|sqft|square|'
            r'feet|metres?|meters?|kilometres?|km|nearest|closest|directions|compare|'
            r'ownership|owner|valuation|legal|value|revenue|forecast|bda|history|count|how many')


def previous_photo(state, memory, ctx):
    previous = memory.previous.get('photos', []) or ctx.get('visualIds') or []
    key = previous[0] if len(previous)==1 else ctx.get('photo') if not previous else None
    return next((p for p in state['photos'] if p['id']==key), None)


def recorded_area(q, pool, previous):
    """Match recorded labels first, then a unique catalogue locality and current pin."""
    from geo_areas import areas
    from geo_search import default_radius
    reference = re.search(r'\b(?:in|at|around|near) (?:this|that|the same) (?:location|area|locality)\b', q)
    if reference:
        point = (previous or {}).get('geo', {}).get('display')
        if not point:
            return q, [], 'Select a photo with a recorded pin first.'
        return q.replace(reference[0], ''), nearby(pool, point, default_radius()), 'Near the selected photo pin.'
    for match in re.finditer(r'\b(?:in|near|around|at|from) (?:the )?(.+?)(?= (?:with|having|showing|featuring|that had|containing|and|uploaded)\b|$)', q):
        place = fold(match[1])
        if not place or re.fullmatch(r'(?:a |an )?(?:'+PROPERTY+'|it|them|front|background|foreground|centre|left|right|top|bottom)', place):
            continue
        if re.match(r'^(?:a |an )?(?:'+CLUE+'|'+'|'.join(COLOURS)+r')\b',place) or place.startswith('front of '):
            continue
        def recorded(p):
            fields = [p.get('area'),p.get('address')]
            if p.get('geo',{}).get('revision') and p['geo'].get('manual'):
                return False
            return any(re.search(r'\b'+re.escape(place)+r'\b', fold(text)) for text in fields if text)
        matches = [p for p in pool if recorded(p)]
        directory = areas()
        if directory:
            point = directory.find(place)
            if not point and len(place)>=3:
                choices = directory.lookup(place)
                if len(choices)==1:
                    point = choices[0]
            if point:
                ids = {p['id'] for p in matches}
                matches.extend(p for p in nearby(pool, point, default_radius()) if p['id'] not in ids)
        if matches:
            return q.replace(match[0], ''), matches, 'Recorded locality or nearby pin. Verify the location.'
        if not re.search(r'\b(?:'+CLUE+'|'+PROPERTY+r'|it|them)\b', place):
            return q, [], 'No matching recorded locality or pin. Check the area name.'
    return q, pool, ''


def nearby(pool, point, radius):
    return [p for p in pool if p.get('geo',{}).get('display') and
            distance(p['geo']['display'], point) <= radius]


def layout_query(q, photos):
    # Speech recognizers join the initial to "group" and omit "Employees".
    layout = r'\b(?:d|de|dee)\s*group(?: employees?)? layout\b'
    if not re.search(layout, q):
        return q
    name = 'd group employees layout'
    if not any(name in fold(p.get(field) or '') for p in photos for field in ('address','area')):
        return q
    q = re.sub(layout, name, q)
    if re.fullmatch(r'(?:(?:show(?: me)?|find|search(?: for)?) )?(?:the )?'+name, q):
        return 'photos in '+name
    q = re.sub(name+r' ('+MEDIA+r'|'+PROPERTY+r')\b', r'\1 in '+name, q)
    return re.sub(r'\b('+MEDIA+r'|'+PROPERTY+r') (?:of )?(?:the )?'+name, r'\1 in '+name, q)


def route(raw, state, memory, ctx, rank):
    q = normalize(raw)
    def has(pattern):
        return re.search(r'\b(?:'+pattern+r')\b', q)
    q = re.sub(r'\b(?:upload|uploading)\b', 'uploaded', q)
    if has(EXTERNAL) or memory.pending or memory.slots or memory.awaiting or not state['photos']:
        return
    q = layout_query(q, state['photos'])
    if has(r'(?:photo|picture|image|site|plot) (?:number |no )?\d+|only|similar|another|these|those'):
        return
    media = has(MEDIA)
    feature = has(CLUE) or (has('|'.join(COLOURS)) and has(PROPERTY+'|'+MEDIA))
    previous = previous_photo(state, memory, ctx)
    if not feature and previous and has('this|that|it|its') and not has('uploaded|captured|taken|today|yesterday'):
        if has('client|customer|buyer') and not has('visit|showed|shown|interested|bought|sold|met'):
            person = next((c for c in state['clients'] if c['id']==previous.get('client')), None)
            if person and not previous.get('demoReference'):
                return dict(kind='records', clients=[person['id']], text='Assigned to this photograph only. '+person['name']+'. A visit or sale is unverified.')
        if has('where|location|located|on the map') and not has('near|in|around'):
            return dict(kind='visual', photos=[dict(id=previous['id'],score=None)],
                        text=previous.get('address') or 'Location unverified.')
    dated = bool(has('uploaded|taken|captured'))
    layout_property = has(PROPERTY) and has('d group employees layout') and not has('sold|reserved|available|unsold')
    if not feature and not (media and has('in|near|around|at|from|uploaded|captured|taken') or dated and has(PROPERTY) or layout_property):
        return
    if has(r'who|clients?|customers?|buyers?') and not has(PROPERTY+'|'+MEDIA):
        return
    if has('hospital|school|metro|station|airport') and not (media or has('with|showing|featuring')):
        return
    if has(r'last|next|tomorrow|week|month|year|before|after|between \d'):
        return
    pool = state['photos']
    clients = [c for c in state['clients'] if re.search(r'\b'+re.escape(normalize(c['name']))+r'\b',q)]
    if len(clients)>1:
        return dict(kind='clarify',text='Choose a single client for the photo search.')
    if clients:
        c = clients[0]
        links = {s['id'] for s in state['sites'] if c['id'] in s.get('interests',{}) or s.get('client')==c['id']}
        pool = [p for p in pool if p.get('client')==c['id'] or c['id'] in p.get('referenceClients',[])
                or links.intersection(p.get('sites',[]))]
        q = re.sub(r'\b'+re.escape(normalize(c['name']))+r'\b(?: s\b)?', '', q)
    else:
        # Do not reinterpret an unresolved person as an optional image attribute.
        person = re.search(r'\b(?:for (?!a |an |the |me )|(?:client|customer) (?:named |called )?)(.+?)(?= (?:with|showing|having|featuring|in)\b|$)',q)
        if person and not has('which|who|whose') and not re.search(
                r'\b(?:'+CLUE+'|'+MEDIA+'|'+PROPERTY+'|'+'|'.join(COLOURS)+r')\b',person[1]):
            return dict(kind='clarify',text='Give the full registered client name for this photo search.')
        if has(r'(?:client|customer) (?:named|called)'):
            return dict(kind='clarify',text='Please check the registered client name.')
    relationship = has('who|whose|clients?|customers?|buyers?')
    if relationship:
        if not has('which|who|whose|showed|shown|visited|interested|associated|linked|assigned') and not clients:
            return
        q = re.sub(r'^.*?\b(?:did we show|we showed|was shown|interested in|associated with|linked to|assigned to)\b','',q)
    if dated:
        uploaded = bool(has('uploaded'))
        pool = [p for p in pool if not uploaded or not p.get('ref')]
        if has('today|yesterday'):
            target = today()-dt.timedelta(days=int(bool(has('yesterday'))))
            def on_date(p):
                stamp = p.get('uploadedAt' if uploaded else 'date')
                if not stamp:
                    return False
                try:
                    instant = dt.datetime.fromisoformat(stamp)
                    return (instant.astimezone(IST) if instant.tzinfo else instant).date()==target
                except (TypeError, ValueError):
                    return False
            pool = [p for p in pool if on_date(p)]
        q = re.sub(r'\b(?:uploaded|today|yesterday|taken|captured|just|we|have)\b',' ',q)
    q, pool, location = recorded_area(' '.join(q.split()),pool,previous)
    if not pool:
        return dict(kind='visual',photos=[],text='No photographs meet those record filters. '+location)
    if not feature and not location and not dated:
        return
    query = ' '.join(q.split())
    ranked = rank(query,{p['id'] for p in pool},all_scores=True)
    out = response(ranked, [c['id'] for c in clients])
    if location:
        out['text'] += ' '+location
    shown = {r['id'] for r in out['photos']}
    out['sites'] = list(dict.fromkeys(k for p in pool if p['id'] in shown for k in p.get('sites',[])))
    if relationship and shown:
        scene_clients(out,pool,state)
        if re.search(r'\binterested\b',raw,re.I):
            interest = {person for site in state['sites'] if site['id'] in out['sites']
                        for person,stage in site.get('interests',{}).items()
                        if stage and stage!='Rejected'}
            people = [c for c in state['clients'] if c['id'] in interest]
            out['clients'] = list(dict.fromkeys(out['clients']+[c['id'] for c in people]))
            out['text'] += (' Recorded property interests include '+', '.join(c['name'] for c in people)+'.'
                            if people else ' No confirmed property interest for these photos.')
    if shown and not out['sites'] and has(PROPERTY):
        out['text'] += ' No confirmed parcel for these results.'
    return out
