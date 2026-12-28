# Builds mcstudio.exe: one file that needs no Python. Run it from the Studio's folder:
#   pip install pyinstaller && pyinstaller packaging/mcstudio.spec
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

a = Analysis(
    ["start.py"],
    pathex=["../src"],
    datas=collect_data_files("mcstudio"),
    hiddenimports=collect_submodules("mcstudio"),
    excludes=["pytest"],
)
# The terminal it is started from stays usable. After a double-click there is none, and its own one is hidden
exe = EXE(PYZ(a.pure), a.scripts, a.binaries, a.datas, name="mcstudio", icon="chicken.ico", console=True, hide_console="hide-early", upx=False)
