# SPDX-License-Identifier: GPL-3.0-or-later
"""Aba e menu «Passeio»: andar pelo modelo com o engenheiro 3D ou pela câmera (comandos da base)."""
import copy
import math
import sys

from PySide6.QtCore import QTimer
from PySide6.QtGui import QAction

from core.history import _dirty_group_chunks
from core.interact import points_of

from . import elementos as E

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


# ---- portas e janelas do ArchBIM durante o passeio do engenheiro (F, botão Y do controle ou clique) ----
def _abre(g):
    d = E.dados(g)
    return bool(d and d["tipo"] in E.VAOS and E.graus_aberta(d["tipo"], d) and not getattr(g, "locked", False))


class _Folha:
    """Abre ou fecha a folha só durante o passeio; ``undo`` devolve a porta como estava no projeto."""

    def __init__(self, g):
        d = copy.deepcopy(E.dados(g))
        d["graus"] = 0.0 if d.get("graus", 0.0) > 0 else E.graus_aberta(d["tipo"], d)
        nova = E._grupo(d, getattr(E.G, d["tipo"])(d), g.layer, g.xform)
        self.g, self.antes, self.depois = g, (g.mesh, g.ext), (nova.mesh, {**g.ext, E.CHAVE: d})

    def _por(self, cena, estado):
        self.g.mesh, self.g.ext = estado
        _dirty_group_chunks(cena)
        cena.version += 1

    def do(self, cena):
        self._por(cena, self.depois)

    def undo(self, cena):
        self._por(cena, self.antes)


def ligar_portas():
    """Ensina o passeio da base a abrir portas e janelas do ArchBIM; sem a extensão, não há o que ligar."""
    modulo = sys.modules.get("ingetrazo_plugin_walkthrough.walker")
    if modulo is None or hasattr(modulo.Walk, "_archbim"):
        return
    Walk = modulo.Walk
    Walk._archbim = True
    da_base, acionar, clicar = Walk._door_ahead, Walk._work, Walk._click_at

    def porta_a_frente(self):
        caminho = da_base(self)
        if caminho is not None:
            return caminho
        perto = []
        for g in self.app.scene.groups:
            if not _abre(g) or not self.app.scene.entity_visible(g):
                continue
            pts = points_of([g])
            longe = self._far(pts)
            meio = (pts.min(axis=0) + pts.max(axis=0))[:2] / 2 - self.pos[:2]
            tamanho = math.hypot(*meio)
            frente = meio[0] * math.cos(self.heading) + meio[1] * math.sin(self.heading)
            if longe <= modulo.DOOR_REACH and (tamanho <= 0.3 or frente >= 0.25 * tamanho):     # como a base: não ao lado nem atrás
                perto.append((longe, len(perto), g))
        return [min(perto)[2]] if perto else None

    def acionar_peca(self, caminho):
        if not caminho or not _abre(caminho[-1]):
            return acionar(self, caminho)
        folha = _Folha(caminho[-1])
        self._look_only(folha.do)
        self._doors.append(folha)               # a base desfaz tudo ao sair do passeio

    def clicar_na_peca(self, x, y):
        g = self.app.viewport.pick_group(x, y)
        if g is not None and _abre(g):
            if self._far(points_of([g])) <= self.CLICK_REACH:
                self._work([g])
            return
        clicar(self, x, y)

    Walk._door_ahead, Walk._work, Walk._click_at = porta_a_frente, acionar_peca, clicar_na_peca


def grupos(c):
    ligar_portas()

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
