# Install and first five minutes

There are three ways to get NeuroLab: one file for Linux, an installer for Windows, and a Python package. Each is the whole program.

## One file for Linux

The AppImage is one file with everything in it. There is nothing to install, and Python does not have to be on your computer. It works on 64-bit Linux since about 2019.

Allow the file to run, then double-click it. In most file managers that is under Properties, Permissions. In a terminal it is:

```sh
chmod +x NeuroLab-*.AppImage
./NeuroLab-*.AppImage             # opens the Studio
```

NeuroLab opens in a window of its own when Chrome, Chromium, Brave, Edge or Vivaldi is there, from your system's packages or from Flatpak. Otherwise it opens in a tab of your browser. A browser from Snap cannot open such a window. When you close the window, NeuroLab stops. A run that you started is finished first.

On the start page, **Add NeuroLab to your applications** puts it in the menu of your desktop. It also gives your terminal the word `lab`, so that every command in this guide works. The word is in `~/.local/bin`. Most systems look there by themselves, some only after you log in again.

If you move or rename the file, open it once and the menu follows. To take NeuroLab out of the menu, type `lab desktop --remove`.

| You type | You get |
| :-- | :-- |
| `./NeuroLab-*.AppImage sim hh` | Any command of NeuroLab, also without the word `lab` |
| `lab python script.py` | Your script, with the Python in the file. NumPy, SciPy, Matplotlib, Neo and h5py are there |
| `lab pip install brian2` | One more package. It is kept in `~/.local/share/neurolab/packages`, apart from the rest of your computer |

If the file says that it cannot be mounted, your system lacks FUSE. Install the package `fuse3`, or start it with `--appimage-extract-and-run`.

## The installer for Windows

`NeuroLab-*-Setup.exe` brings everything, also its own Python. It works on 64-bit Windows 10 and 11, and needs no administrator: NeuroLab is installed for you alone, in `%LOCALAPPDATA%\Programs\NeuroLab`.

Windows may say that it protected your PC, because the file is not signed by a company that Windows knows. Choose **More info**, then **Run anyway**. Do that only with a file from NeuroLab's own page on GitHub.

After that NeuroLab is in the Start menu. It opens in a window of its own, drawn by Chrome or by the Edge that comes with Windows. When you close the window, NeuroLab stops within two minutes. A run that you started is finished first.

The installer also gives your terminal the word `lab`, so that every command in this guide works. Open a new terminal for it.

| You type | You get |
| :-- | :-- |
| `lab sim hh` | Any command of NeuroLab |
| `lab python script.py` | Your script, with the Python of NeuroLab. NumPy, SciPy, Matplotlib, Neo and h5py are there |
| `lab pip install brian2` | One more package. It is kept in `%LOCALAPPDATA%\NeuroLab\packages`, also when you update NeuroLab |

To update, run the newer installer. To take NeuroLab out, use **Installed apps** in the settings of Windows. Your projects and the packages that you added stay.

If NeuroLab does not open, the reason is in `%LOCALAPPDATA%\NeuroLab\log.txt`.

## With Python

You need Python 3.10 or newer, on Linux or Windows.

```sh
pip install neurolab-cli
lab studio                        # the window
lab doctor                        # what is installed, and what is missing
lab desktop                       # Linux: adds NeuroLab to the menu of your desktop
```

Two extras add more.

```sh
pip install "neurolab-cli[files]" # opens NWB, ABF, EDF and many other formats
pip install "neurolab-cli[all]"   # also Brian 2, NEURON, Nengo and snnTorch
```

You need the first extra for [lesson 5](#lesson-5), the recording of a human neuron. The other lessons work without it. The AppImage and the installer have it already.

## Five minutes

Run these one after the other. The first two need nothing but NeuroLab itself.

```sh
lab sim izhikevich chattering     # one neuron
lab sim gamma                     # 200 neurons that find a common rhythm
lab show last --report            # the interactive report, in your browser
lab                               # the dashboard
lab studio                        # the window, with projects to learn from
```

## Where your files go

NeuroLab works in a folder, called the workspace. It is the folder you are in, or one that you choose with `lab projects`. The AppImage starts in the last one, and makes `~/neuro-lab` the first time.

| Folder | What is in it |
| :-- | :-- |
| `models/` | Your own neurons, networks and brain recipes, and your scripts |
| `data/` | Your recordings |
| `scripts/`, `flows/`, `blocks/` | Programs, canvases and blocks you saved in [the Studio](#studio) |
| `tools/`, `readers/`, `packs/` | Tools and file readers of your own, and what others made ([Extend NeuroLab](#extend)) |
| `results/` | One folder for each run. You can delete any of them |

Open data sets are shared between workspaces. They are in `~/.local/share/neurolab/data`, and you can set the variable `NEUROLAB_DATA` to keep them somewhere else.

## Open data

NeuroLab does not contain recordings of people. It knows where they are published, fetches them when you ask, checks that the file is the right one, and tells you the licence and how to cite it.

```sh
lab data                          # what there is, and what you have
lab data get eeg-rest             # 2.6 MB: brain waves of one person at rest
lab data about eeg-rest           # source, licence, citation
```

## When something goes wrong

A tool that cannot do what you ask says why in one line, and usually suggests the next step. Two things to try:

- `lab doctor` shows which packages are installed. `lab doctor --deep` starts each one, and finds those that are installed but broken.
- `lab COMMAND --help` shows the options, with examples that work.
