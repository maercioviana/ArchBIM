# SPDX-License-Identifier: GPL-3.0-or-later
"""Rodapés e rodatetos na janela de verdade: três métodos, janela de modelos e edição.

Uso: python tests_archbim/rodape_tela.py pasta-das-capturas
"""
import os
import sys
import tempfile
from pathlib import Path

SAIDA = Path(sys.argv[1]).resolve()
tmp = tempfile.mkdtemp()
os.environ.update(APPDATA=tmp, LOCALAPPDATA=tmp, INGETRAZO_USER_LIBRARY=tmp)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QEvent, QEventLoop, QPointF, QSettings, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QMouseEvent, QVector3D as V  # noqa: E402
from PySide6.QtWidgets import QApplication, QComboBox, QMessageBox, QPushButton  # noqa: E402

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

from archbim import casca, elementos as E, molduras as M  # noqa: E402
from tools.base import ToolContext  # noqa: E402
from views.main_window import MainWindow  # noqa: E402

assert str(M.user_log_dir()).startswith(tmp), M.user_log_dir()      # não mexe nos modelos do usuário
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


def molduras():
    return [(g, d) for g, d in E.todos(cena) if d["tipo"] == "moldura"]


def campo(rolagem, texto):
    """A lista da barra que tem essa opção."""
    return next(x for x in rolagem.widget().findChildren(QComboBox) if x.findText(texto) >= 0)


def metodo(nome):
    c.ferramenta("moldura")
    campo(c.criacao_rolagem, "por ambiente").setCurrentText(nome)
    esperar(500)
    assert vp.active_tool.metodo == nome, vp.active_tool.metodo


# dois ambientes e uma porta
c.ferramenta("parede")
for p in ((0, 0), (6, 0), (6, 4), (0, 4)):
    clicar(*p)
vp.active_tool.terminar(vp, True)
c.ferramenta("parede")
clicar(3.5, 0)
clicar(3.5, 4)
vp.active_tool.terminar(vp)
c.ferramenta("porta")
clicar(1.5, -0.07, 1.0)

# por ambiente: um clique
metodo("por ambiente")
clicar(1.5, 2)
assert len(molduras()) == 1 and molduras()[0][1]["onde"] == "rodapé", molduras()
assert not avisos, avisos

# troca o modelo na barra: as medidas vêm junto, e agora é rodateto
campo(c.criacao_rolagem, "meia-cana 8 cm").setCurrentText("meia-cana 8 cm")
esperar(700)
assert c.parametros["moldura"]["altura_perfil"] > 0.05, c.parametros["moldura"]
assert vp.active_tool.parametros is c.parametros["moldura"]
clicar(1.5, 2)
assert [d["onde"] for _, d in molduras()] == ["rodapé", "rodateto"], molduras()
c.tres_d()
w._on_zoom_extents()
esperar(900)
w.grab().save(str(SAIDA / "rodape_barra.png"))

# encadeada e retangular, no segundo ambiente
metodo("encadeada")
for p in ((3.6, 0.08), (5.9, 0.08), (5.9, 3.9)):
    clicar(*p)
vp.active_tool.on_hover(ToolContext(vp, V(4, 3.9, 0), QPointF(0, 0), Qt.NoModifier, None))
assert len(vp.active_tool.rubber_band_lines()) >= 4
vp.active_tool.terminar(vp)
assert len(molduras()) == 3 and not molduras()[-1][1]["fechada"], molduras()
metodo("retangular")
clicar(8, 0)
clicar(10, 2)
assert len(molduras()) == 4 and molduras()[-1][1]["fechada"], molduras()

# janela de modelos: desenhar com o mouse, salvar e aplicar em todos os ambientes
for g, _ in molduras():
    E.apagar(cena, vp.history, g)
dlg = c.modelos_de_moldura(False)
esperar(500)
dlg.lista.setCurrentRow(0)
dlg.novo()
esperar(300)
antes = len(dlg.desenho.pontos)


def mouse(tipo, ponto, botao=Qt.LeftButton):
    app.sendEvent(dlg.desenho, QMouseEvent(tipo, ponto, dlg.desenho.mapToGlobal(ponto), botao, botao, Qt.NoModifier))


meio = dlg.desenho.tela((20, 40))
mouse(QEvent.MouseButtonPress, meio)
alvo = dlg.desenho.tela((35, 40))
mouse(QEvent.MouseMove, alvo)
mouse(QEvent.MouseButtonRelease, alvo)
assert len(dlg.desenho.pontos) == antes + 1 and M.medidas(dlg.desenho.pontos)[0] == 35, dlg.desenho.pontos
assert dlg.tabela.rowCount() == antes + 1 and dlg.saliencia.value() == 35
dlg.altura.setValue(100)
assert M.medidas(dlg.desenho.pontos)[1] == 100, dlg.desenho.pontos
dlg.nome.setText("meu teste")
assert dlg.salvar() == "meu teste", dlg.aviso.text()
esperar(500)
dlg.grab().save(str(SAIDA / "rodape_janela.png"))
dlg.em_todos()
esperar(700)
assert len(molduras()) == 2 and all(d["modelo"] == "meu teste" for _, d in molduras()), molduras()
assert abs(molduras()[0][1]["altura_perfil"] - 0.1) < 1e-6, molduras()[0][1]

# edição: seleciona, troca o modelo na barra de baixo e abre o perfil aplicado
vp.set_active_tool(None)
cena.selection.clear()
cena.selection.add(molduras()[0][0])
cena.version += 1
c.atualizar()
assert not c.barra_edicao.isHidden()
assert any(b.text() == "Perfil e modelos…" for b in c.edicao_rolagem.widget().findChildren(QPushButton))
campo(c.edicao_rolagem, "clássico 15 cm").setCurrentText("clássico 15 cm")
c.aplicar()
esperar(500)
assert "clássico 15 cm" in [d["modelo"] for _, d in molduras()], molduras()
assert abs(next(d for _, d in molduras() if d["modelo"] == "clássico 15 cm")["altura_perfil"] - 0.15) < 1e-6
dlg = c.modelos_de_moldura(True)
esperar(500)
assert dlg.nome.text() == "clássico 15 cm", dlg.nome.text()
assert dlg.lista.currentItem().data(Qt.UserRole) == "clássico 15 cm", dlg.lista.currentItem().text()
dlg.grab().save(str(SAIDA / "rodape_perfil.png"))
dlg.close()
c.tres_d()
w._on_zoom_extents()
esperar(900)
w.grab().save(str(SAIDA / "rodape_3d.png"))
c.planta()
w._on_zoom_extents()
esperar(900)
vp.grabFramebuffer().save(str(SAIDA / "rodape_planta.png"))
c.tres_d()
vp.camera.pitch, vp.camera.distance = 1.1, vp.camera.distance * 0.7
vp.update()
esperar(900)
vp.grabFramebuffer().save(str(SAIDA / "rodape_cima.png"))
from formats import ifc  # noqa: E402

arquivo = Path(tmp) / "casa.ifc"
ifc.save_ifc(cena, arquivo)
assert arquivo.read_text(encoding="utf-8", errors="replace").count("IFCCOVERING(") == 2
assert not avisos, avisos
print("OK", flush=True)
w.close()
