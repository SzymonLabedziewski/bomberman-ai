import subprocess
import sys


def test_server_import_does_not_require_analysis_dependencies():
    code = """
import importlib.abc
import sys

class BlockAnalysisImports(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split(".", 1)[0] in {"matplotlib", "pandas"}:
            raise ModuleNotFoundError(f"Unexpected analysis dependency import: {fullname}")
        return None

sys.meta_path.insert(0, BlockAnalysisImports())
import bomberman.server
"""
    result = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        check=False,
        text=True,
    )

    assert result.returncode == 0, result.stderr
