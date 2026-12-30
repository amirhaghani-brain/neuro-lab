"""``python -m neurolab`` does the same as ``neurolab``.

NeuroLab also starts itself by the path of this file. Then the folder that it is
started in is not searched for modules, so a script of yours that is called
``random.py`` never takes the place of Python's own.
"""

import sys

if __name__ == "__main__" and not __package__:
    from os.path import abspath, dirname

    home = dirname(dirname(abspath(__file__)))
    sys.path[0:1] = []
    if home not in sys.path:
        sys.path.append(home)

if __name__ == "__main__":
    from neurolab.cli import main

    main(prog_name="neurolab")
