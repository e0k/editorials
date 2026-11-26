"""python -m editorials update   read the sources and save new editorials
python -m editorials build    build the site into _site/
"""

import sys

from . import build, update

COMMANDS = {"update": update.run, "build": build.run}

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in COMMANDS:
        print(__doc__)
        sys.exit(1)
    COMMANDS[sys.argv[1]]()
