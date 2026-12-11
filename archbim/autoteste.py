# SPDX-License-Identifier: GPL-3.0-or-later
"""Autoteste do programa empacotado: ArchBIM.exe --new-window --autoteste <relatório>."""
from __future__ import annotations

import os
import sys
import tempfile
import traceback
from pathlib import Path


def sair(codigo: int):
    """Encerra sem desmontar a janela GL de teste, o que às vezes quebra dentro das DLLs gráficas."""
    if os.name == "nt":
        import ctypes
        k = ctypes.windll.kernel32
        k.GetCurrentProcess.restype = ctypes.c_void_p
        k.TerminateProcess(ctypes.c_void_p(k.GetCurrentProcess()), codigo)
    os._exit(codigo)


def _testes(janela, confere):
    from PySide6.QtGui import QVector3D

    from core.history import History
    from core.paths import app_root
    from core.scene import Scene
    from formats import dwg_bridge, ifc, skp_out
    from formats.skp import apply_payload, backends_status, parse_skp

    from . import converter, ifc_importar
    from . import elementos as E

    c = janela._casca
    confere("tela montada", not c.faltando)
    s = Scene()
    h = History(s)
    p = E.criar(s, h, "parede", pontos=[[0, 0], [5, 0]], espessura=0.2)
    E.inserir_vao(s, h, "porta", p, QVector3D(1.5, -0.1, 1.0))
    confere("parede com porta", len(E.todos(s)) == 2)
    outro = Scene()
    E.criar(outro, History(outro), "objeto", ponto=[0, 0], peca="cama", largura=1.4, profundidade=1.95, altura=1.0)
    confere("auxílios de desenho", janela._casca.acao_polar is not None and not janela._casca.barra_auxilios.isHidden())
    confere("biblioteca paramétrica", len(E.BIBLIOTECA) > 200 and len(E.todos(outro)) == 1)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        arq = Path(tmp) / "t.ifc"
        ifc.save_ifc(s, arq)
        confere("IFC grava e lê", len(ifc_importar.ler(arq)) == 2)
        arq = Path(tmp) / "t.skp"
        confere("leitor SKP presente", all(ok for _, ok in backends_status()))
        skp_out.save_skp(s, arq)
        outra = Scene()
        apply_payload(outra, parse_skp(arq))
        confere("SKP grava e lê", bool(outra.groups))
        itens = converter.analisar(outra)
        convertidos, _ = converter.converter(outra, History(outra), itens)
        confere("Converter em BIM", convertidos == 1)
    confere("conversor de DWG", dwg_bridge.find_dwg2dxf() is not None)
    confere("componentes da base", any((app_root() / "resources" / "components").glob("*.igz")))


def rodar(janela, relatorio):
    from core import _native

    linhas, falhas = [], []

    def confere(nome, ok):
        linhas.append(("ok      " if ok else "FALHOU  ") + nome)
        if not ok:
            falhas.append(nome)

    try:
        _testes(janela, confere)
    except BaseException:  # noqa: BLE001 - qualquer erro vai para o relatório
        linhas.append(traceback.format_exc())
        falhas.append("exceção")
    linhas.append("FALHA" if falhas else "OK")
    Path(relatorio).write_text("\n".join(linhas) + "\n", encoding="utf-8")
    sys.stdout and sys.stdout.flush()
    # sai antes do 1º quadro: sem isto a base conta partida falha e desliga o motor Rust no perfil
    _native.start_ok()
    sair(1 if falhas else 0)
