# SPDX-License-Identifier: GPL-3.0-or-later
"""Todo comando tem tutorial que se desenha, e a janela acompanha o uso sem atrapalhar."""
import pytest
from PySide6.QtCore import QEvent, QPointF, Qt, QTimer
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QToolButton

from conftest import abrir_janela, fechar_janela


@pytest.fixture(scope="module")
def tela(app):
    w, c = abrir_janela()
    yield w, c
    fechar_janela(w)


@pytest.fixture(autouse=True)
def limpo(tela):
    t = tela[1].tutoriais
    yield
    t.acao_oferecer.setChecked(True)
    for w in (t.tela, t.convite, t.lista):
        if w is not None:
            w.close()
    t._ultimo, t._pendente = 0.0, None


def comando(c, nome, menu=None):
    return next(x for x in c.tutoriais.comandos if x.nome.rstrip("…") == nome and menu in (None, x.caminho[0]))


def clicar(w):
    p = QPointF(200, 200)
    QApplication.sendEvent(w.viewport, QMouseEvent(QEvent.MouseButtonPress, p, w.viewport.mapToGlobal(p), Qt.LeftButton,
                                                   Qt.LeftButton, Qt.NoModifier))
    QTest.qWait(20)


def test_todo_comando_da_faixa_da_caixa_e_dos_menus_tem_tutorial(tela):
    from archbim import tutoriais as T
    _w, c = tela
    t = c.tutoriais
    for onde in (c.faixa, c.dock_ferramentas):
        for b in onde.findChildren(QToolButton):
            assert b.defaultAction() is None or b.defaultAction() in t.por_acao, b.text()
    proprios = {m.title() for m in (c.menu_archbim, *c.menus_proprios.values())} | {"Ferramentas"}
    sem_texto = set()
    for x in t.comandos:
        resumo, passos = t.conteudo(x)
        assert resumo and passos, x.caminho
        assert all(texto and espera in ("", "clique", "feito", "selecao", "comando", "ok") for texto, _d, espera in passos), x.caminho
        if x.caminho[0] in proprios and x.acao.menu() is None and not x.tipo and not x.furo \
                and not any(T.escrito(n) for n in ("/".join((x.caminho[0], x.nome)), "/".join(x.caminho[-2:]), *x.caminho[-2:])):
            sem_texto.add(" / ".join(x.caminho))
    print(len(t.comandos), "comandos; automáticos nos menus do ArchBIM:", sorted(sem_texto))


def test_todos_os_desenhos_e_metodos_se_desenham(tela):
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QImage, QPainter
    from archbim import tutorial, tutoriais as T
    from archbim.ferramentas import METODOS, MODOS
    from archbim.icones import icone
    passos = [p for _r, ps in T._T.values() for p in ps]
    for tipo in MODOS:
        for metodo in METODOS.get(tipo, (None,)):
            if not (metodo or "").startswith("platô"):
                passos += T.do_elemento(tipo, metodo)[1]
    passos += [p for x in tela[1].tutoriais.comandos for p in tela[1].tutoriais.conteudo(x)[1]]
    img = QImage(360, 206, QImage.Format_ARGB32)
    for texto, desenho, _espera in set(passos):
        if desenho.startswith("cena"):
            _c, nome, n = desenho.split()
            assert int(n) < len(T.CENAS[nome].split(";")), desenho
        img.fill(Qt.white)
        p = QPainter(img)
        tutorial.pintar(p, QRectF(8, 8, 344, 190), desenho, "Comando", icone("parede"))
        p.end()
        cores = {img.pixel(x, y) for x in range(0, 360, 2) for y in range(0, 206, 2)}
        assert len(cores) > 1, (texto, desenho)


def test_convite_abre_o_tutorial_e_a_janela_segue_os_cliques(tela):
    w, c = tela
    t = c.tutoriais
    c.botoes["parede"].trigger()
    assert t.convite.isVisible() and "Parede" in t.convite.ver.text()
    QTest.qWait(30)
    ferramenta = w.viewport.active_tool
    t.convite.ver.click()
    assert t.tela.isVisible() and not t.convite.isVisible() and t.tela.i == 0
    assert w.viewport.active_tool is ferramenta                     # abrir o tutorial não larga a ferramenta
    clicar(w)
    assert t.tela.i == 2                                            # o preparo e o 1º clique ficaram para trás
    clicar(w)
    assert t.tela.i == 2
    from core.history import CompoundCommand
    w.viewport.history.undo_stack.append(CompoundCommand([]))
    t._olhar()
    assert t.tela.i == len(t.tela.passos) - 1
    w.viewport.history.undo_stack.pop()
    t._olhar()
    assert t.tela.i == len(t.tela.passos) - 1
    c.parametros["parede"]["metodo"] = "reta"                       # trocar o método na barra troca os passos
    t._olhar()
    assert t.tela.i == 0 and "início" in t.tela.passos[1][0]
    c.parametros["parede"]["metodo"] = "poligonal"
    t.tela.close()
    assert not t.relogio.isActive()


def test_convite_volta_a_cada_comando_seja_qual_for_a_escolha_no_anterior(tela):
    """Fechado, aberto e fechado, ignorado ou logo em seguida: nada do que se fez em um comando vale para o outro."""
    from PySide6.QtWidgets import QPushButton
    _w, c = tela
    t = c.tutoriais
    c.botoes["parede"].trigger()
    convite = t.convite
    assert [b.text() for b in convite.findChildren(QPushButton)] == ["Ver tutorial: Parede"]      # nenhuma escolha vale para todos
    convite.findChild(QToolButton).click()                          # fechou o convite
    assert not convite.isVisible()
    for chave, nome in (("laje", "Laje"), ("porta", "Porta"), ("linha", "Linha"), ("viga", "Viga")):        # sem esperar entre um e outro
        c.botoes[chave].trigger()
        QTest.qWait(20)
        assert convite.isVisible() and convite.comando.nome == nome
    convite.ver.click()
    t.tela.close()                                                  # abriu e fechou o tutorial
    c.botoes["pilar"].trigger()
    assert convite.isVisible() and convite.comando.nome == "Pilar"
    convite.hide()                                                  # o tempo do convite acabou
    t._ultimo -= 5
    c.botoes["pilar"].trigger()                                     # o mesmo comando de novo
    assert convite.isVisible()


def test_tutorial_fechado_durante_o_dialogo_nao_reaparece(tela):
    w, c = tela
    t = c.tutoriais
    t.abrir(comando(c, "Preferências do projeto"))

    def no_dialogo():
        t._olhar()
        t.tela.close()
        QApplication.activeModalWidget().accept()
    QTimer.singleShot(60, no_dialogo)
    QDialog(w).exec()
    assert not t.tela.isVisible()
    t.abrir(comando(c, "Parede", "Ferramentas"))
    assert t.tela.isVisible() and t.relogio.isActive()              # e o próximo volta a acompanhar o uso


def test_opcao_desligada_e_comandos_simples_nao_oferecem(tela):
    _w, c = tela
    t = c.tutoriais
    c.botoes["selecionar"].trigger()
    assert t.convite is None or not t.convite.isVisible()
    t._ultimo = 0.0
    t.acao_oferecer.setChecked(False)
    c.botoes["laje"].trigger()
    assert t.convite is None or not t.convite.isVisible()


def test_tutorial_passa_a_ser_da_janela_do_comando_e_avanca_no_ok(tela):
    w, c = tela
    t = c.tutoriais
    t.abrir(comando(c, "Preferências do projeto"))
    visto = []

    def no_dialogo():
        d = QApplication.activeModalWidget()
        t._olhar()
        visto.append(t.tela.windowHandle().transientParent() is d.windowHandle() and t.tela.isVisible())
        d.accept()
    d = QDialog(w)
    QTimer.singleShot(60, no_dialogo)
    d.exec()
    assert visto == [True]
    assert t.tela.windowHandle().transientParent() is w.windowHandle() and t.tela.isVisible()
    assert t.tela.i == 0                                            # esse OK só conta quando o passo espera por ele… e é o último


def test_lista_procura_e_abre(tela):
    _w, c = tela
    t = c.tutoriais
    t.abrir_lista()
    t.lista.filtrar("matriz série")
    assert "Matriz" in t.lista.lista.currentItem().text()
    t.lista._abrir(t)
    assert t.tela.isVisible() and t.tela.nome.text().startswith("Matriz")
    t.abrir_lista()
    t.lista.filtrar("zzz")
    assert not t.lista.vazio.isHidden()


def test_menu_da_base_oferece_antes_de_abrir_a_janela_e_uma_vez_so(tela):
    w, c = tela
    t = c.tutoriais
    alvo = comando(c, "Texto 3D", "Ferramentas")
    menu = next(a.menu() for a in t.por_acao if a.menu() is not None and alvo.acao in a.menu().actions())
    vezes, original = [], t.convite.oferecer if t.convite else None
    if original is None:
        c.botoes["viga"].trigger()
        t._ultimo = 0.0
    t.convite.oferecer = lambda com, _s: vezes.append(com.nome)
    alvo.acao.blockSignals(True)                                    # sem abrir a janela de verdade
    menu.popup(w.mapToGlobal(w.rect().center()))
    menu.setActiveAction(alvo.acao)
    p = QPointF(menu.actionGeometry(alvo.acao).center())
    QApplication.sendEvent(menu, QMouseEvent(QEvent.MouseButtonRelease, p, menu.mapToGlobal(p), Qt.LeftButton, Qt.NoButton, Qt.NoModifier))
    menu.close()
    alvo.acao.blockSignals(False)
    assert vezes == ["Texto 3D…"]
    t._ultimo = 0.0                                                 # a janela ficou aberta um bom tempo
    t._usado(alvo)
    assert vezes == ["Texto 3D…"]
    del t.convite.oferecer
