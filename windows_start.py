"""Portable Windows entry point for -I mode. Resolve imports from the application only."""
from pathlib import Path
import os
import sys

if __name__ == '__main__':
    directory = Path(__file__).resolve().parent
    sys.path.insert(0, str(directory))
    if os.name == 'nt':
        # pythonw.exe has no console. Some optional packages write progress.
        if sys.stdout is None:
            sys.stdout = open(os.devnull, 'w', encoding='utf-8')
        if sys.stderr is None:
            sys.stderr = open(os.devnull, 'w', encoding='utf-8')
    from jarvis_v10 import main
    main()
