"""Regenerate figures from the active models' measured reports."""
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend.fix_academic_figures import main

if __name__ == '__main__':
    main()
