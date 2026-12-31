import time
from dataclasses import dataclass
from typing import Callable

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from .config import BREAK_MIN, DISPLAY_SIZES, FOCUS_MIN, PETS, WELLNESS_MIN
from .overlays import AlphaWindow
from .planner import note_title
from .platforms import STARTUP_LABEL, capture_popup
from .sprites import Frame
from .ui import Kit, ellipsis, icon, rounded, switch
from .util import clamp, fmt_duration

TOGGLES = (("Chase my cursor", "chase"), ("Gravity", "gravity"), (f"Wellness nudges ({WELLNESS_MIN} min)", "wellness"), ("Sounds", "sound"))
WIDTH, MAX_HEIGHT, IDLE_CLOSE_SEC = 276, 600, 8
HEIGHTS = {"item": 36, "title": 40, "pet": 62, "line": 11, "note": 30}


@dataclass
class Item:
    label: str = ""
    run: Callable = None
    icon: str = None
    detail: str = ""
    kind: str = "item"
    on: bool = None
    page: str = None
    keep: bool = False
    danger: bool = False


LINE = Item(kind="line")


def main_page(app):
    pet = app.pet
    custom = pet.spec.home is not None
    items = [Item(pet.spec.name, kind="pet", detail="Your character" if custom else app.stats_for(pet).mood),
             Item("Change pet", icon="pet", page="pets")]
    if not custom:
        items += [Item("Feed a treat", app.feed, "bone"), Item("Show stats", app.show_stats, "chart"),
                  Item("Stop the show" if app.show else "Put on a show!", app.toggle_show, "star")]
    focus = fmt_duration(app.focus["until"] - time.time()) if app.focus else ""
    return items + [LINE, Item("Set reminder...", app.open_reminder_dialog, "bell"),
                    Item("Active reminders", icon="list", page="reminders", detail=str(len(app.reminders) or "")),
                    Item("Focus timer", icon="timer", page="focus", detail=focus),
                    Item("Calendar", app.open_calendar, "calendar"),
                    Item("Sticky notes", icon="note", page="notes", detail=str(len(app.notes.items) or "")),
                    LINE, Item("Settings", icon="settings", page="settings"), Item("Exit", app.quit, "exit")]


def pets_page(app):
    def pick(key):
        app.pet_var.set(key)
        app.switch_pet()
    items = [Item(key, lambda k=key: pick(k), "check" if key == app.pet.key else None) for key in PETS]
    items += [LINE, Item("Add your own character...", app.add_character, "plus")]
    if app.pet.spec.home:
        items += [Item(f"Edit {app.pet.key}...", app.edit_character, "edit"),
                  Item(f"Remove {app.pet.key}", icon="trash", page="remove", danger=True)]
    return items + [LINE, Item("Send friend home", app.end_playdate, "friend") if app.friend
                    else Item("Invite a friend over", app.invite_friend, "friend")]


def remove_page(app):
    return [Item("This deletes its animations.", kind="note"), Item("Yes, remove it", app.remove_character, "trash", danger=True)]


def reminders_page(app):
    now, items = time.time(), []
    for r in sorted(app.reminders, key=lambda r: r["due"]):
        items.append(Item(r["text"], lambda rid=r["id"]: app.cancel_reminder(rid), "trash", fmt_duration(r["due"] - now), keep=True))
    if not items:
        return [Item("No reminders set", kind="note")]
    return [Item("Click one to cancel it", kind="note"), *items, LINE,
            Item("Cancel all", app.cancel_reminder, "trash", danger=True)]


def notes_page(app):
    notes = [Item(note_title(note), lambda n=note: app.notes.open(n), "note") for note in app.notes.items]
    return [Item("New note", app.notes.new, "plus")] + ([LINE, Item("Click one to open it", kind="note"), *notes] if notes else [])


def focus_page(app):
    if not app.focus:
        return [Item(f"{FOCUS_MIN} min focus, {BREAK_MIN} min break", kind="note"), Item("Start", app.start_focus, "timer")]
    left, phase = fmt_duration(app.focus["until"] - time.time()), app.focus["phase"]
    return [Item(f"Round {app.focus['round']}, {left} left" if phase == "focus" else f"On a break, {left} left", kind="note"),
            Item("Stop timer", app.stop_focus, "timer")]


def settings_page(app):
    def flip(variable, then):
        variable.set(not variable.get())
        then()

    def resize(size):
        app.size_var.set(size)
        app.set_size()
    items = [Item(label, lambda n=name: flip(app.flags[n], app.on_toggle), on=app.flag(name), keep=True) for label, name in TOGGLES]
    items.append(Item(STARTUP_LABEL, lambda: flip(app.startup_var, app.on_startup_toggle), on=app.startup_var.get(), keep=True))
    return items + [LINE, Item("Size", kind="note")] + [
        Item(size, lambda s=size: resize(s), "check" if size == app.size else None, keep=True) for size in DISPLAY_SIZES]


PAGES = {"main": ("", main_page), "pets": ("Change pet", pets_page), "remove": ("Remove this character?", remove_page),
         "reminders": ("Active reminders", reminders_page), "focus": ("Focus timer", focus_page), "notes": ("Sticky notes", notes_page),
         "settings": ("Settings", settings_page)}


class PopupMenu:
    def __init__(self, app, x, y):
        self.app, self.kit, self.path, self.alive = app, Kit(app.scale), ["main"], True
        self.x, self.y, self.area = x, y, app.work_area_at(x, y)
        self.margin, self.pad, self.width = self.kit.px(16), self.kit.px(6), self.kit.px(WIDTH)
        self.frame, self.active = None, time.time()
        self.window = AlphaWindow(app.root, cursor="arrow")
        win = self.window.win
        for event, handler in (("<Motion>", self._hover), ("<Leave>", lambda e: self._point_at(None)), ("<ButtonPress-1>", self._press),
                               ("<ButtonPress-3>", self._press), ("<ButtonRelease-1>", self._click),
                               ("<MouseWheel>", lambda e: self._scroll(-e.delta / 120)), ("<Button-4>", lambda e: self._scroll(-1)),
                               ("<Button-5>", lambda e: self._scroll(1)), ("<Escape>", lambda e: self.close()),
                               ("<Up>", lambda e: self._step(-1)), ("<Down>", lambda e: self._step(1)),
                               ("<Return>", lambda e: self._activate(self.hot)), ("<Right>", lambda e: self._activate(self.hot, True)),
                               ("<Left>", lambda e: self._back()), ("<BackSpace>", lambda e: self._back())):
            win.bind(event, handler)
        self.pressed = False
        self._open_page()
        win.lift()
        capture_popup(win, self.close)
        self._idle_check()

    def close(self):
        if self.alive:
            self.alive = False
            self.window.win.grab_release()
            self.window.destroy()
            self.frame.free()

    def _open_page(self, keep_view=False):
        title, build = PAGES[self.path[-1]]
        self.items = ([Item(title, self._back, kind="title", keep=True)] if title else []) + build(self.app)
        self.tops, total = [], 0
        for item in self.items:
            self.tops.append(total)
            total += self.kit.px(HEIGHTS[item.kind])
        self.total = total
        limit = min(self.kit.px(MAX_HEIGHT), self.area.bottom - self.area.top - 2 * self.pad)
        self.view = min(total, limit)
        self.offset = clamp(self.offset, 0, total - self.view) if keep_view else 0
        self.hot = self.hot if keep_view and self.hot is not None and self.hot < len(self.items) else None
        self._render()
        height, m = self.view + 2 * self.pad, self.margin
        left = clamp(self.x, self.area.left, max(self.area.left, self.area.right - self.width))
        top = self.y if self.y + height <= self.area.bottom else self.y - height
        self.window.move(left - m, clamp(top, self.area.top, max(self.area.top, self.area.bottom - height)) - m)

    def _back(self):
        if len(self.path) > 1:
            self.path.pop()
            self._open_page()

    def _row(self, sheet, d, i, item):
        kit, theme, px = self.kit, self.kit.theme, self.kit.px
        w, h, y = sheet.width, px(HEIGHTS[item.kind]), self.tops[i]
        middle, left, right = y + h / 2, px(12), w - px(12)
        ink = theme.danger if item.danger else theme.text
        if item.kind == "line":
            return d.line((px(8), middle, w - px(8), middle), fill=theme.line, width=px(1))
        if item.kind == "note":
            return d.text((left, middle), ellipsis(item.label, kit.font(12), right - left), font=kit.font(12), fill=theme.muted, anchor="lm")
        if item.kind == "pet":
            size, pet = px(46), self.app.pet
            sheet.alpha_composite(rounded(size, size, size / 2, theme.field), (px(8), y + (h - size) // 2))
            face = pet.sprites.frames["idle"][1][0].image.crop(pet.box)
            face.thumbnail((size - px(8), size - px(8)), Image.LANCZOS)
            sheet.alpha_composite(face, (px(8) + (size - face.width) // 2, y + (h - face.height) // 2))
            x = px(8) + size + px(12)
            d.text((x, middle - px(9)), ellipsis(item.label, kit.font(15, True), right - x), font=kit.font(15, True), fill=ink, anchor="lm")
            return d.text((x, middle + px(11)), item.detail, font=kit.font(12), fill=theme.muted, anchor="lm")
        if i == self.hot:
            sheet.alpha_composite(rounded(w, h - px(2), px(8), theme.field), (0, y + px(1)))
        side = px(18)
        if item.kind == "title":
            sheet.alpha_composite(icon("back", side, theme.muted), (px(8), y + (h - side) // 2))
            return d.text((px(34), middle), item.label, font=kit.font(14, True), fill=ink, anchor="lm")
        if item.icon:
            color = theme.danger if item.danger else theme.accent if item.icon == "check" else theme.muted
            sheet.alpha_composite(icon(item.icon, side, color), (left, y + (h - side) // 2))
        if item.on is not None:
            sw, sh = px(36), px(20)
            right -= sw
            sheet.alpha_composite(switch(sw, sh, item.on, theme), (right, y + (h - sh) // 2))
        elif item.page:
            right -= side
            sheet.alpha_composite(icon("next", side, theme.muted), (right + px(4), y + (h - side) // 2))
        if item.detail:
            right -= round(kit.font(12).getlength(item.detail)) + px(4)
            d.text((right, middle), item.detail, font=kit.font(12), fill=theme.muted, anchor="lm")
        x = left if item.on is not None else left + side + px(12)
        d.text((x, middle), ellipsis(item.label, kit.font(13), right - px(8) - x), font=kit.font(13), fill=ink, anchor="lm")

    def _render(self):
        theme, px, m = self.kit.theme, self.kit.px, self.margin
        w, h = self.width, self.view + 2 * self.pad
        sheet = Image.new("RGBA", (w - 2 * self.pad, self.total), (*theme.panel, 255))
        d = ImageDraw.Draw(sheet)
        for i, item in enumerate(self.items):
            self._row(sheet, d, i, item)
        if self.total > self.view:
            bar = max(px(24), self.view * self.view // self.total)
            top = self.offset + (self.view - bar) * self.offset // (self.total - self.view)
            sheet.alpha_composite(rounded(px(3), bar, px(1.5), theme.muted), (sheet.width - px(3), int(top)))
        panel = rounded(w, h, px(13), theme.line)
        panel.alpha_composite(rounded(w - 2, h - 2, px(12), theme.panel), (1, 1))
        panel.paste(sheet.crop((0, self.offset, sheet.width, self.offset + self.view)), (self.pad, self.pad))
        if getattr(self, "shade_size", None) != (w, h):
            self.shade_size, mask = (w, h), Image.new("L", (w + 2 * m, h + 2 * m))
            ImageDraw.Draw(mask).rounded_rectangle((m, m + px(4), m + w, m + h + px(3)), radius=px(13), fill=90)
            self.shade = Image.new("RGBA", mask.size, (10, 12, 20, 0))
            self.shade.putalpha(mask.filter(ImageFilter.GaussianBlur(px(5))))
            self.corners = rounded(w, h, px(13), theme.panel).getchannel("A")
        panel.putalpha(ImageChops.darker(panel.getchannel("A"), self.corners))
        out = self.shade.copy()
        out.alpha_composite(panel, (m, m))
        old, self.frame = self.frame, Frame(out)
        self.window.show(self.frame)
        if old:
            old.free()

    def _inside(self, e):
        x, y = e.x_root - self.window.pos[0] - self.margin, e.y_root - self.window.pos[1] - self.margin
        return 0 <= x < self.width and 0 <= y < self.view + 2 * self.pad, y - self.pad

    def _usable(self, i):
        return self.items[i].kind in ("item", "title")

    def _at(self, e):
        inside, y = self._inside(e)
        if not inside or not 0 <= y < self.view:
            return None
        i = max(i for i, top in enumerate(self.tops) if top <= y + self.offset)
        return i if self._usable(i) else None

    def _point_at(self, index):
        self.active = time.time()
        if self.alive and index != self.hot:
            self.hot = index
            self._render()

    def _hover(self, e):
        self._point_at(self._at(e))

    def _press(self, e):
        self.pressed = True
        if not self._inside(e)[0]:
            self.close()

    def _click(self, e):
        if self.alive and self.pressed:
            self.pressed = False
            self._activate(self._at(e))

    def _scroll(self, steps):
        self.active = time.time()
        offset = int(clamp(self.offset + steps * self.kit.px(48), 0, self.total - self.view))
        if offset != self.offset:
            self.offset = offset
            self._render()

    def _step(self, direction):
        usable = [i for i in range(len(self.items)) if self._usable(i)]
        at = usable.index(self.hot) + direction if self.hot in usable else 0 if direction > 0 else -1
        i = usable[at % len(usable)]
        bottom = self.tops[i] + self.kit.px(HEIGHTS[self.items[i].kind])
        self.offset = clamp(self.offset, bottom - self.view, self.tops[i])
        self._point_at(i)

    def _activate(self, index, only_pages=False):
        if index is None:
            return
        item, self.active = self.items[index], time.time()
        if item.page:
            self.path.append(item.page)
            self._open_page()
        elif only_pages:
            return
        elif item.kind == "title":
            self._back()
        elif item.keep:
            item.run()
            if self.alive:
                self._open_page(keep_view=True)
        else:
            self.close()
            item.run()

    def _idle_check(self):
        if not self.alive:
            return
        x, y = self.window.win.winfo_pointerxy()
        left, top = self.window.pos
        if left <= x < left + self.width + 2 * self.margin and top <= y < top + self.view + 2 * (self.pad + self.margin):
            self.active = time.time()
        if time.time() - self.active > IDLE_CLOSE_SEC:
            return self.close()
        self.app.root.after(300, self._idle_check)
