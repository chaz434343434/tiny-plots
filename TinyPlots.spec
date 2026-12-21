# PyInstaller recipe for one windowed TinyPlots.exe. Use tools/build_release.py to run it.
import sys

from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct,
                                                 StringTable, VarFileInfo, VarStruct, VSVersionInfo)

sys.path.insert(0, SPECPATH)
from game.version import VERSION

numbers = (*map(int, VERSION.split(".")), 0)
version = VSVersionInfo(
    ffi=FixedFileInfo(filevers=numbers, prodvers=numbers),
    kids=[StringFileInfo([StringTable("040904B0", [
              StringStruct("FileDescription", "Tiny Plots"), StringStruct("FileVersion", VERSION),
              StringStruct("ProductName", "Tiny Plots"), StringStruct("ProductVersion", VERSION),
              StringStruct("CCGame", "tiny-plots"),      # how the CC Game Launcher finds it
              StringStruct("OriginalFilename", "TinyPlots.exe")])]),
          VarFileInfo([VarStruct("Translation", [1033, 1200])])])

analysis = Analysis(
    ["main.py"],
    pathex=[SPECPATH],
    datas=[("assets", "assets"), ("data", "data")],
    excludes=["PIL", "numpy", "pytest", "tkinter", "setuptools", "pygame.docs",
              "pygame.examples", "pygame.tests"],
)
exe = EXE(
    PYZ(analysis.pure), analysis.scripts, analysis.binaries, analysis.datas,
    name="TinyPlots", console=False, upx=False, icon="tools/icon.ico", version=version,
)
