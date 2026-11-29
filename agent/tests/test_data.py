import subprocess
import sys

from conftest import ROOT


def test_data_valid():
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "validate_data.py")], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout
