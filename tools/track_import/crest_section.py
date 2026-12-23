# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline, paired GLB road tiles. No RPK writes or native collision registration."""
import math

from track_import import make_glb, require
from track_package import TrackPackage, sub, cross, unit
from world_star import write_json
from world_support import vertical_gaps

GROUND = '00082c06b8089346_1_polySurfaceShape2117'
LODS = ('0008d7d70d4929b3_1_polySurface556_LOD1', '00089589602c7dc4_1_polySurface556_LOD2',
        '00088a8ba6fbac39_1_polySurface556_LOD3')
MIXED = '0008fce7eef0e673_1_polySurfaceShape2115'
RISE = .16
HALF = 16
WIDTH = 5


def alignment(samples):
    # The sign drive provides horizontal alignment only. Wheel Y is never road Y.
    anchors = [p['center'] for p in samples if p['sample'] in (27,28)]
    require(len(anchors)==2, 'missing sign approach')
    a,b = anchors
    forward = unit((b[0]-a[0],0,b[2]-a[2]))
    require(forward[0]<-.9 and .2<forward[2]<.45 and 12<math.dist(a,b)<14,
            'unexpected crest heading')
    right = (forward[2],0,-forward[0])
    def at(d,lateral=0):
        return tuple((x+y)/2+d*f+lateral*r for x,y,f,r in zip(a,b,forward,right))
    return at


def height(points,faces,p):
    hits = [p[1]-h['wheel_minus_visual_y'] for h in vertical_gaps(points,faces,p)]
    require(hits and max(hits)-min(hits)<.002,'missing or ambiguous ground height')
    return sum(hits)/len(hits)


def rise(d,peak=RISE):
    return peak*.5*(1+math.cos(math.pi*d/HALF))


def build(root,samples,wheels,points,faces,*,shift=0,peak=RISE):
    require(shift in (0,-2,-4,-6) and peak in (.16,.14,.12,.10),'unsupported grade profile')
    aligned = alignment(samples)
    def at(d,lateral):
        return aligned(d+shift,lateral)
    # A single lattice and origin prevent cracks between tiles. Adjacent halves
    # share the seam and its normals. The road shape follows the stored draw,
    # which may differ from physical grade. Do not extrapolate across holes.
    base = {}
    grid = {}
    for i in range(-32,33):
        for j in range(-2,3):
            x,y,z = at(i/2,j*WIDTH/4)
            # Allow grade to vary along the 32 m strip. Only a search seed.
            try:
                base[i,j] = height(points,faces,(x,y-.34+.04*(i/2+shift),z))
            except ValueError as exc:
                raise ValueError(f'{exc} at station {i/2:+} m, lateral {j*WIDTH/4:+} m') from exc
            grid[i,j] = (x,base[i,j]+rise(i/2,peak),z)
    origin = (grid[0,0][0],base[0,0],grid[0,0][2])
    tiles = []
    sizes = {}
    for role,step in [('visual',1),('collision',2)]:
        for start,name in [(-32,'approach'),(0,'departure')]:
            key = role+'-'+name
            mesh = dict(positions=[],normals=[],indices=[],uvs=[])
            for i in range(start,start+33,step):
                for j in range(-2,3):
                    along = sub(grid[min(32,i+1),j],grid[max(-32,i-1),j])
                    across = sub(grid[i,min(2,j+1)],grid[i,max(-2,j-1)])
                    mesh['positions'].append(sub(grid[i,j],origin))
                    mesh['normals'].append(unit(cross(along,across)))
                    mesh['uvs'].append(((j+2)/4,(i+32)/8))
                    if j<2 and i<start+32:
                        k = len(mesh['positions'])-1
                        mesh['indices'].extend((k,k+5,k+1,k+1,k+5,k+6))
            path = root/(key+'.glb')
            with path.open('xb') as f:
                f.write(make_glb(mesh,key))
            tile = dict(id=key,role=role,mesh=path.name,origin=origin)
            if role=='collision':
                tile['surface']='test'
            tiles.append(tile)
            sizes[key] = [len(mesh['positions']),len(mesh['indices'])//3]
    x,y,z = grid[-28,0]
    spec = dict(schema='dc-external-track-2',id='crest-rise',units='metres',axes='RH_Y_UP',
                surfaces={'test':{'friction':1}},tiles=tiles,
                spawns=[dict(id='offline',position=[x,y+.8,z],
                             heading_degrees=math.degrees(math.atan2(origin[0]-x,origin[2]-z)))])
    package = root/'crest.json'
    write_json(package,spec)
    measured = [w for w in wheels if w['sample'] in (27,28)]
    require({(w['sample'],w['wheel']) for w in measured}==
            {(i,j) for i in (27,28) for j in range(4)} and len(measured)==8,'incomplete wheel set')
    with TrackPackage(package) as track:
        for tri in track.index.triangles:
            a,b,c = tri['points']
            require(unit(cross(sub(b,a),sub(c,a)))[1]>.97,'steep or inverted collision')
        def ray(p):
            x,y,z = p
            hit = track.index.raycast((x,y+2,z),(0,-1,0),4)
            require(hit is not None,'missing offline support')
            return hit['position'][1]
        # Sample every visual station including the shared seam using the
        # decoded collider. Stay 1 mm inside the float32 perimeter.
        errors = []
        for (i,j),p in grid.items():
            x,y,z = p
            q = at(i*.49997,j*(WIDTH/4-.0005))
            errors.append(abs(ray(q)-y))
        require(max(errors)<.015,'collision resolution misses grade break')
        deltas = []
        for w in measured:
            p = w['position']
            ground = height(points,faces,p)
            require(.18<p[1]-ground<.55,'wheel height outside measured corridor')
            deltas.append(dict(sample=w['sample'],wheel=w['wheel'],wheel_above_visual_m=p[1]-ground,
                               predicted_surface_delta_m=ray(p)-ground))
        return dict(length_m=32,width_m=WIDTH,peak_added_m=peak,shift_m=shift,origin=origin,tiles=sizes,
                    max_lattice_error_m=max(errors),sign_wheel_replay=deltas,
                    native_collision_verified=False,native_visual_staged=False)
