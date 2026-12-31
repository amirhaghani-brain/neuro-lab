<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/wordmark.png" alt="NeuroLab" width="600">
</p>

<p align="center">
  <a href="https://github.com/amirhaghani-brain/neuro-lab/blob/main/README.md">English</a> ·
  <b>Français</b> ·
  <a href="https://github.com/amirhaghani-brain/neuro-lab/blob/main/translations/README.de.md">Deutsch</a> ·
  <a href="https://github.com/amirhaghani-brain/neuro-lab/blob/main/translations/README.fa.md">فارسی</a> ·
  <a href="https://github.com/amirhaghani-brain/neuro-lab/blob/main/translations/README.ar.md">العربية</a> ·
  <a href="https://github.com/amirhaghani-brain/neuro-lab/blob/main/translations/README.zh-CN.md">简体中文</a>
</p>

<p align="center">
  <b>Apprenez comment les neurones calculent en les construisant. Ensuite, mesurez, modélisez et connectez les vôtres.</b><br>
  Une seule fenêtre sur votre ordinateur, avec 30 instruments derrière elle. Gratuit, ouvert et hors ligne.
</p>

<p align="center">
  <a href="https://pypi.org/project/neurolab-cli/"><img src="https://img.shields.io/pypi/v/neurolab-cli?color=14b8a6" alt="PyPI"></a>
  <a href="https://pypi.org/project/neurolab-cli/"><img src="https://img.shields.io/pypi/pyversions/neurolab-cli" alt="Python"></a>
  <a href="https://github.com/amirhaghani-brain/neuro-lab/actions/workflows/ci.yml"><img src="https://github.com/amirhaghani-brain/neuro-lab/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/amirhaghani-brain/neuro-lab/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-MIT-8b5cf6" alt="MIT"></a>
  <a href="https://hub.xerj.org/contributors/amirhaghani-brain"><img src="https://hub.xerj.org/contributors/amirhaghani-brain/badge.svg" alt="XERJ Corpus Hub contributor"></a>
</p>

<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/station.jpg" alt="La Station : dix-sept lignes de texte à gauche, les cent neurones qu'elles décrivent qui déchargent en rythme à droite, et l'équation de l'un d'eux en dessous" width="900">
</p>

> Traduction du [README anglais](https://github.com/amirhaghani-brain/neuro-lab/blob/main/README.md),
> à jour pour la version 0.5.0. En cas de différence, c'est le texte anglais qui
> fait foi. L'application et son guide sont en anglais pour l'instant.

## L'obtenir

**Un seul fichier, rien à installer.** Téléchargez `NeuroLab-0.5.0-x86_64.AppImage` depuis les
[versions publiées](https://github.com/amirhaghani-brain/neuro-lab/releases), autorisez son
exécution, puis double-cliquez dessus. Il fonctionne sur tout Linux 64 bits
depuis 2019 et apporte son propre Python.

```bash
chmod +x NeuroLab-*-x86_64.AppImage
```

**Ou avec Python** 3.10 ou plus récent :

```bash
pip install https://github.com/amirhaghani-brain/neuro-lab/releases/download/v0.5.0/neurolab_cli-0.5.0-py3-none-any.whl
lab studio                  # la fenêtre
lab                         # les mêmes outils dans le terminal
```

PyPI propose encore l'ancienne version 0.1.7, sans la fenêtre : `pip install neurolab-cli`
seul ne vous donne donc pas cette version. Une fois la 0.5.0 installée,
`pip install neo h5py scipy` ajoute la lecture des fichiers NWB, ABF, MATLAB et autres, et
`pip install brian2 neuron nengo snntorch` ajoute d'autres simulateurs.

## Le Studio

### Apprendre en construisant

Onze projets, d'un simple neurone à fuite jusqu'à un cerveau qui suit votre
règle. Vous devinez d'abord, vous écrivez la ligne qui manque, et vous voyez
aussitôt ce qu'elle fait. Les maths et le vocabulaire sont expliqués au moment
où vous en avez besoin, pas avant.

<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/learn.jpg" alt="La liste des projets d'apprentissage, chacun avec les maths qu'il enseigne" width="800">
</p>

### Écrire un neurone

**Neuro** est un petit langage pour les neurones. Une équation dans le texte est
une équation dans la cellule : une ligne de plus lui donne un courant de plus, un
mot de plus lui donne un voisin.

```
neuron leaky
  v' = (rest - v + I) / tau
  rest = -65 mV, tau = 20 ms
  fire when v > -50, then v = -60, pause 2 ms

cell leaky A
push A with 20
```

La Station le montre vivant pendant que vous écrivez : la cellule en 3D, son
potentiel, ses potentiels d'action (spikes), et chaque terme de son équation avec
sa valeur du moment. Les scripts Python y tournent aussi, avec tout le moteur
sous la forme `import neurolab as nl`.

### Connecter des réseaux

Sur le canevas, vous dessinez ce qui va où. Un bloc peut être des données, une
équation, un neurone, un réseau qui apprend, un script, ou un bloc que vous avez
créé vous-même.

<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/canvas.jpg" alt="Dix petits réseaux, dont chacun connaît un seul chiffre, lisent un 3 dessiné à la main" width="900">
</p>

Ici, dix réseaux ont chacun appris à reconnaître un chiffre. Ensemble, ils
identifient 96,4 % de 1 797 chiffres manuscrits qu'aucun d'eux n'avait jamais vus.

### Regarder dans un cerveau

<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/brain.jpg" alt="Le cerveau vivant : 76 régions avec leur activité, les réglages du modèle et les ondes de cinq lobes" width="900">
</p>

76 régions, leurs rythmes et leur câblage. Endormez-le, déclenchez une crise
d'épilepsie et coupez le pont entre les deux hémisphères, ou donnez-lui votre
propre règle dans un script. `lab brain build` en construit un à partir du
câblage mesuré chez des adultes en bonne santé et le compare à leur IRMf.

**Ce qui est réel :** les nombres, l'activité, le câblage et l'anatomie (une
moyenne de personnes passées au scanner). **Ce qui est dessiné pour l'œil :** les
branches des neurones, qui poussent selon une règle, et la lumière qui les
parcourt. L'image le dit elle-même, sous « What is real here? » (Qu'est-ce qui est
réel ici ?).

### Ouvrir le câblage d'un cerveau entier

```bash
lab connectome get worm               # chaque neurone d'un ver, avec ses branches
lab connectome run fly -d sugar-shiu=100 --watch MN9
```

Un connectome est une carte de tous les neurones et de leurs connexions. NeuroLab
ouvre ceux qui ont été publiés pour un ver et pour une mouche (138 639 neurones,
15,1 millions de connexions), les dessine en 3D et les fait fonctionner. Donnez du
sucre à la mouche, et le neurone qui lève sa trompe pour manger décharge aussi
fort que dans le [modèle publié](https://doi.org/10.1038/s41586-024-07763-9).
Ajoutez quelque chose d'amer, et il se tait. Retirez des neurones, changez une
connexion, ouvrez votre propre tableau, ou faites-en pousser un nouveau à partir
d'une règle.

## Les instruments

Dans le Studio, chaque outil est rangé sous la question à laquelle il répond ;
dans le terminal, c'est une commande. Ce que vous faites à un endroit se retrouve
à l'autre.

### Ouvrir un enregistrement et le comprendre

```bash
lab open cell1.abf
```

CSV, NumPy, MATLAB, et tous les formats que lit [Neo](https://neo.readthedocs.io),
comme ABF, NWB, Spike2, Blackrock et Plexon. Vous obtenez le tracé, une phrase sur
la façon dont chaque neurone décharge, et un contrôle de l'enregistrement
lui-même : écrêtage, dérive, trop peu de spikes, plus d'un neurone dans une unité.
Quand NeuroLab a dû deviner une unité de mesure ou un seuil, il dit ce qu'il a
deviné.

### Ajuster un neurone à vos propres données

```bash
lab fit cell1.abf --model adex
```

Les derniers 30 % de l'enregistrement sont mis de côté et servent d'examen : le
score indique donc ce que vaut le modèle sur des données qu'il n'a jamais vues.
La réponse se termine par la commande qui simule votre neurone ajusté. Avec
seulement les instants des spikes, beaucoup de neurones peuvent expliquer les
données, et NeuroLab vous le dit au lieu de le cacher.

Un bon score ne dit pas tout : les spikes peuvent être justes alors qu'une valeur
ne l'est pas. `lab check last` crée donc trois copies bruitées de votre neurone
ajusté, dont les vraies valeurs sont connues, et les ajuste à nouveau. Il indique
ensuite quelles valeurs votre enregistrement détermine vraiment, lesquelles sont
approximatives, et lesquelles vous ne devriez pas publier. Les nombres qu'il donne
sont l'incertitude minimale à prévoir, pas des barres d'erreur, car aucun vrai
neurone n'est exactement le modèle.

<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/report.png" alt="Un rapport : le potentiel enregistré et le modèle ajusté, superposés" width="760">
</p>

### Simuler en une ligne

```bash
lab sim izhikevich chattering
lab sim adex adapting --sweep I=200:900:8        # toute une courbe f-I
lab sim hh --stimulus ramp -p I=30
lab sim network slow-waves                       # 2 500 neurones connectés
lab sim brain rest --silence "left precentral"   # 76 régions
```

| Modèle | Ce que c'est | D'après |
| :--- | :--- | :--- |
| `lif` | Intégration et tir avec fuite (leaky integrate-and-fire) | |
| `izhikevich` | Deux équations, la plupart des modes de décharge du cortex | Izhikevich 2003 |
| `adex` | Exponentiel adaptatif, avec des paramètres mesurables | Brette & Gerstner 2005 |
| `hh` | Hodgkin-Huxley | Hodgkin & Huxley 1952 |
| `network` | Réseau équilibré, excitateur et inhibiteur | Brunel 2000 |
| `brain` | 76 régions, chacune une masse neurale (neural mass) | Jansen & Rit 1995 |

`lab models adex` montre chaque paramètre, son unité et sa signification. D'autres
neurones (Morris-Lecar, FitzHugh-Nagumo, Wang-Buzsaki, thalamiques, corticaux) et
réseaux (rythmes gamma et bêta, une décision, la mémoire de travail,
l'apprentissage) sont fournis sous forme de fichiers texte que vous pouvez copier
et modifier.

### Comprendre pourquoi il décharge

```bash
lab phase morris-lecar --explore      # un plan de phase avec lequel jouer
lab bifurcation hh --along I=0:180    # où le repos cède, et comment
lab map adex --x I=0:1000 --y b=0:200 # des milliers de neurones sur une image
lab sensitivity adex                  # les paramètres qu'il faut bien connaître
```

### Examiner un enregistrement plus en profondeur

```bash
lab data get human-neuron             # un neurone humain vivant, de l'Allen Institute
lab analyze cell human-neuron         # résistance, constante de temps, rhéobase, gain
lab analyze pairs practice/links      # quel neurone en entraîne un autre
lab analyze rhythm eeg-rest           # les rythmes, distingués du bruit de fond
```

### Construire avec : la neuro-ingénierie

```bash
lab sort practice/tetrode             # quel spike vient de quel neurone
lab decode eeg-imagine                # mains ou pieds ? lu sur le cuir chevelu
lab stim nerve --shape biphasic       # quelle impulsion excite, et sa charge est-elle sûre
lab stim loop beta                    # des impulsions au bon moment d'un rythme
```

Chaque score vient de données que la méthode n'a pas vues, à côté de ce que
donnerait le hasard.

### Savoir s'il faut s'y fier

```bash
lab accuracy      # 74 réponses connues, recalculées sur votre ordinateur
lab check last    # ce résultat tient-il avec un pas de temps plus fin et d'autres tirages aléatoires ?
                  # pour un ajustement : quelles valeurs l'enregistrement détermine-t-il vraiment ?
```

`lab accuracy` compare NeuroLab à des problèmes résolus sur papier, à des nombres
imprimés dans des articles, ainsi qu'à NEURON et NEST. Il montre l'écart pour
chacun : le potentiel d'action que Hodgkin et Huxley ont envoyé le long d'un axone
de calmar en 1952 se propage ici à 18,7 mètres par seconde, et à 18,8 dans leur
article.

Les neurones `lif`, `izhikevich` et `adex` isolés sont vérifiés chaque fois que vous
les simulez. Un pas de temps trop grossier donne des spikes faux sans prévenir, et
ce contrôle le détecte.

### Répéter et comparer

```bash
lab results
lab repeat 3                  # identique, jusqu'au dernier chiffre ?
lab repeat 3 -p I=350         # une seule chose changée
lab compare 1 2               # deux simulations, ou une simulation et un enregistrement
lab export last model.rs      # le même neurone en Rust, ou pour NEURON, NEST, Brian 2
lab import cell.nml           # un modèle NeuroML ou XPPAUT, sous forme de programme à modifier
```

Chaque exécution garde ses réglages, ses données et la commande qui l'a produite,
dans un simple dossier sous `results/`.

Cela fonctionne avec plusieurs simulateurs. Ajoutez deux lignes à un script
Brian 2, NEURON, Nengo, snnTorch ou Neo, et son résultat rejoint la même liste :

```python
import neurolab
neurolab.save(spike_monitor, voltage_monitor, title="My network")
```

### L'étendre, et partager ce que vous avez créé

```bash
lab new tool irregular        # votre propre outil : une fonction Python, qui marche telle quelle
lab tool irregular last       # il a un formulaire, des graphiques et un rapport, comme les autres
lab new reader our-amplifier  # ouvrir un type de fichier que NeuroLab ne connaît pas
lab pack make my-lab          # modèles, outils, blocs, canevas et connectomes dans un seul fichier
lab pack look my-lab.neuropack
```

Le code Python venu de quelqu'un d'autre ne s'exécute jamais avant que vous ayez
dit que vous lui faites confiance.

## Dans le terminal

`lab` ouvre un tableau de bord avec les mêmes outils, un neurone en direct dont
vous tournez les boutons, et vos simulations. `o` ouvre le Studio depuis là, et `?`
affiche toutes les touches.

<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/dashboard.png" alt="Le tableau de bord dans le terminal : un cerveau qui tourne à gauche, ce que vous pouvez faire et vos dernières simulations à droite" width="800">
</p>

```bash
lab example                        # créer un enregistrement pour essayer
lab open data/example-cell.csv     # que contient-il, et est-il propre ?
lab fit data/example-cell.csv      # trouver le neurone modèle qui se comporte comme lui
lab show last --report             # le rapport interactif, dans votre navigateur
lab docs                           # le guide : leçons, méthodes et toutes les commandes
```

## Vos scripts et vos frameworks

```bash
lab new brian2 cortex.py      # partir d'un exemple qui marche
lab run models/cortex.py      # l'exécuter ; dit quoi installer s'il manque quelque chose
lab doctor                    # qu'est-ce qui est installé, et est-ce que ça démarre ?
```

| Touche | Framework | Dossier | L'exemple |
| :-: | :--- | :--- | :--- |
| `1` | JupyterLab | `notebooks/` | Un neurone à partir de zéro, vérifié avec la solution exacte |
| `2` | Brian 2 | `models/` | Un réseau équilibré de 1 000 neurones |
| `3` | NEURON | `models/` | Un corps cellulaire avec une dendrite |
| `4` | Nengo | `models/` | Un groupe de neurones retient deux nombres, le suivant les met au carré |
| `5` | snnTorch | `models/` | Un classifieur à spikes qui apprend |
| `6` | Neo et Elephant | `analysis/` | Statistiques de trains de spikes sur plusieurs essais |

## Avec un assistant IA

`lab mcp` permet à un assistant qui parle le
[Model Context Protocol](https://modelcontextprotocol.io) d'utiliser le même
moteur : il mesure et simule au lieu de deviner. Pour Claude Code :

```bash
claude mcp add neurolab -- lab -w /path/to/your/project mcp
```

Chaque réponse cite la commande qui la reproduit, pour que vous puissiez la
vérifier vous-même.

## Vie privée

NeuroLab n'a ni compte ni télémétrie, et n'envoie rien nulle part. Il n'utilise le
réseau que lorsque vous demandez des données ouvertes avec `lab data get` ou
`lab brain build`. Les rapports sont des fichiers uniques qui s'ouvrent hors ligne.

<details>
<summary><b>Toutes les commandes</b></summary>

<br>

| Commande | Ce qu'elle fait |
| :--- | :--- |
| `lab studio` · `lab` | La fenêtre ; le tableau de bord dans le terminal |
| `lab flow` | Exécuter un canevas sans la fenêtre |
| `lab desktop` | Ajouter NeuroLab au menu de vos applications |
| `lab sim` · `lab models` | Simuler ; lister les modèles, préréglages et paramètres |
| `lab open` · `lab fit` · `lab example` | Enregistrements : regarder, ajuster un neurone, en créer un pour essayer |
| `lab analyze` | Aller plus loin : `cell`, `trains`, `pairs`, `rhythm`, `trigger`, `crowd` |
| `lab check` · `lab accuracy` | Tester une simulation, un enregistrement, ou NeuroLab lui-même |
| `lab phase` · `bifurcation` · `map` · `sensitivity` | Comprendre un modèle |
| `lab sort` · `lab decode` · `lab stim` | Neuro-ingénierie |
| `lab data` | Mesures ouvertes, et enregistrements d'entraînement |
| `lab results` · `show` · `repeat` · `compare` · `export` | Simulations enregistrées |
| `lab brain` | Le cerveau en 3D, et l'atelier : `build`, `tune`, `learn`, `zoom`, `lesion` |
| `lab new` · `run` · `list` · `find` · `editor` | Scripts et notebooks |
| `lab tool` · `lab pack` | Vos propres outils, et un seul fichier pour les partager |
| `lab projects` · `lab doctor` | Changer de projet ; voir ce qui est installé |
| `lab docs` | Leçons, guides et référence |
| `lab shell` | L'invite de commandes classique |
| `lab mcp` | Pour les assistants IA |

`neurolab` est le nom long de `lab`. Les commandes agissent sur le projet où vous
êtes ; `-w <folder>` en choisit un autre. La plupart acceptent `--json`, pour les
scripts.

</details>

<details>
<summary><b>Développement et publication</b></summary>

<br>

```bash
git clone https://github.com/amirhaghani-brain/neuro-lab.git
cd neuro-lab
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

Les tests comparent le moteur à des solutions exactes et, s'ils sont installés, à
Brian 2 et Neo. Ils passent aussi sans aucun framework.

`python tools/appimage/build.py` fabrique l'AppImage. Chaque téléchargement utilisé
est nommé et vérifié par sa somme de contrôle.

La version se trouve dans `src/neurolab/__init__.py`. Changez-la, ajoutez une entrée
à `CHANGELOG.md`, et poussez une étiquette (tag) comme `v0.5.0`. Le workflow de
publication construit le paquet, crée la version sur GitHub et publie sur PyPI
sans mot de passe enregistré.

</details>

## Licence

MIT, voir [LICENSE](https://github.com/amirhaghani-brain/neuro-lab/blob/main/LICENSE).
L'anatomie du cerveau a ses propres conditions et ses propres auteurs :
[SOURCES.md](https://github.com/amirhaghani-brain/neuro-lab/blob/main/src/neurolab/data/SOURCES.md).
