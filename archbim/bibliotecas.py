# SPDX-License-Identifier: GPL-3.0-or-later
"""Bibliotecas em arquivos: componentes do SketchUp, do IngeTrazo e pastas do usuário."""
from __future__ import annotations

import json
import os
from contextlib import contextmanager
from pathlib import Path

from core.paths import app_root, user_log_dir

EXTENSOES = (".skp", ".igz", ".ifc", ".dae", ".obj", ".stl", ".glb", ".gsm", ".rfa", ".3dm", ".kmz")
LIMITE = 3000

SEM_LEITURA = (
    "Objetos do ArchiCAD (.gsm), do SketchUp (.skp), do Rhino (.3dm) e do Google Earth (.kmz) abrem direto.\n\n"
    "Uma biblioteca do ArchiCAD num arquivo só (.lcf) também: use Abrir ou «Importar objeto do ArchiCAD», e os objetos dela "
    "ficam em «Biblioteca ArchiCAD», aqui na lista. O ArchiCAD não precisa estar instalado.\n\n"
    "As famílias do Revit (.rfa) são lidas pelo Revit 2026 ou mais novo, que precisa estar neste computador: o ArchBIM o abre, "
    "converte e guarda as peças em «Famílias do Revit». Depois de convertidas, elas abrem também sem o Revit: "
    "basta levar a pasta Documentos\\ArchBIM\\Biblioteca Revit para o outro computador.\n\n"
    "Para usar uma família sem ter o Revit 2026:\n"
    "1. Noutro computador com o Revit, coloque a peça num projeto vazio.\n"
    "2. Exporte em IFC.\n"
    "3. Salve o IFC numa pasta sua e adicione a pasta aqui, em «Adicionar pasta».")


def _arquivo_pastas() -> Path:
    return user_log_dir() / "biblioteca_pastas.json"


def pastas_do_usuario() -> list:
    try:
        return [Path(p) for p in json.loads(_arquivo_pastas().read_text(encoding="utf-8")) if isinstance(p, str)]
    except (OSError, ValueError, TypeError):
        return []


def adicionar_pasta(pasta) -> None:
    atuais = [str(p) for p in pastas_do_usuario()]
    if str(Path(pasta)) in atuais:
        return
    destino = _arquivo_pastas()
    novo = destino.with_suffix(".tmp")
    novo.write_text(json.dumps([*atuais, str(Path(pasta))], ensure_ascii=False), encoding="utf-8")
    novo.replace(destino)


def pastas_sketchup() -> list:
    """Pasta de componentes de cada SketchUp instalado, da versão mais nova para a mais antiga."""
    base = Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "SketchUp"
    return sorted(base.glob("SketchUp */SketchUp/Components"), reverse=True)


def pastas() -> list:
    """[(título, pasta)] só das que existem."""
    saida = [(f"{p.parent.parent.name} - componentes", p) for p in pastas_sketchup()[:1]]
    from . import gsm, revit
    saida.append(("Famílias do Revit", revit.pasta_da_biblioteca()))
    try:
        saida += [(f"Biblioteca ArchiCAD: {p.name}", p) for p in sorted(gsm.pasta_da_biblioteca().iterdir())]
    except OSError:                                     # nenhuma foi importada ainda
        pass
    saida += [(f"Minha pasta: {p.name or p}", p) for p in pastas_do_usuario()]
    try:
        from core import user_library
        saida += [(f"Componentes do IngeTrazo: {Path(p).name}", Path(p)) for p in user_library.folders()]
    except Exception:  # noqa: BLE001 - sem as pastas do IngeTrazo a lista segue
        pass
    saida.append(("Componentes prontos (base)", app_root() / "resources" / "components"))
    return [(t, p) for t, p in saida if p.is_dir()]


def listar(pasta, profundidade=4, saldo=None) -> dict:
    """{"pastas": {nome: ...}, "arquivos": [caminhos]} com os formatos que o ArchBIM abre."""
    from .gsm import SEM_DESENHO
    saldo = [LIMITE] if saldo is None else saldo
    no = {"pastas": {}, "arquivos": []}
    try:
        entradas = sorted(os.scandir(pasta), key=lambda e: e.name.lower())
    except OSError:
        return no
    for e in entradas:
        if saldo[0] <= 0:
            break
        try:
            if e.name == SEM_DESENHO:
                continue
            if e.is_dir(follow_symlinks=False) and profundidade > 0:
                filho = listar(e.path, profundidade - 1, saldo)
                if filho["pastas"] or filho["arquivos"]:
                    no["pastas"][e.name] = filho
            elif e.is_file() and Path(e.name).suffix.lower() in EXTENSOES:
                no["arquivos"].append(Path(e.path))
                saldo[0] -= 1
        except OSError:
            continue
    return no


@contextmanager
def _como_dxf(caminho):
    """O DWG convertido num DXF temporário; o DXF, ele mesmo."""
    if Path(caminho).suffix.lower() == ".dxf":
        yield Path(caminho)
        return
    from formats.dwg_bridge import DwgConverter, discard_temp_dxf, have_dwg_support
    if not have_dwg_support():
        raise ValueError("o conversor de DWG não está nesta instalação; salve o desenho como DXF")
    dxf = DwgConverter().convert(Path(caminho))
    try:
        yield dxf
    finally:
        discard_temp_dxf(dxf)


def unidade_do_cad(caminho) -> float:
    """Metros por unidade que o desenho sugere; 0 se ele não diz."""
    from formats.dxf_in import open_document, suggest_unit_scale
    with _como_dxf(caminho) as dxf:
        return suggest_unit_scale(open_document(dxf))[0] or 0.0


def carregar(caminho, escala=1.0, avisos=None):
    """O arquivo lido numa cena própria; levanta exceção se não der para ler. ``avisos`` recebe o que ficou de fora."""
    from core.scene import Scene

    caminho = Path(caminho)
    ext = caminho.suffix.lower()
    cena = Scene()
    if ext == ".skp":
        from formats.skp import apply_payload, parse_skp
        apply_payload(cena, parse_skp(caminho))
    elif ext == ".igz":
        from formats import igz
        igz.load_into(cena, caminho)
    elif ext == ".ifc":
        from . import ifc_importar
        cena.groups = list(ifc_importar.ler(caminho))
    elif ext == ".dae":
        from formats.dae import load_dae
        load_dae(cena, caminho)
    elif ext == ".glb":
        from formats.glb import load_glb
        load_glb(cena, caminho)
    elif ext == ".obj":
        from formats.obj import load_obj
        load_obj(cena, caminho, scale=escala)
    elif ext == ".stl":
        from formats.stl import load_stl
        load_stl(cena, caminho, scale=escala)
    elif ext in (".gsm", ".3dm", ".kmz"):
        from . import gsm, kmz, rhino
        faltou = {".gsm": gsm, ".3dm": rhino, ".kmz": kmz}[ext].carregar(cena, caminho)
        if faltou and not cena.groups:
            raise ValueError("; ".join(faltou))
        if avisos is not None:
            avisos.extend(faltou)
    elif ext in (".dxf", ".dwg"):
        from formats.dxf_in import load_dxf
        with _como_dxf(caminho) as dxf:
            cena.deslocado = load_dxf(cena, dxf, scale=escala, name=caminho.stem).get("offset") or (0.0, 0.0, 0.0)
    else:
        raise ValueError("formato não aceito na biblioteca")
    return cena


def componente(cena_destino, caminho, escala=1.0, avisos=None):
    """O arquivo como um componente pronto para colocar; None se não tiver geometria."""
    from core.insert import import_document_as_component

    comp = import_document_as_component(cena_destino, carregar(caminho, escala, avisos), Path(caminho).stem)
    if comp is not None:
        comp.source = Path(caminho).name
    return comp
