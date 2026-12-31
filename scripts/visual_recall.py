"""Leave annotations out of ranking and evaluate against the annotated source photograph.

An annotation identifies one known positive. Other positives may not have labels.
These are discovery probes, not exhaustive relevance or absence judgements.
"""
from pathlib import Path
import argparse
import json
import os
import sys
import time
import statistics

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
from phase1_eval import metrics, peak_mb


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('copy', type=Path, help='Isolated gallery below tmp')
    parser.add_argument('--source', type=Path, default=BASE, help='Trusted local source for comparison')
    args = parser.parse_args()
    path = args.copy.resolve(strict=True)
    if not path.is_relative_to((BASE/'tmp').resolve()) or not (path/'flow.db').is_file():
        parser.error('Provide a disposable gallery under tmp')
    sys.path.insert(0,str(args.source.resolve(strict=True)))
    os.environ.update(PYTHON_DOTENV_DISABLED='1', FLOW_CLOUD_DAILY_CALLS='0',
                      FLOW_DATA=str(path), FLOW_TEST_MEMORY='0', OPENAI_API_KEY='')
    from store import rows
    from visual_search import rank, NONE
    indexed = rows()
    cases = [(m['landmark'],m['id']) for m,_ in indexed if (m.get('landmark') or '').strip()]
    pool = [(dict(m,landmark=''),v) for m,v in indexed]
    outcome, raw, times = [], [], []
    start, cpu = time.perf_counter(), time.process_time()
    for text,key in cases:
        tick = time.perf_counter()
        result = rank(text,pool,use_notes=False)
        times.append(time.perf_counter()-tick)
        outcome.append(([r['id'] for r in result if r.get('category')!=NONE][:12],{key}))
        raw.append(([r['id'] for r in result],{key}))
    elapsed = time.perf_counter()-start
    print(json.dumps(dict(images=len(pool), primary=metrics(outcome), ordering=metrics(raw),
                          first=times[0], median=statistics.median(times), elapsed=elapsed,
                          cpuSeconds=time.process_time()-cpu,peakPythonMB=peak_mb())))


if __name__=='__main__':
    main()
