#!/usr/bin/env python3
"""wolf3 ("utilities") wrapper for the shared generator in wolf/build.py."""
import pathlib
import runpy
import sys

GEN = pathlib.Path(__file__).resolve().parent.parent / "wolf" / "build.py"
sys.argv = [str(GEN), "--instance", "wolf3"] + sys.argv[1:]
runpy.run_path(str(GEN), run_name="__main__")
