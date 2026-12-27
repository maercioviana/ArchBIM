# SPDX-License-Identifier: GPL-3.0-or-later
"""Aba e menu «Modelagem 3D»: sólidos, aberturas e peças que abrem da base, para o que não é elemento BIM."""
from PySide6.QtGui import QAction

from core import live_cut, solids
from core.hinges import hinge_of

from . import elementos as E

AVISO = ("Elemento do ArchBIM não entra em booleana viva: a próxima edição dos parâmetros apagaria o resultado. "
         "Use porta, janela ou Furo na laje")
_conferir = live_cut.LiveCutCommand.prepare


def _sem_elementos(comando):
    """Todas as booleanas vivas passam por aqui antes de mudar o modelo."""
    if E.dados(comando.cutter) or E.dados(comando.target):
        raise solids.SolidError(AVISO)
    _conferir(comando)


live_cut.LiveCutCommand.prepare = _sem_elementos


def sem_dobradica(c, menu):
    """Porta e janela do ArchBIM têm Abrir e Fechar próprios; a dobradiça da base giraria a peça fora do vão."""
    if any(E.dados(g) and hinge_of(g) is None for g in c.cena.selection):
        for a in menu.actions():
            if a.menu() is not None and a.text() == "Dobradiça":
                menu.removeAction(a)


def grupos(c):
    solidos = "Ferramentas/Ferramentas de Sólidos/"

    def base(caminho, curto):
        """A própria ação da base: ícone, atalho e habilitada só quando a seleção serve."""
        a = c.menus.get(caminho)
        if a is None:
            c.faltando.append(caminho)
            return None
        return caminho.rpartition("/")[2], curto, "", a

    barra = c.janela.components_toolbar
    corte = QAction(barra.cut_button.icon(), "Opções do corte", c.janela)
    corte.setMenu(barra.cut_menu)
    corte.setEnabled(barra.cut.isEnabled())
    barra.cut.changed.connect(lambda: corte.setEnabled(barra.cut.isEnabled()))

    grupos = [
        ("Arestas", [("Chanfrar ou bolear arestas e segmentos", "Chanfrar\nBolear", "chanfrar", c.chanfrar)]),
        ("Giro", [("Revolver um perfil em torno de um eixo", "Revolver", "revolver", c.revolver)]),
        ("Booleanas vivas", [base(solidos + "União viva", "União\nviva"),
                             base(solidos + "Subtração viva", "Subtração\nviva"),
                             base(solidos + "Interseção viva", "Interseção\nviva"),
                             base(solidos + "Vão", "Vão")]),
        ("Editar booleana", [base(solidos + "Editar peça", "Editar\npeça"),
                             base(solidos + "Tirar da booleana viva", "Tirar\npeça"),
                             base(solidos + "Aplicar booleana viva", "Aplicar"),
                             base(solidos + "Remover booleana viva", "Remover")]),
        ("Sólidos", [base(solidos + "Dividir com plano", "Dividir\ncom plano")]),
        ("Abertura do componente", [("Cortar abertura", "Cortar\nabertura", "", barra.cut),
                                    ("Inverter direção do corte", "Inverter\ndireção", "", barra.flip),
                                    ("Opções do corte", "Eixo e\nprofundidade", "", corte)])]
    if "Extensões/Dobradiça/Interagir com um clique" in c.menus:        # a extensão pode estar desligada
        d = "Extensões/Dobradiça/"
        grupos.append(("Peças que abrem", [
            ("Interagir com um clique", "Interagir", "porta", d + "Interagir com um clique"),
            ("Abrir todas as peças", "Abrir\ntudo", "abrir_pecas", d + "Abrir tudo"),
            ("Fechar todas as peças", "Fechar\ntudo", "fechar_pecas", d + "Fechar tudo")]))
    return [(titulo, [i for i in itens if i]) for titulo, itens in grupos]
