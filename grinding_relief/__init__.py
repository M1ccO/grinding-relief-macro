"""Grinding Relief macro package for FreeCAD 1.1."""

__version__ = "0.3.0"


def run():
    """Launch the GUI lazily so the geometry core remains headless-testable."""
    from .ui import run as run_ui

    return run_ui()
