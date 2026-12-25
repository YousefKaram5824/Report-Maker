# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['hmis_jrxml_studio_5.py'],
    pathex=[],
    binaries=[],
    datas=[('hmis_jrxml_studio/archetypes', 'hmis_jrxml_studio/archetypes'), ('hmis_jrxml_studio/fragments', 'hmis_jrxml_studio/fragments'), ('hmis_jrxml_studio/rag/*.json', 'hmis_jrxml_studio/rag')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='ReportMaker',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='ReportMaker',
)
