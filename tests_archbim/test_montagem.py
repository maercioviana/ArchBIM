# SPDX-License-Identifier: GPL-3.0-or-later
"""Montagem de paredes e lajes: camadas próprias, contorno desenhado, saliências, frisos, vãos e biblioteca."""
import pytest
from PySide6.QtGui import QVector3D

from archbim import elementos as E, geometria as G, montagem as MO
from archbim.elevacoes import limites
from core import solids
from core.history import History
from core.scene import Scene

BANDA = {"tipo": "saliência", "lado": "externa", "de": "base", "distancia": 1.0, "altura": 0.2, "profundidade": 0.05}
FRISO = {"tipo": "friso", "lado": "externa", "de": "topo", "distancia": 0.3, "altura": 0.1, "profundidade": 0.02}
CAMADAS = [{"funcao": "acabamento externo", "nome": "Reboco", "espessura": 0.03, "nucleo": False, "cor": [0.9, 0.9, 0.8, 1.0]},
           {"funcao": "estrutura", "nome": "Bloco cerâmico", "espessura": 0.14, "nucleo": True, "cor": [0.8, 0.4, 0.3, 1.0]},
           {"funcao": "acabamento interno", "nome": "Reboco", "espessura": 0.03, "nucleo": False, "cor": [0.9, 0.9, 0.8, 1.0]}]


@pytest.fixture(autouse=True)
def _biblioteca(tmp_path, monkeypatch):
    monkeypatch.setattr(MO, "_arquivo", lambda: tmp_path / "montagens.json")


def _volume(g):
    return solids._to_manifold(g, solids._Sources(), 0).volume()


def _parede(s, h, pontos=((0, 0), (4, 0)), **p):
    return E.criar(s, h, "parede", pontos=[list(q) for q in pontos], altura=3.0, **{"espessura": 0.2, **p})


def test_saliencia_e_friso_num_solido_so():
    s = Scene()
    h = History(s)
    g = _parede(s, h, saliencias=[BANDA, FRISO])
    assert _volume(g) == pytest.approx(4 * (0.2 * 3 + 0.2 * 0.05 - 0.1 * 0.02), abs=1e-5)
    x0, y0, _z, x1, y1, _t = limites(g)
    assert (y0, y1) == pytest.approx((-0.1, 0.15), abs=1e-5)
    g = E.editar(s, h, g, altura=3.5)                       # o friso conta do topo e sobe junto
    zs = {round(v.position.z(), 3) for v in g.mesh.vertices}
    assert {1.0, 1.2, 3.1, 3.2, 3.5} <= zs


def test_camadas_proprias_com_saliencia_contorno_e_topo_inclinado():
    s = Scene()
    h = History(s)
    molde = {**BANDA, "contorno": [[0, 0], [1, 0], [0.4, 1], [0, 1]]}
    g = _parede(s, h, estrutura="composta", composicao=MO.PROPRIA, camadas_def=CAMADAS, saliencias=[molde, FRISO])
    assert E.dados(g)["espessura"] == 0.2
    assert _volume(g) == pytest.approx(4 * (0.6 + 0.2 * 0.05 * 0.7 - 0.002), abs=1e-5)
    cores = {tuple(round(c, 2) for c in f.attrs["color"][:3]) for f in g.mesh.faces}
    assert cores == {(0.9, 0.9, 0.8), (0.8, 0.4, 0.3)}
    g = E.editar(s, h, g, forma_topo="inclinado", altura_pico=4.0)
    assert _volume(g) == pytest.approx(4 * (0.2 * 3.5 + 0.2 * 0.05 * 0.7 - 0.002), abs=1e-4)


def test_porta_e_janela_atravessam_a_saliencia_e_o_friso():
    s = Scene()
    h = History(s)
    g = _parede(s, h, saliencias=[BANDA, FRISO])
    cheio = _volume(g)
    porta = E.inserir_vao(s, h, "porta", g, QVector3D(2, 0, 1), largura=0.8, altura=2.1)
    g = E.por_id(s, E.dados(g)["id"])
    furo = 0.8 * (2.1 * 0.2 + 0.2 * 0.05)
    assert _volume(g) == pytest.approx(cheio - furo, abs=1e-4)
    E.editar(s, h, porta, largura=1.0)
    assert _volume(E.por_id(s, E.dados(g)["id"])) == pytest.approx(cheio - furo / 0.8, abs=1e-4)
    h.undo()
    h.undo()
    assert _volume(E.por_id(s, E.dados(g)["id"])) == pytest.approx(cheio, abs=1e-4)
    E.inserir_vao(s, h, "janela", g, QVector3D(2, 0, 1), largura=1.0, altura=1.0, peitoril=0.9)
    g = E.editar(s, h, E.por_id(s, E.dados(g)["id"]), saliencias=[])     # sem saliências volta ao corte comum
    assert _volume(g) == pytest.approx(4 * 0.6 - 0.2, abs=1e-4)


def test_canto_de_duas_paredes_com_a_mesma_saliencia():
    s = Scene()
    h = History(s)
    _parede(s, h, ((0, 0), (0, 4)), saliencias=[BANDA])
    _parede(s, h, ((0, 4), (4, 4)), saliencias=[BANDA])
    # as duas bandas (por fora) se encontram na meia-esquadria: a soma é a do contorno inteiro
    total = sum(_volume(g) for g, _d in E.todos(s))
    assert total == pytest.approx(3 * 0.2 * 8 + 0.2 * 0.05 * (8 + 2 * 0.125), abs=2e-4)


def test_contorno_proprio():
    s = Scene()
    h = History(s)
    perfil = {"altura": 3000, "pontos": [[0, 0], [400, 0], [300, 500], [300, 2800], [400, 3000], [0, 3000]]}
    g = _parede(s, h, estrutura="perfil complexo", perfil=MO.PROPRIA, perfil_def=perfil)
    assert E.dados(g)["espessura"] == 0.4
    a = _volume(g)
    g = E.editar(s, h, g, altura=3.6)                       # só a parte do meio estica
    assert _volume(g) - a == pytest.approx(4 * 0.6 * 0.3, abs=1e-4)
    with pytest.raises(ValueError):
        E.editar(s, h, g, altura=0.4)


def test_biblioteca_e_troca_de_composicao():
    s = Scene()
    h = History(s)
    MO.guardar("Fachada", "parede", {"estrutura": "composta", "camadas_def": CAMADAS, "saliencias": [BANDA]})
    with pytest.raises(ValueError):
        MO.guardar("drywall 10", "parede", {"estrutura": "composta"})
    g = _parede(s, h, estrutura="composta", composicao="Fachada")
    d = E.dados(g)
    assert len(d["camadas_def"]) == 3 and d["saliencias"][0]["altura"] == 0.2
    MO.excluir("Fachada")
    g = E.editar(s, h, g, altura=2.8, composicao="Fachada")  # continua a do projeto
    assert E.dados(g)["camadas_def"]
    g = E.editar(s, h, g, composicao="drywall 10")
    assert "camadas_def" not in E.dados(g) and "saliencias" not in E.dados(g) and E.dados(g)["espessura"] == 0.1
    laje = E.criar(s, h, "laje", pontos=[[0, 0], [3, 0], [3, 3], [0, 3]], estrutura="composta", composicao=MO.PROPRIA,
                   camadas_def=CAMADAS)
    assert _volume(laje) == pytest.approx(9 * 0.2, abs=1e-4)


def test_validacao_e_resumo():
    s = Scene()
    h = History(s)
    for ruim in ({**BANDA, "distancia": 2.9}, {**FRISO, "profundidade": 0.2}, {**BANDA, "altura": 0}):
        with pytest.raises(ValueError):
            _parede(s, h, saliencias=[ruim])
    with pytest.raises(ValueError):
        MO.validar_camadas([{**CAMADAS[0]}])
    with pytest.raises(ValueError):
        MO.validar_camadas([CAMADAS[1], CAMADAS[0], CAMADAS[1]])
    r = MO.resumo(s, CAMADAS)
    assert r["resistencia"] == pytest.approx(0.06 / 1.15 + 0.14 / 0.9) and r["massa"] == pytest.approx(0.06 * 2000 + 0.14 * 1600)
    assert MO.resumo(s, MO.camadas_de(E.dados(_parede(s, h, estrutura="composta"))))["faltam"] == []


def test_janela(app):
    from conftest import abrir_janela, fechar_janela
    w, c = abrir_janela()
    try:
        g = E.criar(c.cena, c.historia, "parede", pontos=[[0, 0], [4, 0]], altura=3.0)
        igual = E.criar(c.cena, c.historia, "parede", pontos=[[0, 5], [4, 5]], altura=3.0)
        c.cena.selection.clear()
        c.cena.selection.add(g)
        c.atualizar()
        c.editar_montagem()
        j = c.janela_montagem
        assert j.alvos == [E.dados(g)["id"]] and j.modelo.currentText() == "(sem montagem)"
        j.estrutura.setCurrentText("composta")
        assert [k["nome"] for k in j.camadas] == ["Bloco cerâmico"]
        j.inserir_camada()
        j.t_camadas.cellWidget(0, 1).setCurrentText("Poliestireno expandido (EPS)")
        j.t_camadas.cellWidget(0, 2).setValue(50)
        assert "200,0 mm" in j.resumo.text() and "Transmitância" in j.resumo.text()
        j.mover_camada(1)
        assert [k["nome"] for k in j.camadas] == ["Bloco cerâmico", "Poliestireno expandido (EPS)"]
        j.t_camadas.cellWidget(0, 3).setChecked(False)      # sem núcleo: avisa e não deixa aplicar
        assert "núcleo" in j.aviso.text() and not j.b_aplicar.isEnabled()
        j.t_camadas.cellWidget(0, 3).setChecked(True)
        j.inserir_saliencia("saliência")
        j._perfil(j.saliencias[0], "reto 7 cm")
        j._mostrar()
        assert j.saliencias[0]["altura"] == pytest.approx(0.07) and len(j.secao.pecas) == 3
        j.iguais.setChecked(True)
        j.aplicar()
        for x in (g, igual):
            d = E.dados(E.por_id(c.cena, E.dados(x)["id"]))
            assert d["composicao"] == MO.PROPRIA and d["espessura"] == 0.2 and len(d["saliencias"]) == 1
            assert d["camadas_def"][1]["receita"]["mat"] == "Poliestireno expandido (EPS)"
        assert "Bloco cerâmico" in c.cena.materials
        c.historia.undo()                                   # tudo num passo
        assert "camadas_def" not in E.dados(E.por_id(c.cena, E.dados(g)["id"]))
        j.guardar("Minha fachada")
        assert j.modelo.currentData() == "Minha fachada"

        c.cena.selection.clear()                            # a ferramenta desenha com ela, e a barra a troca por outra
        c.editar_montagem("parede")
        j.estrutura.setCurrentText("composta")
        j._do_modelo("Minha fachada")
        j.aplicar()
        p = c.parametros["parede"]
        assert p["composicao"] == "Minha fachada" and len(p["camadas_def"]) == 2
        c.esquecer_montagem("parede")
        assert not p["camadas_def"] and not p["saliencias"]
        j.estrutura.setCurrentText("perfil complexo")
        j._contorno_de("talude (base larga)")
        j.pontos.item(0, 0).setText("20")
        assert j.mudancas()["perfil"] == MO.PROPRIA and j.mudancas()["perfil_def"]["pontos"]
        c.editar_montagem("laje")
        assert not j.abas.isTabVisible(2) and j.estrutura.count() == 2
        j.estrutura.setCurrentText("composta")
        assert len(j.secao.pecas) == 1
        j.hide()
    finally:
        fechar_janela(w)
