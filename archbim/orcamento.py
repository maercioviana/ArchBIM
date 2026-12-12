# SPDX-License-Identifier: GPL-3.0-or-later
"""Quantitativos, tomada de preços, orçamento e cronograma físico-financeiro.

Preços nunca vêm embutidos: são lidos da tabela (SINAPI ou outra) que o usuário fornecer, ou digitados.
Consumos de material e produtividades (Hh por unidade) são estimativas usuais, para o orçamentista conferir.
"""
from __future__ import annotations

import csv
import datetime as dt
import html
import math
import re
import unicodedata
import zipfile
from graphlib import CycleError, TopologicalSorter
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

import numpy as np
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

from . import documentacao as DOC
from . import elementos as E

ETAPAS = ("Serviços preliminares", "Fundações", "Estrutura", "Alvenaria e divisórias", "Cobertura", "Esquadrias",
          "Instalações", "Revestimentos", "Pisos", "Pintura", "Complementares", "Limpeza")

#: serviço -> (etapa, unidade, Hh por unidade, palavras para procurar na tabela de preços)
SERVICOS = {
    "Locação da obra": ("Serviços preliminares", "m²", 0.15, "locacao obra"),
    "Concreto estrutural em pilares": ("Estrutura", "m³", 8.0, "concretagem pilares"),
    "Concreto estrutural em vigas": ("Estrutura", "m³", 6.0, "concretagem vigas"),
    "Concreto estrutural em lajes": ("Estrutura", "m³", 4.0, "concretagem lajes"),
    "Concreto em escadas": ("Estrutura", "m³", 10.0, "concretagem escada"),
    "Fôrmas de madeira": ("Estrutura", "m²", 1.2, "forma madeira"),
    "Armação de aço CA-50": ("Estrutura", "kg", 0.08, "armacao aco ca-50"),
    "Alvenaria de blocos cerâmicos": ("Alvenaria e divisórias", "m²", 1.4, "alvenaria vedacao blocos ceramicos"),
    "Pele de vidro / parede cortina": ("Alvenaria e divisórias", "m²", 3.0, "pele vidro"),
    "Madeiramento do telhado": ("Cobertura", "m³", 30.0, "trama madeira telhado"),
    "Telhamento": ("Cobertura", "m²", 0.6, "telhamento"),
    "Portas (fornecimento e instalação)": ("Esquadrias", "un", 3.0, "porta madeira"),
    "Janelas (fornecimento e instalação)": ("Esquadrias", "m²", 2.5, "janela"),
    "Chapisco": ("Revestimentos", "m²", 0.1, "chapisco"),
    "Reboco / massa única": ("Revestimentos", "m²", 0.6, "massa unica"),
    "Forro": ("Revestimentos", "m²", 0.7, "forro"),
    "Contrapiso": ("Pisos", "m²", 0.4, "contrapiso"),
    "Revestimento de piso": ("Pisos", "m²", 0.6, "revestimento ceramico piso"),
    "Rodapés, guarda-corpos e corrimãos": ("Complementares", "m", 0.6, "rodape"),
    "Pintura látex (2 demãos)": ("Pintura", "m²", 0.35, "pintura latex"),
    "Limpeza final": ("Limpeza", "m²", 0.15, "limpeza final obra"),
}

#: serviço -> [(insumo, unidade, consumo por unidade do serviço, com perda)]
CONSUMOS = {
    "Concreto estrutural em pilares": [("Concreto usinado fck 25 MPa", "m³", 1.05)],
    "Concreto estrutural em vigas": [("Concreto usinado fck 25 MPa", "m³", 1.05)],
    "Concreto estrutural em lajes": [("Concreto usinado fck 25 MPa", "m³", 1.05)],
    "Concreto em escadas": [("Concreto usinado fck 25 MPa", "m³", 1.05)],
    "Fôrmas de madeira": [("Chapa compensada para fôrma", "m²", 0.45), ("Sarrafo e pontalete de madeira", "m", 2.5)],
    "Armação de aço CA-50": [("Aço CA-50", "kg", 1.10), ("Arame recozido", "kg", 0.02)],
    "Alvenaria de blocos cerâmicos": [("Bloco cerâmico (face 19 x 39 cm)", "un", 13.5), ("Argamassa de assentamento", "m³", 0.015)],
    "Chapisco": [("Cimento", "kg", 2.4), ("Areia média", "m³", 0.006)],
    "Reboco / massa única": [("Argamassa de revestimento", "m³", 0.022)],
    "Contrapiso": [("Cimento", "kg", 12.0), ("Areia média", "m³", 0.036)],
    "Revestimento de piso": [("Piso cerâmico ou similar", "m²", 1.10), ("Argamassa colante", "kg", 5.0), ("Rejunte", "kg", 0.3)],
    "Pintura látex (2 demãos)": [("Selador acrílico", "L", 0.12), ("Tinta látex", "L", 0.20)],
}

#: kg de aço e m² de fôrma por m³ de concreto, por peça
_ACO = {"pilares": 100.0, "vigas": 100.0, "lajes": 70.0, "escadas": 90.0}
_FORMA = {"pilares": 12.0, "vigas": 10.0, "lajes": 8.5, "escadas": 8.0}


# ---- quantitativos --------------------------------------------------------------------------------------------

def servicos(cena, perda=10.0):
    """[{chave, etapa, servico, un, qtd}] tirados do modelo (elementos ocultos ficam de fora)."""
    todos = [(g, d) for g, d in E.todos(cena) if not g.hidden]
    soma = {}

    def juntar(nome, qtd, detalhe=""):
        if qtd > 1e-6:
            chave = f"{nome} {detalhe}".replace("()", "").strip()          # sem acabamento informado
            item = soma.setdefault(chave, {"chave": chave, "base": nome, "etapa": SERVICOS[nome][0], "servico": chave,
                                           "un": SERVICOS[nome][1], "qtd": 0.0})
            item["qtd"] += qtd

    vaos = {}
    for _g, d in todos:
        if d["tipo"] in ("porta", "janela"):
            vaos[d.get("parede")] = vaos.get(d.get("parede"), 0.0) + d["largura"] * d["altura"]
    concreto = {}
    faixas = []
    for g, d in todos:
        tipo = d["tipo"]
        if tipo == "parede":
            esp = d["espessura"]
            bruta = DOC.volume_do_grupo(g) / esp                      # já descontado o corte do telhado e dos oitões
            area = max(bruta - vaos.get(d["id"], 0.0), 0.0)
            juntar("Alvenaria de blocos cerâmicos", area, f"(parede de {esp * 100:.0f} cm)")
            juntar("Chapisco", 2 * area)
            juntar("Reboco / massa única", 2 * area)
            juntar("Pintura látex (2 demãos)", 2 * area)
            pts = d["pontos"] + d["pontos"][:1] if d.get("fechada") else d["pontos"]
            faixas.append(LineString(pts).buffer(esp / 2, cap_style="square", join_style="mitre"))
        elif tipo == "cortina":
            juntar("Pele de vidro / parede cortina", DOC._comprimento(d) * d["altura"])
        elif tipo in ("pilar", "viga", "laje"):
            if tipo != "laje" and str(d.get("secao", "")).startswith(("I", "H", "U", "metál")):
                continue                                              # perfil metálico não é concreto
            peca = {"pilar": "pilares", "viga": "vigas", "laje": "lajes"}[tipo]
            concreto[peca] = concreto.get(peca, 0.0) + DOC.volume_do_grupo(g)
        elif tipo == "porta":
            juntar("Portas (fornecimento e instalação)", 1, f"{d['largura']:.2f} x {d['altura']:.2f} m")
        elif tipo in ("janela", "janela_canto"):
            juntar("Janelas (fornecimento e instalação)", d["largura"] * d["altura"], f"({d.get('esquadria', '')})")
        elif tipo == "ambiente":
            juntar("Contrapiso", d["area_m2"])
            juntar("Revestimento de piso", d["area_m2"], f"({d.get('piso', '')})")
            juntar("Forro", d["area_m2"], f"({d.get('forro', '')})")
    if any(d["tipo"] == "escada" and d.get("material", "concreto armado") == "concreto armado" for _g, d in todos):
        concreto["escadas"] = sum(v for m, _n, _d, v, _a in E.escadas_por_material(cena) if m == "concreto armado")
    for peca, volume in concreto.items():
        juntar(f"Concreto {'em escadas' if peca == 'escadas' else 'estrutural em ' + peca}", volume)
        juntar("Fôrmas de madeira", volume * _FORMA[peca])
        juntar("Armação de aço CA-50", volume * _ACO[peca])
    try:
        _cortes, totais, telhas = E.materiais(cena, perda=perda)
    except ValueError:                                                # sem telhado montado
        totais, telhas = [], []
    juntar("Madeiramento do telhado", sum(m3 for *_x, m3 in totais))
    for nome, area, *_resto in telhas:
        juntar("Telhamento", area, f"(telha {nome})")
    for item, _secao, metros, _n in E.lineares(cena):
        juntar("Rodapés, guarda-corpos e corrimãos", metros, f"- {item}")
    area = unary_union(faixas) if faixas else None
    pisos = [Polygon(c.exterior).area for c in getattr(area, "geoms", [area])] if area is not None else []
    projecao = sum(pisos) or sum(DOC._area_poligono(d) for _g, d in todos if d["tipo"] == "laje")
    juntar("Locação da obra", projecao)
    juntar("Limpeza final", projecao)
    return sorted(soma.values(), key=lambda i: (ETAPAS.index(i["etapa"]), i["servico"]))


def insumos(cena, itens, perda=10.0):
    """[(insumo, un, quantidade)]: materiais dos serviços, mais telhas, madeira e esquadrias do modelo."""
    soma = {}
    for i in itens:
        for nome, un, consumo in CONSUMOS.get(i.get("base"), ()):
            soma[(nome, un)] = soma.get((nome, un), 0.0) + i["qtd"] * consumo
        if i.get("base") in ("Portas (fornecimento e instalação)", "Janelas (fornecimento e instalação)"):
            chave = (i["servico"].replace("(fornecimento e instalação)", "-"), i["un"])
            soma[chave] = soma.get(chave, 0.0) + i["qtd"]
    try:
        _cortes, totais, telhas = E.materiais(cena, perda=perda)
    except ValueError:
        totais, telhas = [], []
    for peca, b, h, metros, _m3 in totais:
        chave = (f"Madeira {peca} {b * 100:g} x {h * 100:g} cm", "m")
        soma[chave] = soma.get(chave, 0.0) + metros
    for nome, _area, n, capas, _rincao in telhas:
        soma[(f"Telha {nome}", "un")] = n
        if capas:
            soma[(f"Cumeeira (capa) para telha {nome}", "un")] = capas
    return [(nome, un, math.ceil(q - 1e-9) if un == "un" else round(q, 2)) for (nome, un), q in sorted(soma.items())]


# ---- tabela de preços do usuário ------------------------------------------------------------------------------

def _norma(texto):
    t = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return " ".join(t.lower().split())


def _numero(texto):
    t = str(texto).replace("R$", "").strip()
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    try:
        return float(t)
    except ValueError:
        return None


_NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def _planilhas_xlsx(caminho):
    """Cada aba de um .xlsx como lista de linhas de texto (só valores; sem biblioteca externa)."""
    with zipfile.ZipFile(caminho) as z:
        textos = []
        if "xl/sharedStrings.xml" in z.namelist():
            raiz = ET.fromstring(z.read("xl/sharedStrings.xml"))
            textos = ["".join(t.text or "" for t in si.iter(f"{{{_NS['m']}}}t")) for si in raiz.findall("m:si", _NS)]
        for nome in sorted(n for n in z.namelist() if re.match(r"xl/worksheets/sheet\d+\.xml$", n)):
            linhas = []
            for linha in ET.fromstring(z.read(nome)).iterfind(".//m:sheetData/m:row", _NS):
                celulas = []
                for c in linha.findall("m:c", _NS):
                    letras = re.match(r"[A-Z]+", c.get("r", "A")).group()
                    coluna = 0
                    for letra in letras:
                        coluna = coluna * 26 + ord(letra) - 64
                    celulas += [""] * (coluna - 1 - len(celulas))
                    valor = c.findtext("m:v", "", _NS)
                    if c.get("t") == "s" and valor:
                        valor = textos[int(valor)]
                    elif c.get("t") == "inlineStr":
                        valor = "".join(t.text or "" for t in c.iter(f"{{{_NS['m']}}}t"))
                    celulas.append(valor)
                linhas.append(celulas)
            yield linhas


def _precos_das_linhas(linhas, uf):
    colunas = None
    saida = {}
    for linha in linhas:
        nomes = [_norma(c) for c in linha]
        if colunas is None:
            codigo = next((i for i, n in enumerate(nomes) if "codigo" in n), None)
            descricao = next((i for i, n in enumerate(nomes) if "descri" in n), None)
            preco = next((i for i, n in enumerate(nomes) if uf and n == uf.lower()), None)
            if preco is None:
                preco = next((i for termo in ("preco unit", "preco", "custo total", "custo", "valor")
                              for i, n in enumerate(nomes) if termo in n), None)
            if None not in (codigo, descricao, preco):
                colunas = codigo, descricao, next((i for i, n in enumerate(nomes) if n.startswith("unid")), None), preco
            continue
        c, d, u, p = colunas
        if len(linha) <= max(c, d, p):
            continue
        valor = _numero(linha[p])
        chave = str(linha[c]).strip().removesuffix(".0")
        if chave and valor is not None and linha[d]:
            saida[chave] = (str(linha[d]).strip(), str(linha[u]).strip() if u is not None and len(linha) > u else "", valor)
    return saida


def ler_precos(caminho, uf=""):
    """{código: (descrição, unidade, preço)} de um .csv ou .xlsx com colunas de código, descrição e preço."""
    caminho = Path(caminho)
    if caminho.suffix.lower() == ".xlsx":
        try:
            abas = list(_planilhas_xlsx(caminho))
        except (zipfile.BadZipFile, ET.ParseError, KeyError, IndexError) as erro:
            raise ValueError(f"não consegui ler a planilha: {erro}") from erro
    else:
        bruto = caminho.read_bytes()
        try:
            texto = bruto.decode("utf-8-sig")
        except UnicodeDecodeError:
            texto = bruto.decode("latin-1")
        sep = max(";,\t", key=texto[:5000].count)
        abas = [list(csv.reader(texto.splitlines(), delimiter=sep))]
    saida = {}
    for linhas in abas:
        saida.update(_precos_das_linhas(linhas, uf))
    if not saida:
        raise ValueError("não achei colunas de código, descrição e preço na tabela")
    return saida


def procurar(tabela, palavras, limite=40):
    """Códigos cuja descrição contém todas as palavras, os de descrição mais curta primeiro."""
    termos = _norma(palavras).split()
    achados = [(len(d), codigo) for codigo, (d, _u, _p) in tabela.items() if all(t in _norma(d) for t in termos)]
    return [codigo for _n, codigo in sorted(achados)[:limite]]


# ---- preços no tempo e cronograma -----------------------------------------------------------------------------

def data(texto):
    for formato in ("%d/%m/%Y", "%Y-%m-%d", "%m/%Y"):
        try:
            return dt.datetime.strptime(texto.strip(), formato).date()
        except ValueError:
            pass
    raise ValueError(f"data inválida: «{texto}» (use dd/mm/aaaa)")


def fator(base, quando, indice):
    """Correção de ``base`` até ``quando`` a ``indice`` % ao mês (meses cheios; nunca para trás)."""
    meses = max((quando.year - base.year) * 12 + quando.month - base.month, 0)
    return (1 + indice / 100) ** meses


def dia_util(inicio, k):
    """O k-ésimo dia útil a partir de ``inicio`` (0 = o próprio, ou a segunda seguinte)."""
    return np.busday_offset(inicio, k, roll="forward").astype(object)


def indice_do_dia(inicio, d):
    """Contrário de ``dia_util``; no fim de semana, vale a segunda seguinte."""
    return int(np.busday_count(dia_util(inicio, 0), d))


def cronograma(itens, inicio, equipe=4, ajustes=None):
    """Tarefas de segunda a sexta: [{..., numero, dias, depois, espera, feito, posicao, livre, inicio, fim, datas}].

    Sem ajustes, uma começa quando a anterior da lista termina. ``ajustes``: {chave: {"dias", "depois" (chaves das
    que precisam terminar antes), "espera" (dias úteis depois delas, ou do início da obra), "feito" (%)}}.
    ``posicao`` é o dia útil em que começa, contado do início da obra; ``livre``, o que seria sem a espera.
    """
    if equipe < 1:
        raise ValueError("a equipe precisa ter pelo menos 1 pessoa")
    ajustes = ajustes or {}
    ordem = sorted(itens, key=lambda i: ETAPAS.index(i["etapa"]))
    onde = {i["chave"]: n for n, i in enumerate(ordem)}
    antes = {}
    for n, i in enumerate(ordem):
        pedidos = ajustes.get(i["chave"], {}).get("depois")
        validos = [onde[c] for c in pedidos or () if c in onde]
        if pedidos is None or (pedidos and not validos):            # sem escolha, ou a escolhida saiu do projeto
            validos = [n - 1] if n else []
        antes[n] = validos
    try:
        sequencia = list(TopologicalSorter(antes).static_order())
    except CycleError:
        raise ValueError("as tarefas ficariam esperando umas pelas outras, em círculo") from None
    prontas = {}
    for n in sequencia:
        i, a = ordem[n], ajustes.get(ordem[n]["chave"], {})
        dias = a.get("dias") or max(1, math.ceil(i["qtd"] * i.get("hh", 0.0) / (equipe * 8) - 1e-9))
        livre = max((prontas[p]["posicao"] + prontas[p]["dias"] for p in antes[n]), default=0)
        posicao = max(livre + a.get("espera", 0), 0)
        datas = [dia_util(inicio, posicao + k) for k in range(dias)]
        prontas[n] = {**i, "numero": n + 1, "dias": dias, "depois": [ordem[p]["chave"] for p in antes[n]],
                      "espera": posicao - livre, "feito": a.get("feito", 0), "posicao": posicao, "livre": livre,
                      "inicio": datas[0], "fim": datas[-1], "datas": datas}
    return [prontas[n] for n in range(len(ordem))]


def valores(itens, cab):
    """Junta a cada item o preço na base, na data do projeto e no início da obra, e o total com BDI."""
    base, projeto, inicio = data(cab["base"]), data(cab["projeto"]), data(cab["inicio"])
    bdi = 1 + cab.get("bdi", 0.0) / 100
    saida = []
    for i in itens:
        preco = i.get("preco") or 0.0
        no_projeto = preco * fator(base, projeto, cab.get("indice", 0.0))
        no_inicio = preco * fator(base, inicio, cab.get("indice", 0.0))
        saida.append({**i, "preco": preco, "no_projeto": no_projeto, "no_inicio": no_inicio,
                      "total": round(i["qtd"] * no_inicio * bdi, 2)})
    return saida


def por_mes(tarefas):
    """([meses "mm/aaaa"], {chave: {mês: valor}}): o total de cada tarefa repartido pelos dias dela."""
    a, b = min(t["inicio"] for t in tarefas), max(t["fim"] for t in tarefas)
    meses = [f"{m % 12 + 1:02d}/{m // 12}" for m in range(a.year * 12 + a.month - 1, b.year * 12 + b.month)]
    linhas = {}
    for t in tarefas:
        linha = linhas[t["chave"]] = {}
        for d in t["datas"]:
            mes = f"{d.month:02d}/{d.year}"
            linha[mes] = linha.get(mes, 0.0) + t["total"] / t["dias"]
    return meses, linhas


# ---- arquivos -------------------------------------------------------------------------------------------------

def _br(v):
    return f"{v:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


def _ms_project(tarefas, nome, destino):
    """Cronograma no formato XML que o MS Project (e o ProjectLibre) abre."""
    def tarefa(uid, titulo, nivel, inicio, fim, dias, resumo, custo, anteriores=(), espera=0, feito=0):
        # a espera vai em décimos de minuto; sem anterior, vira «não iniciar antes de»
        elo = f"<PercentComplete>{round(feito)}</PercentComplete>" + ("" if resumo or anteriores else (
            f"<ConstraintType>4</ConstraintType><ConstraintDate>{inicio.isoformat()}T08:00:00</ConstraintDate>"))
        elo += "".join(f"<PredecessorLink><PredecessorUID>{a}</PredecessorUID><Type>1</Type>"
                       f"<LinkLag>{espera * 4800}</LinkLag><LagFormat>7</LagFormat></PredecessorLink>" for a in anteriores)
        return (f"<Task><UID>{uid}</UID><ID>{uid}</ID><Name>{escape(titulo)}</Name><OutlineLevel>{nivel}</OutlineLevel>"
                f"<Start>{inicio.isoformat()}T08:00:00</Start><Finish>{fim.isoformat()}T17:00:00</Finish>"
                f"<Duration>PT{dias * 8}H0M0S</Duration><DurationFormat>7</DurationFormat><Summary>{int(resumo)}</Summary>"
                + ("" if resumo else f"<FixedCost>{round(custo * 100)}</FixedCost>") + elo + "</Task>")

    corpo, uid, uids = [], 0, {}
    for etapa in ETAPAS:                                    # os números antes: um vínculo pode apontar para baixo
        grupo = [t for t in tarefas if t["etapa"] == etapa]
        uid += bool(grupo)
        for t in grupo:
            uid += 1
            uids[t["chave"]] = uid
    uid = 0
    for etapa in ETAPAS:
        grupo = [t for t in tarefas if t["etapa"] == etapa]
        if not grupo:
            continue
        uid += 1
        a, b, dias = min(t["inicio"] for t in grupo), max(t["fim"] for t in grupo), sum(t["dias"] for t in grupo)
        corpo.append(tarefa(uid, etapa, 1, a, b, indice_do_dia(a, b) + 1, True, 0,
                            feito=sum(t["dias"] * t["feito"] for t in grupo) / dias))
        for t in grupo:
            uid += 1
            corpo.append(tarefa(uid, t["servico"], 2, t["inicio"], t["fim"], t["dias"], False, t["total"],
                                [uids[c] for c in t["depois"]], t["espera"], t["feito"]))
    Path(destino).write_text(
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Project xmlns="http://schemas.microsoft.com/project">'
        f"<Name>{escape(nome)}</Name><ScheduleFromStart>1</ScheduleFromStart>"
        f"<StartDate>{min(t['inicio'] for t in tarefas).isoformat()}T08:00:00</StartDate><MinutesPerDay>480</MinutesPerDay>"
        f"<MinutesPerWeek>2400</MinutesPerWeek><CurrencySymbol>R$</CurrencySymbol><Tasks>{''.join(corpo)}</Tasks></Project>",
        encoding="utf-8")


def _html(tarefas, cab, destino):
    """Relatório: Gantt por semana, desembolso por mês e curva S (abre no navegador; imprime em PDF)."""
    meses, linhas = por_mes(tarefas)
    total = sum(t["total"] for t in tarefas)
    comeco = min(t["inicio"] for t in tarefas)
    comeco -= dt.timedelta(days=comeco.weekday())
    semanas = (max(t["fim"] for t in tarefas) - comeco).days // 7 + 1
    numero = {t["chave"]: str(t["numero"]) for t in tarefas}
    gantt = []
    for t in tarefas:
        a, b = (t["inicio"] - comeco).days / 7, ((t["fim"] - comeco).days + 1) / 7
        gantt.append(f"<tr><td class=n>{t['numero']}</td><td>{html.escape(t['servico'])}</td><td class=n>{t['dias']}</td><td>{t['inicio']:%d/%m/%Y}</td>"
                     f"<td>{t['fim']:%d/%m/%Y}</td><td>{'; '.join(numero[c] for c in t['depois'])}</td><td class=n>{t['feito']:g}%</td>"
                     f"<td class=g><i style='left:{100 * a / semanas:.2f}%;width:{max(100 * (b - a) / semanas, .5):.2f}%'>"
                     f"<b style='width:{t['feito']:g}%'></b></i></td></tr>")
    fisico, acumulado, curva = [], 0.0, []
    for t in tarefas:
        celulas = []
        for m in meses:
            v = linhas[t["chave"]].get(m)
            parte = f"{_br(v)}<br><small>{100 * v / t['total']:.0f}%</small>" if v is not None and t["total"] else ""
            celulas.append(f"<td class=n>{parte}</td>")
        fisico.append(f"<tr><td>{html.escape(t['servico'])}</td><td class=n>{_br(t['total'])}</td>{''.join(celulas)}</tr>")
    mensal = [sum(linha.get(m, 0.0) for linha in linhas.values()) for m in meses]
    for i, v in enumerate(mensal):
        acumulado += v
        curva.append((60 + 700 * (i + 1) / len(meses), 220 - 200 * (acumulado / total if total else 0)))
    pontos = " ".join(f"{x:.1f},{y:.1f}" for x, y in [(60, 220), *curva])
    rotulos = "".join(f"<text x='{x:.1f}' y='238' text-anchor='middle'>{m}</text>" for (x, _y), m in zip(curva, meses))
    soma = 0.0
    resumo = []
    for m, v in zip(meses, mensal):
        soma += v
        resumo.append(f"<tr><td>{m}</td><td class=n>{_br(v)}</td><td class=n>{_br(soma)}</td>"
                      f"<td class=n>{100 * soma / total if total else 0:.1f}%</td></tr>")
    Path(destino).write_text(f"""<!DOCTYPE html><html lang="pt-BR"><meta charset="utf-8"><title>Cronograma físico-financeiro</title>
<style>body{{font:13px Segoe UI,Arial;margin:24px;color:#222}}table{{border-collapse:collapse;width:100%;margin:8px 0 24px}}
td,th{{border:1px solid #ccc;padding:3px 6px;text-align:left}}.n{{text-align:right;white-space:nowrap}}.g{{width:45%;position:relative}}
.g i{{position:absolute;top:4px;bottom:4px;background:#7fa8d6;print-color-adjust:exact}}.g b{{display:block;height:100%;background:#2f6db0;print-color-adjust:exact}}svg text{{font-size:11px}}@page{{size:A4 landscape}}</style>
<h1>Cronograma físico-financeiro</h1>
<p>{html.escape(cab.get('local', ''))} · projeto: {html.escape(cab['projeto'])} · início da obra: {html.escape(cab['inicio'])} ·
preços base {html.escape(cab['base'])} corrigidos a {cab.get('indice', 0):g}% ao mês até o início · BDI {cab.get('bdi', 0):g}% ·
equipe de {cab.get('equipe', 4)} · <b>total R$ {_br(total)}</b></p>
<p>Produtividades e consumos são estimativas para conferência. Itens sem preço entram com R$ 0,00.</p>
<h2>Cronograma ({semanas} semanas)</h2><table><tr><th>Nº</th><th>Serviço</th><th>Dias</th><th>Início</th><th>Término</th><th>Depois de</th><th>Feito</th><th>Gantt</th></tr>{''.join(gantt)}</table>
<h2>Físico-financeiro por mês (R$)</h2><table><tr><th>Serviço</th><th>Total</th>{''.join(f'<th>{m}</th>' for m in meses)}</tr>{''.join(fisico)}</table>
<h2>Desembolso e curva S</h2><table style="width:auto"><tr><th>Mês</th><th>No mês</th><th>Acumulado</th><th>%</th></tr>{''.join(resumo)}</table>
<svg width="800" height="250" viewBox="0 0 800 250"><path d="M60 20V220H760" fill="none" stroke="#888"/><text x="8" y="24">100%</text>
<text x="24" y="224">0</text><polyline points="{pontos}" fill="none" stroke="#c4561c" stroke-width="2"/>{rotulos}</svg></html>""",
                            encoding="utf-8")


def gerar(pasta, cab, itens, materiais, nome="Obra", ajustes=None):
    """Grava quantitativo, insumos, tomada de preços, orçamento e cronograma na pasta; devolve os arquivos."""
    if not itens:
        raise ValueError("o projeto não tem itens para orçar")
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    com_valor = valores(itens, cab)
    tarefas = cronograma(com_valor, data(cab["inicio"]), int(cab.get("equipe", 4)), ajustes)
    feitos = [DOC.para_csv(["Etapa", "Serviço", "Un.", "Quantidade"],
                           [[i["etapa"], i["servico"], i["un"], round(float(i["qtd"]), 2)] for i in itens],
                           pasta / "quantitativo_servicos.csv"),
              DOC.para_csv(["Insumo (consumo estimado)", "Un.", "Quantidade"],
                           [list(m) for m in materiais], pasta / "quantitativo_insumos.csv"),
              DOC.para_csv(["Item", "Descrição", "Un.", "Quantidade"]
                           + [f"Fornecedor {n} - {c}" for n in (1, 2, 3) for c in ("preço unit.", "total", "prazo/condições")],
                           [[k, m, u, q] + [""] * 9 for k, (m, u, q) in enumerate(materiais, 1)],
                           pasta / "tomada_de_precos.csv")]
    total = sum(i["total"] for i in com_valor)
    feitos.append(DOC.para_csv(
        ["Etapa", "Código", "Serviço", "Un.", "Quantidade", f"Preço unit. ({cab['base']})", f"Atualizado em {cab['projeto']}",
         f"Projetado p/ {cab['inicio']}", f"Total com BDI {cab.get('bdi', 0):g}%"],
        [[i["etapa"], i.get("codigo", ""), i["servico"], i["un"], round(float(i["qtd"]), 2), round(i["preco"], 2),
          round(i["no_projeto"], 2), round(i["no_inicio"], 2), i["total"]] for i in com_valor]
        + [["", "", "TOTAL", "", "", "", "", "", round(total, 2)]], pasta / "orcamento.csv"))
    _ms_project(tarefas, nome, pasta / "cronograma_msproject.xml")
    _html(tarefas, cab, pasta / "cronograma_fisico_financeiro.html")
    return [*feitos, pasta / "cronograma_msproject.xml", pasta / "cronograma_fisico_financeiro.html"]
