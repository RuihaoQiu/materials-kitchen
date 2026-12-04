"""Deprecated entry point kept for existing habits; use `mk` or `python -m materials_kitchen`."""

from materials_kitchen.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
