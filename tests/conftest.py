import sys
from pathlib import Path

# The actuator lives in box/ (it runs inside the box image as the top-level package `actuator`).
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "box"))
