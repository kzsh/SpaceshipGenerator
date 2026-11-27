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

import heapq
import os
from colorsys import hls_to_rgb
from enum import IntEnum
from math import radians, sqrt
from random import randint, random, randrange, seed, uniform

import bmesh
import bpy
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

# --- UVs ----------------------------------------------------------------------

# World units covered by one repeat of the hull texture.
UV_TILE_SIZE = 2.0

# eps sits above the ~1e-4 asymmetry the bevel leaves near the mirror planes.
def _mirror_sign(component, fallback):
    eps = 1e-3
    if component > eps:
        return 1.0
    if component < -eps:
        return -1.0
    return -1.0 if fallback < -eps else 1.0

# Projects a face onto its own plane at a fixed world scale, measured from the
# object origin, with Y and Z folded to their positive side. Lays out the
# root face of each unfolded piece. z = 0 is the keel plane here, before the
# origin is moved.
def _planar_uvs(face, uv_layer):
    n = face.normal
    c = face.calc_center_median()
    sy = _mirror_sign(c.y, n.y)
    sz = _mirror_sign(c.z, n.z)
    nf = Vector((n.x, sy * n.y, sz * n.z))
    # Reference axis switches at 45 degrees, as in a box projection, so the
    # frame does not follow normal noise on faces pointing along x.
    if abs(nf.x) < 0.7071:
        u = Vector((1, 0, 0)) - nf * nf.x
    else:
        u = Vector((0, 0, 1)) - nf * nf.z
    u.normalize()
    v = nf.cross(u)
    for loop in face.loops:
        p = loop.vert.co
        pf = Vector((p.x, sy * p.y, sz * p.z))
        loop[uv_layer].uv = (pf.dot(u) / UV_TILE_SIZE, pf.dot(v) / UV_TILE_SIZE)

def _loop_at(face, vert):
    for loop in face.loops:
        if loop.vert is vert:
            return loop

# Lays face b flat against placed face a by rotating it about their shared
# edge, so the edge's UVs match exactly and b keeps its true shape.
def _unfold(a, b, edge, uv_layer):
    v0, v1 = edge.verts
    uv0 = _loop_at(a, v0)[uv_layer].uv.copy()
    uv1 = _loop_at(a, v1)[uv_layer].uv.copy()
    p0 = v0.co
    e3 = v1.co - p0
    span = uv1 - uv0
    if e3.length < 1e-9 or span.length < 1e-12:
        _planar_uvs(b, uv_layer)
        return
    e3.normalize()
    E = span.normalized()
    perp = Vector((-E.y, E.x))
    # Handedness of a's layout relative to its normal, read from a's vertex
    # farthest from the edge; slivers make nearer ones unreliable.
    wa = a.normal.cross(e3)
    r = max((l for l in a.loops if l.vert not in edge.verts),
            key=lambda l: abs((l.vert.co - p0).dot(wa)), default=None)
    sign = 1.0
    if r is not None:
        ba = (r.vert.co - p0).dot(wa)
        ba_uv = (r[uv_layer].uv - uv0).dot(perp)
        sign = 1.0 if ba * ba_uv >= 0 else -1.0
    wb = b.normal.cross(e3)
    for loop in b.loops:
        if loop.vert is v0:
            loop[uv_layer].uv = uv0
        elif loop.vert is v1:
            loop[uv_layer].uv = uv1
        else:
            d = loop.vert.co - p0
            loop[uv_layer].uv = uv0 + (E * d.dot(e3) + perp * (sign * d.dot(wb))) / UV_TILE_SIZE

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

# Edges across a strip of quads, starting at loop l's edge and stepping to
# the opposite edge of each quad in the set.
def _edge_ring(l, quads):
    first = l.edge
    ring = []
    while True:
        ring.append(l.edge)
        if not l.edge.is_manifold:
            break
        l = l.link_loop_radial_next
        if l.face not in quads:
            break
        l = l.link_loop_next.link_loop_next
        if l.edge is first:
            break
    return ring

# Average edge length of each edge ring, so every quad in a strip gets the
# same UV width (Blender's follow_active_quads LENGTH_AVERAGE).
def _ring_lengths(quads):
    lengths = {}
    for f in quads:
        ls = f.loops[:]
        for a, b in ((ls[0], ls[2]), (ls[1], ls[3])):
            if a.edge in lengths:
                continue
            ring = set(_edge_ring(a, quads)) | set(_edge_ring(b, quads))
            avg = sum(e.calc_length() for e in ring) / len(ring)
            for e in ring:
                lengths[e] = avg
    return lengths

# Lays a quad out as an axis-aligned rectangle, u along whichever of its
# edges runs closest to the ship's length.
def _rect_uvs(face, lengths, uv_layer):
    ls = face.loops[:]
    k = max(range(4), key=lambda i: abs((ls[i].link_loop_next.vert.co - ls[i].vert.co).normalized().x))
    ls = ls[k:] + ls[:k]
    lu = lengths[ls[0].edge] / UV_TILE_SIZE
    lv = lengths[ls[1].edge] / UV_TILE_SIZE
    for loop, uv in zip(ls, ((0, 0), (lu, 0), (lu, lv), (0, lv))):
        loop[uv_layer].uv = uv

# Extends the placed quad owning l_prev across l_prev's edge into the next
# quad, continuing its UV rectangle. Port of follow_active_quads' apply_uv.
def _extend_quad(l_prev, lengths, uv_layer):
    l_a = [l_prev]
    for _ in range(3):
        l_a.append(l_a[-1].link_loop_next)
    l_next = l_prev.link_loop_radial_next
    if l_next.vert is not l_prev.vert:
        l_b = [None, l_next, None, None]
        l_b[0] = l_b[1].link_loop_next
        l_b[3] = l_b[0].link_loop_next
        l_b[2] = l_b[3].link_loop_next
    else:
        l_b = [l_next]
        for _ in range(3):
            l_b.append(l_b[-1].link_loop_next)
    d1 = lengths[l_a[1].edge]
    d2 = lengths[l_b[2].edge]
    fac = d2 / d1 if d1 else 1.0
    a = [l[uv_layer].uv for l in l_a]
    for outer, inner, b_outer, b_inner in ((a[3], a[0], l_b[3], l_b[0]),
                                           (a[2], a[1], l_b[2], l_b[1])):
        b_inner[uv_layer].uv = inner
        b_outer[uv_layer].uv = inner + (inner - outer) * fac

# Lays quads out as rectangles that follow the hull's edge loops, so panel
# lines in the texture stay parallel and perpendicular to the edges and run
# on across quads in the same strip. Faces outside quad strips are unfolded
# from placed neighbors across the flattest edge first. Only the canonical
# side is laid out: port faces copy their starboard twin, and faces below the
# keel copy their twin above it where one exists, so both mirror pairs match
# by construction. Pieces may overlap in UV space; the texture repeats, so
# nothing is packed.
def assign_face_uvs(bm):
    bm.normal_update()
    bm.faces.ensure_lookup_table()
    uv_layer = bm.loops.layers.uv.verify()
    faces = list(bm.faces)
    centers = [f.calc_center_median() for f in faces]

    mirror_y = lambda p: Vector((p.x, -p.y, p.z))
    mirror_z = lambda p: Vector((p.x, p.y, -p.z))
    y_twins = _find_twins(faces, centers, mirror_y)
    z_twins = _find_twins(faces, centers, mirror_z)

    eps = 1e-3
    # source[f] = (face to copy from, mirror); absent means laid out here.
    source = {}
    for i, c in enumerate(centers):
        if c.y < -eps and i in y_twins:
            source[faces[i]] = (faces[y_twins[i]], mirror_y)
        elif c.z < -eps and i in z_twins:
            source[faces[i]] = (faces[z_twins[i]], mirror_z)
    canonical = [f for f in faces if f not in source]
    canonical_set = set(canonical)
    quads = {f for f in canonical if len(f.verts) == 4}
    lengths = _ring_lengths(quads)

    placed = set()
    by_area = sorted(canonical, key=lambda f: -f.calc_area())

    # Quad strips, breadth first from the largest quad of each region.
    for root in by_area:
        if root not in quads or root in placed:
            continue
        _rect_uvs(root, lengths, uv_layer)
        placed.add(root)
        frontier = [root]
        while frontier:
            nxt = []
            for f in frontier:
                for l in f.loops:
                    if not l.edge.is_manifold:
                        continue
                    g = l.link_loop_radial_next.face
                    if g in quads and g not in placed:
                        _extend_quad(l, lengths, uv_layer)
                        placed.add(g)
                        nxt.append(g)
            frontier = nxt

    # Everything else: unfold from placed neighbors, flattest edge first.
    heap = []
    counter = 0

    def push_edges(a):
        nonlocal counter
        for edge in a.edges:
            if len(edge.link_faces) != 2:
                continue
            b = edge.link_faces[0] if edge.link_faces[1] is a else edge.link_faces[1]
            if b in placed or b not in canonical_set:
                continue
            flat = a.normal.dot(b.normal)
            heapq.heappush(heap, (-flat, -edge.calc_length(), counter, a, b, edge))
            counter += 1

    def drain():
        while heap:
            *_, a, b, edge = heapq.heappop(heap)
            if b in placed:
                continue
            _unfold(a, b, edge, uv_layer)
            placed.add(b)
            push_edges(b)

    for f in placed.copy():
        push_edges(f)
    drain()
    for root in by_area:
        if root in placed:
            continue
        _planar_uvs(root, uv_layer)
        placed.add(root)
        push_edges(root)
        drain()

    # z copies first: a port face's starboard twin may itself copy from above
    # the keel.
    for f, (g, mirror) in sorted(source.items(), key=lambda kv: kv[1][1] is mirror_y):
        _copy_mirrored(f, g, mirror, uv_layer)

# --- materials ----------------------------------------------------------------

def getShaderNode(mat):
    ntree = mat.node_tree
    node_out = ntree.get_output_node('EEVEE')
    shader_node = node_out.inputs['Surface'].links[0].from_node
    return shader_node

def getShaderInput(mat, name):
    shaderNode = getShaderNode(mat)
    return shaderNode.inputs[name]

# Adds a box-projected hull normal map slot to a material.
def add_hull_normal_map(mat, hull_normal_map):
    ntree = mat.node_tree
    shader = getShaderNode(mat)
    links = ntree.links

    teximage_node = ntree.nodes.new('ShaderNodeTexImage')
    teximage_node.image = hull_normal_map
    teximage_node.image.colorspace_settings.is_data = True
    teximage_node.projection = 'BOX'
    tex_coords_node = ntree.nodes.new('ShaderNodeTexCoord')
    links.new(tex_coords_node.outputs['Object'], teximage_node.inputs['Vector'])
    normalMap_node = ntree.nodes.new('ShaderNodeNormalMap')
    # Full strength reads as grime mottling; at this level the texture only
    # breaks up flat shading while geometry/bevels carry the panel detail.
    normalMap_node.inputs['Strength'].default_value = 0.15
    links.new(teximage_node.outputs[0], normalMap_node.inputs['Color'])
    links.new(normalMap_node.outputs['Normal'], shader.inputs['Normal'])
    return tex_coords_node

def set_hull_mat_basics(mat, color, hull_normal_map):
    shader_node = getShaderNode(mat)
    shader_node.inputs["Specular IOR Level"].default_value = 0.1
    shader_node.inputs["Base Color"].default_value = color
    return add_hull_normal_map(mat, hull_normal_map)

def create_materials():
    ret = []

    for material in Material:
        mat = bpy.data.materials.new(name=material.name)
        mat.use_nodes = True
        ret.append(mat)

    hull_base_color = hls_to_rgb(random(), uniform(0.05, 0.5), uniform(0, 0.25))
    hull_base_color = (hull_base_color[0], hull_base_color[1], hull_base_color[2], 1.0)

    hull_normal_map = bpy.data.images.load(
        resource_path('textures', 'hull_normal.png'), check_existing=True)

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

    # Before origin_set: assign_face_uvs relies on z = 0 being the keel plane.
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    assign_face_uvs(bm)
    bm.to_mesh(obj.data)
    bm.free()

    # Center the origin on the mass, then put it back at the world origin
    bpy.ops.object.origin_set(type='ORIGIN_CENTER_OF_MASS')
    ob = bpy.context.object
    ob.location = (0, 0, 0)

    me = ob.data
    if assign_materials:
        for mat in create_materials():
            me.materials.append(mat)

    return ob
