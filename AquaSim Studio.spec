# -*- mode: python ; coding: utf-8 -*-


from pathlib import Path
import sys

version='1.5.3'
# Ship only known runtime assets, even when the build directory has local files.
datas = [('style.qss', '.')]
def include(folder, names):
    for name in names:
        path = Path(folder) / name
        if path.is_symlink() or not path.is_file():
            raise ValueError(f'Missing or linked runtime asset: {path}')
        datas.append((str(path), str(folder)))

include('.', ('LICENSE', 'DISCLAIMER.md', 'THIRD_PARTY.md', 'SECURITY.md'))
include('web', ('LICENSE-three.txt', 'camera.js', 'environment.js', 'index.html',
                'model.js', 'scene.js', 'three.min.js'))
include('assets', ('Aqua.icns', 'Aqua.png'))
if sys.platform == 'darwin':
    project = Path('renderer_lab/godot')
    include(project, ('project.godot', 'Live.tscn', 'Live.gd', 'CameraRig.gd',
                      'Conveyor.gd', 'Preview.gd', 'Lake.gd'))
    include(project / 'baked', ('boat.bin', 'bottle.bin', 'buoy.bin', 'can.bin',
            'coast.bin', 'hull.bin', 'sky.bin', 'vessel.bin', 'water.bin',
            'meshes.json', 'noise.rgba', 'sky.gdshader', 'solid.gdshader', 'water.gdshader'))

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['scipy', 'matplotlib', 'tkinter'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='AquaSim Studio',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['assets/Aqua.icns'],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='AquaSim Studio',
)
app = BUNDLE(
    coll,
    name='AquaSim Studio.app',
    icon='assets/Aqua.icns',
    bundle_identifier='tr.aquasim.studio',
    version=version,
    info_plist={'CFBundleShortVersionString': version, 'CFBundleDisplayName':'AquaSim Studio',
                'NSHighResolutionCapable':True, 'LSApplicationCategoryType':'public.app-category.education'},
)
