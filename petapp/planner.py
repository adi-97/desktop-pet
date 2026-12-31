import calendar
import re
from datetime import date, datetime, timedelta

from PIL import ImageDraw

from .config import MAX_NOTE_TEXT, MAX_NOTES
from .ui import LIGHT, Button, Drawn, Form, Writer, css, icon, rounded
from .util import clamp, finite, fmt_clock

YEARS, AGENDA_ROWS = (1900, 2199), 5
NOTE_SIDE, NOTE_MIN = 250, 190
NOTE_COLORS = {"yellow": (255, 243, 176), "pink": (255, 216, 226), "green": (213, 242, 207), "blue": (207, 229, 252)}


def shade(color, part):
    return tuple(round(v * part) for v in color)


def note_theme(color):
    paper = NOTE_COLORS[color]
    return LIGHT._replace(panel=paper, field=shade(paper, 0.93), hover=shade(paper, 0.86), text=(44, 40, 34), muted=shade(paper, 0.4))


class Calendar(Form):
    def __init__(self, app, x, y):
        super().__init__(app, "Calendar")
        kit, px = self.kit, self.kit.px
        self.day, self.seen = date.today(), None
        self.cell, self.head, self.names = px(42), px(40), px(26)
        self.grid = Drawn(self.body, kit, cursor="hand2", takefocus=1)
        self.grid.pack()
        self.title = kit.label(self.body, bold=True)
        self.title.pack(anchor="w", pady=(px(10), px(4)))
        self.agenda = kit.label(self.body, size=12, muted=True, wrap=294)
        self.agenda.pack(anchor="w")
        buttons = kit.frame(self.body)
        buttons.pack(anchor="e", pady=(px(12), 0))
        Button(buttons, kit, "Today", lambda: self.pick(date.today())).pack(side="left", padx=(0, px(8)))
        Button(buttons, kit, "Set reminder...", app.open_reminder_dialog, primary=True).pack(side="left")
        self.grid.bind("<ButtonRelease-1>", self._click)
        for key, days in (("<Left>", -1), ("<Right>", 1), ("<Up>", -7), ("<Down>", 7)):
            self.grid.bind(key, lambda e, days=days: self.pick(self.day + timedelta(days=days)))
        for key, months in (("<Prior>", -1), ("<Next>", 1), ("<Button-4>", -1), ("<Button-5>", 1)):
            self.grid.bind(key, lambda e, months=months: self.turn(months))
        self.grid.bind("<MouseWheel>", lambda e: self.turn(-1 if e.delta > 0 else 1))
        self._watch()
        self.present(x, y)
        self.grid.focus_set()

    def pick(self, day):
        if YEARS[0] <= day.year <= YEARS[1]:
            self.day = day
            self.draw()

    def turn(self, months):
        year, month = divmod(self.day.year * 12 + self.day.month - 1 + months, 12)
        if YEARS[0] <= year <= YEARS[1]:
            self.pick(date(year, month + 1, min(self.day.day, calendar.monthrange(year, month + 1)[1])))

    def _watch(self):
        if self.exists():
            seen = (date.today(), [(r["due"], r["text"]) for r in self.app.reminders])
            if seen != self.seen:
                self.seen = seen
                self.draw()
            self.after(1000, self._watch)

    def _due(self):
        due = {}
        for r in sorted(self.app.reminders, key=lambda r: r["due"]):
            when = datetime.fromtimestamp(r["due"])
            due.setdefault(when.date(), []).append(f"{fmt_clock(when)}  {r['text']}")
        return due

    def draw(self):
        kit, theme, px, cell = self.kit, self.kit.theme, self.kit.px, self.cell
        self.weeks, due, today = calendar.Calendar().monthdatescalendar(self.day.year, self.day.month), self._due(), date.today()
        image = rounded(cell * 7, self.head + self.names + cell * 6, 0, theme.panel)
        d, side, disc = ImageDraw.Draw(image), px(20), px(34)
        d.text((px(4), self.head / 2), f"{self.day:%B} {self.day.year}", font=kit.font(17, True), fill=theme.text, anchor="lm")
        for column, name in ((5, "back"), (6, "next")):
            image.alpha_composite(icon(name, side, theme.text), (column * cell + (cell - side) // 2, (self.head - side) // 2))
        faint = tuple((a + b) // 2 for a, b in zip(theme.muted, theme.panel))
        for column, day in enumerate(self.weeks[0]):
            d.text(((column + 0.5) * cell, self.head + self.names / 2), f"{day:%a}", font=kit.font(11), fill=theme.muted, anchor="mm")
        for row, week in enumerate(self.weeks):
            for column, day in enumerate(week):
                x, y = column * cell, self.head + self.names + row * cell
                if day in (today, self.day):
                    image.alpha_composite(rounded(disc, disc, disc / 2, theme.accent if day == today else theme.hover),
                                          (x + (cell - disc) // 2, y + (cell - disc) // 2))
                ink = (255, 255, 255) if day == today else theme.text if day.month == self.day.month else faint
                d.text((x + cell / 2, y + cell / 2), str(day.day), font=kit.font(13, day == today), fill=ink, anchor="mm")
                if day in due:
                    r, cy = px(2), y + cell / 2 + px(11)
                    d.ellipse((x + cell / 2 - r, cy - r, x + cell / 2 + r, cy + r), fill=ink if day == today else theme.accent)
        self.grid.paint(image)
        plans = due.get(self.day, [])
        more = [f"and {len(plans) - AGENDA_ROWS} more"] if len(plans) > AGENDA_ROWS else []
        self.title.configure(text=f"{self.day:%A}, {self.day.day} {self.day:%B}")
        self.agenda.configure(text="\n".join(plans[:AGENDA_ROWS] + more) or "No reminders on this day.")

    def _click(self, e):
        column, y = int(e.x // self.cell), e.y - self.head - self.names
        if not 0 <= column < 7:
            return
        if 0 <= e.y < self.head and column >= 5:
            self.turn(-1 if column == 5 else 1)
        elif 0 <= y < len(self.weeks) * self.cell:
            self.pick(self.weeks[int(y // self.cell)][column])


class NoteWindow(Form):
    def __init__(self, notes, note, focus):
        super().__init__(notes.app, note_title(note), note_theme(note["color"]))
        self.notes, self.note, self._job = notes, note, None
        top, px = self.top, self.kit.px
        top.attributes("-topmost", False)
        top.resizable(True, True)
        top.minsize(px(NOTE_MIN), px(NOTE_MIN))
        top.unbind("<Escape>")
        self.body.pack(fill="both", expand=True, padx=px(14), pady=px(12))
        self._build()
        area = self.app.work_area_at(note["x"], note["y"])
        w, h = (int(clamp(note[k], px(NOTE_MIN), max(px(NOTE_MIN), span))) for k, span in
                (("w", area.right - area.left), ("h", area.bottom - area.top - px(40))))
        x = int(clamp(note["x"], area.left, max(area.left, area.right - w)))
        y = int(clamp(note["y"], area.top, max(area.top, area.bottom - h - px(40))))
        top.geometry(f"{w}x{h}+{x}+{y}")
        top.update_idletasks()
        self.reveal(focus)
        if focus:
            self.text.focus_set()

    def _build(self):
        self.sure, kit, px = False, self.kit, self.kit.px
        for child in self.body.winfo_children():
            child.destroy()
        bar = kit.frame(self.body)
        bar.pack(side="bottom", fill="x", pady=(px(8), 0))
        for name, color in NOTE_COLORS.items():
            side, ring = px(22), px(2)
            dot = rounded(side, side, side / 2, kit.theme.text if name == self.note["color"] else shade(color, 0.75))
            dot.alpha_composite(rounded(side - 2 * ring, side - 2 * ring, side / 2 - ring, color), (ring, ring))
            swatch = Drawn(bar, kit, cursor="hand2")
            swatch.paint(dot)
            swatch.pack(side="left", padx=(0, px(5)))
            swatch.bind("<ButtonRelease-1>", lambda e, name=name: self.recolor(name))
        self.delete_button = Button(bar, kit, "Delete", self.delete, width=70)
        self.delete_button.pack(side="right")
        self.text = Writer(self.body, kit, MAX_NOTE_TEXT, self._changed, kit.theme.panel)
        self.text.load(self.note["text"])
        self.text.pack(fill="both", expand=True)

    def _changed(self, text):
        self.note["text"] = text
        self.top.title(note_title(self.note))
        if self._job:
            self.app.root.after_cancel(self._job)
        self._job = self.after(800, self._save)

    def _save(self):
        self._job = None
        self.app.save()

    def recolor(self, name):
        self.note["color"], self.kit.theme = name, note_theme(name)
        for part in (self.top, self.body):
            part.configure(bg=css(self.kit.theme.panel))
        self._build()
        self.reveal()
        self.text.focus_set()
        self.app.save()

    def delete(self):
        if self.sure or not self.note["text"].strip():
            return self.notes.remove(self.note)
        self._ask(True)
        self.after(3000, lambda: self.sure and self._ask(False))

    def _ask(self, sure):
        self.sure, self.delete_button.text = sure, "Sure?" if sure else "Delete"
        self.delete_button.light(self.delete_button.lit)

    def sync(self):
        place = re.fullmatch(r"(\d+)x(\d+)\+(-?\d+)\+(-?\d+)", self.top.geometry())
        if place:
            self.note.update(zip("whxy", map(int, place.groups())))
        self.note["text"] = self.text.value()

    def close(self):
        self.sync()
        self.notes.put_away(self.note)


def note_title(note):
    return next((line.strip() for line in note["text"].splitlines() if line.strip()), "New note")[:60]


class Notes:
    def __init__(self, app, saved):
        self.app, self.items, self.windows = app, [], {}
        for data in saved if isinstance(saved, list) else []:
            if len(self.items) < MAX_NOTES and isinstance(data, dict) and isinstance(data.get("text"), str) and data["text"].strip():
                color = data.get("color")
                self._add(data["text"][:MAX_NOTE_TEXT], color if isinstance(color, str) and color in NOTE_COLORS else "yellow",
                          data.get("open") is True, **{k: clamp(finite(data.get(k), 200), -100000, 100000) for k in "xywh"})

    def _add(self, text, color, is_open, **place):
        note = {"id": max([n["id"] for n in self.items] or [0]) + 1, "text": text, "color": color, "open": is_open, **place}
        self.items.append(note)
        return note

    def restore(self):
        for note in self.items:
            if note["open"]:
                self.windows[note["id"]] = NoteWindow(self, note, focus=False)

    def new(self):
        app, side = self.app, round(NOTE_SIDE * self.app.scale)
        if len(self.items) >= MAX_NOTES:
            return app.pet.say(f"I can only keep {MAX_NOTES} notes at once!", 3000)
        step = len(self.windows) % 6 * round(28 * app.scale)
        color = list(NOTE_COLORS)[len(self.items) % len(NOTE_COLORS)]
        self.open(self._add("", color, True, x=app.pet.cx - side * 1.3 - step, y=app.pet.top - side - step, w=side, h=side))

    def open(self, note):
        window = self.windows.get(note["id"])
        if window:
            window.reveal()
            return window.text.focus_set()
        note["open"] = True
        self.windows[note["id"]] = NoteWindow(self, note, focus=True)
        self.app.save()

    def _shut(self, note):
        window = self.windows.pop(note["id"], None)
        if window:
            window.top.destroy()

    def put_away(self, note):
        note["open"] = False
        self._shut(note)
        if not note["text"].strip():
            self.items.remove(note)
        self.app.save()

    def remove(self, note):
        self._shut(note)
        self.items.remove(note)
        self.app.save()

    def saved(self):
        for window in self.windows.values():
            window.sync()
        return self.items
