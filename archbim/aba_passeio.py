# SPDX-License-Identifier: GPL-3.0-or-later
"""Aba e menu «Passeio»: andar pelo modelo com o engenheiro 3D ou pela câmera (comandos da base)."""
from PySide6.QtCore import QTimer
from PySide6.QtGui import QAction

NAVEGACAO = "Câmera/Navegação/"
SAIR = NAVEGACAO + "Sair do passeio"
CAMERA = ("position_camera", "walk", "look_around", "first_person")


def _ligar(c, acao):
    """Passeio é em 3D: na planta, nas elevações e nos cortes o modelo está cortado."""
    if c.vista_aberta()[0] not in (None, "3d"):
        c.tres_d()
    acao.trigger()
    c.janela.viewport.setFocus()            # as teclas de andar vão para a vista


def sair(c):
    """Encerra o passeio antes de outra vista mexer na câmera; sem passeio, não faz nada."""
    acao = c.menus.get(SAIR)
    if acao is not None:
        acao.trigger()                      # desligada fora do passeio
    if c.janela.viewport.active_tool in [c.janela._tools[k] for k in CAMERA]:
        c.janela._activate_tool("select")


def grupos(c):
    def em_3d(nome, curto):
        """Comando da base que precisa do 3D; None se a extensão dele foi desligada."""
        base = c.menus.get(NAVEGACAO + nome)
        if base is None:
            return None
        a = QAction(base.icon(), nome, c.janela)
        a.setToolTip(base.statusTip() or nome)
        a.triggered.connect(lambda _=False: QTimer.singleShot(0, lambda: _ligar(c, base)))
        return nome, curto, "", a

    def da_base(nome, curto):
        base = c.menus.get(NAVEGACAO + nome)
        return None if base is None else (nome, curto, "", base)

    grupos = [
        ("Engenheiro 3D", [em_3d("Percorrer o modelo", "Percorrer\no modelo"),
                           da_base("Sentar / levantar", "Sentar ou\nlevantar"),
                           da_base("Sair do passeio", "Sair do\npasseio")]),
        ("Câmera", [em_3d("Posicionar Câmera", "Posicionar\ncâmera"),
                    em_3d("Andar", "Andar"),
                    em_3d("Olhar ao Redor", "Olhar\nao redor"),
                    em_3d("Primeira Pessoa", "Primeira\npessoa")]),
        ("Voltar", [("Vista anterior", "Vista\nanterior", "voltar", "Câmera/Vista anterior"),
                    ("Próxima vista", "Próxima\nvista", "avancar", "Câmera/Próxima vista")])]
    return [(titulo, [i for i in itens if i]) for titulo, itens in grupos if any(itens)]
