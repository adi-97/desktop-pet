# Desktop Pet

A small animated pet that lives on your desktop, on Windows or Linux. Choose a **Dalmatian**, an **Orange Cat**, a **Tiger** cub, a **Goldfish** or a **Parrot**. It walks, swims or flies around above your other windows, reacts when you click it, eats treats and reminds you about things.

The pets are pre-rendered 3D-style sprites with soft fur and feathers, soft shadows and full transparency, so only the pet itself shows on screen and there's no box around it.

## Features

- **Click** the pet: it barks, meows, roars, blubs or squawks, and shows the time and the local weather.
- **Pet it** by double-clicking it or moving the mouse back and forth over it. Hearts float up.
- **Drag and throw** it. With gravity on, it falls and bounces on the taskbar.
- **Feed a treat**:
  - the dog chews a bone;
  - the cat eats a fish head-first down to the skeleton;
  - the tiger cub tears into a drumstick;
  - the goldfish chases sinking flakes;
  - the parrot flies over and pecks at a pile of seeds.
- **Put on a show**: the pet runs through its tricks (running, barking, eating).
- **Reminders**: "What should I remind you to do?" and "In how many minutes?". When one is due, the pet jumps, shows a speech bubble and sends a desktop notification. Reminders survive a restart.
- **Calendar**: a month view that marks days with reminders and lists them when you click a day.
- **Sticky notes**: coloured notes that save as you type. Closing a note puts it away; open it again from the menu, or press **Delete** to remove it. Notes left open come back when the pet restarts.
- **Focus timer**: 25 minutes of focus and a 5-minute break, on repeat.
- **Wellness nudges** every 45 minutes: drink water, stretch.
- **Hunger and happiness stats**, random chatter, and a sleep mode after 10 minutes without interaction.
- **Chase the cursor**, and **invite a friend over** for a playdate with another pet.
- **Add your own character** from a PNG, JPG, GIF or WebP picture (see below).
- **Small, Medium and Large** sizes, and an option to start when you log in.

Right-click the pet to reach all of these. The menu and windows follow your system's light or dark mode. **Exit** is at the bottom of that menu.

## Add your own character

1. Right-click the pet and choose **Change pet > Add your own character...**, then pick a picture. A full-body cartoon on a plain or transparent background works best. Only the first frame of an animated GIF is used.
2. Adjust **Remove background** until only the character is left. Use **Flip** if it faces left.
3. Optional: pick a part (arm, leg, head or tail) and drag on the picture from where it joins the body to its tip. That part then moves on its own. Without any parts, the whole picture sways, waddles and hops.
4. Optional: write what it says. **Greeting** is its catchphrase, and **Things it says** has separate lists for when it talks by itself, when you click it and when you pet it. Write one thing per line, up to 30 lines of 120 characters each. Emoji may not show in speech bubbles.
5. Press **Bring it to life!**

Your character stands, walks, jumps when you click it, and can be dragged, thrown, invited over as a friend and used for reminders and the focus timer. It doesn't eat, sleep, have stats or put on a show. The same menu lets you edit or remove it. Pictures are processed on your computer and never uploaded.

## Install and run

| | Windows | Linux |
|---|---|---|
| Guide | [docs/windows.md](docs/windows.md) | [docs/linux.md](docs/linux.md) |
| Ready-made app | `DesktopPet.exe` | `DesktopPet` binary |
| From source | `python desktop_pet.py` | `python3 desktop_pet.py` |
| Build it | `packaging\windows\build.bat` | `packaging/linux/build.sh` |
| Status | Tested | Written but not yet tested on a real Linux machine |

PyInstaller can't cross-compile, so build the Windows app on Windows and the Linux app on Linux.

## Project layout

```
desktop_pet.py          entry point
petapp/                 the app (Tkinter + Pillow), shared by both systems
  rig.py                background removal, cutting out limbs, posing a custom character
  custom.py             imports, saves and loads custom characters
  editor.py             the "Add your own character" window
  ui.py                 theme, icons, buttons and window base for everything on screen
  menu.py               the right-click menu
  planner.py            calendar and sticky notes
  platforms/            everything OS-specific, behind one interface
    __init__.py         picks the right backend at startup
    windows.py          Win32: layered windows, mutex, registry, winsound
    linux.py            X11: ARGB windows / shape masks, lock file, autostart, paplay
packaging/
  windows/build.bat     builds dist\DesktopPet.exe
  linux/build.sh        builds dist/DesktopPet
docs/                   per-OS install, build and troubleshooting guides
assets/                 rendered animation strips, treats, effects and sounds (bundled into the app)
tools/                  dev-only generator for assets/ (numpy)
  render.py             entry point: writes everything in assets/
  engine.py             3D-ish shading, fur, animation curves and shared body parts
  pets/                 one renderer per pet
  props.py              treats, crumbs and floating effects
  sounds.py             synthesized voices and eating sounds
```

The rest of `petapp/` never imports a backend directly. It goes through `petapp.platforms`, so a new OS only needs one more file there.

## Changing the art or sounds

Everything in `assets/` is generated by `tools/render.py`, which works on either system:

```sh
pip install -r tools/requirements.txt
python tools/render.py            # all pets, treats, effects and sounds
python tools/render.py goldfish   # one pet (plus treats and effects)
```

You can also drop in your own PNG or GIF frames, or WAV recordings. See [assets/README.md](assets/README.md) for the folder layout. Rebuild the app afterwards, because the assets are bundled inside it.

## Privacy

- The only network request is the weather lookup, sent to [wttr.in](https://wttr.in). It uses your approximate location from your IP address. If that request fails, the pet shows made-up sample weather instead.
- Settings stay on your machine. The per-OS guides say where they are kept.
