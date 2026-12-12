# SPDX-License-Identifier: GPL-3.0-or-later
"""Cronograma com dependências e o gráfico de Gantt editável (mouse e tabela)."""
import datetime as dt
from xml.etree import ElementTree as ET

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMessageBox

from archbim import elementos as E
from archbim import gantt as GA
from archbim import orcamento as O
from archbim import orcamento_ui as OU
from core.history import History
from core.scene import Scene

SEGUNDA = dt.date(2026, 5, 4)


def _item(chave, etapa, qtd):
    return {"chave": chave, "etapa": etapa, "servico": f"Serviço {chave}", "un": "m²", "qtd": qtd, "hh": 1.0, "total": 100.0}


# equipe de 1: 8 Hh por dia -> A 5 dias, B 2, C 3
ITENS = [_item("A", "Fundações", 40), _item("B", "Estrutura", 16), _item("C", "Pisos", 24)]


def _crono(ajustes=None, inicio=SEGUNDA):
    return {t["chave"]: t for t in O.cronograma(ITENS, inicio, 1, ajustes)}


def test_dependencias_esperas_e_circulo():
    t = _crono()
    assert [(x["posicao"], x["dias"]) for x in t.values()] == [(0, 5), (5, 2), (7, 3)]
    assert t["A"]["fim"] == dt.date(2026, 5, 8) and t["B"]["inicio"] == dt.date(2026, 5, 11)      # pula o fim de semana
    t = _crono({"A": {"dias": 7}})
    assert t["B"]["posicao"] == 7 and t["C"]["posicao"] == 9                                      # quem vem depois acompanha
    t = _crono({"B": {"espera": -3}, "C": {"depois": ["A"], "espera": 1}})
    assert t["B"]["posicao"] == 2 and t["C"]["posicao"] == 6
    assert _crono({"B": {"depois": []}})["B"]["posicao"] == 0 and _crono({"B": {"espera": -99}})["B"]["posicao"] == 0
    assert _crono({"C": {"depois": ["sumiu"]}})["C"]["depois"] == ["B"]
    with pytest.raises(ValueError, match="círculo"):
        _crono({"A": {"depois": ["C"]}})
    assert O.indice_do_dia(dt.date(2026, 5, 2), dt.date(2026, 5, 9)) == 5 and O.dia_util(dt.date(2026, 5, 2), 5) == dt.date(2026, 5, 11)


def test_arquivos_levam_os_ajustes(tmp_path):
    cab = {"base": "05/2026", "projeto": "04/05/2026", "inicio": "29/05/2026", "equipe": 1}
    ajustes = {"C": {"depois": ["A"], "espera": 40, "feito": 50}, "A": {"feito": 100}}
    O.gerar(tmp_path, cab, ITENS, [], ajustes=ajustes)
    ns = "{http://schemas.microsoft.com/project}"
    tarefas = {t.find(ns + "Name").text: t for t in ET.parse(tmp_path / "cronograma_msproject.xml").iter(ns + "Task")}
    c = tarefas["Serviço C"]
    assert c.find(f"{ns}PredecessorLink/{ns}PredecessorUID").text == tarefas["Serviço A"].find(ns + "UID").text
    assert c.find(f"{ns}PredecessorLink/{ns}LinkLag").text == str(40 * 4800) and c.find(ns + "PercentComplete").text == "50"
    html = (tmp_path / "cronograma_fisico_financeiro.html").read_text(encoding="utf-8")
    assert "width:50%" in html and "07/2026" in html
    meses, linhas = O.por_mes(O.cronograma(O.valores(ITENS, cab), O.data(cab["inicio"]), 1, ajustes))
    assert meses == ["05/2026", "06/2026", "07/2026", "08/2026"][:len(meses)] and len(meses) >= 3
    assert O.por_mes(list(_crono({"A": {"dias": 60, "depois": []}}).values()))[0][0] == "05/2026"


@pytest.fixture
def painel(app):
    p = GA.Painel()
    p.setAttribute(Qt.WA_DontShowOnScreen)
    p.resize(1300, 500)
    p.show()
    p.mostrar(ITENS, SEGUNDA, 1)
    p.grafico.px = 20.0
    p.grafico.medir()
    yield p
    p.close()


def _arrastar(p, linha, dias, ponta=False, soltar=True):
    v, r = p.grafico.viewport(), p.grafico.barra(linha)
    a = QPoint(int(r.right()) - 2 if ponta else int(r.left()) + 12, int(r.center().y()))
    b = a + QPoint(int(dias * p.grafico.px), 0)
    QTest.mousePress(v, Qt.LeftButton, Qt.NoModifier, a)
    QTest.mouseMove(v, (a + b) / 2)
    QTest.mouseMove(v, b)
    if soltar:
        QTest.mouseRelease(v, Qt.LeftButton, Qt.NoModifier, b)


def _por(p):
    return {t["chave"]: t for t in p.tarefas}


def test_arrastar_a_barra_muda_a_data_e_leva_as_seguintes(painel):
    p, avisos = painel, []
    p.mudou.connect(lambda: avisos.append(1))
    assert [bool(e) for e, _g in p.linhas] == [True, False, True, False, True, False]
    _arrastar(p, 3, 2)                                             # B dois dias para a frente
    assert p.ajustes == {"B": {"espera": 2}} and _por(p)["C"]["posicao"] == 9 and len(avisos) == 1
    assert p.tabela.item(3, GA.INICIO).text() == "13/05/2026" and p.tabela.item(3, GA.ESPERA).text() == "2"
    _arrastar(p, 1, 3, ponta=True)                                 # A estica até a segunda: 6 dias úteis
    assert _por(p)["A"]["dias"] == 6 and _por(p)["B"]["espera"] == 2
    p.desfazer()
    p.desfazer()
    assert p.ajustes == {} and not p.botao_desfazer.isEnabled()
    _arrastar(p, 1, -5)                                            # não passa do início da obra
    assert p.ajustes.get("A", {}) == {} and _por(p)["A"]["posicao"] == 0
    _arrastar(p, 3, 4, soltar=False)
    QTest.keyClick(p.grafico, Qt.Key_Escape)
    assert p.ajustes.get("B", {}) == {} and p.grafico.arrasto is None


def test_editar_pela_tabela(painel):
    p = painel

    def escrever(linha, coluna, texto):
        p.tabela.item(linha, coluna).setText(texto)
    escrever(3, GA.DIAS, "4")
    escrever(3, GA.INICIO, "16/05/2026")                           # sábado: vai para a segunda
    assert _por(p)["B"]["inicio"] == dt.date(2026, 5, 18) and _por(p)["B"]["dias"] == 4
    escrever(5, GA.DEPOIS, "1")
    assert _por(p)["C"]["depois"] == ["A"] and _por(p)["C"]["posicao"] == 5
    escrever(5, GA.DEPOIS, "")
    assert _por(p)["C"]["posicao"] == 0
    escrever(5, GA.FIM, "12/05/2026")
    assert _por(p)["C"]["dias"] == 7
    escrever(5, GA.FEITO, "35")
    escrever(3, GA.DIAS, "")                                       # vazio volta ao calculado
    assert _por(p)["C"]["feito"] == 35 and _por(p)["B"]["dias"] == 2
    antes = dict(p.ajustes)
    for coluna, texto in ((GA.DEPOIS, "3"), (GA.DEPOIS, "9"), (GA.DEPOIS, "abc"), (GA.DIAS, "-2"), (GA.DIAS, "nan"), (GA.DIAS, "inf"),
                          (GA.INICIO, "amanhã"), (GA.FIM, "01/01/2020"), (GA.FEITO, "120"), (GA.ESPERA, "1,5")):
        escrever(5, coluna, texto)
        assert p.ajustes == antes and "c0392b" in p.aviso.text(), (coluna, texto)
    escrever(1, GA.DEPOIS, "2")                                    # B depende de A: círculo
    assert p.ajustes == antes and "círculo" in p.aviso.text()
    p.tudo_automatico()
    assert p.ajustes == {"C": {"feito": 35}}


def test_janela_guarda_no_projeto(app, monkeypatch, tmp_path):
    s = Scene()
    h = History(s)
    E.criar(s, h, "parede", pontos=[[0, 0], [8, 0]])
    d = OU.DialogoOrcamento(None, s, h, aba=1)
    d.setAttribute(Qt.WA_DontShowOnScreen)
    d.show()
    p = d.cronograma
    assert p.tarefas and d.abas.currentWidget() is p
    t = p.tarefas[1]
    assert p.mudar(t, dias=t["dias"] + 3)
    d.campos["inicio"].setText("errado")
    d._atualizar_cronograma()
    assert not p.tarefas and "data" in p.aviso.text().lower()
    d.campos["inicio"].setText("04/05/2026")
    d._atualizar_cronograma()
    assert p.tarefas[0]["inicio"] == SEGUNDA
    respostas = [QMessageBox.Cancel, QMessageBox.Save]
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: respostas.pop(0))
    d.reject()
    assert d.isVisible()
    d.reject()                                                     # fechar pelo X oferece guardar
    assert not d.isVisible() and E.projeto(s)["orcamento"]["cronograma"] == {t["chave"]: {"dias": t["dias"] + 3}}
    outra = OU.DialogoOrcamento(None, s, h)
    assert outra.cronograma.ajustes == {t["chave"]: {"dias": t["dias"] + 3}}
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: None)
    assert len(outra.gerar(str(tmp_path))) == 6
    outra._linha({"chave": "manual 1", "manual": True, "etapa": "Fundações", "servico": "Sapatas", "un": "un", "qtd": 1, "hh": 1.0})
    outra.tabela.setCurrentCell(outra.tabela.rowCount() - 1, 1)
    outra.remover()
    assert not any(i.get("manual") for i in outra.itens)
    outra.reject()                                                 # nada mudou: fecha sem perguntar
