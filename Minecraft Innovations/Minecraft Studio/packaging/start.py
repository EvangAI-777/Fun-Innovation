"""Where mcstudio.exe starts. A double-click opens the window, and in a terminal it is the same tool as ``mcstudio``."""

import sys

from mcstudio.cli import main

if len(sys.argv) == 1:
    sys.argv.append("window")
elif len(sys.argv) == 2 and sys.argv[1].lower().endswith(".json"):
    sys.argv.insert(1, "window")  # a project was dropped on the icon
main()
