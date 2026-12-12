"""
Mini Polo - Blender clay stop-motion test (25 s).
  blender -b --python scripts/clay_scene.py -- <out_dir> <mode: stills|full>
A miniature clay diorama, every object plasticine (fingerprint bumps, soft sheen, slight colour wobble).
Polo (snow-leopard cub explorer, modelled after the mascot) walks in, greets, a giant clay "A" drops and
bounces, Polo pats it (it squashes and wobbles), a clay apple pops up, Polo hops with joy and waves.
Animated "on twos" (12 poses / s) with a tiny texture "boil", like real stop-motion.
"""
import bpy, math, random, sys, os
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else ["out/clay", "stills"]
OUT, MODE = argv[0], argv[1]
os.makedirs(OUT, exist_ok=True)
random.seed(7)
FPS, SECONDS = 24, 25.0

# ---------------------------------------------------------------- reset
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.fps = FPS
scene.frame_start, scene.frame_end = 1, int(SECONDS * FPS)

MATS, MAPPINGS = {}, []


def hexrgb(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return [((x + 0.055) / 1.055) ** 2.4 if x > 0.04045 else x / 12.92 for x in c] + [1]


def clay(hexcol, rough=0.62, gloss=False):
    key = (hexcol, rough, gloss)
    if key in MATS:
        return MATS[key]
    m = bpy.data.materials.new(f"clay_{hexcol}")
    m.use_nodes = True
    nt = m.node_tree; N = nt.nodes; L = nt.links
    bsdf = N["Principled BSDF"]
    tc = N.new("ShaderNodeTexCoord"); mp = N.new("ShaderNodeMapping")
    L.new(tc.outputs["Object"], mp.inputs["Vector"])
    noise = N.new("ShaderNodeTexNoise"); noise.inputs["Scale"].default_value = 38; noise.inputs["Detail"].default_value = 6
    vor = N.new("ShaderNodeTexVoronoi"); vor.inputs["Scale"].default_value = 14
    big = N.new("ShaderNodeTexNoise"); big.inputs["Scale"].default_value = 2.5
    for t in (noise, vor, big):
        L.new(mp.outputs["Vector"], t.inputs["Vector"])
    add = N.new("ShaderNodeMath"); add.operation = "MULTIPLY_ADD"; add.inputs[1].default_value = 0.45
    L.new(vor.outputs["Distance"], add.inputs[0]); L.new(noise.outputs["Fac"], add.inputs[2])
    bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.0 if gloss else 0.24
    bump.inputs["Distance"].default_value = 0.03
    L.new(add.outputs["Value"], bump.inputs["Height"])
    L.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    mix = N.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.inputs["Factor"].default_value = 0.0
    base = hexrgb(hexcol); dark = [c * 0.8 for c in base[:3]] + [1]
    mix.inputs[6].default_value = base; mix.inputs[7].default_value = dark
    fac = N.new("ShaderNodeMapRange"); fac.inputs["To Max"].default_value = 0.35
    L.new(big.outputs["Fac"], fac.inputs["Value"]); L.new(fac.outputs["Result"], mix.inputs["Factor"])
    L.new(mix.outputs[2], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.12 if gloss else rough
    bsdf.inputs["Specular IOR Level"].default_value = 0.5 if gloss else 0.32
    bsdf.inputs["Subsurface Weight"].default_value = 0.0 if gloss else 0.06
    bsdf.inputs["Subsurface Radius"].default_value = (0.05, 0.03, 0.02)
    MATS[key] = m; MAPPINGS.append(mp)
    return m


def finish(o, col, sub=2, rough=0.62, gloss=False, bevel=0.0):
    o.data.materials.append(clay(col, rough, gloss))
    if bevel:
        b = o.modifiers.new("bevel", "BEVEL"); b.width = bevel; b.segments = 3
    if sub:
        s = o.modifiers.new("sub", "SUBSURF"); s.levels = sub; s.render_levels = sub
    for p in o.data.polygons:
        p.use_smooth = True
    return o


def empty(name, loc=(0, 0, 0), parent=None):
    e = bpy.data.objects.new(name, None)
    scene.collection.objects.link(e)
    e.parent = parent; e.location = loc
    return e


def sphere(name, loc, r, scale=(1, 1, 1), col="#ffffff", parent=None, gloss=False, sub=1, seg=24):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=seg // 2, radius=r)
    o = bpy.context.active_object; o.name = name
    o.parent = parent; o.location = loc; o.scale = scale
    # handmade: not perfectly round
    o.scale = (scale[0] * random.uniform(0.97, 1.03), scale[1] * random.uniform(0.97, 1.03), scale[2] * random.uniform(0.97, 1.03))
    return finish(o, col, sub=sub, gloss=gloss)


def cyl(name, loc, r, depth, col, parent=None, rot=(0, 0, 0), bevel=0.02):
    bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=r, depth=depth)
    o = bpy.context.active_object; o.name = name
    o.parent = parent; o.location = loc; o.rotation_euler = rot
    return finish(o, col, sub=2, bevel=bevel)


def capsule(name, top, length, r, col, parent=None):
    """a rolled clay sausage hanging down from `top` (local to parent)"""
    o = sphere(name, (top[0], top[1], top[2] - length / 2), r, (1, 1, (length / 2 + r) / r), col, parent)
    return o


# ---------------------------------------------------------------- the set (a miniature clay diorama)
ground = bpy.ops.mesh.primitive_plane_add(size=60); g = bpy.context.active_object
finish(g, "#74c450", sub=0)
bpy.ops.mesh.primitive_plane_add(size=60, location=(0, 7, 6), rotation=(math.pi / 2, 0, 0)); bd = bpy.context.active_object
finish(bd, "#86cdf2", sub=0, rough=0.8)
sphere("sun", (-2.9, 6.7, 2.75), 0.6, (1, 0.25, 1), "#ffd23f")
for k in range(9):
    a = k / 9 * math.tau
    sphere(f"ray{k}", (-2.9 + 0.85 * math.cos(a), 6.75, 2.75 + 0.85 * math.sin(a)), 0.11, (1, 0.5, 1), "#ffb02e")
for cx, cz, s in ((1.6, 2.95, 0.8), (4.6, 2.6, 0.65), (-5.4, 2.5, 0.6)):
    for dx, dz, r in ((0, 0, 0.45), (0.45, -0.08, 0.36), (-0.45, -0.1, 0.34), (0.2, 0.22, 0.34)):
        sphere("cloud", (cx + dx * s, 6.6, cz + dz * s), r * s, (1, 0.45, 0.82), "#ffffff")
for x, y, r, col in ((-6, 5.0, 3.2, "#7cc35c"), (-1.5, 6.0, 3.6, "#8bd06b"), (4.5, 5.2, 3.4, "#74bb55"), (9, 5.6, 3.0, "#86cc66")):
    sphere("hill", (x, y, -1.6), r, (1.25, 0.6, 0.62), col)
for x, y, h in ((-4.6, 3.0, 1.4), (-5.6, 3.8, 1.8), (4.1, 3.4, 1.5), (5.4, 2.6, 1.2), (-3.2, 4.2, 1.2)):
    cyl("trunk", (x, y, h * 0.22), 0.09 * h, h * 0.45, "#8b5a2b")
    sphere("crown", (x, y, h * 0.62), 0.42 * h, (1, 1, 1.15), random.choice(["#4fae4a", "#5fba50", "#46a046"]))
for _ in range(26):
    x, y = random.uniform(-5.5, 5.5), random.uniform(0.9, 3.4)
    if -2.0 < x < 3.2 and y < 1.6:
        continue
    cyl("stem", (x, y, 0.08), 0.012, 0.16, "#3f8f3a", bevel=0)
    sphere("flower", (x, y, 0.18), 0.055, (1, 1, 0.8), random.choice(["#ff7aa8", "#ffd23f", "#ffffff", "#ff8f4a", "#b58cff"]))

# ---------------------------------------------------------------- Polo (snow leopard cub explorer)
FUR, SPOT, WHITE, PINK = "#ecd9b8", "#4a3a2c", "#fff7ea", "#ef9aa5"
root = empty("polo_root", (-4.2, 0, 0))
squash = empty("polo_squash", (0, 0, 0), root)
body = sphere("body", (0, 0, 0.48), 0.30, (1, 0.88, 1.08), FUR, squash)
sphere("belly", (0, -0.17, 0.45), 0.2, (1, 0.5, 1.1), WHITE, squash)
legs = {}
for side, x in (("L", 0.13), ("R", -0.13)):
    p = empty(f"leg{side}", (x, 0, 0.26), squash)
    capsule(f"legm{side}", (0, 0, 0), 0.2, 0.095, FUR, p)
    sphere(f"foot{side}", (0, -0.04, -0.235), 0.1, (1, 1.25, 0.6), WHITE, p)
    legs[side] = p
arms = {}
for side, x in (("L", 0.27), ("R", -0.27)):
    p = empty(f"arm{side}", (x, -0.02, 0.68), squash)
    capsule(f"armm{side}", (0, 0, 0), 0.26, 0.07, FUR, p)
    sphere(f"paw{side}", (0, 0, -0.29), 0.075, (1, 1, 0.9), WHITE, p)
    arms[side] = p
tail = empty("tail", (0, 0.24, 0.32), squash)
for i in range(7):
    t = i / 6
    sphere(f"tail{i}", (0.05 * math.sin(t * 2.5), 0.07 + 0.11 * i, 0.03 + 0.25 * t * t), 0.085 - 0.03 * t, (1, 1, 1), SPOT if i % 2 else FUR, tail)
neck = empty("neck", (0, 0, 0.74), squash)
head = sphere("head", (0, 0, 0.27), 0.33, (1.07, 0.94, 0.92), FUR, neck)
for side in (1, -1):
    sphere("ear", (0.22 * side, 0.02, 0.5), 0.1, (1, 0.55, 1), FUR, neck)
    sphere("earin", (0.22 * side, -0.035, 0.5), 0.055, (1, 0.4, 1), PINK, neck)
sphere("muzzle", (0, -0.26, 0.19), 0.13, (1.25, 0.75, 0.78), WHITE, neck)
sphere("nose", (0, -0.355, 0.245), 0.045, (1.2, 0.8, 0.8), "#e0707f", neck)
mouth = sphere("mouth", (0, -0.335, 0.13), 0.05, (1, 0.35, 0.35), "#7a2430", neck)
eyes = []
for side in (1, -1):
    e = sphere("eye", (0.125 * side, -0.265, 0.33), 0.075, (1, 0.75, 1.15), "#1d1a1a", neck, gloss=True)
    sphere("glint", (0.125 * side + 0.022, -0.318, 0.365), 0.022, (1, 1, 1), "#ffffff", neck, gloss=True)
    sphere("cheek", (0.21 * side, -0.24, 0.2), 0.055, (1, 0.5, 0.7), "#f4b4b9", neck)
    eyes.append(e)
# spots: small clay dabs pressed onto the head and body
for _ in range(30):
    th, ph = random.uniform(0, math.tau), random.uniform(0.3, 1.3)
    v = Vector((math.sin(ph) * math.cos(th), math.sin(ph) * math.sin(th), math.cos(ph)))
    if v.y < -0.45:
        continue
    sphere("hspot", (v.x * 0.335, v.y * 0.3, 0.27 + v.z * 0.29), random.uniform(0.035, 0.055), (1, 1, 0.75), SPOT, neck, sub=0, seg=12)
for _ in range(45):
    th, ph = random.uniform(0, math.tau), random.uniform(0.4, 2.5)
    v = Vector((math.sin(ph) * math.cos(th), math.sin(ph) * math.sin(th), math.cos(ph)))
    if v.y < -0.4:
        continue
    sphere("bspot", (v.x * 0.29, v.y * 0.255, 0.48 + v.z * 0.33), random.uniform(0.04, 0.062), (1, 1, 0.75), SPOT, squash, sub=0, seg=12)
# explorer kit
cyl("brim", (0, 0.02, 0.55), 0.4, 0.04, "#c8955a", neck, bevel=0.015)
sphere("crown", (0, 0.02, 0.6), 0.27, (1, 1, 0.62), "#d3a265", neck)
cyl("band", (0, 0.02, 0.6), 0.272, 0.06, "#7a4e2a", neck, bevel=0.01)
for side in (1, -1):
    bpy.ops.mesh.primitive_torus_add(major_radius=0.05, minor_radius=0.016, location=(0.08 * side, -0.25, 0.66), rotation=(math.pi / 2, 0, 0))
    gg = bpy.context.active_object; gg.parent = neck; gg.location = (0.08 * side, -0.24, 0.66); finish(gg, "#7d7f86", sub=1)
    sphere("lens", (0.08 * side, -0.245, 0.66), 0.042, (1, 0.5, 1), "#8fd3f0", neck, gloss=True)
bpy.ops.mesh.primitive_torus_add(major_radius=0.2, minor_radius=0.065); sc = bpy.context.active_object
sc.parent = squash; sc.location = (0, -0.01, 0.75); sc.scale = (1.05, 0.95, 0.9); finish(sc, "#f08a24", sub=1)
sphere("scarf_tail", (0.12, -0.2, 0.62), 0.07, (0.8, 0.45, 1.5), "#f08a24", squash)
bpy.ops.mesh.primitive_cube_add(size=1); bp = bpy.context.active_object
bp.parent = squash; bp.location = (0, 0.33, 0.55); bp.scale = (0.36, 0.17, 0.38); finish(bp, "#8b5a2b", sub=2, bevel=0.06)
cyl("roll", (0, 0.33, 0.8), 0.075, 0.42, "#c2703a", squash, rot=(0, math.pi / 2, 0))

# ---------------------------------------------------------------- the letter A and the apple
letter_root = empty("letter_root", (1.05, 0.15, 6))
bpy.ops.object.text_add()
txt = bpy.context.active_object
txt.data.body = "A"; txt.data.align_x = "CENTER"; txt.data.size = 1.9
txt.data.extrude = 0.24; txt.data.bevel_depth = 0.1; txt.data.bevel_resolution = 5
txt.parent = letter_root; txt.location = (0, 0, 0.07); txt.rotation_euler = (math.pi / 2, 0, 0)
txt.data.materials.append(clay("#e8413c"))

apple_root = empty("apple_root", (2.45, 0.35, 0))
sphere("apple", (0, 0, 0.4), 0.42, (1.05, 1.0, 0.92), "#e8332e", apple_root)
cyl("apple_stem", (0.02, 0, 0.82), 0.025, 0.2, "#7a4a22", apple_root, rot=(0, 0.15, 0), bevel=0.0)
leaf_root = empty("leaf_root", (0.05, 0, 0.85), apple_root)
sphere("leaf", (0.13, 0, 0.02), 0.12, (1.2, 0.35, 0.55), "#3fb54a", leaf_root)

# ---------------------------------------------------------------- camera + light
cam_data = bpy.data.cameras.new("cam"); cam_data.lens = 40
cam_data.dof.use_dof = True; cam_data.dof.aperture_fstop = 4.5
cam = bpy.data.objects.new("cam", cam_data); scene.collection.objects.link(cam); scene.camera = cam
target = empty("cam_target", (0.3, 0.4, 0.75))
tc = cam.constraints.new("TRACK_TO"); tc.target = target; tc.track_axis = "TRACK_NEGATIVE_Z"; tc.up_axis = "UP_Y"
cam_data.dof.focus_object = target


def light(name, loc, power, size, color=(1, 1, 1)):
    d = bpy.data.lights.new(name, "AREA"); d.energy = power; d.size = size; d.color = color
    o = bpy.data.objects.new(name, d); scene.collection.objects.link(o); o.location = loc
    o.rotation_euler = (Vector((0, 0, 0)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()


light("key", (-4.5, -5.5, 6.5), 1400, 5, (1.0, 0.95, 0.88))
light("fill", (5.5, -4.5, 3.0), 380, 5, (0.85, 0.92, 1.0))
light("rim", (2.5, 4.5, 5.5), 500, 3, (1.0, 0.97, 0.92))
world = bpy.data.worlds.new("w"); scene.world = world; world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.55, 0.75, 0.92, 1)
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.7

# ---------------------------------------------------------------- animation (a pose function of time)
def ease(x):
    x = min(1, max(0, x)); return x * x * (3 - 2 * x)


def seg(t, a, b):
    return ease((t - a) / (b - a))


def hop_curve(t, start, n, period, height):
    if t < start or t > start + n * period:
        return 0.0, 0.0
    u = ((t - start) % period) / period
    return height * math.sin(math.pi * u), u


BLINKS = (2.0, 5.6, 9.4, 14.1, 20.6, 23.9)


def pose(frame):
    t = (math.floor((frame - 1) / 2) * 2) / FPS          # stop-motion: hold each pose for 2 frames
    k = math.floor((frame - 1) / 2)
    rnd = random.Random(k)
    # --- where Polo is, which way he faces
    x = -4.2 + 3.0 * seg(t, 0.0, 3.8)
    x += 1.35 * seg(t, 10.6, 12.6)
    walking = (0.0 < t < 3.8) or (10.6 < t < 12.6)
    face = math.pi / 2                                   # facing +X (walking right)
    face = face * (1 - seg(t, 3.6, 4.2))                 # turn to camera
    face += (math.pi / 2) * seg(t, 10.1, 10.6)           # turn toward the letter
    face -= (math.pi / 2) * seg(t, 16.3, 16.9)           # back to camera
    jump_back = 0.0
    if 7.7 < t < 8.3:                                    # startled hop back when the letter lands
        jump_back = math.sin(math.pi * (t - 7.7) / 0.6) * 0.25
    x -= 0.18 * seg(t, 7.7, 8.3)
    x += 0.18 * seg(t, 10.6, 12.6) * 0                   # (keeps the walk exact)
    hop, u = hop_curve(t, 18.0, 4, 0.75, 0.28)
    bob = 0.035 * abs(math.sin(t * math.pi * 4)) if walking else 0.0
    root.location = (x, 0, bob + jump_back + hop)
    root.rotation_euler = (0, 0, face + (0.04 * math.sin(t * 8) if walking else 0))
    # squash and stretch: squash on landings, stretch in the air
    sq = 1.0
    if hop > 0:
        sq = 1 + 0.12 * math.sin(math.pi * u)
    elif 18.0 <= t <= 21.0:
        sq = 0.9
    if 8.3 <= t < 8.45:
        sq = 0.9
    squash.scale = (1 / math.sqrt(sq), 1 / math.sqrt(sq), sq)
    # legs
    sw = 0.55 * math.sin(t * math.pi * 4) if walking else 0.0
    legs["L"].rotation_euler = (sw, 0, 0); legs["R"].rotation_euler = (-sw, 0, 0)
    # arms: swing when walking, wave when greeting/goodbye, pat the letter, both up when happy
    aL = [-sw * 0.6, -0.15, 0]; aR = [sw * 0.6, 0.15, 0]
    wave = seg(t, 4.3, 4.6) * (1 - seg(t, 6.8, 7.1)) + seg(t, 22.4, 22.7) * (1 - seg(t, 24.6, 24.9))
    if wave > 0:
        aR = [0, 0.15 + wave * (2.35 + 0.35 * math.sin(t * math.tau * 2.4)), 0]
    pat = seg(t, 12.7, 13.0) * (1 - seg(t, 15.4, 15.7))
    if pat > 0:
        aR = [-pat * (1.2 + 0.35 * max(0, math.sin((t - 13.0) * math.tau * 1.6))), 0.1, 0]
    joy = seg(t, 17.8, 18.0) * (1 - seg(t, 21.2, 21.6))
    if joy > 0:
        aL = [0, -0.15 - joy * 2.5, 0]; aR = [0, 0.15 + joy * 2.5, 0]
    arms["L"].rotation_euler = aL; arms["R"].rotation_euler = aR
    # head: tilt while greeting, look at the letter, look at the apple
    hz_ = 0.0; hx = 0.0; hy = 0.08 * math.sin(t * 3) * seg(t, 4.3, 4.8) * (1 - seg(t, 6.6, 7.0))
    hz_ += 0.45 * seg(t, 7.75, 8.2) * (1 - seg(t, 10.0, 10.3))       # looks at the letter as it lands
    hz_ += 0.5 * seg(t, 16.5, 16.9) * (1 - seg(t, 17.6, 17.9))        # looks at the apple
    hx = -0.12 * seg(t, 7.0, 7.3) * (1 - seg(t, 7.6, 7.8))            # looks up at the falling letter
    neck.rotation_euler = (hx, hy, hz_)
    tail.rotation_euler = (0.1 * math.sin(t * 2.6), 0, 0.35 * math.sin(t * 1.9))
    # face: blinks, talking/smiling mouth
    blink = any(b <= t < b + 0.16 for b in BLINKS)
    for e in eyes:
        e.scale.z = 0.12 if blink else 1.1
    talking = (4.4 < t < 6.8) or (22.4 < t < 24.6)
    happy = joy > 0.5 or (7.75 < t < 8.3)
    open_ = (0.5 + 0.5 * abs(math.sin(t * 14))) if talking else (1.0 if happy else 0.25)
    mouth.scale = (1.0 + 0.5 * (happy or talking), 0.35, 0.3 + 0.55 * open_)
    # --- the letter: falls, bounces with squash & stretch, wobbles when patted
    lz, ls, lrot = 6.0, (1, 1, 1), 0.0
    if t >= 7.0:
        f = t - 7.0
        if f < 0.7:
            lz = 6.0 - 0.5 * 24.5 * f * f
            ls = (0.93, 0.93, 1.12)
        else:
            b = f - 0.7
            lz = 0.6 * math.exp(-b * 2.2) * abs(math.sin(b * math.pi / 0.42))
            contact = abs(math.sin(b * math.pi / 0.42)) < 0.35 and b < 2.0
            amp = math.exp(-b * 1.8)
            ls = (1 + 0.22 * amp, 1 + 0.22 * amp, 1 - 0.28 * amp) if contact else (1 - 0.05 * amp, 1 - 0.05 * amp, 1 + 0.08 * amp)
            lrot = 0.12 * math.exp(-b * 1.2) * math.sin(b * 7)
    if 13.0 < t < 16.2:                                   # each pat squashes it, it wobbles back
        ph = (t - 13.0) * 1.6 % 1
        if ph < 0.25:
            ls = (1.06, 1.06, 0.9)
        lrot = 0.07 * math.sin((t - 13.0) * 9) * math.exp(-max(0, t - 15.5) * 2)
    letter_root.location = (1.05, 0.15, max(0.0, lz))
    letter_root.scale = ls
    letter_root.rotation_euler = (0, lrot, 0)
    # --- the apple pops up from the clay ground, then the leaf
    ap = 0.0 if t < 16.0 else min(1.25, 1 - math.exp(-(t - 16.0) * 7) * math.cos((t - 16.0) * 13))
    apple_root.scale = (max(0.001, ap),) * 3
    lf = 0.0 if t < 16.6 else 1 - math.exp(-(t - 16.6) * 8) * math.cos((t - 16.6) * 14)
    leaf_root.scale = (max(0.001, lf),) * 3
    # --- camera: slow purposeful push-in, a gentle drift toward the action
    cx = -1.9 + 1.6 * seg(t, 0.5, 4.5) + 0.75 * seg(t, 6.8, 8.0) + 0.3 * seg(t, 10.5, 12.6) + 0.45 * seg(t, 15.6, 17.4) - 0.3 * seg(t, 21.5, 23.5)
    cam.location = (cx, -6.0 + 0.9 * seg(t, 0, SECONDS), 1.55 - 0.12 * seg(t, 0, SECONDS))
    target.location = (cx * 0.9 + 0.1, 0.3, 0.78)
    # --- tiny texture "boil": real clay shifts a little between hand-made poses
    for mp in MAPPINGS:
        mp.inputs["Location"].default_value = (rnd.uniform(-0.004, 0.004), rnd.uniform(-0.004, 0.004), 0)


def handler(sc, *_):
    pose(sc.frame_current)


bpy.app.handlers.frame_change_pre.append(handler)

# ---------------------------------------------------------------- render settings
r = scene.render
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 4; scene.cycles.diffuse_bounces = 2; scene.cycles.glossy_bounces = 2
scene.cycles.transmission_bounces = 0; scene.cycles.transparent_max_bounces = 2; scene.cycles.caustics_reflective = False
scene.cycles.caustics_refractive = False
r.use_persistent_data = True
r.image_settings.file_format = "PNG"
scene.view_settings.view_transform = "AgX"
scene.view_settings.exposure = -0.15
try:
    scene.view_settings.look = "AgX - Punchy"
except Exception:  # noqa: BLE001
    pass

if MODE == "stills":
    r.resolution_x, r.resolution_y = 960, 540
    scene.cycles.samples = 20
    for sec in (1.5, 5.0, 7.4, 8.0, 13.2, 16.8, 18.4, 23.0):
        f = int(sec * FPS) + 1
        scene.frame_set(f)
        r.filepath = os.path.join(OUT, f"still_{sec:04.1f}.png")
        bpy.ops.render.render(write_still=True)
        print("still", sec, flush=True)
else:
    r.resolution_x, r.resolution_y = 1280, 720
    scene.cycles.samples = int(os.environ.get("CLAY_SAMPLES", "24"))
    scene.frame_step = 2                                  # on twos: render each pose once
    scene.frame_start = int(os.environ.get("CLAY_START", "1"))
    scene.frame_end = int(os.environ.get("CLAY_END", str(int(SECONDS * FPS))))
    r.filepath = os.path.join(OUT, "f_")
    bpy.ops.render.render(animation=True)
