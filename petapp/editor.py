import math
import threading
import time
import tkinter as tk

from PIL import Image, ImageDraw, ImageOps

from .config import MAX_LINE, MAX_LINES, MAX_NAME
from .custom import BAD_IMAGE, SPEECH, VOICES, WORD, clean_lines, clean_name, name_problem, read_design, read_source, save_character
from .log import log_error
from .rig import FRAMES, PARTS, SIZE, Rig, cutout, guess_width, is_transparent
from .ui import Button, Chips, Drawn, Field, Form, Slider, Writer, rounded
from .util import clamp

TINT, PICKED = (70, 130, 240, 90), (255, 120, 40, 130)
MOVES = {"Idle": "idle", "Walk": "walk", "Jump": "action"}
TALKS = {"By itself": "facts", "When clicked": "clicked", "When petted": "petted"}
TALK_HELP = "Write one thing per line and I'll pick one at random. Leave the box empty to use the ready-made lines."
HELP = "Pick a part, then drag on the picture from where it joins the body to its tip. Skip any your character doesn't have."


class CharacterEditor(Form):
    def __init__(self, app, on_saved, picture=None, spec=None, name=""):
        design, source = {"name": clean_name(name), "voice": "silent", "joints": {}, "word": WORD}, None
        if spec:
            design = read_design(spec.home)
            name = design["name"]
            source = read_source(spec.home)
        super().__init__(app, f"Edit {name}" if spec else "Add your own character")
        self.on_saved, self.picture, self.spec, self.joints, self.source = on_saved, picture, spec, design["joints"], source
        self.speech = {kind: "\n".join(design.get(kind) or lines) for kind, lines in SPEECH.items()}
        self.rig, self.busy, self._job, self._start = None, False, None, None
        kit = self.kit
        self.view, self.mini = kit.px(400), kit.px(196)
        self.cards = {side: rounded(side, side, kit.px(14), kit.theme.card) for side in (self.view, self.mini)}
        self.name_var, self.part_var = tk.StringVar(value=design["name"]), tk.StringVar(value="arm1")
        self.voice_var, self.move_var = tk.StringVar(value=design["voice"]), tk.StringVar(value="walk")
        self.word_var, self.talk_var = tk.StringVar(value=design["word"]), tk.StringVar(value="facts")
        self.tolerance, self.width_var = tk.DoubleVar(value=40), tk.DoubleVar(value=12)
        self._build()
        self._pick_part()
        if self.source is None:
            self._cut()
        else:
            self._rebuild()
        area = app.work_area_at(app.pet.cx, app.pet.cy)
        self.present((area.left + area.right) / 2, (area.top + area.bottom) / 2)
        self._play()

    def _build(self):
        kit, px, wide = self.kit, self.kit.px, 300
        left, right, talk = (kit.frame(self.body) for _ in range(3))
        left.pack(side="left", anchor="n")
        for column in (talk, right):
            column.pack(side="left", anchor="n", fill="y", padx=(px(22), 0))

        def add(parent, widget, title=None, gap=14):
            if title:
                kit.label(parent, title, size=12, bold=True).pack(anchor="w", pady=(0, px(5)))
            widget.pack(anchor="w", pady=(0, px(gap)))
            return widget

        self.canvas = add(left, Drawn(left, kit, cursor="crosshair"))
        for event, handler in (("<ButtonPress-1>", self._press), ("<B1-Motion>", self._drag), ("<ButtonRelease-1>", self._release)):
            self.canvas.bind(event, handler)
        add(left, Chips(left, kit, {label: key for key, label in PARTS.items()}, self.part_var, 400, command=self._pick_part), "Moving parts (optional)", 6)
        add(left, kit.label(left, HELP, size=12, muted=True, wrap=400), gap=10)
        line = kit.frame(left)
        line.pack(fill="x")
        kit.label(line, "Thickness", size=12, bold=True).pack(side="left")
        Slider(line, kit, self.width_var, 4, 100, 200, self._set_width).pack(side="left", padx=px(12))
        Button(line, kit, "Clear part", self._clear).pack(side="right")

        add(talk, Field(talk, kit, self.name_var, wide), "Name")
        add(talk, Field(talk, kit, self.word_var, wide), "Greeting")
        add(talk, Chips(talk, kit, TALKS, self.talk_var, wide, command=self._pick_talk), "Things it says", 8)
        self.lines = Writer(talk, kit, MAX_LINES * (MAX_LINE + 1), self._talk, kit.theme.field, padx=px(11), pady=px(9), spacing3=px(5))
        self.lines.pack(fill="both", expand=True)
        add(talk, kit.label(talk, TALK_HELP, size=12, muted=True, wrap=wide), gap=0).pack_configure(pady=(px(8), 0))
        self._pick_talk()

        add(right, Chips(right, kit, VOICES, self.voice_var, wide, columns=3), "Sounds like")
        if self.picture and not is_transparent(self.picture):
            add(right, Slider(right, kit, self.tolerance, 0, 150, wide, lambda: self._later(self._cut)), "Remove background")
        add(right, Button(right, kit, "Flip it to face right", self._flip, width=wide))
        add(right, Chips(right, kit, MOVES, self.move_var, wide), "Preview", 8)
        self.preview = Drawn(right, kit)
        self.preview.pack(pady=(0, px(6)))
        self.status = add(right, kit.label(right, size=12, wrap=wide), gap=4)
        buttons = kit.frame(right)
        buttons.pack(side="bottom", anchor="e")
        Button(buttons, kit, "Cancel", self.close).pack(side="left", padx=(0, px(8)))
        self.save_button = Button(buttons, kit, "Bring it to life!", self.save, primary=True)
        self.save_button.pack(side="left")

    def close(self):
        if not self.busy:
            super().close()

    def _say(self, text, error=True):
        self.notice(self.status, text, error)

    def _show(self, widget, image, side):
        widget.paint(Image.alpha_composite(self.cards[side], image.resize((side, side), Image.BICUBIC)))

    def _later(self, fn):
        if self._job:
            self.app.root.after_cancel(self._job)

        def run():
            self._job = None
            fn()
        self._job = self.after(150, run)

    def _cut(self):
        try:
            self.source = cutout(self.picture, int(self.tolerance.get()))
            self._say("")
        except ValueError as e:
            self.source = self.rig = None
            self._say(str(e))
        self._rebuild()

    def _rebuild(self):
        self.rig = Rig(self.source, self.joints) if self.source else None
        self._draw()

    def _draw(self):
        image = self.source or Image.new("RGBA", (SIZE, SIZE))
        overlay = Image.new("RGBA", (SIZE, SIZE))
        d = ImageDraw.Draw(overlay)
        for part, (x0, y0, x1, y1, width) in self.joints.items():
            nx, ny = y1 - y0, x0 - x1
            length = math.hypot(nx, ny) or 1
            nx, ny, color = nx / length * width, ny / length * width, PICKED if part == self.part_var.get() else TINT
            d.polygon([(x0 + nx, y0 + ny), (x1 + nx, y1 + ny), (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)], fill=color)
            d.line((x0, y0, x1, y1), fill=color[:3] + (255,), width=2)
            d.ellipse((x0 - 4, y0 - 4, x0 + 4, y0 + 4), fill=(255, 255, 255, 255), outline=color[:3] + (255,), width=2)
        self._show(self.canvas, Image.alpha_composite(image, overlay), self.view)

    def _play(self):
        if self.rig and not self.busy:
            state = self.move_var.get()
            frame = self.rig.frame(state, time.time() / (FRAMES[state] * 0.08) % 1)
            self._show(self.preview, frame, self.mini)
        self.after(60, self._play)

    def _point(self, e):
        return [clamp(v * SIZE / self.view, 0, SIZE) for v in (e.x, e.y)]

    def _press(self, e):
        self._start = self._point(e) if self.source and not self.busy else None

    def _drag(self, e):
        if self._start:
            self.joints[self.part_var.get()] = [*self._start, *self._point(e), 4]
            self._draw()

    def _release(self, e):
        start, self._start = self._start, None
        if not start:
            return
        part, end = self.part_var.get(), self._point(e)
        if math.dist(start, end) < 6:
            self.joints.pop(part, None)
            self._say("Drag from the joint to the tip, not just a click.")
        else:
            self.joints[part] = [*start, *end, guess_width(self.source, part, *start, *end)]
            self._say("")
        self._pick_part()
        self._rebuild()

    def _talk(self, text):
        self.speech[self.talk_var.get()] = text

    def _pick_talk(self):
        self.lines.load(self.speech[self.talk_var.get()])

    def _speech_problem(self, speech):
        for label, kind in TALKS.items():
            if len(speech[kind]) > MAX_LINES:
                return f"{label}: please keep it to {MAX_LINES} lines."
            if any(len(line) > MAX_LINE for line in speech[kind]):
                return f"{label}: please keep each line under {MAX_LINE} characters."
        return ""

    def _pick_part(self):
        joint = self.joints.get(self.part_var.get())
        if joint:
            self.width_var.set(joint[4])
        self._draw()

    def _set_width(self):
        joint = self.joints.get(self.part_var.get())
        if joint and not self.busy:
            joint[4] = self.width_var.get()
            self._draw()
            self._later(self._rebuild)

    def _clear(self):
        if not self.busy and self.joints.pop(self.part_var.get(), None):
            self._rebuild()

    def _flip(self):
        if self.busy or not self.source:
            return
        self.picture = ImageOps.mirror(self.picture) if self.picture else None
        self.source = ImageOps.mirror(self.source)
        self.joints = {part: [SIZE - x0, y0, SIZE - x1, y1, w] for part, (x0, y0, x1, y1, w) in self.joints.items()}
        self._rebuild()

    def save(self):
        if self.busy:
            return
        self._talk(self.lines.value())
        name = clean_name(self.name_var.get())
        speech = {kind: [line.strip() for line in text.splitlines() if line.strip()] for kind, text in self.speech.items()}
        problem = name_problem(name, self.spec.name if self.spec else None) or ("" if self.source else "There is no picture to save.") or self._speech_problem(speech)
        if problem:
            return self._say(problem)
        self.busy = True
        self.save_button.enable(False)
        self._say("Drawing all the moves, a few seconds...", error=False)
        joints = {part: [round(v, 1) for v in joint] for part, joint in self.joints.items()}
        design = {"name": name, "voice": self.voice_var.get(), "joints": joints, "word": clean_name(self.word_var.get()),
                  **{kind: clean_lines(lines) for kind, lines in speech.items()}}
        args = (self.source, design, self.spec.home if self.spec else None)
        threading.Thread(target=self._work, args=args, daemon=True).start()

    def _work(self, *args):
        try:
            self.app.results.put((self._done, save_character(*args)))
        except BAD_IMAGE as e:
            log_error(f"Could not save the character: {e!r}")
            self.app.results.put((self._failed, None))

    def _failed(self, _):
        self.busy = False
        self.save_button.enable(True)
        self._say("Saving failed. The error log has the details.")

    def _done(self, spec):
        self.busy = False
        self.close()
        self.on_saved(spec, self.spec)


def clean_stem(path):
    return clean_name(path.stem.replace("_", " ").replace("-", " ").title())[:MAX_NAME]
