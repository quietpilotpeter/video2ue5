"""Generate a joined filleted shell. Each painted cup shares its rim with the body."""
import math

# Front, left and top. The hidden three faces follow the opposite-sum convention.
LABELS = {"Violet": (4,5,1), "Lemon": (4,5,1), "Blue": (3,1,5),
          "Plum": (5,4,6), "Green": (5,3,1), "Red": (3,2,1)}
DOTS = {1: {(0,0)}, 2: {(-1,1),(1,-1)}, 3: {(-1,1),(0,0),(1,-1)},
        4: {(-1,1),(1,1),(-1,-1),(1,-1)}}
DOTS[5] = DOTS[4] | DOTS[1]
DOTS[6] = DOTS[4] | { (0,-1), (0,1) }


def shell(label, pitch, edge):
    # Each face has right/up unit vectors with cross product pointing out.
    f, l, t = LABELS[label]
    faces = [(f, 1,3), (7-f,-1,3), (l,-2,3), (7-l,2,3), (t,1,2), (7-t,1,-2)]
    verts, polys, paint, ids = [], [], [], {}
    radius, steps, side = .108, 10, 10
    flat = .5-radius

    def vertex(x, y, depth=0.):
        a = [0.,0.,0.]
        a[abs(right)-1] = x if right>0 else -x
        a[abs(up)-1] = y if up>0 else -y
        k = 6-abs(right)-abs(up)
        sign = (1 if (abs(up)-abs(right))%3 == 1 else -1) * (1 if right*up>0 else -1)
        a[k-1] = sign*(.5-depth)
        if max(abs(x),abs(y)) > flat:
            core = [min(flat,max(-flat,v)) for v in a]
            normal = [v-b for v,b in zip(a,core)]
            scale = radius/math.hypot(*normal)
            a = [b+v*scale for b,v in zip(core,normal)]
        # Round the silhouette a little further while preserving all shared seams.
        inner = [min(.342, max(-.342, v)) for v in a]
        delta = [v-b for v,b in zip(a,inner)]
        length = math.hypot(*delta)
        if length > .158:
            a = [b+v*.158/length for b,v in zip(inner,delta)]
        key = tuple(round(v,9) for v in a)
        if key not in ids:
            ids[key] = len(verts)
            verts.append(tuple(v*edge for v in key))
        return ids[key]

    def add(loop, enamel=False):
        polys.append(loop)
        paint.append(int(enamel))

    # All faces need the same seam samples, even where the six has a wider row.
    bounds = (-flat,-.115,.115,flat)
    grid = [a+(b-a)*i/side for a,b in zip(bounds,bounds[1:]) for i in range(side)] + [flat]
    border = [flat + radius*i/steps for i in range(1,steps+1)]
    full = [-x for x in reversed(border)] + grid + border
    for number, right, up in faces:
        for a,b in zip(full,full[1:]):
            for c,d in zip(full,full[1:]):
                if a>=-flat and b<=flat and c>=-flat and d<=flat:
                    continue
                add((vertex(a,c),vertex(b,c),vertex(b,d),vertex(a,d)))
        for i in range(3):
            for j in range(3):
                col,row = i-1,j-1
                u = grid[i*side:(i+1)*side+1]
                v = grid[j*side:(j+1)*side+1]
                if number == 6:
                    if row == 0:
                        continue
                    v = grid[:16] if row < 0 else grid[15:]
                orientation = -1 if number == 3 and right != 1 else 1
                if (col*orientation,row) not in DOTS[number]:
                    for a,b in zip(u,u[1:]):
                        for c,d in zip(v,v[1:]):
                            add((vertex(a,c),vertex(b,c),vertex(b,d),vertex(a,d)))
                    continue
                rim = ([(x,v[0]) for x in u[:-1]]+[(u[-1],y) for y in v[:-1]]
                       +[(x,v[-1]) for x in u[:0:-1]]+[(u[0],y) for y in v[:0:-1]])
                x = col*pitch*(1.196 if number==6 else 1.)
                y = row*pitch*(.852 if number==6 else 1.)
                prev = [vertex(a,b) for a,b in rim]
                angles = [math.atan2(b-y,a-x) for a,b in rim]
                # A narrow clear lip leads to a recessed, pigmented spherical cap.
                for r,h in [(.114,0.),(.111,0.),(.107,.001),(.104,.003),(.096,.011),
                            (.082,.018),(.065,.0255),(.045,.031),(.022,.035)]:
                    ring = []
                    for a in angles:
                        lip = .0016*math.sin(8*a+x*9+number)+.0009*math.sin(13*a+y*45)
                        size = r+lip if .082 <= r <= .107 else r
                        ring.append(vertex(x+size*math.cos(a), y+size*math.sin(a), h))
                    for m in range(len(rim)):
                        add((prev[m-1],prev[m],ring[m],ring[m-1]), r<=.104)
                    prev = ring
                center = vertex(x,y,.036)
                for m in range(len(prev)):
                    add((prev[m-1],prev[m],center),True)
    return verts,polys,paint
