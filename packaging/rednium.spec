# PyInstaller spec: pyinstaller packaging/rednium.spec
import sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules, collect_data_files

root = Path(SPECPATH).parent
hidden = collect_submodules("uvicorn") + collect_submodules("websockets") + ["rednium.server", "yaml"]
datas = [(str(root / "rednium" / "ui"), "rednium/ui"), (str(root / "rednium" / "data"), "rednium/data")]
try:  # browser targets: bundle the Playwright driver; it drives the installed Chrome or Edge
    import playwright  # noqa: F401
    hidden += collect_submodules("playwright")
    datas += collect_data_files("playwright")
except ImportError:
    pass

a = Analysis([str(root / "packaging" / "launcher.py")], pathex=[str(root)], datas=datas, hiddenimports=hidden,
             excludes=["tkinter", "matplotlib", "numpy", "PIL", "pytest"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name="Rednium", console=True, upx=False,
          icon=str(root / "packaging" / "icon.ico"))
