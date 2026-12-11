# SPDX-License-Identifier: GPL-3.0-or-later
"""Abrir e fechar porta e janela pela barra de edição, na janela de verdade.

Uso: python tests_archbim/porta_tela.py pasta-das-capturas
"""
import os
import sys
import tempfile
from pathlib import Path

SAIDA = Path(sys.argv[1]).resolve()
tmp = tempfile.mkdtemp()
os.environ.update(APPDATA=tmp, LOCALAPPDATA=tmp, INGETRAZO_USER_LIBRARY=tmp)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QEventLoop, QPointF, QSettings, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QVector3D as V  # noqa: E402
from PySide6.QtWidgets import QApplication, QComboBox, QMessageBox  # noqa: E402

import main as programa  # noqa: E402

programa._configure_surface_format()
app = QApplication([])
app.setApplicationName("ArchBIMteste")
app.setOrganizationName("ArchBIMteste")
QSettings.setDefaultFormat(QSettings.IniFormat)
from core import i18n  # noqa: E402
from views.theme import LIGHT, apply_theme, save_theme  # noqa: E402

save_theme(LIGHT)
apply_theme(app)
i18n.set_language("pt-BR")
avisos = []
QMessageBox.warning = lambda *a, **k: avisos.append(a[2])
QMessageBox.question = lambda *a, **k: QMessageBox.Discard
QMessageBox.exec = lambda self: QMessageBox.Discard

from archbim import casca, elementos as E  # noqa: E402
from tools.base import ToolContext  # noqa: E402
from views.main_window import MainWindow  # noqa: E402

w = MainWindow()
w.resize(1366, 740)
w.show()
w.load_extensions()
c = casca.montar(w)
vp = w.viewport
cena = vp.scene


def esperar(ms=400):
    laco = QEventLoop()
    QTimer.singleShot(ms, laco.quit)
    laco.exec()


def clicar(x, y, z=0.0):
    ctx = ToolContext(vp, V(x, y, z), QPointF(0, 0), Qt.NoModifier, None)
    vp.active_tool.on_hover(ctx)
    vp.active_tool.on_click(ctx)


def dados(tipo):
    return next((g, d) for g, d in E.todos(cena) if d["tipo"] == tipo)


def folha(rolagem):
    return next(x for x in rolagem.widget().findChildren(QComboBox) if x.accessibleName() == "Folha")


def escolher(tipo, indice):
    vp.set_active_tool(None)
    cena.selection.clear()
    cena.selection.add(dados(tipo)[0])
    cena.version += 1
    c.atualizar()
    assert not c.barra_edicao.isHidden()
    folha(c.edicao_rolagem).setCurrentIndex(indice)
    c.aplicar()
    assert not avisos, avisos


c.ferramenta("parede")
clicar(0, 0)
clicar(5, 0)
vp.active_tool.terminar(vp)
c.ferramenta("porta")
assert folha(c.criacao_rolagem).currentText() == "fechada"
clicar(1.2, -0.07, 1.0)
c.ferramenta("janela")
clicar(3.5, -0.07, 1.6)
assert dados("porta")[1]["graus"] == 0 and dados("janela")[1]["graus"] == 0

escolher("porta", 1)
escolher("janela", 1)
assert dados("porta")[1]["graus"] == 90 and dados("janela")[1]["graus"] == 90, (dados("porta")[1], dados("janela")[1])
c.tres_d()
w._on_zoom_extents()
esperar(1200)
SAIDA.mkdir(parents=True, exist_ok=True)
w.grab().save(str(SAIDA / "porta_aberta.png"))
vp.grabFramebuffer().save(str(SAIDA / "porta_aberta_vista.png"))
assert folha(c.edicao_rolagem).currentText() == "aberta"
escolher("porta", 0)
assert dados("porta")[1]["graus"] == 0

# botão direito sobre a folha: abre e fecha na hora, sem «Aplicar»
from PySide6.QtCore import QPoint  # noqa: E402
from PySide6.QtGui import QContextMenuEvent  # noqa: E402
from PySide6.QtWidgets import QMenu  # noqa: E402
from views import main_window  # noqa: E402

menus, pedido = [], [None]


class MenuDeTeste(QMenu):
    """No lugar do menu da janela: anota as entradas e clica na pedida, sem abrir na tela."""

    def exec(self, *_a):
        menus.append([a.text() for a in self.actions()])
        for a in self.actions():
            if a.text() == pedido[0]:
                a.trigger()


main_window.QMenu = MenuDeTeste


def botao_direito(rotulo):
    pedido[0] = rotulo
    meio = V(1.2, -0.07, 1.0)                    # onde a porta foi inserida
    cena.selection.clear()
    for dx in (0.0, 0.15, -0.15, 0.3, -0.3):                   # até o clique pegar a porta
        px = vp._world_to_pixel(V(meio.x() + dx, meio.y(), meio.z()))
        ponto = QPoint(round(px[0]), round(px[1]))
        vp.contextMenuEvent(QContextMenuEvent(QContextMenuEvent.Mouse, ponto, vp.mapToGlobal(ponto)))
        if rotulo in menus[-1]:
            break
        cena.selection.clear()
    assert rotulo in menus[-1] and menus[-1][0] == rotulo, menus[-1]
    esperar(500)


vp.set_active_tool(None)
cena.selection.clear()
c.tres_d()
w._on_zoom_extents()
esperar(900)
botao_direito("Abrir porta")
assert dados("porta")[1]["graus"] == 90, dados("porta")[1]
botao_direito("Fechar porta")
assert dados("porta")[1]["graus"] == 0, dados("porta")[1]
print("botao direito:", menus[-1][:2], flush=True)
assert not avisos, avisos
print("OK", flush=True)
w.close()
