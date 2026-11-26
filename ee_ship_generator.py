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
import bpy
import bmesh
from math import radians
from mathutils import Vector, Matrix
from random import random, seed, uniform, randint, randrange
from enum import IntEnum
from colorsys import hls_to_rgb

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
        for face in bm.faces[:]:
            if get_aspect_ratio(face) > 3:
                continue

            val = random()
            if is_rear_face(face):
                if not engine_faces or val > 0.5:
                    engine_faces.append(face)
            elif val > 0.8:
                grid_faces.append(face)

        for face in engine_faces:
            add_exhaust_to_face(bm, face)
        for face in grid_faces:
            add_grid_to_face(bm, face)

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

    # Center the origin on the mass, then put it back at the world origin
    bpy.ops.object.origin_set(type='ORIGIN_CENTER_OF_MASS')
    ob = bpy.context.object
    ob.location = (0, 0, 0)

    if apply_bevel_modifier:
        bevel_modifier = ob.modifiers.new('Bevel', 'BEVEL')
        bevel_modifier.width = uniform(5, 20)
        bevel_modifier.offset_type = 'PERCENT'
        bevel_modifier.segments = 2
        bevel_modifier.profile = 0.25
        bevel_modifier.limit_method = 'NONE'

    # Cube projection matches the box-projected textures and gives every
    # face a UV the glTF exporter can use.
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.cube_project()
    bpy.ops.object.mode_set(mode='OBJECT')

    me = ob.data
    if assign_materials:
        for mat in create_materials():
            me.materials.append(mat)

    return ob
