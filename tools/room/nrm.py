"""Чи всі поверхні дивляться назовні: python nrm.py КУДИ. Промінь зсередини назад не має одразу впиратися у власний предмет."""
import bpy, sys, os
from mathutils import Vector
from mathutils.bvhtree import BVHTree
bpy.ops.wm.open_mainfile(filepath=os.path.abspath(sys.argv[1] + '/room.blend'))
n=0
for o in bpy.context.scene.objects:
    if o.type!='MESH' or 'group' not in o or o['group'] in ('goods',): continue
    me=o.data
    t=BVHTree.FromPolygons([v.co for v in me.vertices],[list(p.vertices) for p in me.polygons]); inn=out=0
    P=me.polygons; step=max(1,len(P)//150)
    for p in list(P)[::step]:
        a=t.ray_cast(p.center+p.normal*1e-3,p.normal)[0] is None; b=t.ray_cast(p.center-p.normal*1e-3,-p.normal)[0] is None
        if a and not b: out+=1
        if b and not a: inn+=1
        if a and b and False: pass
    if inn>out*1.0 and inn>3: n+=1; print('ВИВЕРНУТО', o.name, o['group'], o['thing'], inn, out, [round(x,1) for x in P[0].center])
    if o['group']=='floor': print('FLOOR', o.name, len(P), [ [round(x,2) for x in (p.normal.x,p.normal.y,p.normal.z,p.center.z)] for p in list(P)[:2]], inn,out)
print('всього',n)
sys.exit(1 if n else 0)   # build.sh далі не піде
