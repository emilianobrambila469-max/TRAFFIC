"""
Abre la ventana del compilador TRAFFIC con doble clic.
Equivale a ejecutar, desde esta carpeta:  python -m traffic.gui
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from traffic.gui import main  # noqa: E402

main()
