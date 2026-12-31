"""Compare an already indexed original against ALL candidates on a disposable copy."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import time

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("copy", type=Path)
    parser.add_argument("original", type=Path)
    parser.add_argument("questions", type=Path, help="One evaluation query per line")
    args = parser.parse_args()
    path = args.copy.resolve(strict=True)
    if not path.is_relative_to((BASE/'tmp').resolve()) or not (path/'flow.db').is_file():
        parser.error("Use an isolated copy under tmp")
    os.environ.update(FLOW_DATA=str(path), FLOW_MODE='demo', FLOW_TEST_MEMORY='0',
                      PYTHON_DOTENV_DISABLED='1', FLOW_CLOUD_DAILY_CALLS='0', OPENAI_API_KEY='')
    import server
    import visual_search
    key = hashlib.sha256(args.original.read_bytes()).hexdigest()
    rows = server.rows()
    target = next(m for m, _ in rows if m['id'] == key)
    assert not target.get('landmark')
    assert hashlib.sha256((path/key).read_bytes()).hexdigest() == key
    print(json.dumps(dict(count=len(rows), features=target.get('features'))))
    for q in args.questions.read_text(encoding='utf-8-sig').splitlines():
        if not q.strip():
            continue
        info = dict(query=q, plan=vars(visual_search.parse(q)))
        for field, voice in [('typed', False), ('voiceTranscript', True)]:
            start = time.perf_counter()
            answer = server.ask(dict(q=q, context=dict(voice=voice)))
            photos = answer.get('photos', [])
            info[field] = dict(seconds=round(time.perf_counter()-start, 4), kind=answer['kind'],
                               rank=next((i for i, r in enumerate(photos, 1) if r['id']==key), None),
                               shown=len(photos))
        ranked = server.rank_photos(q, all_scores=True)
        for i, row in enumerate(ranked, 1):
            if row['id'] == key:
                info.update(rawRank=i, score=row.get('score'), evidence=row.get('evidence'))
        print(json.dumps(info), flush=True)


if __name__ == '__main__':
    main()
