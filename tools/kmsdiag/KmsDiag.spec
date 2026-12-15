from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules


source_dir = Path(SPECPATH).resolve()
analysis = Analysis(
    [str(source_dir / "kmsdiag.py")],
    pathex=[str(source_dir)],
    binaries=[],
    datas=[(str(source_dir / "KmsCatalog.xml"), ".")],
    hiddenimports=collect_submodules("dns.rdtypes"),
)
pyz = PYZ(analysis.pure)
exe = EXE(
    pyz,
    analysis.scripts,
    analysis.binaries,
    analysis.datas,
    [],
    name="KmsDiag",
    console=True,
    upx=False,
)
