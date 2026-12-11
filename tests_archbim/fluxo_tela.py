# SPDX-License-Identifier: GPL-3.0-or-later
"""Fluxo pela janela de verdade: ferramentas, caixa de informações, navegador e arquivos.

Uso: python tests_archbim/fluxo_tela.py [pasta-das-capturas]
Sem pasta roda sem janela (offscreen); com pasta usa a tela e salva imagens.
"""
import os
import sys
import tempfile
from pathlib import Path

SAIDA = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else None
tmp = tempfile.mkdtemp()
os.environ.update(APPDATA=tmp, LOCALAPPDATA=tmp, INGETRAZO_USER_LIBRARY=tmp)
if SAIDA is None:
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QPointF, QSettings, Qt  # noqa: E402
from PySide6.QtGui import QVector3D  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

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
QMessageBox.information = lambda *a, **k: avisos.append(a[2])

from archbim import casca, elementos as E, ifc_importar  # noqa: E402
from tools.base import ToolContext  # noqa: E402
from core.snap import AXIS_COLORS  # noqa: E402
from PySide6.QtCore import QPoint  # noqa: E402
from PySide6.QtGui import QVector3D as V  # noqa: E402
from views.main_window import MainWindow  # noqa: E402
from formats import ifc  # noqa: E402

w = MainWindow()
w.resize(1366, 740)
w.show()
w.load_extensions()
c = casca.montar(w)
assert not c.faltando, c.faltando
vp = w.viewport
cena = vp.scene


def esperar(ms=400):
    from PySide6.QtCore import QEventLoop, QTimer
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def clicar(x, y, z=0.0):
    ctx = ToolContext(vp, QVector3D(x, y, z), QPointF(0, 0), Qt.NoModifier, None)
    vp.active_tool.on_hover(ctx)
    vp.active_tool.on_click(ctx)


def quantos(tipo):
    return sum(d["tipo"] == tipo for _, d in E.todos(cena))


c.ferramenta("parede")
for p in ((0, 0), (8, 0), (8, 6), (0, 6), (0, 0)):
    clicar(*p)
assert quantos("parede") == 1
c.ferramenta("porta")
clicar(2, -0.07, 1.0)
c.ferramenta("janela")
clicar(5.5, -0.07, 1.6)
clicar(8.07, 3, 1.6)
clicar(3, 6.07, 1.6)
assert (quantos("porta"), quantos("janela")) == (1, 3), vp._value_buffer
c.ferramenta("pilar")
clicar(11, 0)
c.ferramenta("viga")
clicar(11, 0)
clicar(11, 6)
c.ferramenta("laje")
for p in ((9, 0), (12, 0), (12, 6)):
    clicar(*p)
vp.active_tool.terminar(vp)
c.ferramenta("escada")
clicar(1, 3)
clicar(2, 3)
assert all(quantos(t) == 1 for t in ("pilar", "viga", "laje", "escada"))

# caixa de informações: selecionar a parede, mudar a espessura e aplicar
vp.set_active_tool(None)
parede = next(g for g, d in E.todos(cena) if d["tipo"] == "parede")
cena.selection.clear()
cena.selection.add(parede)
cena.version += 1
c.atualizar()
assert "espessura" in c.campos
assert not c.barra_edicao.isHidden() and not c.barra_criacao.isHidden()
if SAIDA:
    esperar(600)
    assert c.barra_edicao.y() >= c.barra_criacao.y() + c.barra_criacao.height(), "edição abaixo da criação"
    w.grab().save(str(SAIDA / "barra_edicao.png"))
campo = next(s for s in c.edicao_rolagem.widget().findChildren(__import__("PySide6.QtWidgets").QtWidgets.QDoubleSpinBox)
             if not s.objectName().startswith("cota_"))        # os dois primeiros são base e topo
campo.setValue(0.20)
c.aplicar()
assert not avisos, avisos
assert next(d for _, d in E.todos(cena) if d["tipo"] == "parede")["espessura"] == 0.20

# biblioteca
item = c.biblioteca.topLevelItem(0).child(1)
c._usar_item(item)                                                  # parede selecionada: o item a substitui
assert next(d for _, d in E.todos(cena) if d["tipo"] == "parede")["espessura"] == 0.15
cena.selection.clear()
item = c.biblioteca.topLevelItem(0).child(2)
c._usar_item(item)                                                  # nada selecionado: prepara a ferramenta
assert c.parametros["parede"]["espessura"] == 0.20
casca.guardar_na_biblioteca("Minha parede", "parede", {"espessura": 0.3})
assert casca.minha_biblioteca() == [("Minha parede", "parede", {"espessura": 0.3})]

# pavimentos, telhado, planta e 3D
E.novo_pavimento(cena, vp.history, "Cobertura", 3.0, 2.0)
c.ferramenta("telhado")
c.parametros["telhado"]["base"] = 0.0
clicar(0, 0)
clicar(8, 6)
assert quantos("telhado") == 1
E.ativar_pavimento(cena, vp.history, 0)
c.atualizar()
c.planta()
assert cena.active_section() is not None and not vp.camera.perspective
if SAIDA:
    SAIDA.mkdir(parents=True, exist_ok=True)
    w._on_zoom_extents()
    c.ferramenta("parede")
    esperar(1200)
    w.grab().save(str(SAIDA / "planta.png"))
if SAIDA:
    from PySide6.QtTest import QTest

    def mouse(x, y, z=0.0):
        esperar(100)                 # a barra de edição pode ter acabado de sumir e mexido na vista
        px = vp._world_to_pixel(QVector3D(x, y, z))
        assert px is not None
        ponto = __import__("PySide6.QtCore").QtCore.QPoint(round(px[0]), round(px[1]))
        assert vp.rect().contains(ponto), (x, y, ponto)
        QTest.mouseMove(vp, ponto)
        esperar(60)
        QTest.mouseClick(vp, Qt.LeftButton, Qt.NoModifier, ponto)
        esperar(500)

    antes_p, antes_v = quantos("parede"), quantos("porta")
    c.ferramenta("parede")
    mouse(3.0, 1.0)
    mouse(3.0, 4.5)
    QTest.keyClick(vp, Qt.Key_Return)
    assert quantos("parede") == antes_p + 1, "parede por mouse"
    nova = [d for _, d in E.todos(cena) if d["tipo"] == "parede"][-1]
    assert abs(nova["pontos"][0][0] - 3.0) < 0.15 and abs(nova["pontos"][1][1] - 4.5) < 0.15, nova["pontos"]
    def ultima():
        return [d for _, d in E.todos(cena) if d["tipo"] == "parede"][-1]["pontos"]

    c.ferramenta("parede")           # sem ortogonal, quase vertical: o ímã endireita
    mouse(5.0, 1.0)
    mouse(5.15, 4.0)
    QTest.keyClick(vp, Qt.Key_Return)
    a, b = ultima()
    assert abs(a[0] - b[0]) < 1e-6, ("ímã de eixo", a, b)
    c.acao_orto.setChecked(True)     # ortogonal: bem torto, sai em esquadro
    c.ferramenta("parede")
    mouse(6.0, 1.0)
    mouse(7.0, 3.5)
    QTest.keyClick(vp, Qt.Key_Return)
    a, b = ultima()
    assert abs(a[0] - b[0]) < 1e-6, ("ortogonal", a, b)
    c.acao_orto.setChecked(False)
    print("mouse: ímã e ortogonal ok", flush=True)
    c.ferramenta("porta")
    mouse(3.0, 2.8, 1.2)
    assert quantos("porta") == antes_v + 1, "porta por mouse"
    esperar(600)
    w.grab().save(str(SAIDA / "mouse.png"))

    # polar 45°: um traço torto sai a 45°
    import math
    c.acao_polar.setChecked(True)
    assert vp.polar_deg == 45 and not c.acao_orto.isChecked()
    c.ferramenta("parede")
    mouse(6.4, 4.0)
    mouse(7.6, 5.25)
    QTest.keyClick(vp, Qt.Key_Return)
    a, b = ultima()
    assert abs((b[0] - a[0]) - (b[1] - a[1])) < 1e-4, ("polar", a, b, vp.last_snap)
    c.acao_orto.setChecked(True)
    assert vp.polar_deg is None, "orto desliga o polar"
    c.acao_orto.setChecked(False)
    # grade ligável e encaixe
    w._act_grid_snap.trigger()
    assert w._act_grid_show.isChecked()
    from core.grid import grid_of, set_grid
    set_grid(cena, spacing=0.5)
    c.ferramenta("parede")
    mouse(4.1, 1.1)
    mouse(4.1, 2.9)
    QTest.keyClick(vp, Qt.Key_Return)
    a, b = ultima()
    assert all(abs(v * 2 - round(v * 2)) < 1e-6 for v in (*a, *b)), ("grade", a, b)
    esperar(500)
    w.grab().save(str(SAIDA / "grade.png"))
    w._act_grid_show.trigger()
    assert not w._act_grid_show.isChecked()
    # snaps: o botão desliga e religa todos
    from core.snap import disabled_snap_toggles
    c.acao_snaps.setChecked(False)
    assert "eixo_parede" in disabled_snap_toggles() and "endpoint" in disabled_snap_toggles()
    c.acao_snaps.setChecked(True)
    assert not disabled_snap_toggles()
    # linhas auxiliares
    n_g = len(cena.guides)
    c.linha_auxiliar("h")
    mouse(2.0, 5.0)
    c.linha_auxiliar("v")
    mouse(7.0, 2.0)
    c.linha_auxiliar("livre")
    mouse(1.0, 1.5)
    mouse(4.0, 5.5)
    assert len(cena.guides) == n_g + 3, len(cena.guides)
    c.acao_polar.setChecked(True)
    c.ferramenta("parede")
    mouse(0.6, 4.6)
    px = vp._world_to_pixel(QVector3D(1.6, 5.63, 0))
    # QTest.mouseMove sem botão mexe no cursor real e às vezes o evento não chega: entrega direto
    from PySide6.QtGui import QMouseEvent
    ponto = QPointF(round(px[0]), round(px[1]))
    app.sendEvent(vp, QMouseEvent(QMouseEvent.MouseMove, ponto, vp.mapToGlobal(ponto),
                                  Qt.NoButton, Qt.NoButton, Qt.NoModifier))
    esperar(600)
    # há uma parede a 45°, então pode vir junto o aviso de paralela
    assert "45°" in (vp.last_snap.label or "") and vp.active_tool.rubber_band_lines(), vp.last_snap
    print("previa:", vp.last_snap.label, flush=True)
    vp.grabFramebuffer().save(str(SAIDA / "polar_vista.png"))
    w.grab().save(str(SAIDA / "auxiliares.png"))
    QTest.keyClick(vp, Qt.Key_Escape)
    c.acao_polar.setChecked(False)
    c.acao_ver_guias.setChecked(False)
    assert not cena.display_style.show_guides
    c.acao_ver_guias.setChecked(True)
    w._on_delete_guides()
    assert not cena.guides
    print("mouse: polar, grade, snaps e auxiliares ok", flush=True)
c.tres_d()
assert cena.active_section() is None and vp.camera.perspective
if SAIDA:
    w._on_zoom_extents()
    esperar(1200)
    w.grab().save(str(SAIDA / "3d.png"))

    # em 3D: pontos fora do chão
    from core.inference import perpendicular_foot
    postes = ((V(20, 0, 0), V(20, 0, 2)), (V(23, -1, 0), V(23, 3, 3)))
    for u, v in postes:
        cena.mesh.add_edge(u, v)
    cena.version += 1
    w._on_zoom_extents()
    esperar(1200)

    def tela(q):
        px = vp._world_to_pixel(q)
        ponto = QPoint(round(px[0]), round(px[1]))
        assert vp.rect().contains(ponto), (q, ponto)
        return ponto

    def mover_mouse(ponto):                      # QTest.mouseMove às vezes não chega
        from PySide6.QtGui import QMouseEvent
        p = QPointF(ponto)
        app.sendEvent(vp, QMouseEvent(QMouseEvent.MouseMove, p, vp.mapToGlobal(p), Qt.NoButton, Qt.NoButton,
                                      Qt.NoModifier))

    def passar(q):
        mover_mouse(tela(q))
        esperar(300)
        return vp.last_snap

    def tocar(q):
        passar(q)
        QTest.mouseClick(vp, Qt.LeftButton, Qt.NoModifier, tela(q))
        esperar(500)

    topo = V(20, 0, 2)
    c.linha_auxiliar("livre")
    tocar(topo)
    assert abs(vp.active_tool.inicio.z() - 2) < 1e-4, vp.active_tool.inicio
    pe = perpendicular_foot(topo, *postes[1])
    s = passar(pe)
    assert s.kind == "perpendicular_foot" and (s.point - pe).length() < 1e-3, (s, pe)
    print("3D:", s.label, "pe em z =", round(s.point.z(), 2), flush=True)
    vp.grabFramebuffer().save(str(SAIDA / "perpendicular_3d.png"))
    c.acao_polar.setChecked(True)
    alvo = topo + V(1.2, 0, 1.2)
    s = passar(alvo)
    assert s.kind == "polar" and "XZ 45" in s.label, s
    print("3D:", s.label, flush=True)
    vp.grabFramebuffer().save(str(SAIDA / "polar_3d.png"))
    tocar(alvo)
    d = cena.guides[-1].direction.normalized()
    assert abs(d.x() - d.z()) < 1e-4 and abs(d.y()) < 1e-4, d
    c.acao_polar.setChecked(False)
    c.linha_auxiliar("z")
    tocar(topo)
    g = cena.guides[-1]
    assert (g.point - topo).length() < 1e-4 and abs(g.direction.normalized().z()) > 0.999, g
    n_p = quantos("parede")
    c.ferramenta("parede")
    tocar(topo)
    tocar(V(20, 2.5, 2))
    QTest.keyClick(vp, Qt.Key_Return)
    assert quantos("parede") == n_p + 1
    alta = [d for _, d in E.todos(cena) if d["tipo"] == "parede"][-1]
    assert abs(alta["z"] - 2) < 1e-4 and abs(alta["pontos"][1][1] - 2.5) < 0.2, alta
    print("3D: perpendicular, polar vertical, prumo e parede a 2 m ok", flush=True)

    def ultimo(tipo):
        return [d for _, d in E.todos(cena) if d["tipo"] == tipo][-1]

    # viga do topo do poste (z=2) até a ponta da aresta inclinada (z=3)
    n_v = quantos("viga")
    c.ferramenta("viga")
    tocar(topo)
    tocar(V(23, 3, 3))
    assert quantos("viga") == n_v + 1
    vg = ultimo("viga")
    assert abs(vg["z"] + vg["topo"] - 2) < 1e-3 and abs(vg["cotas"][1] - 1) < 1e-3, vg
    # parede descendo até o chão
    c.ferramenta("parede")
    tocar(topo)
    tocar(V(23, -1, 0))
    QTest.keyClick(vp, Qt.Key_Return)
    pa = ultimo("parede")
    assert abs(pa["z"] - 2) < 1e-3 and abs(pa["cotas"][1] + 2) < 1e-3, pa
    print("3D: viga e parede inclinadas pelo mouse ok", pa["cotas"], vg["cotas"], flush=True)
    # porta recorta a parede inclinada
    rampa = E.criar(cena, vp.history, "parede", pontos=[[17, 5], [24, 5]], espessura=0.2, altura=3.0,
                    cotas=[0.0, 1.0])
    faces = len(next(g for g, d in E.todos(cena) if d["id"] == E.dados(rampa)["id"]).mesh.faces)
    E.inserir_vao(cena, vp.history, "porta", rampa, V(20.5, 4.9, 1.5))
    esperar(600)
    agora = len(next(g for g, d in E.todos(cena) if d["id"] == E.dados(rampa)["id"]).mesh.faces)
    assert agora > faces, ("recorte", faces, agora)
    print("porta em parede inclinada recortou:", faces, "->", agora, "faces", flush=True)
    # auxiliares na cor do eixo
    w._on_delete_guides()
    for modo in ("h", "v", "z"):
        c.linha_auxiliar(modo)
        tocar(topo)
    c.linha_auxiliar("livre")
    tocar(topo)
    tocar(V(23, 3, 3))
    vp.set_active_tool(None)
    esperar(900)
    assert sorted(vp._guides_colors.values()) == sorted([(AXIS_COLORS[k]) for k in "xyz"]), vp._guides_colors
    vp.grabFramebuffer().save(str(SAIDA / "inclinados.png"))
    print("auxiliares nas cores dos eixos ok", flush=True)

    # ---- barra de opções, métodos, reforma, vistas e layouts
    from PySide6.QtWidgets import QComboBox, QLabel, QPushButton

    def barra():
        c.atualizar()
        esperar(100)
        return c.criacao_rolagem.widget()

    def rotulos():
        return [x.text() for x in barra().findChildren(QLabel)]

    def escolher(valor):
        combo = next(x for x in barra().findChildren(QComboBox) if x.findText(valor) >= 0)
        combo.setCurrentText(valor)
        esperar(200)

    w._on_delete_guides()
    cena.selection.clear()
    c.planta()
    c.ferramenta("parede")
    textos = rotulos()
    for r in ("Camada:", "Método:", "Linha de referência:", "Estrutura:"):
        assert r in textos, (r, textos)
    assert any(b.text() == "Definição padrão…" for b in barra().findChildren(QPushButton))
    escolher("retangular")
    escolher("composta")
    assert "Composição:" in rotulos()
    assert vp.active_tool.metodo == "retangular", vp.active_tool.metodo
    esperar(600)
    w.grab().save(str(SAIDA / "barra_parede.png"))
    n_p = quantos("parede")
    clicar(30, 0)
    clicar(35, 4)
    ret = ultimo("parede")
    assert quantos("parede") == n_p + 1 and ret["fechada"] and len(ret["pontos"]) == 4, ret
    assert ret["estrutura"] == "composta" and abs(ret["espessura"] - 0.15) < 1e-9, ret
    c.ferramenta("laje")
    assert "Plano de referência:" in rotulos()
    escolher("retangular rotacionado")
    escolher("núcleo do topo")
    n_l = quantos("laje")
    clicar(37, 0)
    clicar(40, 3)
    clicar(37, 3)
    assert quantos("laje") == n_l + 1 and ultimo("laje")["plano"] == "núcleo do topo"
    c.ferramenta("pilar")
    assert any(b.text() == "Planta e corte…" for b in barra().findChildren(QPushButton))
    escolher("dois cliques")
    clicar(42, 0)
    clicar(42.4, 0.6)
    pil = ultimo("pilar")
    assert abs(pil["largura"] - 0.4) < 1e-4 and abs(pil["profundidade"] - 0.6) < 1e-4, pil
    c.ferramenta("viga")
    escolher("retangular")
    n_v = quantos("viga")
    clicar(30, 6)
    clicar(34, 9)
    assert quantos("viga") == n_v + 4, quantos("viga") - n_v
    print("barra e métodos de geometria ok", flush=True)

    oitao = E.criar(cena, vp.history, "parede", pontos=[[30, 12], [38, 12]], altura=2.8, forma_topo="oitão",
                    altura_pico=4.8)
    E.inserir_vao(cena, vp.history, "porta", oitao, V(34, 11.9, 1.0))
    nova = E.criar(cena, vp.history, "parede", pontos=[[40, 12], [44, 12]], reforma="novo")
    velha = E.criar(cena, vp.history, "parede", pontos=[[40, 9], [44, 9]], reforma="demolir")
    c.tres_d()
    c.filtrar_reforma("planejamento (cores)")
    w._on_zoom_extents()
    esperar(1200)
    vp.grabFramebuffer().save(str(SAIDA / "reforma_oitao.png"))
    c.filtrar_reforma("depois da reforma")
    c.atualizar()
    assert [g for g, d in E.todos(cena) if d.get("reforma") == "demolir"][0].hidden
    c.filtrar_reforma("mostrar tudo")
    assert not any(g.hidden for g, _ in E.todos(cena))
    print("oitão e filtro de reforma ok", flush=True)

    c.mapas.salvar_vista("Perspectiva geral")
    c.planta()
    c.mapas.salvar_vista("Planta térreo")
    c.tres_d()
    c.mapas.mostrar_vista("Planta térreo")
    esperar(500)
    assert not vp.camera.perspective and cena.active_section() is not None
    folha = c.mapas.novo_layout("A-01", "A3")
    c.mapas.colocar_vista(folha, "Planta térreo", 200)
    c.mapas.colocar_vista(folha, "Perspectiva geral", 200)
    c.atualizar()
    c.abas.setCurrentIndex(2)
    esperar(500)
    assert c.mapas.livro.topLevelItemCount() >= 1 and c.mapas.vistas.topLevelItemCount() == 2
    w.grab().save(str(SAIDA / "layouts.png"))
    c.mapas.abrir_layout(cena.compositions.index(folha))
    esperar(2500)
    comp = w._composer
    assert comp.isVisible() and comp.comp is folha, comp.comp.name
    comp.grab().save(str(SAIDA / "prancha.png"))
    comp.close()
    c.abas.setCurrentIndex(0)
    print("mapa de vistas, livro de layouts e prancha ok", flush=True)

# arquivos: IFC pelo mesmo caminho do duplo clique, DXF/OBJ e formato fechado
arquivo = Path(tmp) / "casa.ifc"
n = ifc.save_ifc(cena, arquivo)
antes = len(cena.groups)
assert c.abrir_arquivo(arquivo), avisos
assert len(cena.groups) == antes + n, (len(cena.groups), antes, n)
assert not c.abrir_arquivo(Path(tmp) / "x.rvt") and "Revit" in avisos[-1]
assert w.file_openers[".pln"] == c.abrir_arquivo
ruim = Path(tmp) / "ruim.ifc"
ruim.write_text("isto não é um IFC", encoding="utf-8")
assert not c.abrir_arquivo(ruim) and "ruim.ifc" in avisos[-1]

# SKP pelo mesmo comando «Abrir»: entra numa aba própria, com geometria
exemplo = Path(__file__).resolve().parent.parent / "tests" / "data" / "test_export.skp"
original = vp.scene
assert w.open_path(exemplo), avisos
esperar(1500)
nova = w.viewport.scene
from core.group import iter_placements  # noqa: E402

faces = len(nova.mesh.faces) + sum(len(p.mesh.faces) for g in nova.groups for p, _m in iter_placements(g))
assert faces > 0, "SKP sem geometria"
print("SKP:", faces, "faces,", len(nova.groups), "grupos", flush=True)
if SAIDA:
    w._on_zoom_extents()
    esperar(1500)
    w.grab().save(str(SAIDA / "skp.png"))
w.activate_document(next(d for d in w._documents if d.viewport.scene is original))
vp = w.viewport
assert vp.scene is original

# Converter em BIM pela janela de conferência
from archbim import geometria as G  # noqa: E402
from core.group import Group  # noqa: E402
from core.history import InsertGroupCommand  # noqa: E402
from core.mesh import Mesh  # noqa: E402

for nome, faces in (("Parede dos fundos", G.caixa(0, 9, 0, 6, 9.2, 3)), ("Laje térrea", G.caixa(0, 10, 0, 4, 13, 0.12)),
                    ("Group 12", G.caixa(7, 9, 0, 7.2, 9.3, 3)), ("Telhado antigo", G.caixa(0, 14, 0, 4, 18, 0.1))):
    m = Mesh()
    for pts in faces:
        m.add_face([QVector3D(*q) for q in pts])
    vp.history.execute(InsertGroupCommand(Group(m, name=nome)))
vp.scene.selection.clear()
antes_c = len(E.todos(cena))
dialogo = c.converter_em_bim()
assert dialogo is not None, avisos
assert dialogo.tabela.rowCount() >= 4, dialogo.tabela.rowCount()
if SAIDA:
    esperar(500)
    dialogo.grab().save(str(SAIDA / "converter.png"))
dialogo.accept()
esperar(800)
assert len(E.todos(cena)) >= antes_c + 3, (antes_c, len(E.todos(cena)))
assert any(g.name == "Telhado antigo" and g.ifc and g.ifc["class"] == "IfcRoof" for g in cena.groups)

# janela «Todos os parâmetros»: vários pilares de uma vez, só o campo mexido
from PySide6.QtCore import QEvent  # noqa: E402
vp.set_active_tool(None)
p1 = E.criar(cena, vp.history, "pilar", ponto=[20, 0], largura=0.2)
p2 = E.criar(cena, vp.history, "pilar", ponto=[22, 0], largura=0.3)
cena.selection.clear()
cena.selection.add(p1)
cena.selection.add(p2)
cena.version += 1
c.atualizar()
dialogo = c.todos_parametros()
assert {"chapa", "elevacao", "cor", "nome"} <= set(dialogo.widgets), set(dialogo.widgets)
dialogo.widgets["chapa"].setValue(0.02)
if SAIDA:
    esperar(500)
    dialogo.grab().save(str(SAIDA / "parametros.png"))
dialogo.accept()
esperar(600)
pilares = [d for _, d in E.todos(cena) if d["tipo"] == "pilar" and d["ponto"] in ([20, 0], [22, 0])]
assert sorted((d["largura"], d["chapa"]) for d in pilares) == [(0.2, 0.02), (0.3, 0.02)], pilares

# biblioteca: busca, objeto paramétrico e componente do SketchUp
c.busca.setText("cama de casal")
visiveis = [c.biblioteca.topLevelItem(i).text(0) for i in range(c.biblioteca.topLevelItemCount())
            if not c.biblioteca.topLevelItem(i).isHidden()]
assert visiveis == ["Móveis - quarto"], visiveis
c.busca.setText("")
quarto = next(c.biblioteca.topLevelItem(i) for i in range(c.biblioteca.topLevelItemCount())
              if c.biblioteca.topLevelItem(i).text(0) == "Móveis - quarto")
c._usar_item(quarto.child(1))
clicar(15, 10)
assert quantos("objeto") == 1
from archbim import bibliotecas  # noqa: E402
su = bibliotecas.pastas_sketchup()
if su:
    arquivo_su = next(su[0].rglob("*.skp"))
    comp = c.inserir_arquivo(arquivo_su)
    assert comp is not None, avisos
    antes_g = len(cena.groups)
    clicar(18, 10)
    assert len(cena.groups) == antes_g + 1, "componente do SketchUp não foi colocado"
    print("componente SketchUp:", arquivo_su.name, flush=True)
if SAIDA:
    vp.set_active_tool(None)
    c.tres_d()
    w._on_zoom_extents()
    c.busca.setText("cama")
    c.docks["bib"].raise_()
    esperar(1200)
    w.grab().save(str(SAIDA / "biblioteca.png"))
    c.busca.setText("")

# salvar e reabrir mantém os parâmetros
from formats import igz  # noqa: E402
from core.scene import Scene  # noqa: E402
destino = Path(tmp) / "casa.igz"
igz.save_scene(cena, destino) if hasattr(igz, "save_scene") else igz.save(cena, destino)
outra = Scene()
igz.load_into(outra, destino)
assert sorted(d["tipo"] for _, d in E.todos(outra)) == sorted(d["tipo"] for _, d in E.todos(cena))
assert E.projeto(outra) == E.projeto(cena)
print("OK", len(E.todos(cena)), "elementos;", n, "no IFC", flush=True)
# fechar como o usuário fecha, descartando o rascunho do teste
w._confirm_discard_documents = w._confirm_close = lambda *a, **k: True
QMessageBox.question = lambda *a, **k: QMessageBox.Discard
QMessageBox.exec = lambda self: QMessageBox.Discard
c.relogio.stop()
w.close()
esperar(500)
print("fechou", flush=True)
