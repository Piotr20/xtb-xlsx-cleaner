"""
Entry point for running the package as a module.

Usage:
    python -m xtb_cleaner [OPTIONS] [FILES]...
    uv run python -m xtb_cleaner [OPTIONS] [FILES]...
"""

from .cli import main

if __name__ == "__main__":
    main()

