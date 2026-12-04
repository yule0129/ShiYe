"""Compatibility entry point for the current cross-view relation trainer."""
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend.train_e2e_national_grade import main

if __name__ == '__main__':
    main()
