# SPDX-License-Identifier: GPL-3.0-or-later
"""Carimbo (legenda) da prancha: modelo em grade de células, modelos ABNT e montagem na folha.

Um modelo é um dicionário JSON: largura e altura totais (mm), alturas das linhas e larguras das
colunas (mm), e as células. Cada célula ocupa uma ou mais linhas/colunas e tem rótulo, valor, fonte,
tamanho, alinhamento, negrito e, se quiser, uma imagem (logotipo). O valor aceita vínculos:
``{projeto} {cliente} {endereco} {autor} {numero} {revisao}`` vêm das Preferências do projeto e são
gravados ao aplicar; ``{escala} {fecha} {hoja} {total} {nombre} {escena} {archivo}`` ficam vivos na
folha (o compositor da base os expande a cada desenho).

Na folha o carimbo vira peças comuns do compositor (retângulos, textos e imagem) num grupo só, que
se move inteiro; o modelo aplicado fica guardado no projeto para ser editado e reaplicado.
"""
from __future__ import annotations

import copy
import json
import uuid

from core.composition import (PAPER_SIZES_MM, AddItemCommand, CompoundCommand, FormaItem, ImagenItem,
                              RemoveItemCommand, TextoItem)

#: NBR 10068 (mantida pela NBR 16752): margem esquerda, demais margens e largura da legenda, em mm
FORMATOS_ABNT = {"A0": (25.0, 10.0, 175.0), "A1": (25.0, 10.0, 175.0), "A2": (25.0, 7.0, 178.0),
                 "A3": (25.0, 7.0, 178.0), "A4": (25.0, 7.0, 178.0)}
ALINHAMENTOS = {"esquerda": "left", "centro": "center", "direita": "right"}
#: vínculos oferecidos no editor: (rótulo, marcador)
VINCULOS = (("Projeto", "{projeto}"), ("Cliente", "{cliente}"), ("Endereço", "{endereco}"),
            ("Autor / responsável", "{autor}"), ("Nº do projeto", "{numero}"), ("Revisão", "{revisao}"),
            ("Escala (viva)", "{escala}"), ("Data (viva)", "{fecha}"), ("Folha nº (viva)", "{hoja}"),
            ("Total de folhas (vivo)", "{total}"), ("Nome da prancha (vivo)", "{nombre}"),
            ("Vista principal (viva)", "{escena}"), ("Arquivo (vivo)", "{archivo}"))
#: o que vem das Preferências do projeto (chave da info)
DO_PROJETO = {"projeto": "nome", "cliente": "cliente", "endereco": "endereco", "autor": "autor",
              "numero": "numero", "revisao": "revisao"}
GRUPO = "carimbo-"
ROTULO_PT = 5.0                 # tamanho do rótulo pequeno no alto da célula
FOLGA = 1.0                     # mm entre o traço da célula e o texto


def celula(linha, coluna, rotulo="", valor="", linhas=1, colunas=1, tamanho=8.0, alinhamento="esquerda",
           negrito=False, fonte="Arial", imagem=""):
    return {"linha": linha, "coluna": coluna, "linhas": linhas, "colunas": colunas, "rotulo": rotulo,
            "valor": valor, "fonte": fonte, "tamanho": tamanho, "alinhamento": alinhamento, "negrito": negrito,
            "imagem": imagem}


def modelo_abnt(formato="A3"):
    """Legenda padrão ABNT (NBR 16752 / NBR 10068) do formato, no canto inferior direito do quadro."""
    _esq, _outras, largura = FORMATOS_ABNT[formato]
    colunas = [40.0, largura - 90.0, 25.0, 25.0]
    linhas = [12.0, 10.0, 9.0, 11.0, 9.0, 9.0]
    return {
        "nome": f"ABNT {formato} (NBR 16752 / 10068)", "formato": formato, "quadro": True,
        "largura": largura, "altura": sum(linhas), "linhas": linhas, "colunas": colunas,
        "borda": 0.5, "traco": 0.25,
        "celulas": [
            celula(0, 0, "", "", linhas=2, imagem=""),
            celula(0, 1, "PROJETO", "{projeto}", colunas=3, tamanho=10, negrito=True),
            celula(1, 1, "CLIENTE", "{cliente}", colunas=3),
            celula(2, 0, "ENDEREÇO DA OBRA", "{endereco}", colunas=4, tamanho=7),
            celula(3, 0, "CONTEÚDO DA FOLHA", "{escena}", colunas=2, tamanho=9, negrito=True),
            celula(3, 2, "ESCALA", "{escala}", alinhamento="centro"),
            celula(3, 3, "FOLHA", "{hoja}/{total}", alinhamento="centro", tamanho=10, negrito=True),
            celula(4, 0, "RESPONSÁVEL TÉCNICO", "{autor}", colunas=2, tamanho=7),
            celula(4, 2, "DATA", "{fecha}", alinhamento="centro", tamanho=7),
            celula(4, 3, "REVISÃO", "{revisao}", alinhamento="centro", tamanho=7),
            celula(5, 0, "Nº DO PROJETO", "{numero}", colunas=2, tamanho=7),
            celula(5, 2, "UNIDADE", "metro", alinhamento="centro", tamanho=7),
            celula(5, 3, "PRANCHA", "{nombre}", alinhamento="centro", tamanho=7, negrito=True),
        ],
    }


def modelos_de_fabrica():
    return [modelo_abnt(f) for f in ("A0", "A1", "A2", "A3", "A4")]


def validar(modelo):
    """A cópia conferida do modelo; ValueError com o motivo se algo não fecha."""
    m = copy.deepcopy(modelo)
    linhas, colunas = [float(v) for v in m.get("linhas") or ()], [float(v) for v in m.get("colunas") or ()]
    if not linhas or not colunas or min(linhas + colunas) <= 0:
        raise ValueError("o carimbo precisa de linhas e colunas com medida maior que zero")
    m["linhas"], m["colunas"] = linhas, colunas
    m["largura"], m["altura"] = sum(colunas), sum(linhas)
    if not str(m.get("nome") or "").strip():
        raise ValueError("dê um nome ao modelo")
    ocupadas = {}
    for i, c in enumerate(m.get("celulas") or ()):
        c = {**celula(0, 0), **c}
        r0, c0, nr, nc = int(c["linha"]), int(c["coluna"]), int(c["linhas"]), int(c["colunas"])
        if r0 < 0 or c0 < 0 or nr < 1 or nc < 1 or r0 + nr > len(linhas) or c0 + nc > len(colunas):
            raise ValueError(f"a célula {i + 1} sai da grade ({len(linhas)} linhas × {len(colunas)} colunas)")
        if c["alinhamento"] not in ALINHAMENTOS:
            raise ValueError(f"alinhamento inválido na célula {i + 1}")
        if not float(c["tamanho"]) > 0:
            raise ValueError(f"tamanho de letra inválido na célula {i + 1}")
        for r in range(r0, r0 + nr):
            for k in range(c0, c0 + nc):
                if (r, k) in ocupadas:
                    raise ValueError(f"as células {ocupadas[(r, k)] + 1} e {i + 1} se sobrepõem")
                ocupadas[(r, k)] = i
        m["celulas"][i] = c
    return m


def caixa(modelo, c):
    """(x, y, largura, altura) da célula dentro do carimbo, em mm, a partir do canto de cima."""
    x = sum(modelo["colunas"][:c["coluna"]])
    y = sum(modelo["linhas"][:c["linha"]])
    return (x, y, sum(modelo["colunas"][c["coluna"]:c["coluna"] + c["colunas"]]),
            sum(modelo["linhas"][c["linha"]:c["linha"] + c["linhas"]]))


def redimensionar(modelo, largura=None, altura=None):
    """O modelo com a largura/altura total pedida: colunas e linhas crescem na mesma proporção."""
    m = copy.deepcopy(modelo)
    if largura:
        k = largura / sum(m["colunas"])
        m["colunas"] = [round(v * k, 3) for v in m["colunas"]]
    if altura:
        k = altura / sum(m["linhas"])
        m["linhas"] = [round(v * k, 3) for v in m["linhas"]]
    m["largura"], m["altura"] = sum(m["colunas"]), sum(m["linhas"])
    return m


def preencher(texto, info):
    """Troca os vínculos do projeto pelo valor das Preferências; os vivos ficam para o compositor."""
    for marcador, chave in DO_PROJETO.items():
        texto = texto.replace("{" + marcador + "}", str(info.get(chave) or ""))
    for chave, valor in info.items():                       # os campos próprios entram pelo nome
        texto = texto.replace("{" + chave + "}", str(valor or ""))
    return texto


def posicao(comp, modelo):
    """Canto de cima à esquerda do carimbo: encostado no canto inferior direito do quadro."""
    pw, ph = comp.page_size_mm()
    _esq, outras = margens(comp, modelo)
    return pw - outras - modelo["largura"], ph - outras - modelo["altura"]


def margens(comp, modelo):
    if modelo.get("quadro") and comp.paper in FORMATOS_ABNT:
        esq, outras, _l = FORMATOS_ABNT[comp.paper]
        return esq, outras
    return comp.margin_mm, comp.margin_mm


def pecas(comp, modelo, info, grupo=None):
    """As peças do compositor que desenham o carimbo na folha ``comp`` (e o quadro ABNT, se pedido)."""
    m = validar(modelo)
    grupo = grupo or GRUPO + uuid.uuid4().hex[:10]
    x0, y0 = posicao(comp, m)
    saida = []

    def marca(peca, nome):
        peca.group_id, peca.list_name, peca.z = grupo, f"Carimbo · {nome}", 50.0
        saida.append(peca)

    if m.get("quadro") and comp.paper in FORMATOS_ABNT:
        pw, ph = comp.page_size_mm()
        esq, outras = margens(comp, m)
        marca(FormaItem(kind="rect", x_mm=esq, y_mm=outras, w_mm=pw - esq - outras, h_mm=ph - 2 * outras,
                        stroke_mm=m.get("borda", 0.5)), "quadro")
    marca(FormaItem(kind="rect", x_mm=x0, y_mm=y0, w_mm=m["largura"], h_mm=m["altura"],
                    stroke_mm=m.get("borda", 0.5)), "contorno")
    for c in m["celulas"]:
        x, y, w, h = caixa(m, c)
        x, y = x0 + x, y0 + y
        nome = c["rotulo"] or ("logotipo" if c["imagem"] else f"L{c['linha'] + 1}C{c['coluna'] + 1}")
        marca(FormaItem(kind="rect", x_mm=x, y_mm=y, w_mm=w, h_mm=h, stroke_mm=m.get("traco", 0.25)), nome)
        topo = y + FOLGA
        if c["rotulo"]:
            marca(TextoItem(x_mm=x + FOLGA, y_mm=topo, w_mm=w - 2 * FOLGA, text=c["rotulo"], size_pt=ROTULO_PT,
                            family=c["fonte"], color="#5a626c"), nome + " (rótulo)")
            topo += ROTULO_PT * 0.3528 + 0.8
        if c["imagem"]:
            marca(ImagenItem(x_mm=x + FOLGA, y_mm=topo, w_mm=w - 2 * FOLGA, h_mm=y + h - FOLGA - topo,
                             path=c["imagem"], fit="contain"), nome + " (imagem)")
        elif c["valor"]:
            marca(TextoItem(x_mm=x + FOLGA, y_mm=topo, w_mm=w - 2 * FOLGA, text=preencher(c["valor"], info),
                            size_pt=float(c["tamanho"]), bold=bool(c["negrito"]), family=c["fonte"],
                            align=ALINHAMENTOS[c["alinhamento"]]), nome)
    return grupo, saida


def do_carimbo(comp):
    """As peças de carimbo do ArchBIM já na folha, por grupo."""
    grupos = {}
    for peca in comp.all_items():
        g = getattr(peca, "group_id", "")
        if g.startswith(GRUPO):
            grupos.setdefault(g, []).append(peca)
    return grupos


def comando_aplicar(comp, modelo, info):
    """(grupo, comando) que troca o carimbo da folha pelo do modelo, num passo de desfazer.

    O carimbo simples da base, se houver, sai também: os dois ficariam um sobre o outro no canto."""
    grupo, novas = pecas(comp, modelo, info)
    velhas = [p for lista in do_carimbo(comp).values() for p in lista]
    if comp.cajetin is not None:
        velhas.append(comp.cajetin)
    return grupo, CompoundCommand([RemoveItemCommand(comp, p) for p in velhas]
                                  + [AddItemCommand(comp, p) for p in novas])


# ---- modelos do usuário --------------------------------------------------------------
def _arquivo():
    from core.paths import user_log_dir
    return user_log_dir() / "carimbos.json"


def modelos_do_usuario():
    try:
        dados = json.loads(_arquivo().read_text(encoding="utf-8"))
        return [validar(m) for m in dados if isinstance(m, dict)]
    except (OSError, ValueError, TypeError):
        return []


def modelos():
    return modelos_de_fabrica() + modelos_do_usuario()


def salvar_modelo(modelo):
    """Grava (ou substitui, pelo nome) um modelo do usuário; os de fábrica não se sobrescrevem."""
    m = validar(modelo)
    if any(f["nome"] == m["nome"] for f in modelos_de_fabrica()):
        raise ValueError("esse nome é de um modelo de fábrica: escolha outro")
    lista = [u for u in modelos_do_usuario() if u["nome"] != m["nome"]] + [m]
    _arquivo().parent.mkdir(parents=True, exist_ok=True)
    _arquivo().write_text(json.dumps(lista, ensure_ascii=False, indent=1), encoding="utf-8")
    return m


def apagar_modelo(nome):
    lista = modelos_do_usuario()
    if not any(u["nome"] == nome for u in lista):
        raise ValueError("só os modelos salvos por você podem ser excluídos")
    _arquivo().write_text(json.dumps([u for u in lista if u["nome"] != nome], ensure_ascii=False, indent=1),
                          encoding="utf-8")


def papel(modelo):
    """O formato ABNT do modelo, se ele tiver um (para ajustar a folha), ou None."""
    f = modelo.get("formato")
    return f if f in PAPER_SIZES_MM else None
