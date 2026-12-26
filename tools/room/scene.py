"""room.json для сайту: python scene.py КУДИ ../../frontend/src/demo/room"""
import json, os, sys
out, room = sys.argv[1:3]
d = json.load(open(f'{out}/scene.json'))
r = lambda p: [round(x, 2) for x in p]
json.dump({
    'things': {k: r([m[i][3] for i in range(3)]) for k, m in d['things'].items()},
    'bulbs': [r(p) for p in d['lights']],
    'bytes': {k: os.path.getsize(f'{room}/room-{k}.glb') for k in ('hi', 'lo')},
}, open(f'{room}/room.json', 'w'), indent=1)
