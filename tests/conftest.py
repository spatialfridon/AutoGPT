import sys
from pathlib import Path

# Make the repository root importable (cap_alerts package) without installing it.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
