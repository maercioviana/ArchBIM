# SPDX-License-Identifier: GPL-3.0-or-later
"""0.42.0: molduras, chamadas das cotas, localizar e selecionar, busca, informações, escada em partes, textos e tempo."""
from datetime import datetime

import pytest
from PySide6.QtGui import QVector3D as V

from archbim import ambiente as AM
from archbim import anotacao as AN
from archbim import anotacao_desenho as AD
from archbim import carimbo as CB
from archbim import chamadas_cota as CC
from archbim import elementos as E
from archbim import escadas as ES
from archbim import localizar as LO
from archbim import tempo
from archbim.janela_info import InfoDoProjeto, nome_livre
from core.dimension import Dimension
from core.history import History
from core.scene import Scene
from tests_archbim.conftest import abrir_janela, fechar_janela

PLANTA = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, -1.0]]


@pytest.fixture
def cena(app):
    s = Scene()
    return s, History(s)


@pytest.fixture(scope="module")
def casca(app):
    w, c = abrir_janela()
    yield c
    fechar_janela(w)


@pytest.mark.parametrize("moldura", AD.MOLDURAS[4:])
@pytest.mark.parametrize("a, b", ((10, 2), (2, 6)))
def test_moldura_envolve_o_texto(moldura, a, b):
    from shapely.geometry import Polygon, box
    meia, pts = AD._contorno(moldura, a, b)
    assert Polygon(pts).buffer(1e-6 if moldura != "oval" else 0.02).contains(box(-a, -b, a, b))
    assert max(p[0] for p in pts) == pytest.approx(meia)


def test_maiusculas_so_na_selecao(cena):
    s, h = cena
    for t in ("cozinha", "sala de estar"):
        g = AN.novo_grupo(s, "texto", [(0, 0, 0)], PLANTA, 50, AN.PREFIXO + "Planta · Térreo", texto=t)
        s.groups.append(g)
    um = s.groups[0]
    assert AN.mudar_caixa(s, h, "MAIÚSCULAS", [um]) == 1
    assert sorted(d["texto"] for _g, d in AN.todas(s)) == ["COZINHA", "sala de estar"]
    assert AN.mudar_caixa(s, h, "Primeira letra maiúscula") == 2
    h.undo()
    h.undo()
    assert sorted(d["texto"] for _g, d in AN.todas(s)) == ["cozinha", "sala de estar"]


# ---- cotas -----------------------------------------------------------------------
def test_chamadas_por_ponta_salvam_e_desfazem(cena, tmp_path):
    from formats.igz import load_into, save_scene
    s, h = cena
    d = Dimension(V(0, 0, 0), V(4, 0, 0), V(0, 1, 0))
    s.dimensions.append(d)
    ap, bp = d.line_points()
    assert [(p, q) for p, q, _c in CC.tracos(d, s.dimension_style, ap, bp)] == list(d.extension_segments(ap, bp))
    novo = {"a": {**CC.PADRAO, "avanco": 0.2, "folga": 0.1, "tipo": "tracejada", "cor": "#ff0000"}, "b": {**CC.PADRAO, "visivel": False}}
    h.execute(CC.MudarChamadas([d], novo))
    (p, q, c), = CC.tracos(d, s.dimension_style, ap, bp)
    assert (p.y(), q.y()) == pytest.approx((0.1, 1.2))
    marcas = CC.no_papel((0, 0), (0, 10), c, (45, 55, 75))
    assert len(marcas) == 4 and all(m[0] == "xpoly" and m[3] == (255, 0, 0) for m in marcas)
    save_scene(s, tmp_path / "c.igz")
    outra = Scene()
    load_into(outra, tmp_path / "c.igz")
    assert outra.dimensions[0].chamadas == novo
    h.undo()
    assert len(CC.tracos(d, s.dimension_style, ap, bp)) == 2
    h.execute(CC.MudarChamadas([], {**CC.PADRAO, "comprimento": 0.3}, padrao=True))
    assert [(q - p).length() for p, q, _c in CC.tracos(d, s.dimension_style, ap, bp)] == pytest.approx([0.3, 0.3])


def test_dialogo_das_chamadas(cena):
    s, _h = cena
    d = Dimension(V(0, 0, 0), V(4, 0, 0), V(0, 1, 0))
    dialogo = CC.DialogoChamadas(None, s, [d])
    dialogo.iguais.setChecked(False)
    dialogo.campos["b"]["avanco"].setValue(0.15)
    novo = dialogo.comando().novo
    assert (novo["a"]["avanco"], novo["b"]["avanco"]) == (0, 0.15)
    assert not dialogo.grab().isNull()


# ---- localizar --------------------------------------------------------------------
@pytest.fixture
def casa(cena):
    s, h = cena
    a = E.criar(s, h, "parede", pontos=[[0, 0], [6, 0]], altura=2.8)
    b = E.criar(s, h, "parede", pontos=[[0, 0], [0, 4]], altura=2.8)
    E.criar(s, h, "pilar", ponto=[3, 0])
    E.criar(s, h, "laje", pontos=[[0, 0], [6, 0], [6, 4], [0, 4]], espessura=0.12)
    E.inserir_vao(s, h, "porta", a, V(1, 0, 0), largura=0.8, altura=2.1)
    return s


def test_localizar(casa):
    s = casa
    a, b = (E.por_id(s, i) for i in ([d["id"] for _g, d in E.todos(s) if d["tipo"] == "parede"]))
    assert len(LO.achar(s)) == len(E.todos(s))
    assert LO.achar(s, "parede", [("Rotação da parede (°)", "=", "90")]) == [b]
    assert LO.achar(s, "parede", [("Comprimento no eixo (m)", ">", "5,5")]) == [a]
    assert LO.achar(s, "parede", [("Número de pilares", "≥", "1")]) == [a]
    assert LO.achar(s, "parede", [("Área das portas (m²)", "=", "1,68"), ("Número de portas", "=", "1")]) == [a]
    assert len(LO.achar(s, "laje", [("Espessura", "=", "0,12"), ("Área medida (m²)", ">", "20")])) == 1
    assert LO.achar(s, None, [("Espessura", "=", "0.12"), ("Pavimento", "contém", "ausente")]) == []
    with pytest.raises(ValueError, match="número"):
        LO.achar(s, "parede", [("Altura", "=", "alto")])


def test_janela_localizar_seleciona(casca):
    c = casca
    c.cena.groups.clear()
    E.criar(c.cena, c.historia, "parede", pontos=[[0, 0], [6, 0]])
    E.criar(c.cena, c.historia, "parede", pontos=[[0, 5], [2, 5]])
    LO.JanelaLocalizar.ultima = (None, [])
    j = c.localizar()
    j.tipo.setCurrentIndex(j.tipo.findData("parede"))
    j.criterio("Comprimento no eixo (m)", ">", "3")
    assert j.contagem.text() == "1 elemento encontrado"
    j.selecionar()
    assert len(c.cena.selection) == 1
    j.selecionar("tirar")
    assert not c.cena.selection
    j.close()


# ---- busca de parâmetros -----------------------------------------------------------
def test_busca_nas_janelas(casca):
    from archbim.formulario import DialogoParametros
    d = DialogoParametros(None, "escada", {}, "x")
    d.busca.setText("espessura degrau")
    form = d.widgets["espessura_degrau"].parentWidget().layout()
    assert [k for k, w in d.widgets.items() if form.isRowVisible(w)] == ["espessura_degrau"]
    c = casca
    c.cena.groups.clear()
    c.cena.selection.clear()
    g = E.criar(c.cena, c.historia, "parede", pontos=[[0, 0], [6, 0]])
    E.inserir_vao(c.cena, c.historia, "porta", g, V(1, 0, 0))
    for tipo, texto, chave in (("parede", "espessura", "espessura"), ("porta", "pux", "puxador")):
        alvo = next(g for g, d in E.todos(c.cena) if d["tipo"] == tipo)
        c.cena.selection.clear()
        c.cena.selection.add(alvo)
        c._visto = None
        c.atualizar()
        j = c.janela_edicao
        j._procurar(texto)
        pai = j.widgets[chave].parentWidget().layout()
        assert pai.isRowVisible(j.widgets[chave])
        if tipo == "porta":
            assert j.pilha.currentWidget() is j.widgets[chave].parentWidget()
        j._procurar("")


# ---- informações do projeto ----------------------------------------------------------
def test_info_do_projeto(cena):
    s, h = cena
    prefs = AM.ler(s)
    w = InfoDoProjeto({**prefs["info"], "cliente": "Ana"}, prefs["grupos_info"])
    i = w.novo_campo()
    i.setText(0, "Alvará")
    i.setText(1, "123/2026")
    info, grupos = w.ler()
    assert info["Alvará"] == "123/2026" and info["cliente"] == "Ana" and "Alvará" in grupos[0][1]
    AM.gravar(s, h, {**prefs, "info": info, "grupos_info": grupos})
    assert AM.ler(s)["grupos_info"] == grupos and AM.ler(s)["info"]["Alvará"] == "123/2026"
    assert CB.preencher("{Alvará} de {cliente}", AM.ler(s)["info"]) == "123/2026 de Ana"
    w.busca.setText("alvar")
    assert not i.isHidden() and sum(not c.isHidden() for _g, cs in w._todos() for c in cs) == 1
    with pytest.raises(ValueError, match="já existe"):
        nome_livre("escala", [])
    w.arvore.setCurrentItem(w.arvore.topLevelItem(0))
    w.excluir()                                             # grupo com campos do programa não se apaga
    assert w.arvore.topLevelItemCount() == 3
    # projeto gravado antes dos grupos abre com todos os campos
    velho = InfoDoProjeto({"nome": "Casa"}, [])
    assert set(velho.ler()[0]) == set(AM.PADRAO["info"])


# ---- escada -----------------------------------------------------------------------------
@pytest.mark.parametrize("forma", ES.FORMAS)
def test_escada_em_partes(cena, forma):
    s, h = cena
    g = E.criar(s, h, "escada", pontos=[[0, 0], [1, 0]], tipo_escada=forma, altura=2.8, acabamento_piso=0.03)

    def alturas(g):
        zs = [v.position.z() for v in g.mesh.vertices]
        return min(zs), max(zs)
    inteira = alturas(g)
    sem = E.editar(s, h, g, acabamento_piso=0.0)
    assert alturas(sem) == pytest.approx(inteira, abs=1e-4)  # o piso acabado fica na mesma altura
    estrutura = E.editar(s, h, sem, acabamento_piso=0.03, mostrar_escada="só a estrutura")
    assert alturas(estrutura)[0] >= inteira[0] - 1e-4
    n = len(estrutura.mesh.faces)
    acabamento = E.editar(s, h, estrutura, mostrar_escada="só o acabamento")
    assert len(acabamento.mesh.faces) + n >= len(g.mesh.faces)
    with pytest.raises(ValueError, match="acabamento"):
        E.editar(s, h, acabamento, acabamento_piso=0.0)


# ---- tempo --------------------------------------------------------------------------------
def test_folha_de_horas(tmp_path):
    f = tmp_path / "horas.csv"
    tempo.anotar(f, "Casa; Ana", "Planta", datetime(2026, 12, 27, 8), datetime(2026, 12, 27, 9, 30))
    tempo.anotar(f, "Casa; Ana", "Corte", datetime(2026, 12, 27, 10), datetime(2026, 12, 27, 10, 15))
    linhas = tempo.ler(f)
    assert len(linhas) == 2 and tempo.total(linhas, "Casa; Ana") == pytest.approx(1.75)
    assert tempo.relogio(1.75) == "01:45:00"
    assert f.read_bytes().startswith(b"\xef\xbb\xbf") and f.read_bytes().count(b"\xef\xbb\xbf") == 1
