"""Quantitativos, preços do usuário, correção no tempo e cronograma."""
import datetime as dt
import zipfile
from xml.etree import ElementTree as ET

import pytest
from PySide6.QtGui import QVector3D as V

from archbim import documentacao as DOC
from archbim import elementos as E
from archbim import orcamento as O
from core.history import History
from core.scene import Scene

CAB = {"base": "01/2026", "projeto": "10/03/2026", "inicio": "04/05/2026", "indice": 1.0, "bdi": 25.0, "equipe": 4}


@pytest.fixture
def casa():
    s = Scene()
    h = History(s)
    p = E.criar(s, h, "parede", pontos=[[0, 0], [8, 0], [8, 6], [0, 6]], fechada=True)
    E.inserir_vao(s, h, "porta", p, V(4, -0.07, 1))
    E.criar(s, h, "laje", pontos=[[0, 0], [8, 0], [8, 6], [0, 6]], nivel=3.0)
    E.criar(s, h, "pilar", ponto=[1, 1])
    E.criar(s, h, "telhado", pontos=[[0, 0], [8, 6]])
    return s


def test_quantidades(casa):
    itens = {i["chave"]: i for i in O.servicos(casa)}
    alvenaria = next(i for k, i in itens.items() if k.startswith("Alvenaria"))
    porta = next(i for k, i in itens.items() if k.startswith("Portas"))
    assert porta["qtd"] == 1 and 70 < alvenaria["qtd"] < 28 * 3
    assert itens["Chapisco"]["qtd"] == pytest.approx(2 * alvenaria["qtd"])
    assert itens["Concreto estrutural em lajes"]["qtd"] > 4 and itens["Madeiramento do telhado"]["qtd"] > 0
    assert any(k.startswith("Telhamento") for k in itens) and not any("()" in k for k in itens)
    nomes = [n for n, _u, _q in O.insumos(casa, list(itens.values()))]
    assert "Aço CA-50" in nomes and any(n.startswith("Telha ") for n in nomes)


@pytest.mark.parametrize("pontos, fechada, vaos", [
    ([[0, 0], [6, 0]], False, [("porta", 2, 0)]),
    ([[0, 0], [6, 0]], False, [("janela", 2, 0)]),
    ([[50, 90], [56, 90]], False, [("janela", 52, 90)]),                        # longe da origem
    ([[0, 0], [6, 0], [6, 4], [0, 4]], True, [("porta", 1, 0), ("janela", 4, 0), ("janela", 6, 2), ("janela", 3, 4)]),
])
def test_alvenaria_desconta_cada_vao_uma_vez(pontos, fechada, vaos):
    s = Scene()
    h = History(s)
    parede = E.criar(s, h, "parede", pontos=pontos, fechada=fechada, altura=2.8)
    bruta = DOC.volume_do_grupo(parede) / 0.15
    for tipo, x, y in vaos:
        E.inserir_vao(s, h, tipo, next(g for g, d in E.todos(s) if d["tipo"] == "parede"), V(x, y, 0))
    liquida = bruta - sum(d["largura"] * d["altura"] for _g, d in E.todos(s) if d["tipo"] != "parede")
    itens = {i["base"]: i["qtd"] for i in O.servicos(s)}
    assert itens["Alvenaria de blocos cerâmicos"] == pytest.approx(liquida, rel=1e-3)
    assert itens["Chapisco"] == pytest.approx(2 * liquida, rel=1e-3)


def test_precos_csv_e_xlsx(tmp_path):
    c = tmp_path / "p.csv"
    c.write_text("Tabela\nCódigo;Descrição;Unidade;Preço unitário\n87;CHAPISCO APLICADO;M2;4,50\n88;CIMENTO;KG;R$ 1.234,56\n",
                 encoding="latin-1")
    t = O.ler_precos(c)
    assert t["87"] == ("CHAPISCO APLICADO", "M2", 4.5) and t["88"][2] == 1234.56
    assert O.procurar(t, "chapisco") == ["87"]
    x = tmp_path / "p.xlsx"
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    def linha(n, *v):
        return f"<row r='{n}'>" + "".join(f"<c r='{l}{n}' t='inlineStr'><is><t>{t}</t></is></c>" for l, t in zip("ABCD", v)) + "</row>"
    with zipfile.ZipFile(x, "w") as z:
        z.writestr("xl/worksheets/sheet1.xml", f"<worksheet {ns}><sheetData>{linha(1, 'Código', 'Descrição', 'SP', 'RJ')}"
                   f"{linha(2, '9', 'AREIA', '10.5', '12')}</sheetData></worksheet>")
    assert O.ler_precos(x, "RJ")["9"][2] == 12.0
    vazio = tmp_path / "v.csv"
    vazio.write_text("a;b\n1;2\n")
    with pytest.raises(ValueError):
        O.ler_precos(vazio)


def test_correcao_cronograma_e_arquivos(casa, tmp_path):
    itens = O.servicos(casa)
    for i in itens:
        i.update(preco=100.0, hh=O.SERVICOS[i["base"]][2])
    v = O.valores(itens, CAB)
    assert v[0]["no_projeto"] == pytest.approx(100 * 1.01 ** 2) and v[0]["no_inicio"] == pytest.approx(100 * 1.01 ** 4)
    t = O.cronograma(v, dt.date(2026, 5, 2), 4)                    # sábado: começa na segunda
    assert t[0]["inicio"] == dt.date(2026, 5, 4) and all(d.weekday() < 5 for x in t for d in x["datas"])
    assert all(a["fim"] < b["inicio"] for a, b in zip(t, t[1:]))
    meses, linhas = O.por_mes(t)
    assert sum(sum(l.values()) for l in linhas.values()) == pytest.approx(sum(x["total"] for x in v))
    arquivos = O.gerar(tmp_path / "saida", CAB, itens, O.insumos(casa, itens))
    assert len(arquivos) == 6 and all(a.stat().st_size > 100 for a in arquivos)
    xml = ET.parse(tmp_path / "saida" / "cronograma_msproject.xml")
    assert len(xml.findall(".//{http://schemas.microsoft.com/project}Task")) > len(itens)
