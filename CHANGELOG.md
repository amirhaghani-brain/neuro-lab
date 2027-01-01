# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- **NeuroLab for Windows.** One installer, `NeuroLab-*-Setup.exe`, with its own Python
  and every library, for one person and without administrator rights. The Studio opens
  from the Start menu in a window of its own, and the terminal knows the word `lab`.
  Every change is now tested on Windows too.
- **A welcome** at the first start: three questions that you answer by pulling a
  light into a neuron until it fires. They decide how much is explained, where you
  start and how the Studio looks. You can skip them, and change every answer later
  under **You**. The answers stay on your computer.
- **The welcome is in 3D.** The spike of the cell takes you along its axon to the next
  question, and at the end you see the first cells of your network. Without 3D, or
  with reduced motion, the same questions come without the flights.
- **Three spaces** in the Studio: **Learn**, a path of projects; **Work**, a desk for
  one recording and the questions you ask it; and **Build**, a workshop for code,
  blocks and tools of your own. Each shows only what belongs there.
- **Spaces side by side**: two or all three stand next to each other, and a model, a
  recording, a program or a result can be dragged from one to the next.
- **A network that grows.** Learn begins among the neurons of the projects you
  finished, and a new project grows a new one. **Your network** shows them together
  with your recordings, their answers and your models, in 3D or as a list.
- **How a result was made.** The page **History** goes from a recording to a result,
  step by step, with the command, the settings and a fingerprint of the file, and says
  when the file has changed since. Run a step again, or save all of them as a script,
  also with `lab export last how.sh`.
- **A desk for every channel** of a recording, with what was asked before and what to
  ask next.
- **Questions that come back.** The ideas of a finished project return after 7,
  21, 60 and 150 days, mixed and with new numbers. An idea counts as learned
  when you still knew it, without help, three weeks later.
- **A task from an empty page** for each of the eleven projects. The engine
  tests whether what you wrote does what it should.
- **Say first what you expect**, before 15 of the experiments in the projects.
- **An AI as tutor.** The server of `lab mcp` has a tool, `learning`, and a
  prompt, `teach`. The assistant sees the step that is open and what you tried,
  and is told to ask and hint, not to give the answer away.
- `lab learning` shows what you solved in the projects and what comes back when.
- **Larger text** for the whole window, the guide and the reports, in three sizes.
- Under many tools, a link to the project in which you build what is behind it.
- The guide says [how the projects teach](src/neurolab/docs/learning.md), what
  studies found, and how sure that is.
- The Studio is ready for other languages, also for those that run from right to left.

### Changed

- A project counts what you solved yourself. Steps that you skipped, or that
  NeuroLab showed you, stay open. `Show me` comes after a try, after the hints
  or after half a minute, and a slider counts when it rests at the right place.
- The projects work with a thumb on a small screen.
- A recording in a table is read with more care. A clock that jumps is refused, with
  the place of the jump. A missing value is filled with a straight line, and the notes
  say where. Times that were rounded in the file no longer look like spikes.
- Below 2,000 samples a second no spikes are looked for, since a spike is too short to
  be seen there.

### Fixed

- "What kind of cell did I record?" (`lab analyze cell`) measured any current as if it
  were steps. On a restless current it gave a wrong resting voltage without a warning:
  -53.8 mV for the example cell, which rests at -68 mV. It now says that it needs
  steps, also for a current that flows from the very start.
- "Look at it", after a recording was dropped on the window, opened the wrong tool.
- A tool could keep the settings of the tool before it when you changed quickly.
- A slider with whole steps on a logarithmic scale could give a fraction. In
  project 9 that stopped the decoder.
- NeuroLab opens in a window of its own when the browser comes from Flatpak, as it
  often does on Fedora. Until now it opened as an ordinary page of that browser.
- When a browser fails to open the window, NeuroLab tries the next one that is
  installed before it falls back to an ordinary page.

## [0.5.0] - 2026-12-30

NeuroLab gets a window. In it you learn by building, write neurons as equations,
connect networks that learn, and look into a brain, with every tool beside it.

### Added

- **NeuroLab Studio**: `lab studio`, or `o` in the dashboard. Pages open side by
  side in one window and stand where you left them. It runs on your computer only:
  other computers and other websites cannot reach it.
- **One file for any Linux**: an AppImage with its own Python. A double click opens
  the Studio in a window of its own. `lab desktop` adds NeuroLab to the
  application menu.
- **How right is NeuroLab?** `lab accuracy` calculates 74 known answers again on
  your computer: problems solved on paper, numbers printed in papers from 1952 to
  2026, and what NEURON and NEST say. Each comes with its source and its error.
- **Extend it**: a small Python file becomes a tool of your own (`lab tool`), with
  its form, charts and report, or a reader for a file that NeuroLab does not know.
  A pack (`lab pack`) takes models, tools, blocks, canvases and connectomes to
  somebody else as one file. Python in it stays out until you say that you trust it.
- **Eleven learning projects**, from one leaking neuron to a brain that follows a
  rule of yours. They teach the science, the maths, the code and the vocabulary
  together.
- **Neuro**, a small language for neurons and networks. An equation in the text
  is an equation in the cell. `.neuro` files work with `lab sim` and in Python.
- **The Station**: text on one side, the living cells, their charts and their
  equations on the other. Python scripts run there as well.
- **The canvas** (`lab flow`, `nl.Flow`): data, equations, neurons, networks that
  learn and scripts as connected blocks. New blocks can be made from others or
  written in Neuro or Python.
- **Networks that learn** from any table or pictures, scored on examples they have
  not seen. Ten of them, one for each digit, name 96.4% of 1,797 new numbers.
- **Neurons with their full shape** in Python: `nl.Cell` and `nl.grow` make
  branched cells of seven kinds and solve their cable equations.
- **A brain that takes orders**: `nl.Brain` runs step by step, and a script can
  read and change any region while it runs.
- `nl.show(...)` draws results in 3D and in charts, in the Studio or as one page
  that opens anywhere.
- **Export to eight languages**: `lab export last model.rs`, and `.c .cs .jl .m .go
  .js .py`. Each is one file that needs no library and gives the same spikes. It
  compares itself with NeuroLab's run. Also for NEURON, NEST, Brian 2 and XPPAUT,
  and with a page of its own in the Studio.
- **Models from other tools**: `lab import` opens NeuroML 2 and XPPAUT files as
  programs in Neuro, ready to change. Or drop them on the Studio.
- `nl.export` and `nl.open_model` do the same in Python.
- **Connectomes**: `lab connectome` opens the wiring of a worm (every neuron with
  its branches) and of the whole brain of a fly (138,639 neurons, 15.1 million
  connections). Search them, drive some neurons and see who answers, silence
  others, change them in plain sentences, open a table of your own, or grow one. The
  Studio shows them in 3D under **Wiring**. In Python it is `nl.connectome("worm")`,
  in Neuro `cell N from worm` and `N -> N wired`.
- **Gap junctions** (`A -- B`), connections written one by one, stimuli for single
  neurons, and neurons that lose their input while they rest (`pause 2 ms deaf`).
- **"The maths you need"** in the guide: eleven ideas, each with a small program.

### Changed

- One look for the window, the reports, the guide, the pages and the terminal.
- The code of the engine is sorted into folders by what it is for.
- `lab bifurcation` closes in on the points where a neuron starts or stops firing,
  instead of reading them off a grid. They now agree with proven values to ten digits.
- A run keeps going when a file of yours is called `random.py` or `numpy.py`.

### Fixed

- The Izhikevich and the adaptive exponential neuron live through the rest of a
  time step after a spike. Before, each spike cost them up to half a step, so they
  fired slightly too slowly. Runs with these two can differ in the last digits.
- Facts and sources in the guide and the tools were checked against the papers and
  the original data, and thirty of them were corrected or worded more carefully.

## [0.4.0] - 2026-12-24

One workbench for three groups of people: those who learn, those who test ideas
of their own, and those who know what they need. It has 28 tools, 28 pages of
documentation, and a new part for neuroengineering. (0.3.0 and 0.4.0 were never released on their own.)

### Added

- **Documentation**: `lab docs`, or `d` in the dashboard. Eight lessons from the
  first spike to a whole brain, ten guides, and a reference for every command,
  model and file format. One page, with search and interactive charts, that works
  without a network.
- **A brain from measurements**: `lab brain build` puts the wiring of real people
  (diffusion MRI) into the whole-brain model, looks at it with a simulated fMRI
  scanner, and scores it against the fMRI and EEG of real people. `tune` and
  `learn` improve it on one half of the data and test it on the other. `zoom`
  rebuilds a region from copies of human neurons. `lesion` takes regions out and
  tells which changes are larger than chance. Recipes are short text files.
- **Neuroengineering**: `lab sort` (spike sorting), `lab decode` (imagined
  movement from EEG, movement from spikes), `lab stim nerve` and `lab stim cell`
  (which pulse excites, and is its charge safe), and `lab stim loop` (pulses at
  the right phase of a rhythm).
- **Neurons and networks of your own**, as equations in a text file: `lab new
  cell` and `lab new network`. Synapses with delays, NMDA, fatigue and learning.
  A file can only calculate: it cannot run code. All tools work with them.
- **Tools that explain a model**: `lab phase` (also as a page to play with),
  `lab bifurcation`, `lab map` and `lab sensitivity`.
- **Deeper analysis**: `lab analyze cell`, `trains`, `pairs`, `rhythm`, `trigger`
  and `crowd`. Each compares its answer with chance.
- **Open data**: `lab data` fetches recordings, EEG, wiring and cell measurements
  from the people who published them, with licence and citation. None of it comes
  with NeuroLab. Practice recordings with a known answer are made on the spot.
- **The Workbench**, a new page of the dashboard (`w`): every tool under the
  question it answers, with a command that works.
- `lab export` writes figures (SVG) and tables for every result, and networks as
  Brian 2 scripts.
- Files in EDF, BDF and the first version of NWB open.
- `lab models NAME --equations` shows what a model calculates.
- New extra: `pip install "neurolab-cli[files]"`.

### Changed

- Heavy work uses all processors.
- Linear algebra uses one thread. On a busy computer, several threads waited for
  each other, and decoding took 40 times as long.

- After `lab open`, NeuroLab names the tools that fit what is in the file.
- For tools that work on data, `last` is the newest result that holds spikes or
  signals, so several analyses of one recording can follow each other. The
  command that is kept with a result names the run and not `last`.

### Fixed

- Runs saved within the same second were listed in the wrong order.
- A brain with a silenced region reported that no regions move together.

## [0.3.0] - 2026-12-24

NeuroLab now does the science itself, next to launching other tools. It opens
recordings, fits neurons to them, simulates, and tells you whether to trust the
result. (0.2.0 was built but never released.)

### Added

- **An engine of its own**, in NumPy: `lif`, `izhikevich`, `adex` and `hh`
  neurons, a balanced network and a 76-region brain. `lab sim` runs them in one
  line, with presets, sweeps, stimuli, noise and seeds. `lab models` explains
  every parameter.
- **`lab open`** reads CSV, NumPy, MATLAB and every format Neo knows. It says how
  each neuron fires, how clean the recording is, and what it had to guess.
- **`lab fit`** finds the model neuron that behaves like a recorded one. It keeps
  the last 30% of the recording back as an exam.
- **`lab check`** compares the engine with exact solutions and published results,
  tests a run with a finer time step and other seeds, or checks a recording. For
  a fit it tells which values the recording pins down: it records the fitted
  neuron again and sees which values come back (a parameter recovery test).
- **Saved runs**: `lab results`, `show`, `repeat`, `compare` and `export` (tables,
  or a Brian 2 script of the same neuron). Each run is a plain folder with an
  interactive report that opens offline.
- **`neurolab.save(...)`** puts results from Brian 2, NEURON, Nengo, snnTorch and
  Neo scripts in the same list.
- **`lab brain`**, a 3D brain for learning, on the ICBM 152 anatomy with CerebrA
  regions. It says what is real and what is a sketch.
- **`lab example`** makes a recording to try things with.
- **`lab mcp`** lets an AI assistant use the engine through the Model Context
  Protocol.

### Changed

- **New dashboard**, with five pages: Home, Live neuron, Runs, Files and Check. It
  works from 80 x 24, has a dark and a light theme, and a command palette on
  `ctrl+p`. Moving pictures rest when nobody is there.
- **New starting examples**, one for each framework. Each does something worth
  looking at and saves its result.
- NumPy is now required. Textual must be 6.0 or newer.
- `lab run` passes arguments to the script, runs it in its own folder, and uses
  the project's own `.venv` when there is one.
- A command that works in another folder than the one you are in says so.

### Fixed

- The notebook example reported 839 spikes where the right answer is 7: it kept
  integrating from the drawn peak of each spike.
- `lab doctor` crashed when any framework was missing.
- `lab run` could run a file of the same name from `~/neuro-lab` instead of the
  one next to you.
- The import check refused scripts that import a file beside them, and suggested
  installing packages with made-up names.
- `q` in a dialog closed the whole dashboard.
- Also hardened in the same sweep: import-based classification is AST-based
  (comments/strings/docstrings no longer count as imports) and falls back to
  regex for unparseable or binary-blob `.py` files; `doctor` no longer bleeds
  framework import noise (NEURON/CUDA) into its output; `run`'s launcher and
  editor launchers report a missing toolchain instead of a raw traceback;
  `find` and `projects` print their listing and exit when piped.
- `neurolab new brian2 exp/model.py` crashed with a raw `FileNotFoundError`;
  scaffolding now creates subdirectories under the tool folder.
- `neurolab new neuron cell.hoc` copied the Python template into a `.hoc` file;
  `new` now converts any name to the tool's primary extension (`cell.hoc` and
  `weird.txt` become `cell.py` / `weird.py`).
- In the classic shell, `r` (run) duplicated unclassified scripts three times
  and silently omitted snnTorch and Neo/Elephant models; it now offers every
  Python model/analysis script once, via the same registry as `neurolab list`.
- The `b` (back) key of three interactive prompts was swallowed by rich markup
  and invisible; the key now displays.
- `neurolab find <query>` accepted an argument and ignored it; it now uses it
  as the search query (still interactive when omitted).
- The missing-dependency report told installed-CLI users to run
  `pip install -e ".[all]"`, which only works inside a source checkout; it now
  matches the README: `pip install "neurolab-cli[all]"`.
- The telemetry panel claimed "(Virtualenv)" even for system Python installs;
  it now reports actual interpreter isolation.

## [0.1.7] - 2026-10-17

Today's work: the TUI is now reachable and fixed, the registry is
framework-aware, `run` explains missing dependencies, and the project gained a
test suite, CI, and tag-driven releases.

### Added

- Interactive **Textual TUI dashboard** with a tool-hub grid, telemetry panel,
  anatomical ASCII brain, rotating daily neuroscience foundation, toolchain
  doctor modal, file picker, and new-file scaffolding modal.
- `neurolab tui` and `neurolab shell` commands. Running `neurolab` (or `lab`)
  with no subcommand launches the TUI on a real terminal and falls back to the
  scriptable prompt shell when output is piped (CI, scripts, redirection).
- **Framework-aware file registry** (`neurolab list`): each model script is
  attributed to the framework it actually imports, so scripts sharing `models/`
  are never reported under every toolchain.
- **Pre-flight dependency check** in `neurolab run`: missing frameworks are
  reported with `pip install` hints instead of a raw `ModuleNotFoundError`
  traceback. On a TTY the run can proceed; when piped it is skipped.
- `neurolab --version`.
- Test suite covering workspace discovery, import-based classification,
  template scaffolding, diagnostics, dependency detection, telemetry, the CLI
  surface and exit codes, and headless TUI rendering (57 tests).
- GitHub Actions CI running the suite on Python 3.10–3.13.
- GitHub Actions release workflow: pushing a `v*` tag verifies the tag matches
  `neurolab.__version__`, builds the sdist and wheel, creates a GitHub Release,
  and publishes to PyPI when the `PYPI_PUBLISH` repository variable is enabled.

### Changed

- `list` no longer lists the same file under multiple toolchains and no longer
  leaks workspace-root scripts into every tool's file count.
- `run` now propagates the executed script's exit code, so failures exit
  non-zero for scripts and CI.
- `doctor` adapts to narrow terminals (single-line rows, redundant column
  dropped below 110 columns) and expands the full details of every WARN/FAIL
  in an "Attention needed" section.
- Dashboard telemetry counts only real models, excluding `tests/`, `data/`,
  and `results/`, and no longer double-counts notebooks.
- The version is single-sourced from `neurolab.__version__`; `pyproject.toml`
  reads it dynamically.

### Fixed

- TUI crash: `ToolDefinition` had no `icon` attribute, so any tool card raised
  `AttributeError` as soon as it was painted.
- The TUI source was unreachable dead code — there was no command to launch it.
- `doctor` output was unreadable at 80 columns, wrapping to one word per line.
- nengo's pytest plugin is incompatible with pytest >= 8 and broke the test
  suite when nengo was installed; it is now disabled.

## [0.1.0] - 2026-08-28

Initial release: the terminal-native Neuro-Lab command center.

### Added

- Adaptive dashboard banner with anatomical ASCII brain, environment telemetry
  (Python, virtualenv, RAM, CUDA), and a rotating daily neuroscience
  foundation.
- Interactive prompt-toolkit shell with autocompletion and single-character
  shortcuts.
- Toolchain bridges and standard templates for **JupyterLab**, **Brian 2**,
  **NEURON**, **Nengo & Nengo GUI**, **snnTorch**, and **Neo / Elephant**.
- Toolchain diagnostics (`doctor`) covering compilers, `nrnivmodl`, CUDA, and
  the scientific stack.
- Fuzzy file finder across the workspace.
- Multi-project workspace manager: switch workspaces or scaffold new ones.
- LazyVim / Neovim workspace integration.
- Adaptive layout that scales from compact split panes to widescreen.

[Unreleased]: https://github.com/amirhaghani-brain/neuro-lab/compare/v0.5.0...HEAD
[0.5.0]: https://github.com/amirhaghani-brain/neuro-lab/compare/v0.1.7...v0.5.0
[0.1.7]: https://github.com/amirhaghani-brain/neuro-lab/compare/v0.1.0...v0.1.7
[0.1.0]: https://github.com/amirhaghani-brain/neuro-lab/releases/tag/v0.1.0
