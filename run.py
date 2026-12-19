"""Launcher: enter the control directory and run app.py."""
import os
import runpy
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
PYLIBS = os.path.join(BASE, "pylibs")
if os.path.isdir(PYLIBS):
    sys.path.insert(0, PYLIBS)
CONTROL = os.path.join(BASE, "control")
sys.path.insert(0, CONTROL)
os.chdir(CONTROL)
runpy.run_path(os.path.join(CONTROL, "app.py"), run_name="__main__")
