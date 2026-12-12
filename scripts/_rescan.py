import json, sys
sys.path.insert(0, '/workspace/rss_work/travel/scripts')
import fix_text_thumbs as F
from multiprocessing import Pool

def work(args):
    slug, path = args
    try:
        raw = open(path, 'rb').read()
    except Exception:
        return slug, None
    return slug, (F.is_clean(F.boxes_of(raw)) and F.photo_like(raw))

if __name__ == '__main__':
    import os
    data = json.load(open('/workspace/rss_work/travel/data.json'))
    lo, hi = int(sys.argv[1]), int(sys.argv[2])
    items = []
    for e in data[lo:hi]:
        s = str(e['slug'])
        items.append((s, f'/workspace/rss_work/travel/images/thumbs/{s}.webp'))
    out = {}
    with Pool(6) as p:
        for slug, ok in p.imap_unordered(work, items, chunksize=4):
            out[slug] = ok
    json.dump(out, open(f'/workspace/trip_thumbs/clean_{lo}_{hi}.json', 'w'))
    bad = [s for s, ok in out.items() if ok is False]
    print(f'{lo}-{hi}: total {len(out)} bad {len(bad)}')
    for s in bad[:40]:
        e = [x for x in data if str(x['slug']) == s]
        print(' ', s, e[0]['ty'], e[0]['t'][:50])
