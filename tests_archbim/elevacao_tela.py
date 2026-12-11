# SPDX-License-Identifier: GPL-3.0-or-later
"""Elevações na janela de verdade: marcadores, vistas, níveis, seleção, porta na vista e pavimentos.

Uso: python tests_archbim/elevacao_tela.py pasta-das-capturas
"""
import os
import sys
import tempfile
from pathlib import Path

SAIDA = Path(sys.argv[1]).resolve()
tmp = tempfile.mkdtemp()
os.environ.update(APPDATA=tmp, LOCALAPPDATA=tmp, INGETRAZO_USER_LIBRARY=tmp)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QEvent, QEventLoop, QPoint, QPointF, QSettings, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QMouseEvent, QVector3D as V  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QDoubleSpinBox, QMessageBox  # noqa: E402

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

from archbim import casca, elementos as E, elevacoes as EL  # noqa: E402
from tools.base import ToolContext  # noqa: E402
from views.main_window import MainWindow  # noqa: E402

SAIDA.mkdir(parents=True, exist_ok=True)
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


def de(tipo):
    return [(g, d) for g, d in E.todos(cena) if d["tipo"] == tipo]


def foto(nome):
    vp.update()
    esperar(900)
    vp.grabFramebuffer().save(str(SAIDA / nome))


def pixel(p):
    q = vp._world_to_pixel(p)
    return QPoint(round(q[0]), round(q[1]))


def mouse_em(ponto):
    p = QPointF(pixel(ponto))
    app.sendEvent(vp, QMouseEvent(QEvent.MouseMove, p, vp.mapToGlobal(p), Qt.NoButton, Qt.NoButton, Qt.NoModifier))
    esperar(300)
    QTest.mouseClick(vp, Qt.LeftButton, Qt.NoModifier, pixel(ponto))
    esperar(500)


c.ferramenta("parede")
for p in ((0, 0), (6, 0), (6, 4), (0, 4)):
    clicar(*p)
vp.active_tool.terminar(vp, True)
c.ferramenta("telhado")
clicar(0, 0)
clicar(6, 4)
c.ferramenta("janela")
clicar(4.5, -0.07, 1.6)

# planta com os marcadores
vp.set_active_tool(None)
c.planta()
w._on_zoom_extents()
vp.camera.distance *= 1.35
foto("elev_planta.png")

# as quatro padrão pelo navegador
nomes = []
raiz = [c.navegador.topLevelItem(i) for i in range(c.navegador.topLevelItemCount())]
ramo = next(r for r in raiz if r.text(0) == "Elevações")
for i in range(ramo.childCount()):
    nomes.append(ramo.child(i).text(0))
assert nomes[:4] == ["Elevação Norte", "Elevação Sul", "Elevação Leste", "Elevação Oeste"], nomes
c._navegar(ramo.child(1))
esperar(700)
assert c.elevacao_aberta == "S" and not vp.camera.perspective and abs(vp.camera.pitch) < 1e-6
assert EL._olhando(vp.camera, EL.por_id(cena, "S"))
foto("elev_sul.png")

# dentro da elevação: inserir uma porta clicando na parede e selecionar para ver as cotas
c.ferramenta("porta")
mouse_em(V(1.5, -0.075, 1.0))
assert len(de("porta")) == 1, (de("porta"), avisos)
# seleção com o mouse e edição pela barra, sem sair da elevação
w._activate_tool("select")
cena.selection.clear()
mouse_em(V(4.05, -0.1, 1.15))                    # marco da janela
c.atualizar()
assert [E.dados(g)["tipo"] for g in cena.selection] == ["janela"], [E.dados(g) for g in cena.selection]
assert not c.barra_edicao.isHidden()
peitoril = next(s for s in c.barra_edicao.findChildren(QDoubleSpinBox) if abs(s.value() - 1.1) < 1e-9
                and not s.objectName().startswith("cota_"))
peitoril.setValue(1.3)
c.aplicar()
esperar(500)
assert abs(EL.limites(de("janela")[0][0])[2] - 1.3) < 1e-6, EL.limites(de("janela")[0][0])
assert c.elevacao_aberta == "S" and EL._olhando(vp.camera, EL.por_id(cena, "S"))
foto("elev_sul_selecao.png")
w.grab().save(str(SAIDA / "elev_janela.png"))

# elevação marcada pelo usuário na planta (corta o que fica antes da linha)
c.nova_elevacao()
esperar(500)
clicar(-1, 2)
clicar(7, 2)
clicar(3, 5)
esperar(900)
minha = EL.listar(cena)[-1]
assert minha["nome"] == "Elevação E-01" and c.elevacao_aberta == minha["id"], (EL.listar(cena), avisos)
assert cena.active_section() is not None and cena.active_section().name == EL.CORTE_ELEVACAO
foto("elev_minha.png")
c.tres_d()
assert cena.active_section() is None

# pavimentos: mudar a altura do térreo leva o resto
dlg = c.pavimentos()
esperar(500)
dlg.acrescentar()
dlg.tabela.item(1, 2).setText("3,40")           # linha do térreo (a de baixo)
assert abs(dlg.linhas[0]["cota"] - 3.4) < 1e-9, dlg.linhas
dlg.grab().save(str(SAIDA / "elev_pavimentos.png"))
dlg.aplicar()
esperar(700)
assert [p["cota"] for p in E.projeto(cena)["pavimentos"]] == [0.0, 3.4], (E.projeto(cena), dlg.aviso.text())
assert abs(EL.limites(de("parede")[0][0])[5] - 3.4) < 1e-6, EL.limites(de("parede")[0][0])
assert len(de("janela")) == 1 and len(de("porta")) == 1
c.abrir_elevacao("S")
foto("elev_sul_depois.png")
assert not avisos, avisos
print("OK", flush=True)
w.close()
