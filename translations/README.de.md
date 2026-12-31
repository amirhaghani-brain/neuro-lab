<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/wordmark.png" alt="NeuroLab" width="600">
</p>

<p align="center">
  <a href="https://github.com/amirhaghani-brain/neuro-lab/blob/main/README.md">English</a> ·
  <a href="https://github.com/amirhaghani-brain/neuro-lab/blob/main/translations/README.fr.md">Français</a> ·
  <b>Deutsch</b> ·
  <a href="https://github.com/amirhaghani-brain/neuro-lab/blob/main/translations/README.fa.md">فارسی</a> ·
  <a href="https://github.com/amirhaghani-brain/neuro-lab/blob/main/translations/README.ar.md">العربية</a> ·
  <a href="https://github.com/amirhaghani-brain/neuro-lab/blob/main/translations/README.zh-CN.md">简体中文</a>
</p>

<p align="center">
  <b>Lerne, wie Neuronen rechnen, indem du sie baust. Dann miss, modelliere und verbinde deine eigenen.</b><br>
  Ein Fenster auf deinem eigenen Computer, dahinter 30 Instrumente. Kostenlos, offen und offline.
</p>

<p align="center">
  <a href="https://pypi.org/project/neurolab-cli/"><img src="https://img.shields.io/pypi/v/neurolab-cli?color=14b8a6" alt="PyPI"></a>
  <a href="https://pypi.org/project/neurolab-cli/"><img src="https://img.shields.io/pypi/pyversions/neurolab-cli" alt="Python"></a>
  <a href="https://github.com/amirhaghani-brain/neuro-lab/actions/workflows/ci.yml"><img src="https://github.com/amirhaghani-brain/neuro-lab/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/amirhaghani-brain/neuro-lab/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-MIT-8b5cf6" alt="MIT"></a>
  <a href="https://hub.xerj.org/contributors/amirhaghani-brain"><img src="https://hub.xerj.org/contributors/amirhaghani-brain/badge.svg" alt="XERJ Corpus Hub contributor"></a>
</p>

<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/station.jpg" alt="Die Station: links siebzehn Zeilen Text, rechts die hundert Neuronen, die sie beschreiben und die im Rhythmus feuern, darunter die Gleichung eines dieser Neuronen" width="900">
</p>

> Übersetzung des [englischen README](https://github.com/amirhaghani-brain/neuro-lab/blob/main/README.md),
> Stand Version 0.5.0. Bei Unterschieden gilt der englische Text. Die Anwendung
> selbst und ihr Handbuch gibt es bisher nur auf Englisch.

## Herunterladen

**Eine Datei, nichts zu installieren.** Lade `NeuroLab-0.5.0-x86_64.AppImage` von den
[Releases](https://github.com/amirhaghani-brain/neuro-lab/releases) herunter, mach
die Datei ausführbar und öffne sie mit einem Doppelklick. Sie läuft auf jedem
64-Bit-Linux ab 2019 und bringt ihr eigenes Python mit.

```bash
chmod +x NeuroLab-*-x86_64.AppImage
```

**Oder mit Python** 3.10 oder neuer:

```bash
pip install https://github.com/amirhaghani-brain/neuro-lab/releases/download/v0.5.0/neurolab_cli-0.5.0-py3-none-any.whl
lab studio                  # das Fenster
lab                         # dieselben Werkzeuge im Terminal
```

Auf PyPI liegt noch die ältere Version 0.1.7 ohne das Fenster. `pip install neurolab-cli`
allein bringt dir also nicht diese Version. Sobald 0.5.0 installiert ist, liest NeuroLab mit
`pip install neo h5py scipy` auch NWB, ABF, MATLAB und andere Dateien, und
`pip install brian2 neuron nengo snntorch` fügt weitere Simulatoren hinzu.

## Das Studio

### Lernen durch Bauen

Elf Projekte, von einem einzelnen Neuron mit Leckstrom bis zu einem Gehirn, das
deiner Regel folgt. Du rätst zuerst, schreibst die fehlende Zeile und siehst
sofort, was sie bewirkt. Mathematik und Fachwörter werden in dem Moment erklärt,
in dem du sie brauchst, nicht vorher.

<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/learn.jpg" alt="Die Liste der Lernprojekte, jedes mit der Mathematik, die es vermittelt" width="800">
</p>

### Ein Neuron schreiben

**Neuro** ist eine kleine Sprache für Neuronen. Eine Gleichung im Text ist eine
Gleichung in der Zelle: Eine Zeile mehr gibt ihr einen Strom mehr, ein Wort mehr
gibt ihr einen Nachbarn.

```
neuron leaky
  v' = (rest - v + I) / tau
  rest = -65 mV, tau = 20 ms
  fire when v > -50, then v = -60, pause 2 ms

cell leaky A
push A with 20
```

Die Station zeigt das Neuron lebendig, während du tippst: die Zelle in 3D, ihre
Spannung, ihre Aktionspotenziale (Spikes) und jeden Term ihrer Gleichung mit dem
Wert, den er gerade hat. Auch Python-Skripte laufen dort, mit der ganzen Engine
als `import neurolab as nl`.

### Netze verbinden

Auf der Leinwand zeichnest du, was wohin geht. Ein Block kann Daten sein, eine
Gleichung, ein Neuron, ein lernendes Netz, ein Skript oder ein Block, den du
selbst gebaut hast.

<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/canvas.jpg" alt="Zehn kleine Netze, von denen jedes eine Ziffer kennt, lesen eine von Hand gezeichnete 3" width="900">
</p>

Hier hat jedes von zehn Netzen gelernt, eine Ziffer zu finden. Zusammen erkennen
sie 96,4 % von 1.797 handgeschriebenen Ziffern, die keines von ihnen je gesehen
hatte.

### In ein Gehirn hineinschauen

<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/brain.jpg" alt="Das lebendige Gehirn: 76 Regionen mit ihrer Aktivität, die Regler des Modells und die Wellen von fünf Hirnlappen" width="900">
</p>

76 Regionen, ihre Rhythmen und ihre Verschaltung. Schick es schlafen, löse einen
epileptischen Anfall aus und durchtrenne die Brücke zwischen den beiden Hälften,
oder gib ihm in einem Skript eine eigene Regel. `lab brain build` baut eines aus
der gemessenen Verschaltung gesunder Erwachsener und vergleicht es mit deren fMRT.

**Was echt ist:** die Zahlen, die Aktivität, die Verschaltung und die Anatomie (ein
Durchschnitt gescannter Menschen). **Was fürs Auge gezeichnet ist:** die Äste der
Neuronen, die nach einer Regel wachsen, und das Licht, das an ihnen entlangläuft.
Das Bild sagt es selbst, unter „What is real here?“ (Was ist hier echt?).

### Die Verschaltung eines ganzen Gehirns öffnen

```bash
lab connectome get worm               # jedes Neuron eines Wurms, mit seinen Ästen
lab connectome run fly -d sugar-shiu=100 --watch MN9
```

Ein Konnektom ist eine Karte aller Neuronen und ihrer Verbindungen. NeuroLab öffnet
die veröffentlichten Konnektome eines Wurms und einer Fliege (138.639 Neuronen,
15,1 Millionen Verbindungen), zeichnet sie in 3D und lässt sie laufen. Gib der
Fliege Zucker, und das Neuron, das ihren Rüssel zum Fressen hebt, feuert so stark
wie im [veröffentlichten Modell](https://doi.org/10.1038/s41586-024-07763-9). Gib
etwas Bitteres dazu, und es verstummt. Nimm Neuronen heraus, ändere eine
Verbindung, öffne eine eigene Tabelle oder lass ein neues nach einer Regel wachsen.

## Die Instrumente

Im Studio steht jedes Werkzeug unter der Frage, die es beantwortet, im Terminal
ist es ein Befehl. Was du an einer Stelle machst, findest du an der anderen wieder.

### Eine Aufnahme öffnen und verstehen

```bash
lab open cell1.abf
```

CSV, NumPy, MATLAB und jedes Format, das [Neo](https://neo.readthedocs.io) liest, zum
Beispiel ABF, NWB, Spike2, Blackrock und Plexon. Du bekommst die Kurve, einen Satz
dazu, wie jedes Neuron feuert, und eine Prüfung der Aufnahme selbst: Übersteuerung
(Clipping), Drift, zu wenige Spikes, mehr als ein Neuron in einer Unit. Wenn
NeuroLab eine Einheit oder eine Schwelle raten musste, sagt es, was es geraten hat.

### Ein Neuron an deine eigenen Daten anpassen

```bash
lab fit cell1.abf --model adex
```

Die letzten 30 % der Aufnahme werden zurückgehalten und dienen als Prüfung. Der
Wert sagt also, wie gut das Modell bei Daten ist, die es nie gesehen hat. Die
Antwort endet mit dem Befehl, der dein angepasstes Neuron simuliert. Wenn es nur
Spike-Zeiten gibt, können viele Neuronen die Daten erklären, und NeuroLab sagt dir
das, statt es zu verstecken.

Ein guter Wert ist nicht die ganze Antwort: Die Spikes können stimmen, während ein
Parameter falsch ist. Deshalb erzeugt `lab check last` drei verrauschte Kopien
deines angepassten Neurons, deren wahre Werte bekannt sind, und passt sie noch
einmal an. Danach steht da, welche Werte deine Aufnahme wirklich festlegt, welche
nur grob sind und welche du nicht berichten solltest. Die Zahlen sind die
Unsicherheit, mit der du mindestens rechnen musst, keine Fehlerbalken, denn kein
echtes Neuron ist genau das Modell.

<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/report.png" alt="Ein Bericht: die aufgenommene Spannung und das angepasste Modell übereinander" width="760">
</p>

### Simulieren in einer Zeile

```bash
lab sim izhikevich chattering
lab sim adex adapting --sweep I=200:900:8        # eine ganze f-I-Kurve
lab sim hh --stimulus ramp -p I=30
lab sim network slow-waves                       # 2.500 verbundene Neuronen
lab sim brain rest --silence "left precentral"   # 76 Regionen
```

| Modell | Was es ist | Nach |
| :--- | :--- | :--- |
| `lif` | Leaky Integrate-and-Fire | |
| `izhikevich` | Zwei Gleichungen, die meisten Feuermuster der Hirnrinde | Izhikevich 2003 |
| `adex` | Adaptiv-exponentiell, mit messbaren Parametern | Brette & Gerstner 2005 |
| `hh` | Hodgkin-Huxley | Hodgkin & Huxley 1952 |
| `network` | Balanciertes Netz aus erregenden und hemmenden Neuronen | Brunel 2000 |
| `brain` | 76 Regionen, jede eine neuronale Masse (Neural Mass) | Jansen & Rit 1995 |

`lab models adex` zeigt jeden Parameter, seine Einheit und seine Bedeutung. Weitere
Neuronen (Morris-Lecar, FitzHugh-Nagumo, Wang-Buzsaki, thalamische, kortikale) und
Netze (Gamma- und Beta-Rhythmen, eine Entscheidung, Arbeitsgedächtnis, Lernen)
liegen als Textdateien bei, die du kopieren und ändern kannst.

### Verstehen, warum es feuert

```bash
lab phase morris-lecar --explore      # eine Phasenebene zum Ausprobieren
lab bifurcation hh --along I=0:180    # wo die Ruhe ihren Halt verliert, und wie
lab map adex --x I=0:1000 --y b=0:200 # Tausende Neuronen in einem Bild
lab sensitivity adex                  # welche Parameter du genau kennen musst
```

### Tiefer in eine Aufnahme schauen

```bash
lab data get human-neuron             # ein lebendes menschliches Neuron, vom Allen Institute
lab analyze cell human-neuron         # Widerstand, Zeitkonstante, Rheobase, Verstärkung
lab analyze pairs practice/links      # welches Neuron welches antreibt
lab analyze rhythm eeg-rest           # Rhythmen, vom Hintergrund getrennt
```

### Damit bauen: Neuroengineering

```bash
lab sort practice/tetrode             # welcher Spike von welchem Neuron kam
lab decode eeg-imagine                # Hände oder Füße? von der Kopfhaut abgelesen
lab stim nerve --shape biphasic       # welcher Puls erregt, und ist seine Ladung sicher
lab stim loop beta                    # Pulse im richtigen Moment eines Rhythmus
```

Jeder Wert stammt aus Daten, die das Verfahren nicht gesehen hat, und steht neben
dem, was der Zufall ergibt.

### Wissen, ob man dem Ergebnis trauen kann

```bash
lab accuracy      # 74 bekannte Antworten, auf deinem Computer neu berechnet
lab check last    # hält das Ergebnis einem feineren Zeitschritt und anderen Zufallszahlen stand?
                  # bei einer Anpassung: welche Werte legt die Aufnahme wirklich fest?
```

`lab accuracy` vergleicht NeuroLab mit Aufgaben, die auf dem Papier gelöst wurden,
mit Zahlen aus veröffentlichten Arbeiten sowie mit NEURON und NEST. Es zeigt, wie
groß jede Abweichung ist: Das Aktionspotenzial, das Hodgkin und Huxley 1952 durch
das Axon eines Tintenfischs schickten, läuft hier mit 18,7 Metern pro Sekunde, in
ihrer Arbeit mit 18,8.

Einzelne `lif`-, `izhikevich`- und `adex`-Neuronen werden bei jeder Simulation
geprüft. Ein zu grober Zeitschritt liefert unbemerkt falsche Spikes, und diese
Prüfung fängt das ab.

### Wiederholen und vergleichen

```bash
lab results
lab repeat 3                  # dasselbe, bis zur letzten Stelle?
lab repeat 3 -p I=350         # eine Sache geändert
lab compare 1 2               # zwei Läufe, oder ein Lauf und eine Aufnahme
lab export last model.rs      # dasselbe Neuron in Rust, oder für NEURON, NEST, Brian 2
lab import cell.nml           # ein Modell aus NeuroML oder XPPAUT, als änderbares Programm
```

Jeder Lauf behält seine Einstellungen, seine Daten und den Befehl, der ihn erzeugt
hat, in einem einfachen Ordner unter `results/`.

Das klappt über Simulatoren hinweg. Füge einem Skript für Brian 2, NEURON, Nengo,
snnTorch oder Neo zwei Zeilen hinzu, und sein Ergebnis kommt in dieselbe Liste:

```python
import neurolab
neurolab.save(spike_monitor, voltage_monitor, title="My network")
```

### Erweitern und teilen, was du gebaut hast

```bash
lab new tool irregular        # ein eigenes Werkzeug: eine Python-Funktion, die sofort läuft
lab tool irregular last       # mit Formular, Diagrammen und Bericht wie alle anderen
lab new reader our-amplifier  # eine Dateiart öffnen, die NeuroLab nicht kennt
lab pack make my-lab          # Modelle, Werkzeuge, Blöcke, Leinwände und Konnektome in einer Datei
lab pack look my-lab.neuropack
```

Python-Code von anderen läuft nie, bevor du sagst, dass du ihm vertraust.

## Im Terminal

`lab` öffnet eine Übersicht mit denselben Werkzeugen, einem laufenden Neuron, an
dessen Reglern du drehen kannst, und deinen Läufen. `o` öffnet von dort das Studio,
und `?` listet alle Tasten auf.

<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/dashboard.png" alt="Die Übersicht im Terminal: links ein sich drehendes Gehirn, rechts, was du tun kannst, und deine letzten Läufe" width="800">
</p>

```bash
lab example                        # eine Aufnahme zum Ausprobieren erzeugen
lab open data/example-cell.csv     # was steckt darin, und ist sie sauber?
lab fit data/example-cell.csv      # das Modellneuron finden, das sich genauso verhält
lab show last --report             # der interaktive Bericht, in deinem Browser
lab docs                           # das Handbuch: Lektionen, Methoden und jeder Befehl
```

## Deine Skripte und Frameworks

```bash
lab new brian2 cortex.py      # mit einem funktionierenden Beispiel anfangen
lab run models/cortex.py      # ausführen; sagt, was zu installieren ist, wenn etwas fehlt
lab doctor                    # was ist installiert, und startet es?
```

| Taste | Framework | Ordner | Das Beispiel |
| :-: | :--- | :--- | :--- |
| `1` | JupyterLab | `notebooks/` | Ein Neuron von Grund auf, geprüft an der exakten Lösung |
| `2` | Brian 2 | `models/` | Ein balanciertes Netz aus 1.000 Neuronen |
| `3` | NEURON | `models/` | Ein Zellkörper mit einem Dendriten |
| `4` | Nengo | `models/` | Eine Gruppe von Neuronen hält zwei Zahlen, die nächste quadriert sie |
| `5` | snnTorch | `models/` | Ein spikender Klassifikator, der lernt |
| `6` | Neo und Elephant | `analysis/` | Statistik von Spike-Folgen über mehrere Durchgänge |

## Mit einem KI-Assistenten

Mit `lab mcp` nutzt ein Assistent, der das
[Model Context Protocol](https://modelcontextprotocol.io) spricht, dieselbe Engine.
So misst und simuliert er, statt zu raten. Für Claude Code:

```bash
claude mcp add neurolab -- lab -w /path/to/your/project mcp
```

Jede Antwort nennt den Befehl, der sie wiederholt, damit du sie selbst prüfen
kannst.

## Datenschutz

NeuroLab hat kein Konto und keine Telemetrie und sendet nichts irgendwohin. Es nutzt
das Netz nur, wenn du mit `lab data get` oder `lab brain build` offene Daten
anforderst. Berichte sind einzelne Dateien, die sich offline öffnen lassen.

<details>
<summary><b>Alle Befehle</b></summary>

<br>

| Befehl | Was er tut |
| :--- | :--- |
| `lab studio` · `lab` | Das Fenster; die Übersicht im Terminal |
| `lab flow` | Eine Leinwand ohne das Fenster ausführen |
| `lab desktop` | NeuroLab ins Anwendungsmenü aufnehmen |
| `lab sim` · `lab models` | Simulieren; Modelle, Voreinstellungen und Parameter auflisten |
| `lab open` · `lab fit` · `lab example` | Aufnahmen: ansehen, ein Neuron anpassen, eine zum Ausprobieren erzeugen |
| `lab analyze` | Tiefer schauen: `cell`, `trains`, `pairs`, `rhythm`, `trigger`, `crowd` |
| `lab check` · `lab accuracy` | Einen Lauf, eine Aufnahme oder NeuroLab selbst prüfen |
| `lab phase` · `bifurcation` · `map` · `sensitivity` | Ein Modell verstehen |
| `lab sort` · `lab decode` · `lab stim` | Neuroengineering |
| `lab data` | Offene Messdaten und Übungsaufnahmen |
| `lab results` · `show` · `repeat` · `compare` · `export` | Gespeicherte Läufe |
| `lab brain` | Das 3D-Gehirn und die Werkstatt: `build`, `tune`, `learn`, `zoom`, `lesion` |
| `lab new` · `run` · `list` · `find` · `editor` | Skripte und Notebooks |
| `lab tool` · `lab pack` | Eigene Werkzeuge, und eine Datei, um sie zu teilen |
| `lab projects` · `lab doctor` | Projekt wechseln; sehen, was installiert ist |
| `lab docs` | Lektionen, Anleitungen und die Referenz |
| `lab shell` | Die klassische Eingabezeile |
| `lab mcp` | Für KI-Assistenten |

`neurolab` ist der lange Name von `lab`. Befehle wirken auf das Projekt, in dem du
gerade bist; `-w <folder>` wählt ein anderes. Die meisten verstehen `--json`, für
Skripte.

</details>

<details>
<summary><b>Entwicklung und Veröffentlichung</b></summary>

<br>

```bash
git clone https://github.com/amirhaghani-brain/neuro-lab.git
cd neuro-lab
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

Die Tests vergleichen die Engine mit exakten Lösungen und, falls installiert, mit
Brian 2 und Neo. Sie laufen auch ganz ohne Frameworks durch.

`python tools/appimage/build.py` baut das AppImage. Jeder Download, den es
verwendet, ist namentlich genannt und wird anhand seiner Prüfsumme geprüft.

Die Version steht in `src/neurolab/__init__.py`. Ändere sie, ergänze einen Eintrag in
`CHANGELOG.md` und pushe ein Tag wie `v0.5.0`. Der Release-Workflow baut das Paket,
legt das GitHub-Release an und veröffentlicht auf PyPI, ohne gespeicherte
Passwörter.

</details>

## Lizenz

MIT, siehe [LICENSE](https://github.com/amirhaghani-brain/neuro-lab/blob/main/LICENSE).
Für die Anatomie des Gehirns gelten eigene Bedingungen, und sie hat eigene Autoren:
[SOURCES.md](https://github.com/amirhaghani-brain/neuro-lab/blob/main/src/neurolab/data/SOURCES.md).
