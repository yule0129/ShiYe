"""Plog v2 training entry point. Sealed event/person trainers are untouched."""
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
from backend.train_plog_v2 import main
if __name__=='__main__':main()
