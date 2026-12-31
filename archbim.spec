# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller do ArchBIM (Windows, pasta). Derivado de ingetrazo.spec. Use construir.py."""
import ast
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules

ROOT = Path(SPECPATH).resolve()

datas = [
    ('resources/shaders/*.vert', 'resources/shaders'),
    ('resources/shaders/*.frag', 'resources/shaders'),
    ('resources/shaders/*.geom', 'resources/shaders'),
    ('resources/blender/*.py', 'resources/blender'),
    ('resources/preview/*.npz', 'resources/preview'),
    ('resources/icons/*.png', 'resources/icons'),
    ('resources/icons/*.ico', 'resources/icons'),
    ('resources/icons/mimetypes/*.ico', 'resources/icons/mimetypes'),
    ('resources/mime/*.xml', 'resources/mime'),
    ('resources/colors/*.json', 'resources/colors'),
    ('resources/bim/*.json', 'resources/bim'),
    ('resources/textures/*.png', 'resources/textures'),
    ('resources/textures/library.json', 'resources/textures'),
    ('resources/revit/*', 'resources/revit'),
    ('resources/ui/*.state', 'resources/ui'),
    ('resources/textures/library', 'resources/textures/library'),
    ('resources/components/*.igz', 'resources/components'),
    ('resources/components/*.json', 'resources/components'),
    ('resources/components/SOURCES.md', 'resources/components'),
    ('resources/components/*.png', 'resources/components'),
    ('resources/components/thumbs/*.png', 'resources/components/thumbs'),
    ('i18n/*.json', 'i18n'),
    ('plugins/*.py', 'plugins'),
    ('examples/extensions', 'examples/extensions'),
    ('scripts/ingetrazo_mcp.py', 'scripts'),
    ('vendor/libredwg/bin/*', 'vendor/libredwg/bin'),
    ('vendor/libredwg/SOURCES.md', 'vendor/libredwg'),
]
# Extensões em pasta que vêm com a base (Render Studio): lidas por caminho, vão inteiras.
for pasta in sorted((ROOT / 'plugins').iterdir()):
    if (pasta / '__init__.py').is_file():
        datas.append((f'plugins/{pasta.name}', f'plugins/{pasta.name}'))
for opcional in ('resources/styles', 'resources/fonts'):
    if (ROOT / opcional).is_dir():
        datas.append((opcional, opcional))


def importados(arquivos):
    """Tudo que os arquivos carregados por caminho importam: a análise estática não os vê."""
    achados = set()
    for arq in arquivos:
        for no in ast.walk(ast.parse(Path(arq).read_text(encoding='utf-8'))):
            if isinstance(no, ast.Import):
                nomes = [(a.name, []) for a in no.names]
            elif isinstance(no, ast.ImportFrom) and no.module and not no.level:
                nomes = [(no.module, [a.name for a in no.names])]
            else:
                continue
            for modulo, itens in nomes:
                if modulo.split('.')[0] in ('ingetrazo_core',):
                    continue
                achados.add(modulo)
                for item in itens:      # «from core import ai»: o item também pode ser um módulo
                    p = ROOT.joinpath(*modulo.split('.'), item)
                    if p.with_suffix('.py').is_file() or (p / '__init__.py').is_file():
                        achados.add(modulo + '.' + item)
    return sorted(achados)


plugins = [*(ROOT / 'plugins').rglob('*.py'), *(ROOT / 'examples/extensions').rglob('*.py'),
           ROOT / 'scripts/ingetrazo_mcp.py']
hiddenimports = importados(plugins)
hiddenimports += ['PySide6.QtOpenGL', 'PySide6.QtOpenGLWidgets', 'PySide6.QtNetwork', 'PySide6.QtMultimedia',
                  'PySide6.QtSvg', 'core.text3d', 'core.textlabel', 'core._native', 'core.solids', 'tools.solid_tools',
                  'manifold3d', 'truststore', 'rhino3dm', 'formats.clip', 'formats.gltf', 'tools.place_group', 'tools.paste',
                  'georef.points', 'georef.terrain', 'georef.dem', 'georef.profile']
hiddenimports += collect_submodules('ezdxf') + collect_submodules('archbim')
datas += collect_data_files('ezdxf')
# IFC e SKP: pacotes com dados e extensões nativas
binaries = []
for pacote in ('ifcopenshell', 'shapely', 'openskp', 'mapbox_earcut', 'defusedxml'):
    d, bi, h = collect_all(pacote, filter_submodules=lambda n: '.tests' not in n and not n.startswith('shapely.plotting'),
                           on_error='ignore')
    datas += d
    binaries += bi
    hiddenimports += h

a = Analysis(['main.py'], pathex=[str(ROOT)], binaries=binaries, datas=datas, hiddenimports=hiddenimports,
             excludes=['tkinter', 'matplotlib', 'pandas', 'IPython', 'jupyter', 'numpy.tests', 'pytest', 'PySide6.QtWebEngineCore', 'PySide6.QtWebEngineWidgets', 'PySide6.QtQml',
                       'PySide6.QtQuick', 'PySide6.Qt3DCore', 'PySide6.QtCharts', 'PySide6.QtDataVisualization'])
# DLLs do conversor DWG ficam só ao lado do dwg2dxf.exe; OpenSSL do Qt fora (o Windows usa schannel).
a.binaries = [b for b in a.binaries
              if not (Path(b[0]).name.lower() in ('libredwg-0.dll', 'libiconv-2.dll') and Path(b[0]).parent == Path('.'))
              and Path(b[0]).name.lower() not in ('qopensslbackend.dll', 'libssl-3-x64.dll', 'libcrypto-3-x64.dll')]
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='ArchBIM', console=False, upx=False,
          icon=str(ROOT / 'resources/icons/archbim.ico'))
coll = COLLECT(exe, a.binaries, a.datas, name='ArchBIM', upx=False)
