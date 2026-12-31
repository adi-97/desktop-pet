import io
import tkinter as tk
from tkinter import font as tkfont
from typing import NamedTuple

from PIL import Image, ImageDraw

from .overlays import font
from .platforms import prefers_dark, style_window
from .util import clamp

K = 4


class Theme(NamedTuple):
    panel: tuple
    card: tuple
    field: tuple
    hover: tuple
    line: tuple
    text: tuple
    muted: tuple
    accent: tuple
    danger: tuple


LIGHT = Theme((250, 250, 252), (240, 241, 246), (234, 235, 241), (225, 227, 236), (224, 226, 233), (28, 29, 36), (103, 107, 122),
              (84, 92, 220), (200, 44, 58))
DARK = Theme((35, 36, 43), (45, 47, 56), (53, 55, 66), (66, 69, 82), (62, 64, 76), (240, 241, 246), (163, 167, 184),
             (98, 107, 232), (255, 118, 126))
ICONS = {
    "pet": (("dot", 5, 9, 2), ("dot", 9.5, 5.5, 2.1), ("dot", 14.5, 5.5, 2.1), ("dot", 19, 9, 2), ("dot", 12, 15, 4.6)),
    "bone": (("line", 8, 16, 16, 8), ("ring", 6, 15, 2.2), ("ring", 9, 18, 2.2), ("ring", 15, 6, 2.2), ("ring", 18, 9, 2.2)),
    "chart": (("line", 5, 19, 5, 12), ("line", 12, 19, 12, 5), ("line", 19, 19, 19, 9)),
    "star": (("line", 12, 3.5, 14.6, 9.2, 20.8, 9.9, 16.2, 14.1, 17.5, 20.2, 12, 17.1, 6.5, 20.2, 7.8, 14.1, 3.2, 9.9, 9.4, 9.2, 12, 3.5),),
    "bell": (("line", 4, 17, 6, 14.5, 6, 10, 8, 6, 12, 4.5, 16, 6, 18, 10, 18, 14.5, 20, 17, 4, 17), ("line", 10.5, 20, 13.5, 20)),
    "calendar": (("line", 4, 6, 20, 6, 20, 20, 4, 20, 4, 6), ("line", 4, 10.5, 20, 10.5), ("line", 8, 3.5, 8, 6), ("line", 16, 3.5, 16, 6)),
    "note": (("line", 4, 4, 20, 4, 20, 14, 14, 20, 4, 20, 4, 4), ("line", 20, 14, 14, 14, 14, 20), ("line", 8, 9, 16, 9)),
    "list": (("line", 9, 6, 20, 6), ("line", 9, 12, 20, 12), ("line", 9, 18, 20, 18), ("dot", 4.5, 6, 1.3), ("dot", 4.5, 12, 1.3),
             ("dot", 4.5, 18, 1.3)),
    "timer": (("ring", 12, 13, 7.5), ("line", 12, 13, 12, 8.5), ("line", 9.5, 2.5, 14.5, 2.5)),
    "settings": (("line", 4, 7, 20, 7), ("line", 4, 17, 20, 17), ("dot", 9, 7, 3), ("dot", 15, 17, 3)),
    "exit": (("line", 14, 4, 5, 4, 5, 20, 14, 20), ("line", 10, 12, 20, 12), ("line", 16, 8, 20, 12, 16, 16)),
    "plus": (("line", 12, 5, 12, 19), ("line", 5, 12, 19, 12)),
    "edit": (("line", 5, 19, 6, 15, 16, 5, 19, 8, 9, 18, 5, 19),),
    "trash": (("line", 4, 7, 20, 7), ("line", 6.5, 7, 7.5, 20, 16.5, 20, 17.5, 7), ("line", 9.5, 7, 9.5, 4, 14.5, 4, 14.5, 7)),
    "friend": (("ring", 8, 8, 3.2), ("ring", 16.5, 9, 2.6), ("line", 2.5, 19, 4, 15, 8, 14, 12, 15, 13.5, 19), ("line", 16, 14.5, 20, 15.5, 21.5, 19)),
    "check": (("line", 5, 12.5, 10, 17.5, 19, 7),),
    "next": (("line", 9.5, 6, 15.5, 12, 9.5, 18),),
    "back": (("line", 14.5, 6, 8.5, 12, 14.5, 18),),
}


def css(color):
    return "#%02x%02x%02x" % tuple(color[:3])


def rounded(w, h, r, fill):
    mask = Image.new("L", (w * K, h * K))
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w * K - 1, h * K - 1), radius=r * K, fill=255)
    out = Image.new("RGBA", (w, h), (*fill, 0))
    out.putalpha(mask.resize((w, h), Image.LANCZOS))
    return out


def icon(name, size, color):
    unit, mask = size * K / 24, Image.new("L", (size * K, size * K))
    d, pen = ImageDraw.Draw(mask), max(1, round(1.8 * size * K / 24))
    for kind, *values in ICONS[name]:
        points = [v * unit for v in values]
        if kind == "line":
            d.line(points, fill=255, width=pen, joint="curve")
            for x, y in (points[:2], points[-2:]):
                d.ellipse((x - pen / 2, y - pen / 2, x + pen / 2, y + pen / 2), fill=255)
        else:
            x, y, r = points
            d.ellipse((x - r, y - r, x + r, y + r), fill=255 if kind == "dot" else None, outline=255, width=pen)
    out = Image.new("RGBA", (size, size), (*color, 0))
    out.putalpha(mask.resize((size, size), Image.LANCZOS))
    return out


def switch(w, h, on, theme):
    out = rounded(w, h, h / 2, theme.accent if on else theme.hover)
    knob = h - 2 * max(2, h // 7)
    out.alpha_composite(rounded(knob, knob, knob / 2, (255, 255, 255) if on else theme.muted), (w - h + (h - knob) // 2 if on else (h - knob) // 2, (h - knob) // 2))
    return out


def ellipsis(text, fnt, width):
    if fnt.getlength(text) <= width:
        return text
    while text and fnt.getlength(text + "...") > width:
        text = text[:-1]
    return text.rstrip() + "..."


def photo(image, background=None):
    data = io.BytesIO()
    if background is None:
        image.save(data, "PNG")
        return tk.PhotoImage(data=data.getvalue(), format="PNG")
    flat = Image.new("RGBA", image.size, (*background, 255))
    Image.alpha_composite(flat, image).convert("RGB").save(data, "PPM")
    return tk.PhotoImage(data=data.getvalue(), format="PPM")


class Kit:
    def __init__(self, scale, theme=None):
        self.scale, self.theme = scale, theme or (DARK if prefers_dark() else LIGHT)

    def px(self, value):
        return max(1, round(value * self.scale))

    def font(self, size=13, bold=False):
        return font(self.px(size), bold)

    def tk_font(self, size=13, bold=False):
        return tkfont.nametofont("TkDefaultFont").actual("family"), -self.px(size), "bold" if bold else "normal"

    def writing(self, fill):
        theme = self.theme
        return {"font": self.tk_font(14), "relief": "flat", "borderwidth": 0, "highlightthickness": 0, "bg": css(fill), "fg": css(theme.text),
                "insertbackground": css(theme.text), "selectbackground": css(theme.accent), "selectforeground": "#ffffff"}

    def label(self, parent, text="", size=13, bold=False, muted=False, wrap=None):
        return tk.Label(parent, text=text, font=self.tk_font(size, bold), justify="left", anchor="w",
                        bg=css(self.theme.panel), fg=css(self.theme.muted if muted else self.theme.text),
                        wraplength=self.px(wrap) if wrap else 0)

    def frame(self, parent):
        return tk.Frame(parent, bg=css(self.theme.panel))


class Drawn(tk.Label):
    def __init__(self, parent, kit, **options):
        super().__init__(parent, borderwidth=0, highlightthickness=0, bg=css(kit.theme.panel), **options)
        self.kit = kit

    def paint(self, image):
        self._photo = photo(image, self.kit.theme.panel)
        self.configure(image=self._photo)

    def watch(self, variable, fn):
        trace = variable.trace_add("write", lambda *_: fn())
        self.bind("<Destroy>", lambda e: variable.trace_remove("write", trace), add="+")


class Button(Drawn):
    def __init__(self, parent, kit, text, command, primary=False, width=None):
        super().__init__(parent, kit, cursor="hand2", takefocus=1)
        self.text, self.command, self.primary, self.enabled, self.lit = text, command, primary, True, False
        self.size = (kit.px(width) if width else round(kit.font(13, primary).getlength(text)) + kit.px(32), kit.px(34))
        for event, lit in (("<Enter>", True), ("<Leave>", False), ("<FocusIn>", True), ("<FocusOut>", False)):
            self.bind(event, lambda e, lit=lit: self.light(lit))
        for event in ("<ButtonRelease-1>", "<Return>", "<space>"):
            self.bind(event, self.press)
        self.light(False)

    def light(self, lit):
        self.lit, theme = lit, self.kit.theme
        fill = theme.accent if self.primary and self.enabled else theme.hover if lit and self.enabled else theme.field
        if lit and self.primary and self.enabled:
            fill = tuple(max(0, v - 18) for v in fill)
        image = rounded(*self.size, self.kit.px(9), fill)
        ink = theme.muted if not self.enabled else (255, 255, 255) if self.primary else theme.text
        ImageDraw.Draw(image).text((self.size[0] / 2, self.size[1] / 2), self.text, font=self.kit.font(13, self.primary), fill=ink, anchor="mm")
        self.paint(image)

    def press(self, event):
        inside = event.type != tk.EventType.ButtonRelease or (0 <= event.x < self.size[0] and 0 <= event.y < self.size[1])
        if self.enabled and inside:
            self.command()
        return "break"

    def enable(self, enabled):
        self.enabled = enabled
        self.light(self.lit)


class Chips(Drawn):
    def __init__(self, parent, kit, options, variable, width, columns=None, command=None):
        super().__init__(parent, kit, cursor="hand2", takefocus=1)
        self.options, self.variable, self.command = list(options.items()), variable, command
        self.columns = columns or len(self.options)
        self.rows = -(-len(self.options) // self.columns)
        self.w, self.cell = kit.px(width), kit.px(32)
        self.bind("<ButtonRelease-1>", self._click)
        self.bind("<Left>", lambda e: self._move(-1))
        self.bind("<Right>", lambda e: self._move(1))
        self.watch(variable, self.draw)
        self.draw()

    def draw(self):
        kit, theme = self.kit, self.kit.theme
        image, d_font, gap = rounded(self.w, self.cell * self.rows, kit.px(9), theme.field), kit.font(12), kit.px(3)
        step, d = self.w / self.columns, ImageDraw.Draw(image)
        for i, (label, value) in enumerate(self.options):
            x, y, chosen = step * (i % self.columns), self.cell * (i // self.columns), value == self.variable.get()
            if chosen:
                image.alpha_composite(rounded(round(step) - 2 * gap, self.cell - 2 * gap, kit.px(7), theme.accent), (round(x) + gap, y + gap))
            d.text((x + step / 2, y + self.cell / 2), ellipsis(label, d_font, step - 2 * gap), font=d_font, anchor="mm",
                   fill=(255, 255, 255) if chosen else theme.text)
        self.paint(image)

    def _choose(self, index):
        self.variable.set(self.options[index][1])
        if self.command:
            self.command()

    def _click(self, event):
        index = int(event.y // self.cell) * self.columns + int(event.x // (self.w / self.columns))
        if 0 <= event.x < self.w and 0 <= event.y and index < len(self.options):
            self._choose(index)

    def _move(self, step):
        values = [value for _, value in self.options]
        current = values.index(self.variable.get()) if self.variable.get() in values else -step
        self._choose((current + step) % len(values))


class Slider(Drawn):
    def __init__(self, parent, kit, variable, low, high, width, command):
        super().__init__(parent, kit, cursor="hand2", takefocus=1)
        self.variable, self.low, self.high, self.w, self.command = variable, low, high, kit.px(width), command
        self.knob = kit.px(18)
        self.bind("<ButtonPress-1>", self._slide)
        self.bind("<B1-Motion>", self._slide)
        self.bind("<Left>", lambda e: self._set(variable.get() - (high - low) / 40))
        self.bind("<Right>", lambda e: self._set(variable.get() + (high - low) / 40))
        self.watch(variable, self.draw)
        self.draw()

    def draw(self):
        kit, theme, k = self.kit, self.kit.theme, self.knob
        part = clamp((self.variable.get() - self.low) / (self.high - self.low), 0, 1)
        x, h, bar = round(part * (self.w - k)), kit.px(24), kit.px(5)
        image = Image.new("RGBA", (self.w, h))
        image.alpha_composite(rounded(self.w, bar, bar / 2, theme.hover), (0, (h - bar) // 2))
        image.alpha_composite(rounded(x + k // 2 + 1, bar, bar / 2, theme.accent), (0, (h - bar) // 2))
        image.alpha_composite(rounded(k, k, k / 2, theme.accent), (x, (h - k) // 2))
        dot = k - 2 * kit.px(5)
        image.alpha_composite(rounded(dot, dot, dot / 2, (255, 255, 255)), (x + (k - dot) // 2, (h - dot) // 2))
        self.paint(image)

    def _set(self, value):
        self.variable.set(clamp(value, self.low, self.high))
        self.command()

    def _slide(self, event):
        self._set(self.low + (event.x - self.knob / 2) / (self.w - self.knob) * (self.high - self.low))


class Field(tk.Canvas):
    def __init__(self, parent, kit, variable, width):
        w, h, theme = kit.px(width), kit.px(36), kit.theme
        super().__init__(parent, width=w, height=h, bg=css(theme.panel), highlightthickness=0, borderwidth=0)
        base = rounded(w, h, kit.px(9), theme.field)
        ring, edge = rounded(w, h, kit.px(9), theme.accent), kit.px(2)
        ring.alpha_composite(rounded(w - 2 * edge, h - 2 * edge, kit.px(8), theme.field), (edge, edge))
        self.looks = {False: photo(base, theme.panel), True: photo(ring, theme.panel)}
        back = self.create_image(0, 0, image=self.looks[False], anchor="nw")
        self.entry = tk.Entry(self, textvariable=variable, **kit.writing(theme.field))
        self.create_window(kit.px(11), h / 2, window=self.entry, anchor="w", width=w - kit.px(22))
        for event, focused in (("<FocusIn>", True), ("<FocusOut>", False)):
            self.entry.bind(event, lambda e, f=focused: self.itemconfigure(back, image=self.looks[f]))


class Writer(tk.Text):
    def __init__(self, parent, kit, limit, on_change, fill, **options):
        super().__init__(parent, wrap="word", undo=True, width=1, height=1, **kit.writing(fill), **options)
        self.limit, self.on_change = limit, on_change
        self.bind("<<Modified>>", self._changed)

    def value(self):
        return self.get("1.0", "end-1c")

    def load(self, text):
        self.delete("1.0", "end")
        self.insert("1.0", text)
        self.edit_reset()
        self.edit_modified(False)

    def _changed(self, _):
        if not self.edit_modified():
            return
        text = self.value()
        if len(text) > self.limit:
            at = self.index("insert")
            self.delete("1.0", "end")
            self.insert("1.0", text[:self.limit])
            self.mark_set("insert", at)
        self.edit_modified(False)
        self.on_change(self.value())


class Form:
    def __init__(self, app, title, theme=None):
        self.app, self.kit, self.top = app, Kit(app.scale, theme), tk.Toplevel(app.root)
        top = self.top
        top.withdraw()
        top.title(title)
        top.configure(bg=css(self.kit.theme.panel))
        top.attributes("-topmost", True)
        top.resizable(False, False)
        top.protocol("WM_DELETE_WINDOW", self.close)
        top.bind("<Escape>", lambda e: self.close())
        self.body = self.kit.frame(top)
        self.body.pack(padx=self.kit.px(20), pady=self.kit.px(18))

    def present(self, x, y):
        top = self.top
        top.update_idletasks()
        w, h, area = top.winfo_reqwidth(), top.winfo_reqheight() + self.kit.px(40), self.app.work_area_at(x, y)
        top.geometry(f"+{int(max(area.left, min(x - w / 2, area.right - w)))}+{int(max(area.top, min(y - h / 2, area.bottom - h)))}")
        self.reveal()

    def reveal(self, focus=True):
        style_window(self.top, self.kit.theme.panel, self.kit.theme.text, self.kit.theme is DARK)
        self.top.deiconify()
        if focus:
            self.app.pet.bubble.hide()
            self.top.lift()
            self.top.focus_force()

    def after(self, ms, fn):
        return self.app.root.after(ms, lambda: self.exists() and fn())

    def exists(self):
        try:
            return bool(self.top.winfo_exists())
        except tk.TclError:
            return False

    def close(self):
        self.top.destroy()

    def notice(self, label, text, error=True):
        label.configure(text=text, fg=css(self.kit.theme.danger if error else self.kit.theme.muted))


class ReminderDialog(Form):
    def __init__(self, app, x, y, on_submit):
        super().__init__(app, "Set a reminder")
        self.on_submit, kit, body = on_submit, self.kit, self.body
        self.text_var, self.minutes_var = tk.StringVar(), tk.StringVar(value="10")
        kit.label(body, "What should I remind you to do?", bold=True).pack(anchor="w")
        text = Field(body, kit, self.text_var, 360)
        text.pack(pady=(kit.px(8), kit.px(16)))
        kit.label(body, "In how many minutes?", bold=True).pack(anchor="w")
        line = kit.frame(body)
        line.pack(fill="x", pady=(kit.px(8), 0))
        Field(line, kit, self.minutes_var, 72).pack(side="left")
        Chips(line, kit, {"5": "5", "10": "10", "15": "15", "30": "30", "60": "60"}, self.minutes_var, 278).pack(side="right")
        self.error = kit.label(body, size=12, wrap=360)
        self.error.pack(anchor="w", pady=(kit.px(8), 0))
        buttons = kit.frame(body)
        buttons.pack(anchor="e", pady=(kit.px(6), 0))
        Button(buttons, kit, "Cancel", self.close).pack(side="left", padx=(0, kit.px(8)))
        Button(buttons, kit, "Remind me", self.submit, primary=True).pack(side="left")
        self.top.bind("<Return>", lambda e: self.submit())
        self.present(x, y)
        text.entry.focus_set()

    def submit(self):
        text = self.text_var.get().strip()
        try:
            minutes = float(self.minutes_var.get().strip().replace(",", "."))
        except ValueError:
            minutes = -1
        if not text or not 0 < minutes <= 7 * 24 * 60:
            return self.notice(self.error, "Please type something for me to remember." if not text
                               else "Minutes must be a number between 0.1 and 10080.")
        self.close()
        self.on_submit(text, minutes)
