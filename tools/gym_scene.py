"""Render the app's gym pictures: a 3D rack, barbell and neon sign, path-traced with Mitsuba.

    pip install mitsuba pyoidn opencv-python-headless pillow
    python tools/gym_scene.py neon 1080 1920 88 neon.png --font TiltNeon.woff2
    python tools/gym_scene.py rack 1080 1920 80 rack.png
    python tools/gym_scene.py plates 1400 960 80 plates.png

The numbers are the width, the height and how many light paths to trace for each
pixel. More is cleaner and slower: these took about 5 minutes each on two cores.
The sign needs the Tilt Neon font (SIL Open Font License).
"""

import argparse
import math
import tempfile
import time

import cv2
import mitsuba as mi
import numpy as np
import pyoidn
from PIL import Image, ImageDraw, ImageFont

mi.set_variant("llvm_ad_rgb")
from mitsuba import ScalarTransform4f as T  # noqa: E402

parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
parser.add_argument("shot", choices=("neon", "rack", "plates"))
parser.add_argument("width", type=int)
parser.add_argument("height", type=int)
parser.add_argument("samples", type=int)
parser.add_argument("out")
parser.add_argument("--font", help="the Tilt Neon font file, for the sign")
args = parser.parse_args()
shot, W, H, SPP = args.shot, args.width, args.height, args.samples

TMP = tempfile.mkdtemp()
LIME = [0.52, 0.86, 0.035]
RUBBER = {
    "type": "principled",
    "base_color": {"type": "rgb", "value": [0.018, 0.019, 0.021]},
    "roughness": 0.42,
    "specular": 0.5,
}
RUBBER_SOFT = {
    "type": "principled",
    "base_color": {"type": "rgb", "value": [0.03, 0.032, 0.035]},
    "roughness": 0.6,
    "specular": 0.4,
}
STEEL = {"type": "roughconductor", "material": "Cr", "distribution": "ggx", "alpha": 0.16}
STEEL_DULL = {"type": "roughconductor", "material": "Cr", "distribution": "ggx", "alpha": 0.32}
POWDER = {
    "type": "principled",
    "base_color": {"type": "rgb", "value": [0.022, 0.024, 0.028]},
    "roughness": 0.38,
    "specular": 0.55,
}
LIME_PAINT = {"type": "principled", "base_color": {"type": "rgb", "value": LIME}, "roughness": 0.35, "specular": 0.5}


def neon_sign():
    """The sign's lettering, white on black, a line for "spot me" and one for "bro"."""
    if not args.font:
        parser.error("the neon picture needs --font")
    font = ImageFont.truetype(args.font, 560)
    art = Image.new("L", (2048, 1100))
    draw = ImageDraw.Draw(art)
    for text, baseline in (("spot me", 565), ("bro", 1055)):
        draw.text((1024, baseline), text, font=font, fill=255, anchor="ms")
    return art


def lathe(name, profile, material, segments=360, position=(0, 0, 0)):
    """A solid made by spinning a (axial, radius) profile around the x axis."""
    profile = np.array(profile, dtype=np.float64)
    n = len(profile)
    angles = np.linspace(0, 2 * math.pi, segments, endpoint=False)
    vertices, faces = [], []
    # Each profile edge gets its own ring pair, so edges stay crisp and sides stay smooth.
    normals = []
    for k in range(n - 1):
        (x0, r0), (x1, r1) = profile[k], profile[k + 1]
        dx, dr = x1 - x0, r1 - r0
        length = math.hypot(dx, dr) or 1
        nx, nr = -dr / length, dx / length
        base = len(vertices)
        for x, r in ((x0, r0), (x1, r1)):
            for a in angles:
                vertices.append((x + position[0], r * math.cos(a) + position[1], r * math.sin(a) + position[2]))
                normals.append((nx, nr * math.cos(a), nr * math.sin(a)))
        for i in range(segments):
            j = (i + 1) % segments
            faces.append((base + i, base + segments + i, base + segments + j))
            faces.append((base + i, base + segments + j, base + j))
    path = f"{TMP}/{name}.ply"
    v = np.hstack([np.array(vertices, dtype="<f4"), np.array(normals, dtype="<f4")])
    f = np.array(faces, dtype="<i4")
    rows = np.empty(len(f), dtype=[("n", "u1"), ("i", "<i4", 3)])
    rows["n"], rows["i"] = 3, f
    with open(path, "wb") as out:
        out.write(
            (
                "ply\nformat binary_little_endian 1.0\n"
                f"element vertex {len(v)}\nproperty float x\nproperty float y\nproperty float z\n"
                "property float nx\nproperty float ny\nproperty float nz\n"
                f"element face {len(f)}\nproperty list uchar int vertex_indices\nend_header\n"
            ).encode()
        )
        out.write(v.tobytes())
        out.write(rows.tobytes())
    return {
        "type": "ply",
        "filename": path,
        "bsdf": {"type": "twosided", "b": material} if material["type"] == "roughconductor" else material,
    }


def rounded(profile, radius=0.004, steps=5):
    """Rounds the corners of a profile a little, so edges catch the light."""
    out = [profile[0]]
    for k in range(1, len(profile) - 1):
        p0, p1, p2 = (np.array(profile[k - 1]), np.array(profile[k]), np.array(profile[k + 1]))
        a, b = p0 - p1, p2 - p1
        la, lb = np.linalg.norm(a), np.linalg.norm(b)
        r = min(radius, la * 0.45, lb * 0.45)
        s, e = p1 + a / la * r, p1 + b / lb * r
        for t in np.linspace(0, 1, steps):
            out.append(tuple((1 - t) ** 2 * s + 2 * t * (1 - t) * p1 + t**2 * e))
    out.append(profile[-1])
    return out


def bumper(name, x, width, radius, side, ring=LIME_PAINT):
    """A bumper plate: thick lip, dished face, steel hub and a painted ring."""
    w = width
    outer = [
        (0, 0.026),
        (0, 0.055),
        (0.004, 0.06),
        (0.012, 0.065),
        (0.012, radius * 0.72),
        (0.0, radius * 0.79),
        (0.0, radius * 0.985),
        (0.006, radius),
        (w - 0.006, radius),
        (w, radius * 0.985),
        (w, radius * 0.79),
        (w - 0.012, radius * 0.72),
        (w - 0.012, 0.065),
        (w - 0.004, 0.06),
        (w, 0.055),
        (w, 0.026),
    ]
    parts = {f"{name}_body": lathe(name + "b", rounded(outer), RUBBER, position=(x, 0, BAR_Z))}
    hub = [(-0.001, 0.0255), (-0.001, 0.05), (w + 0.001, 0.05), (w + 0.001, 0.0255)]
    parts[f"{name}_hub"] = lathe(name + "h", rounded(hub, 0.002), STEEL_DULL, position=(x, 0, BAR_Z))
    if ring:
        for tag, at, d in (("o", w + 0.0006, 1), ("i", -0.0006, -1)):
            r0, r1 = radius * 0.83, radius * 0.865
            face = [(at, r1), (at, r0)] if d > 0 else [(at, r0), (at, r1)]
            parts[f"{name}_ring{tag}"] = lathe(name + "r" + tag, face, ring, position=(x, 0, BAR_Z))
    return parts


WALL = shot == "neon"
BAR_Z = 0.2255 if WALL else 1.42
scene = {
    "type": "scene",
    "integrator": {
        "type": "aov",
        "aovs": "alb:albedo,nn:sh_normal",
        "img": {"type": "path", "max_depth": 7, "rr_depth": 5},
    },
}

# ---------- The bar ----------
shaft = [(-0.655, 0.0), (-0.655, 0.0142), (0.655, 0.0142), (0.655, 0.0)]
scene["shaft"] = lathe("shaft", shaft, STEEL, position=(0, 0, BAR_Z))
for side in (-1, 1):
    # Knurling: many fine rings read as a rough grip from here.
    grip = []
    for k in range(150):
        x = side * (0.18 + k * 0.0026)
        grip += [(x, 0.01425), (x + side * 0.0013, 0.0150)]
    grip = sorted(grip)
    scene[f"grip{side}"] = lathe(f"grip{side}", grip, STEEL_DULL, segments=120, position=(0, 0, BAR_Z))
    a, b = sorted((side * 0.655, side * 0.685))
    scene[f"flange{side}"] = lathe(
        f"flange{side}", rounded([(a, 0.0), (a, 0.037), (b, 0.037), (b, 0.0)], 0.003), STEEL, position=(0, 0, BAR_Z)
    )
    a, b = sorted((side * 0.685, side * 1.1))
    scene[f"sleeve{side}"] = lathe(
        f"sleeve{side}", rounded([(a, 0.0), (a, 0.025), (b, 0.025), (b, 0.0)], 0.003), STEEL, position=(0, 0, BAR_Z)
    )
    at = 0.688
    for k, (width, radius, ring) in enumerate(
        ((0.062, 0.225, LIME_PAINT), (0.062, 0.225, None), (0.05, 0.225, LIME_PAINT), (0.03, 0.17, None))
    ):
        x = side * at if side > 0 else side * at - width
        scene.update(bumper(f"plate{side}_{k}", x, width, radius, side, ring))
        at += width + 0.0015
    x = side * (at + 0.002) if side > 0 else side * (at + 0.002) - 0.034
    clip = [(0, 0.0255), (0, 0.046), (0.034, 0.046), (0.034, 0.0255)]
    scene[f"clip{side}"] = lathe(f"clip{side}", rounded(clip, 0.003), LIME_PAINT, position=(x, 0, BAR_Z))


# ---------- The rack ----------
RACKED = set(scene)


def box(center, size, material):
    return {"type": "cube", "to_world": T().translate(list(center)).scale([s / 2 for s in size]), "bsdf": material}


for side in (-1, 1):
    x = side * 0.56
    for depth, y in (("front", 0.075), ("back", 1.15)):
        scene[f"post{side}{depth}"] = box((x, y, 1.3), (0.076, 0.076, 2.6), POWDER)
        for k in range(46):
            z = 0.12 + k * 0.05
            scene[f"hole{side}{depth}_{k}"] = {
                "type": "disk",
                "to_world": T().translate([x, y - 0.0385, z]).rotate([1, 0, 0], 90).scale([0.0105] * 3),
                "bsdf": {"type": "diffuse", "reflectance": {"type": "rgb", "value": 0.004}},
            }
    scene[f"beam{side}"] = box((x, 0.61, 2.56), (0.07, 1.1, 0.07), POWDER)
    scene[f"foot{side}"] = box((x, 0.61, 0.05), (0.07, 1.1, 0.07), POWDER)
    scene[f"cup{side}"] = box((x, 0.0, BAR_Z - 0.03), (0.07, 0.09, 0.03), RUBBER_SOFT)
    scene[f"cuplip{side}"] = box((x, -0.052, BAR_Z - 0.008), (0.07, 0.014, 0.07), POWDER)
    scene[f"cupback{side}"] = box((x, 0.033, BAR_Z + 0.02), (0.07, 0.014, 0.13), POWDER)
for name, y in (("crossfront", 0.075), ("crossback", 1.15)):
    scene[name] = box((0, y, 2.56), (1.05, 0.07, 0.07), POWDER)

if WALL:  # the bar on the floor, with no rack
    for key in [k for k in scene if k not in RACKED and k not in ("type", "integrator")]:
        del scene[key]

# ---------- The room ----------
rng = np.random.default_rng(5)
tile = np.full((1024, 1024, 3), 0.02, dtype=np.float32)
tile += rng.normal(0, 0.004, tile.shape[:2])[..., None]
for _ in range(3600):
    cx, cy = rng.integers(0, 1024, 2)
    shade = rng.choice([0.035, 0.05, 0.075]) * (0.7 + 0.6 * rng.random())
    r = rng.integers(1, 3)
    tile[max(0, cy - r) : cy + r, max(0, cx - r) : cx + r] = [shade, shade, shade * 1.05]
tile[:3] = tile[:, :3] = 0.004
scene["floor"] = {
    "type": "rectangle",
    "to_world": T().scale([9, 9, 1]),
    "bsdf": {
        "type": "principled",
        "base_color": {
            "type": "bitmap",
            "bitmap": mi.Bitmap(np.clip(tile, 0, 1)),
            "raw": True,
            "to_uv": T().scale([18, 18, 1]),
        },
        "roughness": 0.36,
        "specular": 0.42,
    },
}


def smooth(shape, cells):
    small = rng.normal(0, 1, (cells, cells)).astype(np.float32)
    grid = np.linspace(0, cells - 1, shape)
    i = np.clip(grid.astype(int), 0, cells - 2)
    t = grid - i
    t = t * t * (3 - 2 * t)
    rows = small[i] * (1 - t)[:, None] + small[i + 1] * t[:, None]
    return rows[:, i] * (1 - t) + rows[:, i + 1] * t


concrete = (
    1 + 0.16 * smooth(2048, 9) + 0.1 * smooth(2048, 34) + 0.05 * smooth(2048, 160) + rng.normal(0, 0.035, (2048, 2048))
)
seams = np.ones((2048, 2048))
for at in range(0, 2048, 136):  # panels about 1.2 m wide
    seams[:, at : at + 2] = 0.45
for at in range(100, 2048, 420):
    seams[at : at + 4] = 0.45
concrete = np.clip(concrete * seams, 0.2, 1.8)[..., None] * np.array([0.05, 0.055, 0.065])
wall = {
    "type": "principled",
    "base_color": {"type": "bitmap", "bitmap": mi.Bitmap(concrete.astype(np.float32)), "raw": True},
    "roughness": 0.62,
    "specular": 0.3,
}
scene["back"] = {
    "type": "rectangle",
    "to_world": T().translate([0, 1.75 if WALL else 5.4, 2]).rotate([1, 0, 0], 90).scale([9, 4, 1]),
    "bsdf": {"type": "twosided", "b": wall},
}
scene["ceiling"] = {
    "type": "rectangle",
    "to_world": T().translate([0, 0, 3.6]).rotate([1, 0, 0], 180).scale([9, 9, 1]),
    "bsdf": {"type": "twosided", "b": {"type": "diffuse", "reflectance": {"type": "rgb", "value": 0.015}}},
}

# Dumbbells on a rack along the back wall, soft in the background.
for row, z in enumerate(() if WALL else (0.55, 1.0)):
    scene[f"shelf{row}"] = box((0, 4.7, z - 0.1), (6.4, 0.5, 0.05), POWDER)
    for k in range(17):
        x = -3.1 + k * 0.39
        for y in (4.52, 4.86):
            scene[f"db{row}_{k}_{int(y * 100)}"] = {
                "type": "cylinder",
                "p0": [x, y - 0.08, z],
                "p1": [x, y + 0.06, z],
                "radius": 0.085,
                "bsdf": RUBBER,
            }
            scene[f"dbc{row}_{k}_{int(y * 100)}"] = {
                "type": "disk",
                "to_world": T().translate([x, y - 0.08, z]).rotate([1, 0, 0], 90).scale([0.085] * 3),
                "bsdf": RUBBER,
            }
            if y < 4.6:
                scene[f"dbt{row}_{k}"] = {
                    "type": "disk",
                    "to_world": T().translate([x, y - 0.0812, z]).rotate([1, 0, 0], 90).scale([0.03] * 3),
                    "bsdf": STEEL_DULL,
                }

# Hexagon ceiling lights.
size, tubes, edges = 0.78, 0, set()
for i in range(-3, 4):
    for j in range(-1, 5):
        cx, cy = size * 1.5 * i, size * math.sqrt(3) * (j + (i % 2) / 2) - 0.4
        corners = [
            (cx + size * math.cos(math.radians(60 * k)), cy + size * math.sin(math.radians(60 * k))) for k in range(6)
        ]
        for k in range(6):
            p, q = corners[k], corners[(k + 1) % 6]
            key = tuple(sorted(((round(p[0], 2), round(p[1], 2)), (round(q[0], 2), round(q[1], 2)))))
            if key in edges or p[1] < -2.2 or q[1] < -2.2:
                continue
            edges.add(key)
            scene[f"tube{tubes}"] = {
                "type": "cylinder",
                "p0": [*p, 3.45],
                "p1": [*q, 3.45],
                "radius": 0.018,
                "emitter": {"type": "area", "radiance": {"type": "rgb", "value": [9.5, 10.4, 11.8]}},
            }
            tubes += 1

# A soft key from the camera's left, and a lime kicker from behind on the right.
scene["key"] = {
    "type": "rectangle",
    "to_world": T().look_at(origin=[-2.4, -2.6, 2.7], target=[0, 0, 1.3], up=[0, 0, 1]).scale([0.75, 0.5, 1]),
    "emitter": {"type": "area", "radiance": {"type": "rgb", "value": [5.4, 5.0, 4.5]}},
}
if WALL:
    art = np.asarray(neon_sign(), dtype=np.float32)[::-1] / 255
    glow = np.stack([art * c for c in (0.5 * 7.6, 0.92 * 7.6, 0.03 * 7.6)], axis=-1).astype(np.float32)
    scene["sign"] = {
        "type": "rectangle",
        "to_world": T().translate([0.0, 1.69, 1.52]).rotate([1, 0, 0], 90).scale([1.12, 0.6016, 1]),
        "bsdf": {
            "type": "mask",
            "opacity": 0.0,
            "b": {"type": "diffuse", "reflectance": {"type": "rgb", "value": 0.0}},
        },
        "emitter": {"type": "area", "radiance": {"type": "bitmap", "bitmap": mi.Bitmap(glow), "raw": True}},
    }
else:
    scene["kick"] = {
        "type": "rectangle",
        "to_world": T().look_at(origin=[2.9, 1.9, 1.5], target=[0.6, 0, 1.35], up=[0, 0, 1]).scale([0.085, 1.0, 1]),
        "emitter": {"type": "area", "radiance": {"type": "rgb", "value": [8 * LIME[0], 8 * LIME[1], 8 * LIME[2]]}},
    }

# ---------- Cameras ----------
cameras = {
    "neon": dict(origin=[-0.62, -3.52, 0.66], target=[-0.02, 0.7, 0.97], fov=57, focus=3.55, aperture=0.012),
    "rack": dict(origin=[-2.32, -1.22, 1.13], target=[-0.36, 0.16, 1.37], fov=54, focus=1.98, aperture=0.018),
    # Close on the plates, dark on the left for words.
    "plates": dict(origin=[-2.12, -1.42, 1.58], target=[-0.98, 0.32, 1.36], fov=30, focus=1.62, aperture=0.024),
}
cam = cameras[shot]
scene["sensor"] = {
    "type": "thinlens",
    "fov": cam["fov"],
    "fov_axis": "larger",
    "aperture_radius": cam["aperture"],
    "focus_distance": cam["focus"],
    "to_world": T().look_at(origin=cam["origin"], target=cam["target"], up=[0, 0, 1]),
    "sampler": {"type": "independent", "sample_count": 4},
    "film": {"type": "hdrfilm", "width": W, "height": H, "rfilter": {"type": "gaussian"}, "pixel_format": "rgb"},
}

started = time.time()
loaded = mi.load_dict(scene)
print("loaded in", round(time.time() - started, 1))
total, per = None, max(1, min(8, int(6e6 // (W * H)) or 1))
passes = max(1, SPP // per)
started = time.time()
for k in range(passes):
    image = np.array(mi.render(loaded, spp=per, seed=k))
    # Clamp fireflies per pass.
    image[..., :3] = np.minimum(image[..., :3], 12.0)
    total = image if total is None else total + image
    if k == 0:
        print("one pass", round(time.time() - started, 1), "s, passes", passes, "of", per, "spp", flush=True)
hdr = (total / passes).astype(np.float32)
print("rendered in", round(time.time() - started, 1), "s")

# ---------- Turning the light into a picture ----------
light, albedo, normal = hdr[..., :3], np.clip(hdr[..., 3:6], 0, 1), np.clip(hdr[..., 6:9], -1, 1)
light = pyoidn.denoise(
    np.ascontiguousarray(light), hdr=True, albedo=np.ascontiguousarray(albedo), normal=np.ascontiguousarray(normal)
)
x = light * (1.2 if WALL else 1.15)
# Glow around the lights.
small = cv2.resize(np.maximum(x - 0.9, 0), (W // 4, H // 4), interpolation=cv2.INTER_AREA)
glow = cv2.GaussianBlur(small, (0, 0), W / 4 * 0.012) * 0.5 + cv2.GaussianBlur(small, (0, 0), W / 4 * 0.05) * 0.35
x = x + cv2.resize(glow, (W, H), interpolation=cv2.INTER_LINEAR) * 0.42
# A film-like curve (the ACES fit), then cooler shadows.
x = np.clip((x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14), 0, 1) ** (1 / 2.2)
x = x + (1 - x.mean(axis=2, keepdims=True)) ** 3 * np.array([-0.006, 0.004, 0.02])
# Darker corners and a little grain.
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
corner = np.sqrt(((xx - W / 2) / (W * 0.72)) ** 2 + ((yy - H / 2) / (H * 0.72)) ** 2)
x = x * (1 - 0.3 * np.clip(corner - 0.35, 0, 1) ** 1.6)[..., None]
grain = cv2.GaussianBlur(np.random.default_rng(3).normal(0, 1, (H, W)).astype(np.float32), (0, 0), 0.7)
x = np.clip(x + grain[..., None] * 0.012, 0, 1)
cv2.imwrite(args.out, (x[..., ::-1] * 255 + 0.5).astype(np.uint8))
print("saved", args.out)
