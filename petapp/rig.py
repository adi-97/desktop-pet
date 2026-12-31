import math
import statistics

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

from .util import clamp, sign

SIZE, GROUND, FIT_W, FIT_H, WORK_SIDE = 256, 250, 180, 188, 480
FRAMES = {"idle": 24, "walk": 16, "action": 12}
PARTS = {"arm1": "Arm 1", "arm2": "Arm 2", "leg1": "Leg 1", "leg2": "Leg 2", "head": "Head", "tail": "Tail"}
DRAW_ORDER = ("tail", "leg1", "leg2", "body", "head", "arm1", "arm2")
TAU, RAISED = math.tau, 150


def is_transparent(image):
    return sum(image.getchannel("A").histogram()[:16]) > image.width * image.height * 0.02


def remove_background(image, tolerance):
    rgb, (w, h) = image.convert("RGB"), image.size
    edges = [rgb.getpixel(p) for x in range(w) for p in ((x, 0), (x, h - 1))]
    edges += [rgb.getpixel(p) for y in range(h) for p in ((0, y), (w - 1, y))]
    color = tuple(int(statistics.median(channel)) for channel in zip(*edges))
    r, g, b = ImageChops.difference(rgb, Image.new("RGB", rgb.size, color)).split()
    near = ImageChops.lighter(ImageChops.lighter(r, g), b).point(lambda v: 255 if v <= tolerance else 0)
    near = ImageOps.expand(near, 1, 255)
    ImageDraw.floodfill(near, (0, 0), 128)
    keep = near.point(lambda v: 0 if v == 128 else 255).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(0.7))
    out = image.copy()
    out.putalpha(ImageChops.multiply(image.getchannel("A"), keep.crop((1, 1, w + 1, h + 1))))
    return out


def cutout(image, tolerance):
    if tolerance and not is_transparent(image):
        image = remove_background(image, tolerance)
    solid = image.getchannel("A").point(lambda v: 255 if v > 20 else 0)
    box = solid.getbbox()
    if not box or solid.histogram()[255] < image.width * image.height * 0.005:
        raise ValueError("Nothing is left of the picture. Try a lower background setting.")
    image = image.crop(box)
    factor = min(FIT_W / image.width, FIT_H / image.height)
    image = image.resize((max(1, round(image.width * factor)), max(1, round(image.height * factor))), Image.LANCZOS)
    canvas = Image.new("RGBA", (SIZE, SIZE))
    canvas.paste(image, ((SIZE - image.width) // 2, GROUND - image.height))
    return canvas


def guess_width(image, part, x0, y0, x1, y1):
    alpha, length = image.getchannel("A"), max(1.0, math.hypot(x1 - x0, y1 - y0))
    nx, ny, spans = -(y1 - y0) / length, (x1 - x0) / length, []
    for i in range(3, 10):
        px, py, sides = x0 + (x1 - x0) * i / 10, y0 + (y1 - y0) * i / 10, []
        for direction in (-1, 1):
            d = 0
            while d < SIZE // 2:
                qx, qy = int(px + nx * d * direction), int(py + ny * d * direction)
                if not (0 <= qx < SIZE and 0 <= qy < SIZE) or alpha.getpixel((qx, qy)) < 100:
                    break
                d += 1
            sides.append(d)
        spans.append(max(sides) if part == "head" else min(sides))
    return clamp(max(spans) + 3 if part == "head" else statistics.median(spans) * 1.2 + 3, 5, 100)


def multiply(m, n):
    a, b, c, d, e, f = m
    g, h, i, j, k, l = n
    return a * g + b * j, a * h + b * k, a * i + b * l + c, d * g + e * j, d * h + e * k, d * i + e * l + f


def inverse(m):
    a, b, c, d, e, f = m
    det = a * e - b * d
    return e / det, -b / det, (b * f - c * e) / det, -d / det, a / det, (c * d - a * f) / det


def about(x, y, degrees=0.0, sx=1.0, sy=1.0):
    cos, sin = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    a, b, d, e = cos * sx, -sin * sy, sin * sx, cos * sy
    return a, b, x - a * x - b * y, d, e, y - d * x - e * y


def extremes(layer):
    pixels, points = layer.getchannel("A").point(lambda v: 255 if v > 40 else 0), []
    data = pixels.tobytes()
    for y in range(SIZE):
        row = data[y * SIZE:(y + 1) * SIZE]
        if 255 in row:
            points += [(row.index(255), y), (row.rindex(255), y)]
    angles = [TAU * i / 32 for i in range(32)]
    return {max(points, key=lambda p: p[0] * math.cos(a) + p[1] * math.sin(a)) for a in angles} if points else set()


def masked(image, mask):
    out = image.copy()
    out.putalpha(ImageChops.multiply(image.getchannel("A"), mask))
    return out


def repeat(image, make_filter, times):
    for _ in range(times):
        image = image.filter(make_filter(9))
    return image


def reach_of_limb(pixels, joint):
    x0, y0, x1, y1, width = joint
    length = max(1.0, math.hypot(x1 - x0, y1 - y0))
    ux, uy, allowed, steps = (x1 - x0) / length, (y1 - y0) / length, bytearray(SIZE * SIZE), int(width * 2) + 1
    rays = [(x0 + ux * i / 2, y0 + uy * i / 2, uy * s, -ux * s) for i in range(int(length * 2) + 1) for s in (-1, 1)]
    fan, heading = max(8, int(width * 7)), math.atan2(uy, ux)
    rays += [(x1, y1, math.cos(heading + math.pi * (i / fan - 0.5)), math.sin(heading + math.pi * (i / fan - 0.5)))
             for i in range(fan + 1)]
    for px, py, nx, ny in rays:
        trail, stop, base, darkest = [], None, None, 999
        for step in range(steps):
            x, y = int(px + nx * step / 2), int(py + ny * step / 2)
            i = y * SIZE + x
            if not (0 <= x < SIZE and 0 <= y < SIZE) or pixels[i * 4 + 3] < 30:
                stop = None
                break
            color = pixels[i * 4:i * 4 + 3]
            base, light = base or color, sum(color)
            crossed = darkest < 240 and light > darkest + 150
            changed = light > 240 and light > sum(base) * 0.6 and sum(abs(a - b) for a, b in zip(color, base)) > 90
            if stop is None and step > 2 and (crossed or changed):
                stop = len(trail)
            darkest = min(darkest, light)
            trail.append(i)
        for i in trail[:stop]:
            allowed[i] = 1
    return allowed


def segment(image, joints):
    alpha, limbs, pixels = image.getchannel("A").tobytes(), [], image.tobytes()
    for name, (x0, y0, x1, y1, width) in joints.items():
        length = max(1.0, math.hypot(x1 - x0, y1 - y0))
        limbs.append((name, x0, y0, (x1 - x0) / length, (y1 - y0) / length, length, width,
                      None if name == "head" else reach_of_limb(pixels, (x0, y0, x1, y1, width))))
    masks, rest = {name: bytearray(SIZE * SIZE) for name in joints}, bytearray(SIZE * SIZE)
    for i, a in enumerate(alpha):
        if not a:
            continue
        y, x = divmod(i, SIZE)
        best, owner, weight = 1.0, None, 0.0
        for name, x0, y0, ux, uy, length, width, allowed in limbs:
            if allowed and not allowed[i]:
                continue
            along = (x - x0) * ux + (y - y0) * uy
            if along <= -0.5:
                continue
            side = abs((x - x0) * uy - (y - y0) * ux)
            distance = side if along <= length else math.hypot(side, along - length)
            if distance / width < best:
                best, owner, weight = distance / width, name, clamp(min(width - distance, along + 0.5), 0.0, 1.0)
        if owner:
            masks[owner][i] = round(255 * weight)
        rest[i] = 255 - round(255 * weight)
    return masks, rest, alpha


def adopt_scraps(masks, rest, alpha):
    seen, pieces = bytearray(SIZE * SIZE), []
    for start in range(SIZE * SIZE):
        if seen[start] or rest[start] < 128 or alpha[start] < 40:
            continue
        seen[start], piece, touching = 1, [start], {}
        for i in piece:
            x = i % SIZE
            for j in ((i - 1) if x else -1, (i + 1) if x < SIZE - 1 else -1, i - SIZE, i + SIZE):
                if not 0 <= j < SIZE * SIZE or alpha[j] < 40:
                    continue
                if rest[j] >= 128:
                    if not seen[j]:
                        seen[j] = 1
                        piece.append(j)
                    continue
                for name, mask in masks.items():
                    if mask[j] >= 128:
                        touching[name] = touching.get(name, 0) + 1
        pieces.append((piece, touching))
    pieces.sort(key=lambda p: len(p[0]))
    for piece, touching in pieces[:-1]:
        if touching:
            mask = masks[max(touching, key=touching.get)]
            for i in piece:
                mask[i], rest[i] = 255, 0


def tidy(mask, alpha):
    faint = alpha.point(lambda v: 255 if v < 40 else 0)
    strong = ImageChops.multiply(mask, ImageChops.invert(faint))
    return ImageChops.lighter(strong, ImageChops.multiply(strong.filter(ImageFilter.MaxFilter(3)), faint))


def patch_body(image, body, limbs, reach):
    times = math.ceil(reach / 4) + 1
    solid = ImageOps.expand(body.getchannel("A").point(lambda v: 255 if v > 128 else 0), 64, 0)
    closed = repeat(repeat(solid, ImageFilter.MaxFilter, times), ImageFilter.MinFilter, times).crop((64, 64, 64 + SIZE, 64 + SIZE))
    core = body.copy()
    core.putalpha(body.getchannel("A").filter(ImageFilter.MinFilter(5)))
    fill = Image.new("RGBA", body.size)
    for radius in (24, 10, 4):
        blur = core.convert("RGBa").filter(ImageFilter.GaussianBlur(radius)).convert("RGBA")
        blur.putalpha(blur.getchannel("A").point(lambda v: min(255, v * 8)))
        fill = Image.alpha_composite(fill, blur)
    hole = ImageChops.multiply(ImageChops.multiply(closed, limbs.point(lambda v: 255 if v else 0)), image.getchannel("A"))
    return Image.alpha_composite(masked(fill, hole), body)


def leap(t, height):
    if t < 0.2:
        dip = math.sin(t / 0.2 * math.pi)
        return {"lift": 0, "sy": 1 - 0.14 * dip, "sx": 1 + 0.08 * dip}
    if t > 0.8:
        dip = math.sin((t - 0.8) / 0.2 * math.pi)
        return {"lift": 0, "sy": 1 - 0.12 * dip, "sx": 1 + 0.08 * dip}
    air = math.sin((t - 0.2) / 0.6 * math.pi)
    return {"lift": height * air, "sy": 1 + 0.05 * air, "sx": 1 - 0.04 * air, "arms": (air, air), "legs": (14 * air, -14 * air)}


def idle(t, rig):
    s = math.sin(TAU * t)
    return {"sy": 1 + 0.018 * s, "sx": 1 - 0.008 * s, "rot": 0 if rig.parts else 1.5 * s, "out": (4 + 4 * s,) * 2,
            "head": 3 * math.sin(TAU * t + 1), "tail": 12 * math.sin(2 * TAU * t)}


def walk(t, rig):
    s, c = math.sin(TAU * t), math.cos(TAU * t)
    pose = {"swing": (-24 * s, 24 * s), "head": -3 * s, "tail": 14 * s}
    if rig.has("leg"):
        return {**pose, "rot": 2 + 2 * s, "lift": 3 * abs(c), "legs": (28 * s, -28 * s),
                "tuck": (0.12 * max(0.0, c), 0.12 * max(0.0, -c))}
    return {**pose, "rot": 7 * s, "lift": 11 * abs(s), "sy": 1 - 0.06 * (1 - abs(s)), "sx": 1 + 0.04 * (1 - abs(s))}


def action(t, rig):
    return leap(t, 34)


POSES = {f.__name__: f for f in (idle, walk, action)}


class Layer:
    def __init__(self, image):
        self.box = image.getchannel("A").getbbox() or (0, 0, 1, 1)
        self.image, self.points = image.crop(self.box).convert("RGBa"), extremes(image)

    def draw(self, out, m):
        l, t, r, b = self.box
        xs, ys = zip(*((m[0] * x + m[1] * y + m[2], m[3] * x + m[4] * y + m[5]) for x in (l, r) for y in (t, b)))
        x0, y0 = max(0, math.floor(min(xs)) - 1), max(0, math.floor(min(ys)) - 1)
        x1, y1 = min(SIZE, math.ceil(max(xs)) + 1), min(SIZE, math.ceil(max(ys)) + 1)
        if x1 > x0 and y1 > y0:
            back = multiply((1, 0, -l, 0, 1, -t), multiply(inverse(m), (1, 0, x0, 0, 1, y0)))
            out.alpha_composite(self.image.transform((x1 - x0, y1 - y0), Image.AFFINE, back, Image.BICUBIC).convert("RGBA"), (x0, y0))


class Part(Layer):
    def __init__(self, image, joint, center):
        super().__init__(image)
        x0, y0, x1, y1, _ = joint
        self.x, self.y = x0, y0
        self.angle, self.side = math.degrees(math.atan2(x1 - x0, y1 - y0)), sign(x1 - center) or 1

    def matrix(self, name, pose):
        kind, i = name.rstrip("12"), int(name.endswith("2"))
        if kind == "arm":
            raised, out, swing = (pose.get(k, (0, 0))[i] for k in ("arms", "out", "swing"))
            return about(self.x, self.y, -(raised * (self.side * RAISED - self.angle) + self.side * out + swing))
        if kind == "leg":
            size = 1 - pose.get("tuck", (0, 0))[i]
            return about(self.x, self.y, -pose.get("legs", (0, 0))[i], size, size)
        return about(self.x, self.y, pose.get(kind, 0))


class Rig:
    def __init__(self, image, joints=None):
        joints = joints or {}
        left, top, right, bottom = image.getchannel("A").getbbox()
        self.cx = (left + right) / 2
        self.steady, self.parts, self.body = clamp(1.5 - (right - left) / (bottom - top) * 0.6, 0.35, 1.0), {}, None
        if joints:
            masks, rest, alpha = segment(image, joints)
            adopt_scraps(masks, rest, alpha)
            solid, limbs = image.getchannel("A"), Image.new("L", image.size)
            keep = tidy(Image.frombytes("L", image.size, bytes(rest)), solid)
            draw = ImageDraw.Draw(keep)
            for name, joint in joints.items():
                mask = tidy(Image.frombytes("L", image.size, bytes(masks[name])), solid)
                limbs = ImageChops.lighter(limbs, mask)
                self.parts[name] = Part(masked(image, mask), joint, self.cx)
                r = joint[4] * (0.5 if name == "head" else 0.9)
                draw.ellipse((joint[0] - r, joint[1] - r, joint[0] + r, joint[1] + r), fill=255)
            reach = max([j[4] for n, j in joints.items() if n != "head"] or [8])
            image = patch_body(image, masked(image, keep), limbs, min(reach, 30))
        self.body = Layer(image)

    def has(self, kind):
        return any(name.startswith(kind) for name in self.parts)

    def frame(self, state, t):
        pose = POSES[state](t, self)
        whole = about(self.cx, GROUND, pose.get("rot", 0) * self.steady, pose.get("sx", 1), pose.get("sy", 1))
        layers, spots = [], []
        for name in DRAW_ORDER:
            part = self.parts.get(name)
            if part or name == "body":
                m = multiply(whole, part.matrix(name, pose)) if part else whole
                layers.append((part or self.body, m))
                spots += [(m[0] * x + m[1] * y + m[2], m[3] * x + m[4] * y + m[5]) for x, y in layers[-1][0].points]
        xs, ys = zip(*spots)
        dx = max(0, 3 - min(xs)) or min(0, SIZE - 3 - max(xs))
        dy = GROUND - 1 - max(ys) - pose.get("lift", 0)
        dy = min(GROUND - 1 - max(ys), max(dy, 3 - min(ys)))
        out = self._shadow((min(xs) + max(xs)) / 2 + dx, max(xs) - min(xs), GROUND - 1 - max(ys) - dy)
        for layer, m in layers:
            layer.draw(out, (m[0], m[1], m[2] + dx, m[3], m[4], m[5] + dy))
        return out

    @staticmethod
    def _shadow(x, width, height):
        out, mask = Image.new("RGBA", (SIZE, SIZE), (20, 22, 30, 0)), Image.new("L", (SIZE, SIZE))
        r = width * 0.38 * (1 - min(height, 80) / 160)
        ImageDraw.Draw(mask).ellipse((x - r, GROUND - 6, x + r, GROUND + 3), fill=36)
        out.putalpha(mask.filter(ImageFilter.GaussianBlur(2)))
        return out

    def frames(self, state):
        count = FRAMES[state]
        return [self.frame(state, i / count) for i in range(count)]
