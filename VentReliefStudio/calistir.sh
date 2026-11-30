#!/bin/sh
# Creates a local virtual environment on first use, then starts the application.
set -e
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
    python3 -m venv .venv
fi
if ! .venv/bin/python -c "from PyQt6 import QtWidgets; import numpy, scipy.integrate, pyqtgraph" 2>/dev/null; then
    if [ -d wheelhouse ]; then
        .venv/bin/python -m pip install --no-index --find-links wheelhouse -r requirements.txt
    else
        .venv/bin/python -m pip install -r requirements.txt
    fi
fi
exec .venv/bin/python app.py "$@"
