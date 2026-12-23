# SPDX-License-Identifier: GPL-3.0-or-later
"""Parede cortina, janela de canto, membrana, malha, morph e operações com sólidos na janela de verdade.

Uso: python tests_archbim/ferramentas022_tela.py pasta-das-capturas
"""
import math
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
from PySide6.QtWidgets import QApplication, QComboBox, QDoubleSpinBox, QMessageBox  # noqa: E402

import main as programa  # noqa: E402

programa._configure_surface_format()
app = QApplication([])
app.setApplicationName("ArchBIMteste")
app.setOrganizationName("ArchBIMteste")
QSettings.setDefaultFormat(QSettings.IniFormat)
QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, tmp)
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

SAIDA.mkdir(parents=True, exist_ok=True)
w = MainWindow()
w.setAttribute(Qt.WA_DontShowOnScreen)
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


def foto(nome):
    vp.update()
    esperar(900)
    img = vp.grabFramebuffer()
    img.save(str(SAIDA / nome))
    return img


def pixel(p):
    q = vp._world_to_pixel(p)
    return QPoint(round(q[0]), round(q[1]))


def mover(ponto, botoes=Qt.NoButton):
    p = QPointF(ponto)
    app.sendEvent(vp, QMouseEvent(QEvent.MouseMove, p, vp.mapToGlobal(p), Qt.NoButton, botoes, Qt.NoModifier))


def arrastar(de, ate):
    QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, de)
    mover(ate, Qt.LeftButton)
    esperar(150)
    QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, ate)
    esperar(300)


import math
from PySide6.QtCore import QPoint
from archbim import documentacao as DOC

import os, tempfile
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QDialog, QMenu, QFileDialog

pasta = Path(tempfile.mkdtemp())
os.environ["USERPROFILE"] = str(pasta)
w.resize(1500, 860)
esperar(600)


def tela(nome):
    """Janela inteira; o miolo 3D (que o grab comum deixa preto) vem do framebuffer."""
    vp.update()
    esperar(900)
    base = w.grab().toImage()
    miolo = vp.grabFramebuffer()
    p = QPainter(base)
    p.drawImage(vp.mapTo(w, QPoint(0, 0)), miolo)
    p.end()
    base.save(str(SAIDA / (nome + ".png")))


def dialogo(nome, abrir, titulo="", antes=None):
    """Abre o diálogo modal com `abrir`, fotografa (o que tiver `titulo` na barra) e fecha."""
    feito = []

    def olhar():
        if feito:
            return
        for d in QApplication.topLevelWidgets():
            if isinstance(d, QDialog) and d is not c.janela_edicao and d.isVisible() and titulo in d.windowTitle():
                feito.append(1)
                if antes:
                    antes(d)
                    esperar(300)
                d.grab().save(str(SAIDA / (nome + ".png")))
                d.reject()
                return
        QTimer.singleShot(300, olhar)
    QTimer.singleShot(700, olhar)
    abrir()
    esperar(1500)
    assert feito, "não achei o diálogo " + nome


def menu(nome, m):
    m.popup(w.mapToGlobal(QPoint(300, 40)))
    esperar(500)
    m.grab().save(str(SAIDA / (nome + ".png")))
    m.hide()


def recortar(origem, nome, x, y, l, a):
    QImage(str(SAIDA / (origem + ".png"))).copy(x, y, l, a).save(str(SAIDA / (nome + ".png")))


# ---- projeto de exemplo -----------------------------------------------------
def parede(i):
    return [g for g, d in E.todos(cena) if d["tipo"] == "parede"][i]


def conferir_vaos():
    """A foto não pode sair com parede maciça atrás da porta, como até a 0.35.0."""
    n = [len(g.mesh.faces) for g, d in E.todos(cena) if d["tipo"] == "parede"]
    assert min(n) > 6 and max(n) > 16, f"parede sem o vão: {n}"


E.criar(cena, vp.history, "parede", pontos=[[0, 0], [10, 0], [10, 7], [0, 7]], fechada=True, altura=2.8)
E.inserir_vao(cena, vp.history, "porta", parede(0), V(2.5, 0, 0))
E.inserir_vao(cena, vp.history, "janela", parede(0), V(7.5, 0, 0))
E.inserir_vao(cena, vp.history, "janela", parede(0), V(10, 4, 0))
E.criar(cena, vp.history, "parede", pontos=[[5, 0], [5, 7]], altura=2.8)
E.inserir_vao(cena, vp.history, "porta", parede(-1), V(5, 3.5, 0), largura=0.8)
E.criar(cena, vp.history, "laje", pontos=[[0, 0], [10, 0], [10, 7], [0, 7]])
E.criar(cena, vp.history, "pilar", ponto=[5, 3.5])
E.criar_ambiente_em(cena, vp.history, (2.5, 3.5), nome="Sala")
E.criar_ambiente_em(cena, vp.history, (7.5, 3.5), nome="Quarto")
E.criar(cena, vp.history, "trelica", pontos=[[0, 12], [10, 12]], sistema="Warren", forma="duas águas", altura=1.8, paineis=8)
E.criar(cena, vp.history, "estacionamento", pontos=[[0, -6], [12, -6]], quantidade=4)
E.criar(cena, vp.history, "escada", pontos=[[13, 1], [13, 5]])
E.criar(cena, vp.history, "telhado", pontos=[[-0.4, -0.4], [10.4, 7.4]])
conferir_vaos()
from archbim import ambiente as AM
prefs = AM.ler(cena)
prefs["info"].update(nome="Casa de exemplo", cliente="Cliente Exemplo", endereco="Rua das Flores, 100", autor="Arq. Fulano", numero="2026-014")
AM.gravar(cena, vp.history, prefs)
c.planta()
esperar(500)
w._on_zoom_extents()
tela("01-tela-planta")
c.tres_d()
w._on_zoom_extents()
vp.camera.yaw, vp.camera.pitch = math.radians(35), math.radians(28)
tela("02-tela-3d")

# paleta, topo, navegador (recortes da tela)
img = QImage(str(SAIDA / "02-tela-3d.png"))
print("janela", img.width(), img.height())

# ---- elementos ---------------------------------------------------------------

# ---- barras e painéis --------------------------------------------------------
c.planta()
w._on_zoom_extents()
w._activate_tool("parede") if False else None
c.ferramenta("parede")
tela("03-barra-parede")
w._activate_tool("select")
cena.selection.clear()
paredes = [g for g, d in E.todos(cena) if d["tipo"] == "parede"]
cena.selection.add(paredes[0])
tela("04-barra-edicao")


def edicao(nome, g, largura, altura, pagina=None):
    """Janela flutuante de edição (0.37) do elemento ``g``."""
    cena.selection.clear()
    cena.selection.add(g)
    j = c.janela_edicao
    j.setAttribute(Qt.WA_DontShowOnScreen)
    j.mostrar([g])
    j.resize(largura, altura)
    if pagina:
        lista = next(b for b in j.findChildren(QComboBox) if any(pagina in b.itemText(i) for i in range(b.count())))
        lista.setCurrentIndex(next(i for i in range(lista.count()) if pagina in lista.itemText(i)))
    esperar(500)
    j.grab().save(str(SAIDA / (nome + ".png")))
    j.hide()


edicao("31-edicao-parede", paredes[0], 560, 700)
porta = next(g for g, d in E.todos(cena) if d["tipo"] == "porta")
edicao("32-edicao-porta", porta, 560, 640, "Vão na parede")
dialogo("05-todos-parametros", lambda: w.menus_archbim_params() if hasattr(w, "menus_archbim_params") else c.menus["ArchBIM/Todos os parâmetros…"].trigger() if "ArchBIM/Todos os parâmetros…" in c.menus else None, "arâmetros") if False else None
cena.selection.clear()

c.abrir_elevacao("S")
esperar(600)
w._on_zoom_extents()
tela("06-elevacao")
c.planta()
w._on_zoom_extents()

# ---- treliça ------------------------------------------------------------------
cena.selection.clear()
tr = [g for g, d in E.todos(cena) if d["tipo"] == "trelica"][0]
cena.selection.add(tr)
c.tres_d()
w._on_zoom_selection() if hasattr(w, "_on_zoom_selection") else w._on_zoom_extents()
vp.camera.yaw, vp.camera.pitch = math.radians(25), math.radians(20)
tela("07-trelica")
dialogo("08-trelica-editar", lambda: c.botoes["mod_trelica"].trigger(), "reli")
cena.selection.clear()

# ---- preferências, integração, documentação -------------------------------------
dialogo("09-preferencias", c.preferencias_do_projeto, "Preferências")
dialogo("10-ambiente-de-trabalho", c.ambiente_de_trabalho, "mbiente")
menu("11-menu-integracao", c.menu_integracao)
menu("12-menu-documentacao", c.menu_documentacao)
dialogo("13-lista-ambientes", lambda: c.lista("Ambientes"), "Ambientes", lambda d: d.resize(820, 230))
dialogo("14-lista-portas", lambda: c.lista("Portas"), "Portas", lambda d: d.resize(820, 230))
dialogo("15-lista-resumo", lambda: c.lista("Resumo por tipo"), "Resumo", lambda d: d.resize(820, 330))
from archbim import integracao as IT
IT.executavel = lambda n: Path("C:/Users/usuario/AppData/Local/Programs") / n / (n + ".exe")
IT.pasta_de_troca = lambda raiz=None: Path("C:/Users/usuario/Documents/ArchBIM/Troca")
dialogo("16-programas", c.programas_instalados, "parceiros")

orig = c._perguntar
def pergunta_real(titulo, campos):
    return orig(titulo, campos)
dialogo("17-revisoes", c.revisoes, "Revis")
dialogo("18-modelos-de-vista", c.modelos_de_vista, "Modelos")

c.planta()
w._on_zoom_extents()
c.cotar_paredes()
tela("19-cotas-automaticas")

# ---- 0.27: cotas automáticas, escada tracejada, abas, parede sob o telhado, matriz e orçamento ----
vp.history.undo()                       # tira as cotas de paredes, para a planta nova ficar limpa
for g, d in E.todos(cena):
    if d["tipo"] in ("trelica", "estacionamento", "telhado"):
        g.hidden = True
c.planta()
c.criar_cotas("ambas")
tela("20-cotas-planta")
c.abrir_elevacao("S")
c.criar_cotas("ambas")
tela("21-cotas-elevacao")
for g, _d in E.todos(cena):
    g.hidden = False

c.tres_d()
paredes = [g for g, d in E.todos(cena) if d["tipo"] == "parede"]
c.levantar_paredes(paredes, 1.8)
conferir_vaos()
cena.selection.clear()
for g, d in E.todos(cena):
    g.hidden = d["tipo"] not in ("parede", "porta", "janela", "telhado")
w._on_zoom_extents()
vp.camera.yaw, vp.camera.pitch = math.radians(35), math.radians(22)
tela("22-parede-sob-telhado")
tel = [g for g, d in E.todos(cena) if d["tipo"] == "telhado"][0]
tel.hidden = True
cena.version += 1
tela("23-parede-cortada")
for g, _d in E.todos(cena):
    g.hidden = False
cena.version += 1

c.planta()
cena.selection.clear()
cena.selection.add([g for g, d in E.todos(cena) if d["tipo"] == "pilar"][0])
dialogo("24-matriz", c.abrir_matriz, "Matriz")
cena.selection.clear()


def preencher(d):
    d.resize(1050, 640)
    d.campos["local"].setText("Cidade/UF")
    d.campos["indice"].setText("0,5")


dialogo("25-orcamento", c.orcamento, "Orçamento", preencher)

from archbim import orcamento as O
itens = O.servicos(cena)
for n, i in enumerate(itens):               # preços FICTÍCIOS, só para o manual mostrar o relatório
    i.update(preco=20.0 + 15 * (n % 5), hh=O.SERVICOS[i["base"]][2])
cab = {"local": "Cidade/UF", "base": "01/2027", "projeto": "10/01/2027", "inicio": "01/03/2027", "indice": 0.5,
       "bdi": 25.0, "equipe": 4}
O.gerar(pasta / "orcamento", cab, itens, O.insumos(cena, itens))
import subprocess
edge = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
subprocess.run([edge, "--headless", "--disable-gpu", f"--user-data-dir={pasta / 'edge'}", "--window-size=1300,1500",
                f"--screenshot={SAIDA / '26-cronograma.png'}",
                (pasta / "orcamento" / "cronograma_fisico_financeiro.html").as_uri()], timeout=120, check=True,
               capture_output=True)
c.tres_d()
w._on_zoom_extents()
vp.camera.yaw, vp.camera.pitch = math.radians(35), math.radians(28)
# ---- 0.34 e 0.35: tela inicial, passeio e modelagem 3D ------------------------
import gc
from core.group import Group
from core.history import InsertGroupCommand
from core.mesh import Mesh

dialogo("27-comecar", w.offer_templates_at_start, "Começar")


def aba(nome):
    c.faixa.setCurrentIndex([c.faixa.tabText(i) for i in range(c.faixa.count())].index(nome))


def botao(aba_, rotulo):
    return next(a for a in c.menus_proprios[aba_].actions() if a.text() == rotulo)


def caixa(x, y, z, dx, dy, dz, nome):
    p = [V(x + i * dx, y + j * dy, z + k * dz) for k in (0, 1) for j in (0, 1) for i in (0, 1)]
    m = Mesh()
    for f in ((0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)):
        m.add_face([p[i] for i in f])
    g = Group(m, name=nome)
    vp.history.execute(InsertGroupCommand(g))
    return g


for g, d in E.todos(cena):
    g.hidden = d["tipo"] in ("trelica", "estacionamento", "ambiente")
cena.version += 1
aba("Passeio")
botao("Passeio", "Percorrer o modelo").trigger()
esperar(1200)
andar = next(o for o in gc.get_objects() if type(o).__name__ == "Walk" and o.playing)
andar.pos[:] = (2.5, -1.2, 0.0)
andar.draw_z, andar.cam_dist = 0.0, 4.5
andar.cam_yaw = andar.heading = math.pi / 2
esperar(800)
tela("28-passeio")
andar.open_door()
andar.help_until = 0
esperar(600)
foto("29-passeio-porta.png")
botao("Passeio", "Sair do passeio").trigger()
esperar(400)

bloco, cortador = caixa(0, -8, 0, 3, 3, 2.4, "Bloco"), caixa(0.8, -9, 0.6, 1.4, 5, 1.2, "Cortador")
for g, _d in E.todos(cena):
    g.hidden = True
from core import live_cut
cmd = live_cut.LiveCutCommand(cortador, bloco)
cmd.prepare()
vp.history.execute(cmd)
aba("Modelagem 3D")
cena.selection = {bloco}
w._on_zoom_selection()
vp.camera.yaw, vp.camera.pitch = math.radians(-60), math.radians(24)
tela("30-modelagem-3d")
for g, _d in E.todos(cena):
    g.hidden = False
cena.selection = set()

print("OK", flush=True)
w.close()
