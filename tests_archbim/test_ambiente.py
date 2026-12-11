# SPDX-License-Identifier: GPL-3.0-or-later
"""Preferências do projeto e ambiente de trabalho."""
import json

import pytest

from archbim import ambiente as A
from archbim import elementos as E
from core.history import History
from core.scene import Scene


@pytest.fixture
def cena():
    s = Scene()
    return s, History(s)


def test_preferencias_gravam_no_projeto_e_desfazem(cena):
    s, h = cena
    assert A.ler(s) == A.PADRAO
    prefs = {"info": {"nome": "Casa Rio", "autor": "M"}, "unidades": {"comprimento": "cm", "casas": 1},
             "referencia": {"cota_zero": 100.0}, "padroes": {"parede": {"espessura": 0.2}}}
    A.gravar(s, h, prefs)
    lido = A.ler(s)
    assert lido["info"]["nome"] == "Casa Rio" and lido["info"]["revisao"] == "A"
    assert lido["unidades"] == {"comprimento": "cm", "casas": 1, "angulo_casas": 1}
    E.novo_pavimento(s, h, "1º", 3.0, 3.0)                          # outras gravações do projeto preservam as preferências
    assert A.ler(s)["info"]["nome"] == "Casa Rio"
    h.undo()
    h.undo()
    assert A.ler(s) == A.PADRAO


@pytest.mark.parametrize("ruim", [
    {"unidades": {"comprimento": "km"}}, {"unidades": {"casas": 9}}, {"unidades": {"casas": 1.5}},
    {"referencia": {"cota_zero": float("nan")}}, {"info": {"nome": 3}}, {"padroes": {"nave": {"x": 1}}},
    {"padroes": {"parede": {"inexistente": 1}}}, {"padroes": {"parede": {"espessura": "fina"}}},
    {"padroes": {"porta": {"visor": 1.0}}}, {"padroes": []}])
def test_preferencias_invalidas(cena, ruim):
    s, h = cena
    with pytest.raises(ValueError):
        A.gravar(s, h, ruim)
    assert A.ler(s) == A.PADRAO


def test_padroes_em_texto_ida_e_volta():
    texto = "parede.espessura = 0,2\n# comentário\nporta.visor = sim\nescada.tipo_escada = em L\nviga.largura=0.25"
    p = A.padroes_de_texto(texto)
    assert p == {"parede": {"espessura": 0.2}, "porta": {"visor": True}, "escada": {"tipo_escada": "em L"},
                 "viga": {"largura": 0.25}}
    assert A.padroes_de_texto(A.padroes_em_texto(p)) == p
    assert A.padroes_de_texto("trelica.paineis = 8")["trelica"]["paineis"] == 8 and isinstance(
        A.padroes_de_texto("trelica.paineis = 8")["trelica"]["paineis"], int)
    with pytest.raises(ValueError):
        A.padroes_de_texto("sem igual")


def test_aplicar_padroes_aos_parametros_das_ferramentas():
    par = {t: {**E.TIPOS[t][3], **E.COMUNS} for t in E.TIPOS}
    A.aplicar_padroes(par, {"padroes": {"parede": {"espessura": 0.3, "nao_existe": 1}, "fantasma": {"a": 1}}})
    assert par["parede"]["espessura"] == 0.3 and "nao_existe" not in par["parede"]


def test_formatacao_com_unidades_do_projeto():
    p = A.validar({"unidades": {"comprimento": "cm", "casas": 1}, "referencia": {"cota_zero": 10.0}})
    assert A.comprimento(p, 1.234) == "123.4 cm"
    assert A.cota_do_projeto(p, 12.5) == "250.0 cm"
    assert A.angulo(p, 33.333) == "33.3°"
    assert A.comprimento(A.validar({"unidades": {"comprimento": "mm", "casas": 0}}), 0.0125) == "12 mm"


def test_perfil_do_usuario_guarda_so_o_que_mudou(tmp_path):
    par = {t: {**E.TIPOS[t][3], **E.COMUNS} for t in E.TIPOS}
    par["parede"]["espessura"] = 0.22
    par["viga"]["largura"] = 0.3
    perfil = A.perfil_do_usuario(par, "cm", {"midpoint"})
    assert perfil == {"parametros": {"parede": {"espessura": 0.22}, "viga": {"largura": 0.3}}, "regua": "cm",
                      "snaps_desligados": ["midpoint"]}
    A.salvar_perfil(tmp_path, "Meu jeito", perfil)
    assert "Meu jeito" in A.listar_perfis(tmp_path) and A.listar_perfis(tmp_path)[:4] == list(A.INCLUIDOS)
    assert A.carregar_perfil(tmp_path, "Meu jeito") == perfil
    outro = {t: {**E.TIPOS[t][3], **E.COMUNS} for t in E.TIPOS}
    regua, snaps = A.aplicar_perfil(A.carregar_perfil(tmp_path, "Meu jeito"), outro)
    assert outro["parede"]["espessura"] == 0.22 and regua == "cm" and snaps == ["midpoint"]
    A.aplicar_perfil({}, outro)                                       # restaurar o padrão
    assert outro["parede"]["espessura"] == E.TIPOS["parede"][3]["espessura"]
    A.excluir_perfil(tmp_path, "Meu jeito")
    assert "Meu jeito" not in A.listar_perfis(tmp_path)
    for erro in (lambda: A.excluir_perfil(tmp_path, "Padrão"), lambda: A.carregar_perfil(tmp_path, "nada"),
                 lambda: A.salvar_perfil(tmp_path, "  ", {})):
        with pytest.raises(ValueError):
            erro()


def test_perfis_incluidos_sao_validos_e_perfil_ruim_e_recusado(tmp_path):
    par = {t: {**E.TIPOS[t][3], **E.COMUNS} for t in E.TIPOS}
    for nome in A.INCLUIDOS:
        A.aplicar_perfil(A.carregar_perfil(tmp_path, nome), par)
    for ruim in ({"regua": "km"}, {"parametros": {"nave": {}}}, [], {"parametros": []}):
        with pytest.raises(ValueError):
            A.validar_perfil(ruim)
    (tmp_path / "quebrado.json").write_text("{nao é json", encoding="utf-8")
    with pytest.raises(ValueError):
        A.carregar_perfil(tmp_path, "quebrado")
    (tmp_path / "x.json").write_text(json.dumps({"parametros": {"parede": {"espessura": 0.5, "lixo": 1}}}), encoding="utf-8")
    assert A.validar_perfil(A.carregar_perfil(tmp_path, "x"))["parametros"] == {"parede": {"espessura": 0.5}}


def test_cota_do_elemento_respeita_as_preferencias(cena):
    from archbim import cotas
    s, h = cena
    p = E.criar(s, h, "pilar", ponto=[0, 0])
    assert cotas.texto(s, p, 1.5) == cotas.EL.texto_cota(1.5)                 # sem preferências: como sempre
    A.gravar(s, h, {"unidades": {"comprimento": "cm", "casas": 0}, "referencia": {"cota_zero": 0.5}})
    assert cotas.texto(s, p, 1.5) == "100 cm"
    E.novo_pavimento(s, h, "1º", 3.0, 3.0)
    p2 = E.criar(s, h, "pilar", ponto=[2, 0])
    assert cotas.texto(s, p2, 3.4).endswith("(pav. 40 cm)")
