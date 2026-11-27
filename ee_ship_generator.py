#
# ee_ship_generator.py
#
# Procedural spaceship generator, independent of spaceship_generator.py.
# Built to the EmptyEpsilon model contract from the start:
#   - bow at +x, engines at -x, z up
#   - bilaterally symmetric about the XZ plane (mirrored, never coin-flipped)
#   - straight keel: hull segment centers stay on the X axis, so the hull
#     never arcs or yaws and cannot torque asymmetrically
#
# Same bmesh approach and textures/ set as the original generator, but the
# hull is lofted as a tapering tube instead of a perturbed extrusion chain.

import os
from colorsys import hls_to_rgb
from enum import IntEnum
from math import radians, sqrt
from random import randint, random, randrange, seed, uniform

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector, kdtree

DIR = os.path.dirname(os.path.abspath(__file__))

def resource_path(*path_components):
    return os.path.join(DIR, *path_components)

class Material(IntEnum):
    hull = 0            # Plain spaceship hull
    hull_dark = 1       # Plain spaceship hull, darkened
    exhaust_burn = 2    # Emissive engine burn material

# --- bmesh helpers -----------------------------------------------------------

# Extrudes a face along its normal. Returns the new cap face; optionally
# collects the side walls into extruded_face_list.
def extrude_face(bm, face, translate_forwards=0.0, extruded_face_list=None):
    new_faces = bmesh.ops.extrude_discrete_faces(bm, faces=[face])['faces']
    if extruded_face_list != None:
        extruded_face_list += new_faces[:]
    new_face = new_faces[0]
    bmesh.ops.translate(bm,
                        vec=new_face.normal * translate_forwards,
                        verts=new_face.verts)
    return new_face

# Corrugates the extrusion into ribs.
def ribbed_extrude_face(bm, face, translate_forwards, num_ribs=3, rib_scale=0.9):
    translate_forwards_per_rib = translate_forwards / float(num_ribs)
    new_face = face
    for i in range(num_ribs):
        new_face = extrude_face(bm, new_face, translate_forwards_per_rib * 0.25)
        new_face = extrude_face(bm, new_face, 0.0)
        scale_face(bm, new_face, rib_scale, rib_scale, rib_scale)
        new_face = extrude_face(bm, new_face, translate_forwards_per_rib * 0.5)
        new_face = extrude_face(bm, new_face, 0.0)
        scale_face(bm, new_face, 1 / rib_scale, 1 / rib_scale, 1 / rib_scale)
        new_face = extrude_face(bm, new_face, translate_forwards_per_rib * 0.25)
    return new_face

# Scales a face in local face space.
def scale_face(bm, face, scale_x, scale_y, scale_z):
    face_space = get_face_matrix(face)
    face_space.invert()
    bmesh.ops.scale(bm,
                    vec=Vector((scale_x, scale_y, scale_z)),
                    space=face_space,
                    verts=face.verts)

# Rough 4x4 transform matrix for a face (ignores shear) with optional
# position override.
def get_face_matrix(face, pos=None):
    x_axis = (face.verts[1].co - face.verts[0].co).normalized()
    z_axis = -face.normal
    y_axis = z_axis.cross(x_axis)
    if not pos:
        pos = face.calc_center_bounds()

    # https://i.stack.imgur.com/3TnQP.png
    mat = Matrix()
    mat[0][0] = x_axis.x
    mat[1][0] = x_axis.y
    mat[2][0] = x_axis.z
    mat[3][0] = 0
    mat[0][1] = y_axis.x
    mat[1][1] = y_axis.y
    mat[2][1] = y_axis.z
    mat[3][1] = 0
    mat[0][2] = z_axis.x
    mat[1][2] = z_axis.y
    mat[2][2] = z_axis.z
    mat[3][2] = 0
    mat[0][3] = pos.x
    mat[1][3] = pos.y
    mat[2][3] = pos.z
    mat[3][3] = 1
    return mat

def get_face_width_and_height(face):
    if not face.is_valid or len(face.verts[:]) < 4:
        return -1, -1
    width = (face.verts[0].co - face.verts[1].co).length
    height = (face.verts[2].co - face.verts[1].co).length
    return width, height

# Rough aspect ratio of a face, always >= 1.
def get_aspect_ratio(face):
    if not face.is_valid:
        return 1.0
    face_aspect_ratio = max(0.01, face.edges[0].calc_length() / face.edges[1].calc_length())
    if face_aspect_ratio < 1.0:
        face_aspect_ratio = 1.0 / face_aspect_ratio
    return face_aspect_ratio

def is_rear_face(face):
    return face.normal.x < -0.95

# --- detailing ----------------------------------------------------------------
# Detail functions only ever produce geometry connected to the face they were
# given, so the final Y-symmetrize cannot leave floating islands.

# Grid-subdivides the rear face and bores exhaust housings into it.
def add_exhaust_to_face(bm, face):
    if not face.is_valid:
        return

    num_cuts = randint(1, int(4 - get_aspect_ratio(face)))
    result = bmesh.ops.subdivide_edges(bm,
                                    edges=face.edges[:],
                                    cuts=num_cuts,
                                    fractal=0.02,
                                    use_grid_fill=True)

    exhaust_length = uniform(0.1, 0.2)
    scale_outer = 1 / uniform(1.3, 1.6)
    scale_inner = 1 / uniform(1.05, 1.1)
    for face in result['geom']:
        if isinstance(face, bmesh.types.BMFace):
            if is_rear_face(face):
                face.material_index = Material.hull_dark
                face = extrude_face(bm, face, exhaust_length)
                scale_face(bm, face, scale_outer, scale_outer, scale_outer)
                extruded_face_list = []
                face = extrude_face(bm, face, -exhaust_length * 0.9, extruded_face_list)
                for extruded_face in extruded_face_list:
                    extruded_face.material_index = Material.exhaust_burn
                scale_face(bm, face, scale_inner, scale_inner, scale_inner)

# Grid of small extruded blocks, some window-lit.
def add_grid_to_face(bm, face):
    if not face.is_valid:
        return
    result = bmesh.ops.subdivide_edges(bm,
                                    edges=face.edges[:],
                                    cuts=randint(2, 4),
                                    fractal=0.02,
                                    use_grid_fill=True,
                                    use_single_edge=False)
    grid_length = uniform(0.025, 0.15)
    scale = 0.8
    for face in result['geom']:
        if isinstance(face, bmesh.types.BMFace):
            face = extrude_face(bm, face, grid_length)
            scale_face(bm, face, scale, scale, scale)

# Per-segment length along the main hull: mostly the standard length, with
# the occasional stub or long run for silhouette variety.
def draw_hull_segment_length(base_length):
    val = random()
    if val < 0.1:
        return base_length * uniform(0.2, 0.5)
    if val > 0.85:
        return base_length * uniform(1.5, 2.5)
    return base_length * uniform(0.85, 1.15)

# Pointy antennas scattered over a face in a jittered grid. Positions are
# confined to the port half (y < -margin) so the final symmetrize mirrors
# each spire into a symmetric pair instead of slicing islands on the plane.
def add_antennas_to_face(bm, face):
    if not face.is_valid or len(face.verts[:]) < 4:
        return
    horizontal_step = randint(4, 10)
    vertical_step = randint(4, 10)
    for h in range(horizontal_step):
        top = face.verts[0].co.lerp(
            face.verts[1].co, (h + 1) / float(horizontal_step + 1))
        bottom = face.verts[3].co.lerp(
            face.verts[2].co, (h + 1) / float(horizontal_step + 1))
        for v in range(vertical_step):
            if random() > 0.9:
                pos = top.lerp(bottom, (v + 1) / float(vertical_step + 1))
                face_size = sqrt(face.calc_area())
                depth = uniform(0.1, 1.5) * face_size
                depth_short = depth * uniform(0.02, 0.15)
                base_diameter = uniform(0.005, 0.05)
                if pos.y > -(base_diameter + 0.02):
                    continue

                material_index = Material.hull if random() > 0.5 else Material.hull_dark

                num_segments = int(uniform(3, 6))
                result = bmesh.ops.create_cone(bm,
                                               cap_ends=False,
                                               cap_tris=False,
                                               segments=num_segments,
                                               radius1=0,
                                               radius2=base_diameter / 2,
                                               depth=depth,
                                               matrix=get_face_matrix(face, pos + face.normal * depth * 0.5))
                for vert in result['verts']:
                    for vert_face in vert.link_faces:
                        vert_face.material_index = material_index

                result = bmesh.ops.create_cone(bm,
                                               cap_ends=True,
                                               cap_tris=False,
                                               segments=num_segments,
                                               radius1=base_diameter * uniform(1, 1.5) / 2,
                                               radius2=base_diameter * uniform(1.5, 2) / 2,
                                               depth=depth_short,
                                               matrix=get_face_matrix(face, pos + face.normal * depth_short * 0.45))
                for vert in result['verts']:
                    for vert_face in vert.link_faces:
                        vert_face.material_index = material_index

# Cluster of cylinders laid on a face, like nacelles or reactor pods.
# Same port-half placement rule as the antennas; on faces whose plane runs
# along y (top/bottom) the cylinder radius could cross the mirror plane,
# so the position filter accounts for it.
def add_cylinders_to_face(bm, face):
    if not face.is_valid or len(face.verts[:]) < 4:
        return
    horizontal_step = randint(1, 3)
    vertical_step = randint(1, 3)
    num_segments = randint(6, 12)
    face_width, face_height = get_face_width_and_height(face)
    cylinder_depth = 1.3 * min(face_width / (horizontal_step + 2),
                               face_height / (vertical_step + 2))
    cylinder_size = cylinder_depth * 0.5
    for h in range(horizontal_step):
        top = face.verts[0].co.lerp(
            face.verts[1].co, (h + 1) / float(horizontal_step + 1))
        bottom = face.verts[3].co.lerp(
            face.verts[2].co, (h + 1) / float(horizontal_step + 1))
        for v in range(vertical_step):
            pos = top.lerp(bottom, (v + 1) / float(vertical_step + 1))
            if pos.y < -(cylinder_size / 2 + 0.02):
                cylinder_matrix = get_face_matrix(face, pos) @ \
                    Matrix.Rotation(radians(90), 3, 'X').to_4x4()
                bmesh.ops.create_cone(bm,
                                      cap_ends=True,
                                      cap_tris=False,
                                      segments=num_segments,
                                      radius1=cylinder_size/2,
                                      radius2=cylinder_size/2,
                                      depth=cylinder_depth,
                                      matrix=cylinder_matrix)

# Mini-loft: a short extrusion chain off a hull spine face (top, bottom, or
# side). Length is a fraction of the main hull segment so it reads as a
# superstructure rather than a second hull. The cap is scaled about its own
# center, and spine faces are centered on the mirror plane, so a loft off
# top or bottom stays port/starboard symmetric on its own; side lofts are
# only built on the -Y half and the final symmetrize mirrors them.
def draw_loft_params(loft_length):
    """Draw a loft's random profile once so it can be applied to more than
    one face -- identical profiles on paired faces give top/bottom as well
    as port/starboard symmetry."""
    num_segments = randint(1, 3)
    return loft_length / num_segments, [uniform(0.55, 0.9) for _ in range(num_segments)]

def add_loft_to_face(bm, face, seg_length, tapers):
    for taper in tapers:
        face = extrude_face(bm, face, seg_length)
        scale_face(bm, face, 1, taper, taper)
    return face

# Pair of fins swept back from the hull, one per side; the symmetrize pass
# keeps them mirrored.
def add_fin_to_face(bm, face):
    if not face.is_valid or get_aspect_ratio(face) > 3:
        return
    fin_width = face.calc_center_bounds()
    fin_length = uniform(0.3, 0.8)
    face = extrude_face(bm, face, fin_length)
    scale_face(bm, face, uniform(0.2, 0.5), uniform(0.2, 0.5), uniform(0.2, 0.5))
    return face

# --- hull panel texture ---------------------------------------------------------

# Each canonical face gets its own island in a generated normal-map atlas,
# laid out true to shape. Panel lines are drawn into the islands along strips
# of quads (rings), at fractions shared by every quad in the strip, so a line
# leaving one quad enters the next at the same point and carries on through
# the bevel's quads around creases.

ATLAS_SIZE = 2048
ATLAS_PAD = 4           # texels of bleed around each island, for filtering
ATLAS_FILL = 0.7        # share of the atlas the packed islands aim to cover
PANEL_SIZE = 0.1        # target world spacing between panel lines
# Strips at least this wide get one line even when narrower than the panel
# spacing; narrower ones (bevel strips) get none.
MIN_LINE_EDGE = 0.06
GROOVE_WIDTH = 0.01     # world half-width of a panel line
GROOVE_MIN_TEXELS = 1.5
GROOVE_TILT = 0.7       # tangent-space slope of the groove walls

# Mirror twin of each face: the face whose center sits at the mirrored
# position, within the bevel's ~1e-4 asymmetry.
def _find_twins(faces, centers, mirror):
    tree = kdtree.KDTree(len(faces))
    for i, c in enumerate(centers):
        tree.insert(c, i)
    tree.balance()
    twins = {}
    for i, c in enumerate(centers):
        _, j, dist = tree.find(mirror(c))
        if j is not None and dist < 1e-3 and len(faces[j].verts) == len(faces[i].verts):
            twins[i] = j
    return twins

def _copy_mirrored(dst, src, mirror, uv_layer):
    for loop in dst.loops:
        target = mirror(loop.vert.co)
        match = min(src.loops, key=lambda l: (l.vert.co - target).length_squared)
        loop[uv_layer].uv = match[uv_layer].uv

# Faces laid out here; the rest copy a mirror twin. Port faces copy their
# starboard twin, and faces below the keel copy their twin above it where one
# exists, so both mirror pairs match by construction. Returns (canonical
# faces, {copy: (source, mirror)}); z copies sort first so a port face's
# source has its UVs before it is copied.
def _canonical_faces(faces):
    centers = [f.calc_center_median() for f in faces]
    mirror_y = lambda p: Vector((p.x, -p.y, p.z))
    mirror_z = lambda p: Vector((p.x, p.y, -p.z))
    y_twins = _find_twins(faces, centers, mirror_y)
    z_twins = _find_twins(faces, centers, mirror_z)
    eps = 1e-3
    copies = {}
    for i, c in enumerate(centers):
        if c.y < -eps and i in y_twins:
            copies[faces[i]] = (faces[y_twins[i]], mirror_y, 1)
        elif c.z < -eps and i in z_twins:
            copies[faces[i]] = (faces[z_twins[i]], mirror_z, 0)
    canonical = [f for f in faces if f not in copies]
    ordered = dict(sorted(copies.items(), key=lambda kv: kv[1][2]))
    return canonical, {f: (g, m) for f, (g, m, _) in ordered.items()}

# Walks a strip of quads from loop l, whose edge is measured from vertex
# start. Each quad's opposite edge is measured from the vertex joined to start
# by a side edge, so a fraction t names the same point on every edge across
# the strip. Records (entry loop, start, exit loop, exit start) per quad.
def _walk_ring(l, start, quads, rung_of, ring, edges):
    while True:
        f = l.face
        side = 0 if f.loops[0] is l or f.loops[2] is l else 1
        if (f, side) in rung_of:
            return
        lo = l.link_loop_next.link_loop_next
        start2 = lo.link_loop_next.vert if start is l.vert else lo.vert
        rung_of[(f, side)] = ring
        ring['rungs'].append((l, start, lo, start2))
        edges.add(lo.edge)
        if not lo.edge.is_manifold:
            return
        l = lo.link_loop_radial_next
        if l.face not in quads:
            return
        start = start2

def _build_rings(quads):
    rung_of = {}
    rings = []
    for f in quads:
        for side in (0, 1):
            if (f, side) in rung_of:
                continue
            l = f.loops[side]
            ring = {'rungs': []}
            edges = {l.edge}
            _walk_ring(l, l.vert, quads, rung_of, ring, edges)
            # And the other way, from the far side of the entry edge.
            if l.edge.is_manifold:
                back = l.link_loop_radial_next
                if back.face in quads:
                    _walk_ring(back, l.vert, quads, rung_of, ring, edges)
            avg = sum(e.calc_length() for e in edges) / len(edges)
            n = max(round(avg / PANEL_SIZE) - 1, 1 if avg >= MIN_LINE_EDGE else 0)
            ring['ts'] = [(i + 1) / (n + 1) for i in range(n)]
            rings.append(ring)
    return rings

def _edge_point(l, start, t):
    a, b = l.vert.co, l.link_loop_next.vert.co
    if start is not l.vert:
        a, b = b, a
    return a.lerp(b, t)

NGON_INSET = 0.02       # world inset of the border groove in non-quads

def _ray_hit(p, d, poly):
    best = None
    for i in range(len(poly)):
        a, b = poly[i], poly[(i + 1) % len(poly)]
        e = b - a
        den = d.x * e.y - d.y * e.x
        if abs(den) < 1e-12:
            continue
        w = a - p
        s = (w.x * e.y - w.y * e.x) / den
        r = (w.x * d.y - w.y * d.x) / den
        if s > 1e-9 and -1e-9 <= r <= 1 + 1e-9 and (best is None or s < best):
            best = s
    return None if best is None else p + d * best

# Carries panel lines entering a triangle or n-gon onward: a collinear,
# opposed pair joins straight across; any other line ends on a groove inset
# from the face outline, so every line meets another line. Entries are
# (edge, 3D point on it, 3D direction of travel). Lines entering from mirror
# copies are not in entries; they are added by mirroring the canonical ones
# onto edges whose neighbor is a copy.
def _continue_lines(face, entries, canonical_set):
    c, u, v = _face_frame(face)
    n = face.normal
    to2 = lambda p: Vector(((p - c).dot(u), (p - c).dot(v)))
    to3 = lambda q: c + u * q.x + v * q.y
    poly = [to2(l.vert.co) for l in face.loops]
    center = sum(poly, Vector((0, 0))) / len(poly)

    def inward(edge, d):
        # Unfold the direction across the edge into this face's plane.
        e = (edge.verts[1].co - edge.verts[0].co).normalized()
        d = d.normalized()
        along = d.dot(e)
        w = n.cross(e)
        mid = (edge.verts[0].co + edge.verts[1].co) / 2
        if w.dot(face.calc_center_median() - mid) < 0:
            w = -w
        d3 = e * along + w * sqrt(max(0.0, 1 - along * along))
        return Vector((d3.dot(u), d3.dot(v))).normalized()

    pts = [(to2(p), inward(edge, d)) for edge, p, d in entries]
    for mirror in (lambda p: Vector((p.x, -p.y, p.z)), lambda p: Vector((p.x, p.y, -p.z))):
        for edge, p, d in entries:
            mp = mirror(p)
            target = min(face.edges, key=lambda e: _point_edge_dist(mp, e))
            if _point_edge_dist(mp, target) > 1e-4 or target is edge:
                continue
            other = [g for g in target.link_faces if g is not face]
            if other and other[0] not in canonical_set:
                pts.append((to2(mp), inward(target, mirror(d))))

    segments = []
    used = set()
    for i, (p, d) in enumerate(pts):
        if i in used:
            continue
        for j in range(i + 1, len(pts)):
            if j in used:
                continue
            q, dq = pts[j]
            off = q - p
            if d.dot(dq) < -0.996 and abs(off.x * d.y - off.y * d.x) < GROOVE_WIDTH:
                segments.append((p, q))
                used.update((i, j))
                break

    # Inset by scaling toward the center: exact for regular polygons, close
    # enough for the near-regular caps the generator makes.
    radius = min(_point_seg_dist2(center, poly[k], poly[(k + 1) % len(poly)])
                 for k in range(len(poly)))
    loose = [i for i in range(len(pts)) if i not in used]
    if loose and radius > 2 * NGON_INSET:
        k = (radius - NGON_INSET) / radius
        inset = [center + (p - center) * k for p in poly]
        segments += [(inset[i], inset[(i + 1) % len(inset)]) for i in range(len(inset))]
        for i in loose:
            p, d = pts[i]
            hit = _ray_hit(p, d, inset)
            if hit is not None:
                segments.append((p, hit))
    return [(to3(a), to3(b)) for a, b in segments]

def _point_seg_dist2(p, a, b):
    e = b - a
    t = 0.0 if e.length_squared == 0 else max(0.0, min(1.0, (p - a).dot(e) / e.length_squared))
    return (p - (a + e * t)).length

def _point_edge_dist(p, edge):
    a, b = edge.verts[0].co, edge.verts[1].co
    e = b - a
    t = 0.0 if e.length_squared == 0 else max(0.0, min(1.0, (p - a).dot(e) / e.length_squared))
    return (p - (a + e * t)).length

# Face-plane frame: u along the face's longest edge, v = n x u.
def _face_frame(face):
    longest = max(face.loops, key=lambda l: l.edge.calc_length())
    u = longest.link_loop_next.vert.co - longest.vert.co
    n = face.normal
    u = u - n * u.dot(n)
    if u.length < 1e-12:
        u = Vector((1, 0, 0))
    u.normalize()
    return face.calc_center_median(), u, n.cross(u)

# Packs islands (w, h in texels) into rows. Returns per-island offsets, or
# None if they overflow the atlas.
def _shelf_pack(sizes):
    order = sorted(range(len(sizes)), key=lambda i: -sizes[i][1])
    offsets = [None] * len(sizes)
    x = y = row_h = 0
    for i in order:
        w, h = sizes[i]
        if x + w > ATLAS_SIZE:
            x, y, row_h = 0, y + row_h, 0
        if y + h > ATLAS_SIZE or w > ATLAS_SIZE:
            return None
        offsets[i] = (x, y)
        x += w
        row_h = max(row_h, h)
    return offsets

# Normal-map texels for one island: shallow V-grooves along each segment,
# walls tilted toward the line. Coordinates are in the face's plane frame.
def _raster_island(pixels, ox, oy, w, h, origin, density, segments, groove):
    xs = origin[0] + (np.arange(w) + 0.5) / density
    ys = origin[1] + (np.arange(h) + 0.5) / density
    px, py = np.meshgrid(xs, ys)
    best = np.full(px.shape, np.inf)
    dx = np.zeros(px.shape)
    dy = np.zeros(px.shape)
    for (ax, ay), (bx, by) in segments:
        sx, sy = bx - ax, by - ay
        ll = sx * sx + sy * sy
        t = np.clip(((px - ax) * sx + (py - ay) * sy) / ll, 0, 1) if ll > 0 else 0
        qx, qy = px - (ax + t * sx), py - (ay + t * sy)
        d = np.hypot(qx, qy)
        closer = d < best
        best = np.where(closer, d, best)
        dx = np.where(closer, qx, dx)
        dy = np.where(closer, qy, dy)
    # Smooth the wall edge over one texel to limit aliasing.
    wall = np.clip((groove - best) * density, 0, 1) * GROOVE_TILT
    inv = np.where(best > 0, 1 / np.maximum(best, 1e-12), 0)
    nx = -dx * inv * wall
    ny = -dy * inv * wall
    nz = np.ones(px.shape)
    norm = np.sqrt(nx * nx + ny * ny + nz * nz)
    block = pixels[oy:oy + h, ox:ox + w]
    block[..., 0] = nx / norm * 0.5 + 0.5
    block[..., 1] = ny / norm * 0.5 + 0.5
    block[..., 2] = nz / norm * 0.5 + 0.5

# Lays every face into a generated atlas and draws panel lines into it.
# Returns the normal-map image.
def build_hull_texture(bm):
    bm.normal_update()
    uv_layer = bm.loops.layers.uv.verify()
    faces = list(bm.faces)
    canonical, copies = _canonical_faces(faces)
    quads = {f for f in canonical if len(f.verts) == 4}
    rings = _build_rings(quads)

    # 3D panel-line segments per quad, and where they run into other faces.
    canonical_set = set(canonical)
    lines = {}
    entries = {}
    for ring in rings:
        for l, start, lo, start2 in ring['rungs']:
            for t in ring['ts']:
                a, b = _edge_point(l, start, t), _edge_point(lo, start2, t)
                lines.setdefault(l.face, []).append((a, b))
                for loop, p, q in ((l, a, b), (lo, b, a)):
                    if not loop.edge.is_manifold:
                        continue
                    other = loop.link_loop_radial_next.face
                    if other in canonical_set and other not in quads:
                        entries.setdefault(other, []).append((loop.edge, p, p - q))
    for f, es in entries.items():
        lines.setdefault(f, []).extend(_continue_lines(f, es, canonical_set))

    # Face-plane layout and island sizes, densest that fits.
    frames = {}
    bounds = {}
    for f in canonical:
        c, u, v = _face_frame(f)
        pts = [((l.vert.co - c).dot(u), (l.vert.co - c).dot(v)) for l in f.loops]
        frames[f] = (c, u, v)
        bounds[f] = (min(p[0] for p in pts), min(p[1] for p in pts),
                     max(p[0] for p in pts), max(p[1] for p in pts))
    area = sum((b[2] - b[0]) * (b[3] - b[1]) for b in bounds.values()) or 1.0
    density = ATLAS_SIZE * sqrt(ATLAS_FILL / area)
    while True:
        sizes = [(int(np.ceil((bounds[f][2] - bounds[f][0]) * density)) + 2 * ATLAS_PAD,
                  int(np.ceil((bounds[f][3] - bounds[f][1]) * density)) + 2 * ATLAS_PAD)
                 for f in canonical]
        offsets = _shelf_pack(sizes)
        if offsets is not None:
            break
        density *= 0.9

    groove = max(GROOVE_WIDTH, GROOVE_MIN_TEXELS / density)
    pixels = np.empty((ATLAS_SIZE, ATLAS_SIZE, 4), dtype=np.float32)
    pixels[...] = (0.5, 0.5, 1.0, 1.0)
    for f, (ox, oy), (w, h) in zip(canonical, offsets, sizes):
        c, u, v = frames[f]
        minx, miny = bounds[f][0], bounds[f][1]
        for l in f.loops:
            d = l.vert.co - c
            tx = ox + ATLAS_PAD + (d.dot(u) - minx) * density
            ty = oy + ATLAS_PAD + (d.dot(v) - miny) * density
            l[uv_layer].uv = (tx / ATLAS_SIZE, ty / ATLAS_SIZE)
        segs = [(((a - c).dot(u), (a - c).dot(v)), ((b - c).dot(u), (b - c).dot(v)))
                for a, b in lines.get(f, ())]
        if segs:
            origin = (minx - ATLAS_PAD / density, miny - ATLAS_PAD / density)
            _raster_island(pixels, ox, oy, w, h, origin, density, segs, groove)

    for f, (g, mirror) in copies.items():
        _copy_mirrored(f, g, mirror, uv_layer)

    image = bpy.data.images.new('hull_panels', ATLAS_SIZE, ATLAS_SIZE, alpha=False)
    image.colorspace_settings.is_data = True
    image.pixels.foreach_set(pixels.ravel())
    # Packed so the .blend carries it and the glTF exporter writes it out.
    image.pack()
    return image

# --- materials ----------------------------------------------------------------

def getShaderNode(mat):
    ntree = mat.node_tree
    node_out = ntree.get_output_node('EEVEE')
    shader_node = node_out.inputs['Surface'].links[0].from_node
    return shader_node

def getShaderInput(mat, name):
    shaderNode = getShaderNode(mat)
    return shaderNode.inputs[name]

# Adds the generated hull normal map to a material, sampled through UVs.
def add_hull_normal_map(mat, hull_normal_map):
    ntree = mat.node_tree
    shader = getShaderNode(mat)
    links = ntree.links

    teximage_node = ntree.nodes.new('ShaderNodeTexImage')
    teximage_node.image = hull_normal_map
    tex_coords_node = ntree.nodes.new('ShaderNodeTexCoord')
    links.new(tex_coords_node.outputs['UV'], teximage_node.inputs['Vector'])
    normalMap_node = ntree.nodes.new('ShaderNodeNormalMap')
    links.new(teximage_node.outputs[0], normalMap_node.inputs['Color'])
    links.new(normalMap_node.outputs['Normal'], shader.inputs['Normal'])
    return tex_coords_node

def set_hull_mat_basics(mat, color, hull_normal_map):
    shader_node = getShaderNode(mat)
    shader_node.inputs["Specular IOR Level"].default_value = 0.1
    shader_node.inputs["Base Color"].default_value = color
    return add_hull_normal_map(mat, hull_normal_map)

def create_materials(hull_normal_map):
    ret = []

    for material in Material:
        mat = bpy.data.materials.new(name=material.name)
        mat.use_nodes = True
        ret.append(mat)

    hull_base_color = hls_to_rgb(random(), uniform(0.05, 0.5), uniform(0, 0.25))
    hull_base_color = (hull_base_color[0], hull_base_color[1], hull_base_color[2], 1.0)

    mat = ret[Material.hull]
    set_hull_mat_basics(mat, hull_base_color, hull_normal_map)

    mat = ret[Material.hull_dark]
    set_hull_mat_basics(mat, [0.3 * x for x in hull_base_color], hull_normal_map)

    glow_color = hls_to_rgb(random(), uniform(0.5, 1), 1)
    glow_color = (glow_color[0], glow_color[1], glow_color[2], 1.0)

    mat = ret[Material.exhaust_burn]
    shader_node = getShaderNode(mat)
    # Black albedo so the burn reads as pure glow in albedo bakes too
    shader_node.inputs["Base Color"].default_value = (0, 0, 0, 1)
    shader_node.inputs["Emission Color"].default_value = glow_color
    shader_node.inputs["Emission Strength"].default_value = 5.0

    return ret

# --- generation ----------------------------------------------------------------

# Generates a bilaterally symmetric spaceship mesh and returns the object.
# Bow at +x, engines at -x. Takes an optional random seed value to generate
# a specific ship.
def generate_spaceship(random_seed='',
                       num_bow_segments_min=2,
                       num_bow_segments_max=5,
                       num_stern_segments_min=2,
                       num_stern_segments_max=4,
                       create_face_detail=True,
                       create_fins=True,
                       create_superstructure=True,
                       apply_bevel_modifier=True,
                       assign_materials=True):
    if random_seed:
        seed(random_seed)

    # Midship cross-section: a scaled cube whose cap faces we extrude fore
    # and aft. Its center sits on the origin and every cap we extrude stays
    # centered on the X axis -- that is the straight keel.
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    bmesh.ops.scale(bm,
                    vec=Vector((1.0, uniform(0.6, 1.0), uniform(0.6, 1.0))),
                    verts=bm.verts)

    bow_face = [face for face in bm.faces if face.normal.x > 0.5][0]
    stern_face = [face for face in bm.faces if face.normal.x < -0.5][0]

    # Bow: taper hard toward a point. Each cap is scaled about its own
    # on-axis center, so width/height variation never bends the keel.
    hull_segment_length = uniform(0.3, 0.8)
    for i in range(randrange(num_bow_segments_min, num_bow_segments_max + 1)):
        bow_face = extrude_face(
            bm, bow_face, draw_hull_segment_length(hull_segment_length))
        taper = uniform(0.6, 0.9)
        scale_face(bm, bow_face, 1, taper, taper)

    # Stern: gentler taper, sometimes flaring, occasionally ribbed.
    for i in range(randrange(num_stern_segments_min, num_stern_segments_max + 1)):
        segment_length = draw_hull_segment_length(hull_segment_length)
        if random() > 0.75:
            stern_face = ribbed_extrude_face(
                bm, stern_face, segment_length, randint(2, 4), uniform(0.8, 0.95))
        else:
            stern_face = extrude_face(bm, stern_face, segment_length)
        flare = uniform(0.85, 1.1)
        scale_face(bm, stern_face, 1, flare, flare)

    # Superstructure lofts off the spine faces. Top/bottom lofts must be
    # centered on the mirror plane; side lofts sit at mid-height and are
    # mirrored by symmetrize, so side lofts are doubly symmetric already.
    # A paired top+bottom loft applies one profile to both faces of a
    # segment, gaining symmetry about the mid-height plane too -- rarer
    # than the single-face case on purpose.
    if create_superstructure:
        top_faces = [face for face in bm.faces
                     if face.normal.z > 0.9
                     and abs(face.calc_center_bounds().y) < 0.05]
        bottom_faces = [face for face in bm.faces
                        if face.normal.z < -0.9
                        and abs(face.calc_center_bounds().y) < 0.05]
        side_faces = [face for face in bm.faces if face.normal.y < -0.9]

        # Loft length: small fraction of the main hull segment
        loft_length = hull_segment_length * uniform(0.15, 0.4) * uniform(0.6, 1.4)

        if (top_faces or bottom_faces) and random() > 0.35:
            if random() < 0.25 and top_faces and bottom_faces:
                face = top_faces[randrange(len(top_faces))]
                x = face.calc_center_bounds().x
                mate = [f for f in bottom_faces
                        if abs(f.calc_center_bounds().x - x) < 0.05]
                seg_length, tapers = draw_loft_params(loft_length)
                add_loft_to_face(bm, face, seg_length, tapers)
                if mate:
                    add_loft_to_face(bm, mate[0], seg_length, tapers)
            else:
                faces = top_faces + bottom_faces
                seg_length, tapers = draw_loft_params(loft_length)
                add_loft_to_face(bm, faces[randrange(len(faces))], seg_length, tapers)

        if side_faces and random() > 0.35:
            seg_length, tapers = draw_loft_params(loft_length)
            add_loft_to_face(bm, side_faces[randrange(len(side_faces))], seg_length, tapers)

    # Fin roots on the widest side faces, added before detailing so the
    # detail pass sees them.
    if create_fins and random() > 0.3:
        side_faces = [face for face in bm.faces
                      if abs(face.normal.y) > 0.9
                      and face.calc_center_bounds().x < 0]
        if side_faces:
            add_fin_to_face(bm, side_faces[randrange(len(side_faces))])

    if create_face_detail:
        engine_faces = []
        grid_faces = []
        antenna_faces = []
        cylinder_faces = []
        for face in bm.faces[:]:
            if get_aspect_ratio(face) > 3:
                continue

            val = random()
            if is_rear_face(face):
                if not engine_faces or val > 0.5:
                    engine_faces.append(face)
            elif face.normal.z > 0.9 and face.calc_center_bounds().z > 0:
                # Upper deck: spires, pod clusters, plating
                if val > 0.6:
                    antenna_faces.append(face)
                elif val > 0.35:
                    cylinder_faces.append(face)
                elif val > 0.2:
                    grid_faces.append(face)
            elif face.normal.y < -0.9:
                # Port flank; symmetrize mirrors whatever lands here
                if val > 0.55:
                    cylinder_faces.append(face)
                elif val > 0.4:
                    grid_faces.append(face)
            elif val > 0.85:
                grid_faces.append(face)

        for face in engine_faces:
            add_exhaust_to_face(bm, face)
        for face in grid_faces:
            add_grid_to_face(bm, face)
        for face in antenna_faces:
            add_antennas_to_face(bm, face)
        for face in cylinder_faces:
            add_cylinders_to_face(bm, face)

    # Always mirror: port/starboard symmetry is a hard constraint here.
    bmesh.ops.symmetrize(bm, input=bm.verts[:] + bm.edges[:] + bm.faces[:],
                         direction="Y")

    # Write the bmesh into a new mesh and add it to the scene
    me = bpy.data.meshes.new('Mesh')
    bm.to_mesh(me)
    bm.free()

    scene = bpy.context.scene
    obj = bpy.data.objects.new('Spaceship', me)
    scene.collection.objects.link(obj)

    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)

    # Applied here so its faces get their own projected UVs below. Left live,
    # the modifier copies UVs onto its faces from neighbors chosen by element
    # order, which differs between the two symmetrized halves.
    if apply_bevel_modifier:
        bevel_modifier = obj.modifiers.new('Bevel', 'BEVEL')
        bevel_modifier.width = uniform(5, 20)
        bevel_modifier.offset_type = 'PERCENT'
        bevel_modifier.segments = 2
        bevel_modifier.profile = 0.25
        bevel_modifier.limit_method = 'NONE'
        bpy.ops.object.modifier_apply(modifier=bevel_modifier.name)

    # Before origin_set: mirror twins are found across z = 0, the keel plane.
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    hull_normal_map = build_hull_texture(bm)
    bm.to_mesh(obj.data)
    bm.free()

    # Center the origin on the mass, then put it back at the world origin
    bpy.ops.object.origin_set(type='ORIGIN_CENTER_OF_MASS')
    ob = bpy.context.object
    ob.location = (0, 0, 0)

    me = ob.data
    if assign_materials:
        for mat in create_materials(hull_normal_map):
            me.materials.append(mat)

    return ob
