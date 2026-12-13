"""
Mini Polo clay MUSIC VIDEO: the clay world from clay_scene.py, animated to a sung song.
  blender -b --python scripts/clay_song.py -- <out_dir> <full|stills>
env: SONG_TIMING (from song_timing.py), SONG_SCENE = day | night, CLAY_START / CLAY_END (frame chunk)
Polo dances on every beat (bounce, sway, alternating dance moves that change every 4 bars) and acts the
words: claps on "clap", jumps on "jump", arms up on "hooray"/"proud"/"go"; the A drops on the first "A",
the apple pops on "apple", an ant marches in on "ant", an alligator snaps on "chomp". Confetti in the
choruses. Night scene (lullabies): moon, twinkling clay stars, slow sway, looking up at the sky.
"""
import bpy, json, math, os, random, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, "clay_scene.py"), encoding="utf-8").read()
exec(src.split("# ---------------------------------------------------------------- animation")[0])  # builds the clay world

T = json.load(open(os.environ["SONG_TIMING"]))
NIGHT = os.environ.get("SONG_SCENE", "day") == "night"
BEATS = T["beats"] or [i * 0.5 for i in range(int(T["duration"] * 2))]
WORDS = T["words"]
DUR = T["duration"]
scene.frame_end = int(DUR * FPS)


def times(*keys):
    return [w["start"] for w in WORDS if w["w"] in keys]


def first(key, default):
    ts = times(key)
    return ts[0] if ts else default


CLAPS, JUMPS = times("clap"), times("jump")
CHEERS = times("hooray", "proud", "go", "loud")
MARCH = times("march")
CHOMPS = times("chomp", "snaps")
LOOKUP = times("star", "sky", "high", "wonder", "diamond", "light")
T_A = max(1.0, first("a", 3.0)); T_APPLE = first("apple", T_A + 3); T_ANT = first("ant", T_APPLE + 1.5); T_GATOR = first("alligator", T_ANT + 1.5)
CHORUS = [(l["start"] - 0.2, l["end"] + 0.3) for l in T["lines"] if re.match(r"(?i)(clap|jump|a, a, a, let|mini polo makes)", l["text"])]


def near(ts, t, before=0.12, after=0.35):
    return any(s - before <= t <= s + after for s in ts)


def chorus_w(t):
    w = 0.0
    for a, b in CHORUS:
        w = max(w, min(1, max(0, (t - a + 0.8) / 0.8)) * min(1, max(0, (b + 0.8 - t) / 0.8)))
    return w


def beat_at(t):
    i = max(0, sum(1 for b in BEATS if b <= t) - 1)
    b0 = BEATS[i] if BEATS else 0
    b1 = BEATS[i + 1] if i + 1 < len(BEATS) else b0 + 0.5
    return i, (t - b0) / max(1e-3, b1 - b0)


# ---------------------------------------------------------------- extra clay cast
ant_root = empty("ant_root", (3.3, -0.75, 0))
ant_root.scale = (1.5, 1.5, 1.5)
for k, (x, r) in enumerate(((-0.22, 0.11), (0, 0.09), (0.2, 0.12))):
    sphere("antb", (x, 0, 0.16), r, (1.1, 0.9, 0.9), "#5a3418", ant_root)
for k in range(3):
    for s_ in (1, -1):
        capsule("antleg", (-0.05 + 0.1 * (k - 1), 0.06 * s_, 0.12), 0.12, 0.018, "#3a2210", ant_root)
for s_ in (1, -1):
    sphere("anteye", (0.3, 0.05 * s_, 0.2), 0.03, (1, 1, 1), "#ffffff", ant_root, gloss=True)
    capsule("antenna", (0.27, 0.04 * s_, 0.36), 0.12, 0.012, "#3a2210", ant_root)
gator = empty("gator_root", (-2.55, -0.25, 0))
sphere("gbody", (0, 0, 0.28), 0.34, (1.9, 0.95, 0.8), "#4caf50", gator)
sphere("gtail", (-0.75, 0, 0.14), 0.2, (1.8, 0.6, 0.45), "#46a346", gator)
jaw_top = empty("jaw_top", (0.6, 0, 0.36), gator)
sphere("snout", (0.3, 0, 0.02), 0.2, (1.9, 0.75, 0.38), "#5cbf5c", jaw_top)
for s_ in (1, -1):
    sphere("geye", (0.0, 0.13 * s_, 0.14), 0.07, (1, 1, 1), "#ffffff", jaw_top)
    sphere("gpupil", (0.04, 0.15 * s_, 0.16), 0.035, (1, 1, 1), "#1d1a1a", jaw_top, gloss=True)
jaw_bot = empty("jaw_bot", (0.6, 0, 0.27), gator)
sphere("jaw", (0.28, 0, -0.03), 0.17, (1.9, 0.7, 0.3), "#3f9a3f", jaw_bot)
for k in range(5):
    sphere("bump", (-0.45 + 0.2 * k, 0, 0.53), 0.055, (1, 1, 0.8), "#3c8f3c", gator)
gator.rotation_euler = (0, 0, -0.35)
confetti = []
for k in range(70):
    c = sphere("confetti", (random.uniform(-3.5, 3.5), random.uniform(-0.6, 1.6), 5), random.uniform(0.04, 0.07), (1, 1, 0.35),
               random.choice(["#ff6b9a", "#ffd23f", "#4fc3f7", "#7cd67c", "#b58cff", "#ff8f4a"]), sub=0, seg=10)
    confetti.append((c, random.uniform(0, 5), random.uniform(0.7, 1.2), random.uniform(0, math.tau)))

stars = []
if NIGHT:
    bd.data.materials[0] = clay("#1c2858", 0.85); g.data.materials[0] = clay("#3d7d45")
    for o in bpy.data.objects:
        if o.name.startswith(("sun", "ray", "cloud", "Text")) or o.name in ("apple", "apple_stem", "leaf"):
            o.hide_render = True
    for o in (letter_root, apple_root, ant_root, gator):
        o.location.z = -50
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.05, 0.07, 0.18, 1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.5
    bpy.data.objects["key"].data.energy = 520; bpy.data.objects["key"].data.color = (0.75, 0.82, 1.0)
    bpy.data.objects["fill"].data.energy = 260; bpy.data.objects["fill"].data.color = (1.0, 0.85, 0.6)
    sphere("moon", (2.9, 6.6, 3.0), 0.62, (1, 0.3, 1), "#fff1b8")
    sphere("moonbite", (3.2, 6.45, 3.12), 0.56, (1, 0.3, 1), "#1c2858")

    def star_mesh(name, loc, r):
        import bmesh
        me = bpy.data.meshes.new(name); bm = bmesh.new()
        ring = []
        for k in range(10):
            a = math.pi / 2 + k * math.pi / 5; rr = r if k % 2 == 0 else r * 0.45
            ring.append(bm.verts.new((rr * math.cos(a), 0, rr * math.sin(a))))
        front, back = bm.verts.new((0, -r * 0.35, 0)), bm.verts.new((0, r * 0.35, 0))
        for k in range(10):
            bm.faces.new((ring[k], ring[(k + 1) % 10], front)); bm.faces.new((ring[(k + 1) % 10], ring[k], back))
        bm.to_mesh(me); bm.free()
        o = bpy.data.objects.new(name, me); scene.collection.objects.link(o); o.location = loc
        m = bpy.data.materials.new(name + "_m"); m.use_nodes = True
        b = m.node_tree.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value = (1.0, 0.82, 0.25, 1); b.inputs["Roughness"].default_value = 0.5
        b.inputs["Emission Color"].default_value = (1.0, 0.8, 0.3, 1); b.inputs["Emission Strength"].default_value = 1.0
        o.data.materials.append(m)
        s = o.modifiers.new("sub", "SUBSURF"); s.levels = s.render_levels = 2
        return o, b
    rs = random.Random(3)
    for k in range(16):
        x, z = rs.uniform(-6, 6), rs.uniform(1.6, 3.9)
        if 2.2 < x < 3.6 and z > 2.4:
            continue
        stars.append((*star_mesh(f"star{k}", (x, 6.5, z), rs.uniform(0.14, 0.26)), rs.uniform(0, math.tau), rs.uniform(1.5, 3.0)))


def pose(frame):
    t = (math.floor((frame - 1) / 2) * 2) / FPS
    k = math.floor((frame - 1) / 2); rnd = random.Random(k)
    bi, u = beat_at(t)
    bar_i = bi // 4
    move = (bar_i // 4) % 3 if not NIGHT else 3
    cw = chorus_w(t)
    # ---- Polo: on the beat
    bounce = (0.07 + 0.05 * cw) * math.sin(math.pi * min(1, u)) if not NIGHT else 0.02 * math.sin(math.pi * u)
    hop = 0.0
    for j in JUMPS:
        if j - 0.05 <= t <= j + 0.45:
            hop = max(hop, 0.38 * math.sin(math.pi * (t - j + 0.05) / 0.5))
    root.location = (-1.0 if not NIGHT else -0.4, 0.0, bounce + hop)
    sway = math.sin(math.pi * (bi + u) / 2)
    root.rotation_euler = (0, (0.06 if not NIGHT else 0.09) * sway, 0.12 * sway if not NIGHT else 0.05 * sway)
    land = math.exp(-u * 9)
    sq = 1 - (0.1 if not NIGHT else 0.03) * land + (0.06 if hop > 0.05 else 0)
    squash.scale = (1 / math.sqrt(sq), 1 / math.sqrt(sq), sq)
    stepping = near(MARCH, t, 0.1, 1.2) or move == 2
    sw = 0.45 * math.sin(math.pi * (bi + u)) if stepping else 0.0
    legs["L"].rotation_euler = (sw, 0, 0); legs["R"].rotation_euler = (-sw, 0, 0)
    up = (bi % 2 == 0)
    if move == 0:      # alternate arms up on each beat
        aL = [0, -(0.4 + 2.0 * (1 if up else 0.15)), 0]; aR = [0, 0.4 + 2.0 * (0.15 if up else 1), 0]
    elif move == 1:    # both arms overhead, waving side to side
        aL = [0, -2.5 - 0.3 * sway, 0]; aR = [0, 2.5 - 0.3 * sway, 0]
    elif move == 2:    # marching arms
        aL = [-0.6 * math.sin(math.pi * (bi + u)), -0.15, 0]; aR = [0.6 * math.sin(math.pi * (bi + u)), 0.15, 0]
    else:              # lullaby: gentle swing
        aL = [0.25 * sway, -0.25, 0]; aR = [-0.25 * sway, 0.25, 0]
    if near(CLAPS, t, 0.1, 0.25):       # clap: hands meet in front
        aL = [-1.35, -0.55, 0]; aR = [-1.35, 0.55, 0]
    elif near(CLAPS, t, 0.35, 0.6):     # open between claps
        aL = [-1.25, -0.95, 0]; aR = [-1.25, 0.95, 0]
    if near(CHEERS, t, 0.1, 0.8) or hop > 0.1:
        aL = [0, -2.7, 0]; aR = [0, 2.7, 0]
    arms["L"].rotation_euler = aL; arms["R"].rotation_euler = aR
    look_up = near(LOOKUP, t, 0.3, 1.4)
    hz_ = 0.25 * math.sin(math.pi * (bar_i + (bi % 4 + u) / 4)) if not NIGHT else 0.1 * sway
    neck.rotation_euler = (-0.28 if look_up else 0.0, 0.1 * sway, hz_)
    tail.rotation_euler = (0.1 * math.sin(t * 3), 0, 0.4 * sway)
    blink = (k % 37) in (0,) or (k % 53) == 0
    for e in eyes:
        e.scale.z = 0.12 if blink else 1.15
    singing = any(w["start"] - 0.05 <= t <= w["end"] + 0.02 for w in WORDS)
    mouth.scale = (1.4, 0.35, 0.35 + (0.55 * abs(math.sin(t * 18)) if singing else 0.15) + (0.4 if near(CHEERS, t, 0.1, 0.8) else 0))
    if NIGHT:
        for o, b, ph, sp in stars:
            tw = 0.5 + 0.5 * math.sin(t * sp + ph)
            b.inputs["Emission Strength"].default_value = 0.6 + 2.2 * tw
            o.scale = (0.85 + 0.25 * tw,) * 3
            o.rotation_euler = (0, 0.15 * math.sin(t * 0.7 + ph), 0)
    else:
        # ---- the letter A: drops on the first "A", then bounces with every beat
        f = t - (T_A - 0.7)
        if f < 0:
            letter_root.location.z = 7; ls = (1, 1, 1)
        elif f < 0.7:
            letter_root.location.z = max(0, 6 - 0.5 * 24.5 * f * f); ls = (0.93, 0.93, 1.12)
        else:
            b_ = f - 0.7
            hopz = 0.45 * math.exp(-b_ * 2.5) * abs(math.sin(b_ * math.pi / 0.4))
            letter_root.location.z = hopz
            ls = (1 + 0.07 * land, 1 + 0.07 * land, 1 - 0.1 * land) if b_ > 1.2 else (1.1, 1.1, 0.85) if hopz < 0.05 else (1, 1, 1)
        letter_root.location.x, letter_root.location.y = 1.05, 0.15
        letter_root.scale = ls
        letter_root.rotation_euler = (0, 0.05 * sway if f > 2 else 0, 0)
        ap = 0.0 if t < T_APPLE else min(1.25, 1 - math.exp(-(t - T_APPLE) * 7) * math.cos((t - T_APPLE) * 13))
        apple_root.scale = (max(0.001, ap), max(0.001, ap), max(0.001, ap * (1 - 0.06 * land)))
        leaf_root.scale = (max(0.001, min(1, ap)),) * 3
        # ant marches in and keeps stepping on the beat
        a_in = min(1, max(0, (t - T_ANT) / 1.6))
        ant_root.location = (3.3 - 1.45 * a_in, -0.75, 0.03 * abs(math.sin(math.pi * (bi + u))) if t > T_ANT else -5)
        ant_root.rotation_euler = (0, 0, math.pi + 0.08 * math.sin(math.pi * (bi + u)))
        # alligator rises from the ground, snaps on "chomp"
        g_in = min(1, max(0, (t - T_GATOR) / 0.6))
        gator.location.z = -0.6 + 0.6 * (1 - (1 - g_in) ** 3) if t > T_GATOR - 0.1 else -5
        snap = 0.55 if near(CHOMPS, t, 0.05, 0.22) else (0.12 * (0.5 + 0.5 * math.sin(t * 6)))
        jaw_top.rotation_euler = (0, -snap, 0); jaw_bot.rotation_euler = (0, snap * 0.4, 0)
        for c, ph, sp, rot in confetti:
            z = 4.6 - ((t * sp + ph) % 5)
            vis = cw > 0.3
            c.location.z = z if vis else -10
            c.rotation_euler = (rot + t * 2, rot, t * 1.5)
    # ---- camera: wide in verses, a little closer and livelier in choruses, a slow drift always
    cam.location = (-0.2 + 0.35 * math.sin(t * 0.15) + (0.0 if not NIGHT else 0.3), -6.3 + 0.9 * cw + 0.25 * math.sin(t * 0.1),
                    1.5 - 0.1 * cw + (0.3 if NIGHT else 0))
    target.location = (-0.1 + 0.3 * cw * 0, 0.3, 0.8 + (0.45 if NIGHT else 0))
    for mp in MAPPINGS:
        mp.inputs["Location"].default_value = (rnd.uniform(-0.004, 0.004), rnd.uniform(-0.004, 0.004), 0)


bpy.app.handlers.frame_change_pre.append(lambda sc, *_: pose(sc.frame_current))

scene.render.engine = "CYCLES"; scene.cycles.device = "CPU"; scene.cycles.use_denoising = True
scene.cycles.max_bounces = 4; scene.cycles.diffuse_bounces = 2; scene.cycles.glossy_bounces = 2
scene.cycles.transmission_bounces = 0; scene.cycles.caustics_reflective = False; scene.cycles.caustics_refractive = False
scene.render.use_persistent_data = True; scene.render.image_settings.file_format = "PNG"
scene.view_settings.view_transform = "AgX"; scene.view_settings.exposure = -0.15 if not NIGHT else 0.2
try:
    scene.view_settings.look = "AgX - Punchy"
except Exception:  # noqa: BLE001
    pass
if MODE == "stills":
    scene.render.resolution_x, scene.render.resolution_y = 960, 540; scene.cycles.samples = 16
    for sec in [s for s in (2.0, T_A + 0.2, T_APPLE + 0.5, T_GATOR + 1.0) + tuple(c[0] + 1.0 for c in CHORUS[:2]) + tuple(CLAPS[:1]) if s < DUR][:8]:
        scene.frame_set(int(sec * FPS) + 1)
        scene.render.filepath = os.path.join(OUT, f"still_{sec:05.1f}.png"); bpy.ops.render.render(write_still=True)
        print("still", sec, flush=True)
else:
    scene.render.resolution_x, scene.render.resolution_y = 1280, 720
    scene.cycles.samples = int(os.environ.get("CLAY_SAMPLES", "16"))
    scene.frame_step = 2
    scene.frame_start = int(os.environ.get("CLAY_START", "1"))
    scene.frame_end = min(int(os.environ.get("CLAY_END", str(int(DUR * FPS)))), int(DUR * FPS))
    scene.render.filepath = os.path.join(OUT, "f_")
    bpy.ops.render.render(animation=True)
