# The design of the Studio

How the Studio looks, moves and speaks, and why. The values are the ones in `src/neurolab/views/look.css`, `static/studio.css` and `static/welcome/`. If you change one there, change it here.

## The idea

The interface is grey. Colour is activity. A cell takes in charge, reaches its threshold and fires, and only then does something change. So you can always see what is alive: it is the thing that has a colour.

The welcome says this without words. A question is a grey neuron. You pull a light along one of its branches and it fills with teal. Let go too early and the charge leaks away. Reach the threshold and it fires, and its spike carries you to the next question. The cell is a real one: a leaky integrate-and-fire model with its rest at -70 mV and its threshold at -50 mV.

## Colour

| Name | Light | Dark | For |
|---|---|---|---|
| `--bg` | `#f1f0ec` | `#0b0d10` | the ground, like paper or a dark room |
| `--panel`, `--raise`, `--press` | `#fff`, `#f7f6f3`, `#e8e6e0` | `#13161a`, `#1a1e24`, `#262c34` | what lies on the ground, under the pointer, pressed or chosen |
| `--rule`, `--edge` | `#dbd8d1`, `#b9b5ac` | `#262b33`, `#3d4550` | lines, and lines under the pointer |
| `--ink`, `--soft` | `#15171a`, `#54585f` | `#e9ebee`, `#a3abb6` | words, and words that explain |
| `--a` teal | `#008a7c` | `#17a398` | charge: the cell that runs, the light you pull, where you are on a way |
| `--b` indigo, `--c` red, `--d` amber | `#4f46e5`, `#c8325a`, `#b47614` | `#7f86f5`, `#e8637a`, `#c98a12` | the second, third and fourth trace of data |
| `--good`, `--warn`, `--bad` | `#0f766e`, `#8a5a06`, `#b42342` | `#35c2b3`, `#dba63a`, `#fb7f95` | a state, always with a word beside it |

- Teal, indigo, red and amber are for traces, cells and marks, never for sentences. Teal on the light ground is only 3.7 to 1. `--ink` and `--soft` are 6.3 to 1 or more in both themes.
- The main button is ink on paper, not a colour. There is one of it in a view.
- A 3D stage is dark in both themes (`#0b0d10`), because light can only be seen in the dark.
- The three spaces have no colours of their own. Each has its own form (see below).

## Type

Plex Sans in 400 and 500, with 600 for small titles. Plex Mono for code. Numbers stand in columns (`tabular-nums`). Body text is 16 px on a line of 1.55.

| Size | For |
|---|---|
| 13 to 13.5 | notes, axes, labels of the rail |
| 14 to 14.5 | controls, dense lists |
| 15 to 16 | text that explains, body |
| 17 to 19 | titles of boxes, an answer you can choose, the text of a lesson |
| 26 to 50, with `clamp()` | the title of a page, a question |
| 40 to 76, with `clamp()` | the greeting; once, at the start |

Large type is set closer: `-.02em` from about 26 px, `-.035em` for the greeting. Write sizes as plain `px`. The server multiplies them by the text size the person chose (1, 1.15 or 1.3), so leave room: a row may grow to 1.3 times its height.

## Space and shape

- Inside a control or a row: 2 to 14 px in steps of 2. Between things: 14 to 30. The edge of a page: 22 on a phone, up to 128 on a wide window.
- Text is at most 620 px or 66 characters wide.
- Corners: 8 for controls, 9 to 10 in the bars, 11 for menus, 12 for boxes, 14 for dialogs, round for lights. A thing inside another one has the smaller corner.
- Lines before boxes. A list of choices is only rows with a line of 1 px between them. A box means "this can be taken away from here".
- Depth is focus: what is far is out of focus and faint. A shadow is only for what floats: a menu, a dialog, a card you carry.

## Controls

A button is 36 px high, the big one 46, a field 38. An answer in the welcome is 56 to 88, a language 44. Where a finger goes, nothing is less than 44. Take them from `NL.button` and `NL.segment`, and they behave the same everywhere: `--raise` under the pointer, `--press` when pressed, 45 % when closed.

## Motion

Only a thing with a cause moves. Nothing loops to be looked at. At rest, a cell may breathe: one faint spark every 2.3 s.

| What | Time | Curve |
|---|---|---|
| answer to a pointer: colour, line, shade | .12 to .18 s | `ease` |
| words come, from 10 px below, one row after the other by .05 s | .42 s | `cubic-bezier(.2,.7,.2,1)` |
| words go | .18 s | `ease-in` |
| a light goes to its cell by itself | .6 s | slow at both ends |
| a flight to the next cell | 2.3 to 3 s, never more than 3.5 s | slow at both ends |
| the words of the next question come | at 70 % of the flight | as all words |
| the way back to the question before | 1.1 s | slow at both ends |
| the camera draws back and shows the whole network | 2.4 s | very slow at first |
| the way to the next cell in the flat picture | 1.2 s | slow at both ends |
| a new theme opens as a circle from the cell that fired | .62 s | `cubic-bezier(.3,.1,.3,1)` |
| a layer leaves | .48 s | `ease-out` |

- Move with `transform` and `opacity`. Paint what stands still once, and draw only what moves on every frame. No CSS blur on a frame: depth of field belongs to the 3D view, and only where a graphics card draws it.
- The person never waits for a motion. A click or a key shortens it, or is kept and done when it has arrived. It gets faster and never jumps.
- 60 frames a second without a graphics card is the aim. Where a machine cannot do it, what is far away goes first, never what can be touched.
- With reduced motion nothing travels, grows or has to be pulled. Pictures change with a fade of .19 s, and everything still works.

## Flights and the network

The network is the picture of what a person has done. **A neuron stands for something that is really finished**: an answer, a lesson, a project. It is never there to fill a space, to make a page look alive, or to count a visit. What is still to come is drawn faint. The cells out of focus behind the questions of the welcome are tissue: they have no name, nobody can touch them, and they are gone when the network is shown.

**What may start a flight.** Only a spike, and only a choice or a finished piece of work makes a cell fire: an answer in the welcome, a finished lesson or project in Learn. The camera follows the spike along the axon, and a new cell grows where it arrives. Opening a page, a menu, a hover or time that passes never move the camera. While nothing is chosen the camera stands still, and it leans a little after the pointer.

**How a flight looks.** The spike is in the picture from beginning to end, the axon is always in it, and the camera never goes through a cell. Two flights in a row are different: one dives, one climbs, one passes close to another cell. No words stand over a flight.

**How it is shortened.** Any click and any key bring it to its end in a few tenths of a second. The next words can be answered as soon as they are there, and an answer given early is kept. After the last answer any click or key goes straight to the space that was chosen. The whole welcome has one Skip, and it is always there.

**Where 3D is used.** In the welcome and in Learn, where one thing at a time is shown. Work and Build are flat and still: there a network is a plan to read, opened on request, and it shows how a result was made. Never put a 3D view behind a table, a trace or a form.

**How it is drawn.** `NL.World` (`static/scene/world.js`) draws the cells and the flights, `NL.grove` (`static/scene/grove.js`) says where each neuron stands. The picture is a little coarser while it moves and sharp when it stands. Without a graphics card there is no depth of field and no glow, and without WebGL 2 the welcome draws itself flat. The questions, the hands and the model are the same in all of them, so a page never needs 3D to work. Give every 3D view such a flat version, and with reduced motion a fade instead of the flight.

## The charge gesture

Use it where a choice really takes you on: the welcome, the next project on the path of Learn. Do not use it to save, to delete, or for anything done often. It always has a plain way beside it: a click, a tap or Enter does the same.

Draw it with `NL.nerve` (`static/core/nerve.js`): `small` and `join` for cells and axons, `paintCell` and `paintAxon` for the grey picture, `charged`, `spike` and `glow` for the light. It works from a radius of 10 px up.

## The three spaces

One look, three forms. Teal means "alive" in all of them.

- **Learn** is a path. One thing at a time, large type (17 to 19), much room, cells that fill as you go. It is made for a thumb as well as for a mouse, as the welcome is.
- **Work** is a desk. Dense rows of 13.5 to 14.5, numbers in columns, and the trace of your recording as its picture. It is made for a computer.
- **Build** is a workshop. The rail, tabs, a dark stage, blocks and wires. It is made for a computer.

Work and Build stay readable on a phone, but nobody has to be able to build there.

**For a thumb** (Learn and the welcome): targets of at least 44 px, what you touch in the lower two thirds, nothing that needs a pointer to hover. A drag never moves the page (`touch-action: none` on what is pulled, and only there), and no step needs a drag. Width from 360 px, and also with the phone on its side.

## Words

- Short and plain, for somebody who is new to it. One new word at a time, explained where it is met.
- A choice says what it changes: "Nothing is explained unless you ask, and every setting is open."
- A button is a verb or a place. "Skip", not "Maybe later".
- An error says what happened and what to do next. No exclamation marks, no praise.
- Every text goes through `NL.t("English text")`, with `{0}` where a value stands. Never glue sentences from parts.

## For everybody

- Everything works with the keyboard. Arrows move inside a list, Enter chooses, Escape leaves. The focus is a line of 2 px in ink, never a colour alone.
- What moves in a canvas is `aria-hidden`, and the same thing is said in words beside it.
- Colour is never the only sign: a chosen answer has a dot, a state has a word, a trace has a name.
- Right to left: use `inline-start` and `inline-end`, never left and right. Pictures and motion are mirrored. Numbers, units, traces and time axes are not (`dir="ltr"`).
- Languages: a German word may be half as long again, and Chinese has no spaces. Do not set a width that only fits English.

## Do and do not

| Do | Do not |
|---|---|
| show the state of the model with light | colour a button, a title or an icon to make it nice |
| let one thing in a view be the brightest | light up everything that can be clicked |
| show a real trace, a real cell, a real number | draw a decoration that looks like data |
| leave room | fill room with a second box |
| use a line | use a line, a shade and a shadow for one edge |

## A new page

1. Make `static/pages/name.js`: `NL.pages.name = { name, icon, about, open(host, params, ctx) { ... return { show, close } } }`. Add it to `static/index.html`, and to `pages` or `more` of its space in `static/core/spaces.js`.
2. Build it with `NL.el`, so that text is always text and never markup. Take colours from the variables, and in a canvas from `NL.C`, and draw again in `NL.onTheme`.
3. Say in one line what the page is for, and show its result, not its settings, first.
4. A picture that moves runs in `NL.loop`, so that it stops when nobody can see it.
5. Look at it in light and dark, with text at 1.3, at 1024 by 640, right to left (`dir="rtl"`), with reduced motion, and with the keyboard only. For Learn also at 360 by 640, with a finger.
