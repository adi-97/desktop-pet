import json
import shutil
import uuid

from PIL import Image, ImageOps, PngImagePlugin

from . import config
from .config import MAX_CHARACTERS, MAX_LINE, MAX_LINES, MAX_NAME, PETS, PetSpec
from .log import log_error
from .rig import FRAMES, PARTS, SIZE, WORK_SIDE, Rig
from .sprites import open_image
from .util import clamp, finite

IMPORT_FORMATS = ("PNG", "GIF", "JPEG", "WEBP")
MAX_IMPORT_SIDE, MAX_IMPORT_BYTES, MAX_DESIGN_BYTES = 6000, 25 * 1024 * 1024, 192 * 1024
VOICES = {**{spec.name: spec.folder for spec in PETS.values()}, "Silent": "silent"}
SPEECH = {"facts": ("You brought me to life!", "I used to be just a picture, you know.", "Click me and watch me jump!",
         "Being two-dimensional is great. I never have a bad side.", "Don't forget to blink!", "You're doing great today.",
         "I believe in you!", "Try tossing me! Drag fast and let go."),
          "clicked": (), "petted": ("Hehe, that tickles!", "Aww, thank you!", "*happy wiggle*")}
WORD = "Hey!"
BAD_IMAGE = (OSError, ValueError, SyntaxError, Image.DecompressionBombError)


def library():
    return config.DATA_DIR / "characters"


def load_picture(path):
    with open_image(path, IMPORT_FORMATS, MAX_IMPORT_SIDE, MAX_IMPORT_BYTES) as image:
        image = ImageOps.exif_transpose(image).convert("RGBA")
    image.thumbnail((WORK_SIDE, WORK_SIDE), Image.LANCZOS)
    return image


def clean_joints(data):
    joints = {}
    for part in PARTS:
        values = data.get(part) if isinstance(data, dict) else None
        numbers = [finite(v) for v in values] if isinstance(values, list) and len(values) == 5 else [None]
        if None not in numbers:
            joints[part] = [clamp(v, 0, SIZE) for v in numbers[:4]] + [clamp(numbers[4], 3, 100)]
    return joints


def clean_name(text, limit=MAX_NAME):
    return "".join(ch for ch in text if ch.isprintable()).strip()[:limit].strip()


def clean_lines(values):
    lines = [clean_name(v, MAX_LINE) for v in values if isinstance(v, str)] if isinstance(values, list) else []
    return [line for line in lines if line][:MAX_LINES]


def name_problem(name, current=None):
    if not name:
        return "Please give your character a name."
    if any(name.casefold() == key.casefold() for key in PETS if key != current):
        return f"There is already a pet called {name}."
    if current is None and sum(spec.home is not None for spec in PETS.values()) >= MAX_CHARACTERS:
        return f"You can keep up to {MAX_CHARACTERS} characters. Remove one first."
    return ""


def read_design(folder):
    path = folder / "character.json"
    if path.stat().st_size > MAX_DESIGN_BYTES:
        raise ValueError(f"{path} is unexpectedly large")
    data = json.loads(path.read_text("utf-8"))
    name = clean_name(data["name"]) if isinstance(data, dict) and isinstance(data.get("name"), str) else ""
    if not name:
        raise ValueError(f"{path} has no name")
    voice = data.get("voice") if data.get("voice") in VOICES.values() else "silent"
    word = clean_name(data["word"]) if isinstance(data.get("word"), str) else ""
    return {"name": name, "voice": voice, "joints": clean_joints(data.get("joints")), "word": word or WORD,
            **{kind: clean_lines(data.get(kind)) for kind in SPEECH}}


def read_source(folder):
    with open_image(folder / "source.png") as image:
        source = image.convert("RGBA")
    if source.size != (SIZE, SIZE) or not source.getchannel("A").getbbox():
        raise ValueError(f"{folder / 'source.png'} is not a character picture")
    return source


def make_spec(folder):
    design = read_design(folder)
    read_source(folder)
    with open_image(folder / "idle.png") as image:
        image.load()
    petted, facts, clicked = (tuple(design[kind]) or SPEECH[kind] for kind in ("petted", "facts", "clicked"))
    return PetSpec(design["name"], design["word"], None, None, petted, facts, None, 0, None,
                   home=folder, voice=design["voice"], clicked=clicked)


def load_characters():
    folders = sorted(p for p in library().iterdir() if p.is_dir()) if library().is_dir() else []
    for folder in folders:
        if folder.suffix:
            shutil.rmtree(folder, ignore_errors=True)
            continue
        try:
            spec = make_spec(folder)
            if not name_problem(spec.name):
                PETS[spec.name] = spec
        except BAD_IMAGE as e:
            log_error(f"Could not load the character in {folder}: {e!r}")


def save_character(source, design, folder=None):
    folder = folder or library() / uuid.uuid4().hex
    fresh, old = folder.with_suffix(".new"), folder.with_suffix(".old")
    for leftover in (fresh, old):
        shutil.rmtree(leftover, ignore_errors=True)
    fresh.mkdir(parents=True)
    source.save(fresh / "source.png")
    (fresh / "character.json").write_text(json.dumps(design), "utf-8")
    rig = Rig(source, design["joints"])
    for state, count in FRAMES.items():
        strip, info = Image.new("RGBA", (SIZE * count, SIZE)), PngImagePlugin.PngInfo()
        for i, frame in enumerate(rig.frames(state)):
            strip.paste(frame, (i * SIZE, 0))
        info.add_text("frames", str(count))
        strip.save(fresh / f"{state}.png", pnginfo=info)
    if folder.exists():
        folder.rename(old)
    fresh.rename(folder)
    shutil.rmtree(old, ignore_errors=True)
    return make_spec(folder)


def delete_character(spec):
    if spec.home and spec.home.parent == library():
        shutil.rmtree(spec.home, ignore_errors=True)
