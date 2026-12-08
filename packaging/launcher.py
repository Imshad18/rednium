"""Entry point for the packaged app (Windows .exe / Linux binary).
Double-click starts Rednium and opens the UI in your browser."""
import sys

from rednium.cli import main

if __name__ == "__main__":
    main(sys.argv[1:])
