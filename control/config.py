"""Deployment configuration for the single-PC setup.

Every value can be overridden with an environment variable. Nothing here is
specific to one machine; do not commit a customised copy with real addresses
or credentials.
"""
import os
import shutil
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(BASE)
# Optional folder for a wheel-unpacked dependency bundle (not needed with pip).
PYLIBS = os.path.join(PROJECT, "pylibs")
DESKTOP_DIR = os.path.join(PROJECT, "desktop")

# Recording work directory. Keep the path ASCII: OpenCV cannot open non-ASCII
# paths on Windows, which breaks the template match in desktop/Clipper.py.
WORK_DIR = os.environ.get("CS2_WORK_DIR", os.path.join(PROJECT, "records"))
MIDI_DIR = os.environ.get("CS2_MIDI_DIR", os.path.join(PROJECT, "midi"))

# ESP32 BadUSB endpoint. The firmware advertises remote-hid.local via mDNS;
# mDNS can take ~3 s to resolve, so a fixed DHCP reservation + CS2_ESP32_URL
# is recommended for timing-sensitive runs.
ESP32_URL = os.environ.get("CS2_ESP32_URL", "http://remote-hid.local/run")

# OBS WebSocket 5.x (OBS 28+). When CS2_OBS_PASSWORD is unset the password is
# read from the local OBS profile at runtime and never written to this repo.
def _obs_ws_config():
    path = os.path.join(os.environ.get("APPDATA", ""), "obs-studio",
                        "plugin_config", "obs-websocket", "config.json")
    try:
        import json
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


_OBS_CFG = _obs_ws_config()
OBS_IP = os.environ.get("CS2_OBS_IP", "127.0.0.1")
OBS_PORT = int(os.environ.get("CS2_OBS_PORT", _OBS_CFG.get("server_port") or 4455))
OBS_PASSWORD = os.environ.get("CS2_OBS_PASSWORD", _OBS_CFG.get("server_password") or "")

# Python used for the desktop-side scripts (defaults to this interpreter).
PYTHON = os.environ.get("CS2_PYTHON", sys.executable)

# ffmpeg / ffprobe in PATH, or override with CS2_FFMPEG / CS2_FFPROBE.
FFMPEG = os.environ.get("CS2_FFMPEG") or shutil.which("ffmpeg") or "ffmpeg"
FFPROBE = os.environ.get("CS2_FFPROBE") or shutil.which("ffprobe") or "ffprobe"


def ensure_pylibs():
    """Make an optional wheel-unpacked package dir importable."""
    if os.path.isdir(PYLIBS) and PYLIBS not in sys.path:
        sys.path.insert(0, PYLIBS)
    if os.path.isdir(PYLIBS):
        os.environ.setdefault("PYTHONPATH", PYLIBS)
