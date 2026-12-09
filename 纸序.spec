# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

from PyInstaller.utils.win32 import versioninfo as vi


root = Path(SPECPATH)
strings = {
    "FileDescription": "纸序 Word 排版工具",
    "FileVersion": "2.2.0",
    "ProductName": "纸序",
    "ProductVersion": "2.2.0",
    "OriginalFilename": "纸序.exe",
}
version = vi.VSVersionInfo(
    ffi=vi.FixedFileInfo(filevers=(2, 2, 0, 0), prodvers=(2, 2, 0, 0), fileType=1),
    kids=[
        vi.StringFileInfo([vi.StringTable("080404B0", [
            vi.StringStruct(key, value) for key, value in strings.items()
        ])]),
        vi.VarFileInfo([vi.VarStruct("Translation", [2052, 1200])]),
    ],
)

app = Analysis(
    [str(root / "app.py")],
    datas=[(str(root / "web"), "web"), (str(root / "assets" / "sample.docx"), "assets")],
)
exe = EXE(
    PYZ(app.pure), app.scripts, app.binaries, app.datas,
    name="纸序", console=False, icon=str(root / "assets" / "icon.ico"), version=version,
)
