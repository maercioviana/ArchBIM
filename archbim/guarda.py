# SPDX-License-Identifier: GPL-3.0-or-later
"""Guarda-corpo e corrimão: modelos e geometria ao longo de um caminho que pode subir.

Caminho: pontos (x, y, z) na linha do piso (ou dos bocéis, na escada), em metros.
"""
from __future__ import annotations

import json
import math

from core.paths import user_log_dir

from . import geometria as G
from . import molduras as M

USOS = ("guarda-corpo", "corrimão")
FECHAMENTOS = ("balaústres", "barras horizontais", "vidro", "nenhum")
ACABAMENTOS = ("metal", "madeira")
#: medidas em metros que precisam ser maiores que zero
MEDIDAS = ("altura_guarda", "espacamento_montantes", "montante", "balaustre", "vao_balaustre", "barra",
           "vidro_espessura")


def _tubo(d, n=12):
    r = d / 2
    return [[round(r + r * math.cos(2 * math.pi * i / n), 1), round(r + r * math.sin(2 * math.pi * i / n), 1)]
            for i in range(n)]


_BASE = {"uso": "guarda-corpo", "altura_guarda": 1.05, "fechamento": "balaústres", "acabamento": "metal",
         "espacamento_montantes": 1.20, "montante": 0.05, "balaustre": 0.015, "vao_balaustre": 0.11, "barras": 4,
         "barra": 0.02, "folga_base": 0.08, "vidro_espessura": 0.012, "afastamento": 0.05,
         "perfil_corrimao": _tubo(50)}
_MADEIRA = [[5, 0], [65, 0], [65, 20], [70, 25], [70, 38], [58, 50], [12, 50], [0, 38], [0, 25], [5, 20]]
PRONTOS = {
    "balaústres de metal": _BASE,
    "barras horizontais": {**_BASE, "fechamento": "barras horizontais"},
    "vidro temperado": {**_BASE, "fechamento": "vidro", "espacamento_montantes": 1.00},
    "madeira clássica": {**_BASE, "acabamento": "madeira", "montante": 0.09, "balaustre": 0.035, "barra": 0.05,
                         "perfil_corrimao": _MADEIRA},
    "corrimão tubular": {**_BASE, "uso": "corrimão", "altura_guarda": 0.92, "espacamento_montantes": 1.00,
                         "perfil_corrimao": _tubo(45)},
    "corrimão de madeira": {**_BASE, "uso": "corrimão", "acabamento": "madeira", "altura_guarda": 0.92,
                            "espacamento_montantes": 1.00, "perfil_corrimao": _MADEIRA},
}
PADRAO = "balaústres de metal"
CAMPOS = tuple(_BASE)


def validar(m):
    """Uma cópia completa e conferida do modelo."""
    try:
        m = {k: m.get(k, v) for k, v in _BASE.items()}
        for chave in (*MEDIDAS, "folga_base", "afastamento"):
            m[chave] = float(m[chave])
        m["barras"] = int(m["barras"])
    except (TypeError, ValueError, AttributeError):
        raise ValueError("o modelo tem uma medida inválida") from None
    G._positivo(**{k: m[k] for k in MEDIDAS})
    if not 1 <= m["barras"] <= 20 or not 0 <= m["folga_base"] < 2 or not 0 <= m["afastamento"] < 1:
        raise ValueError("barras, folga da base ou afastamento fora do limite")
    if m["uso"] not in USOS or m["fechamento"] not in FECHAMENTOS or m["acabamento"] not in ACABAMENTOS:
        raise ValueError("uso, fechamento ou acabamento desconhecido")
    # peças demais travariam o programa
    if m["espacamento_montantes"] < 0.2 or m["balaustre"] + m["vao_balaustre"] < 0.03:
        raise ValueError("espaçamento pequeno demais")
    m["perfil_corrimao"] = M.validar(m["perfil_corrimao"])
    topo = m["altura_guarda"] - M.medidas(m["perfil_corrimao"])[1] / 1000
    if topo <= m["folga_base"] + m["barra"]:
        raise ValueError("a altura é pequena demais para o corrimão e a folga da base")
    return m


# ---- modelos do usuário ---------------------------------------------------
def _arquivo():
    return user_log_dir() / "guardas.json"


def meus_modelos() -> dict:
    try:
        lidos = json.loads(_arquivo().read_text(encoding="utf-8")).items()
    except (OSError, ValueError, AttributeError):
        return {}
    saida = {}
    for nome, m in lidos:
        try:
            saida[str(nome)] = validar(m)
        except ValueError:
            pass
    return saida


def modelos() -> dict:
    return {**{n: validar(m) for n, m in PRONTOS.items()}, **meus_modelos()}


def _gravar(todos):
    destino = _arquivo()
    novo = destino.with_suffix(".tmp")
    novo.write_text(json.dumps(todos, ensure_ascii=False, indent=1), encoding="utf-8")
    novo.replace(destino)


def salvar_modelo(nome, m):
    nome = nome.strip()
    if not nome:
        raise ValueError("dê um nome ao modelo")
    if nome in PRONTOS:
        raise ValueError("esse nome é de um modelo que vem com o programa; escolha outro")
    _gravar({**meus_modelos(), nome: validar(m)})


def excluir_modelo(nome):
    _gravar({n: v for n, v in meus_modelos().items() if n != nome})


# ---- geometria -------------------------------------------------------------
def comprimento(pontos, fechado=False):
    volta = list(pontos) + list(pontos[:1]) if fechado else list(pontos)
    return sum(math.dist(a, b) for a, b in zip(volta, volta[1:]))


def pecas(pontos, fechado, m, pisos=None, lado=1):
    """[(faces, cor)] do guarda-corpo ou corrimão ``m`` pelo caminho.

    ``pisos``: por trecho, uma função fração -> cota onde o montante apoia (padrão: o próprio caminho).
    ``lado``: para onde fica a parede do corrimão (+1 esquerda, -1 direita).
    """
    m = validar(m)
    if len(pontos) < (3 if fechado else 2):
        raise ValueError("pontos insuficientes para o guarda-corpo")
    largura, altura_perfil = (v / 1000 for v in M.medidas(m["perfil_corrimao"]))
    perfil = [(x / 1000 - largura / 2, y / 1000) for x, y in m["perfil_corrimao"]]
    h, cor = m["altura_guarda"], "folha" if m["acabamento"] == "madeira" else "ferragem"
    sob = h - altura_perfil                     # face de baixo do corrimão
    corrimao = m["uso"] == "corrimão"
    n = len(pontos)
    # trechos em pé (mesmo ponto em planta): o corrimão se divide neles e sobe por uma peça vertical
    em_pe = [] if fechado else [i for i in range(n - 1)
                                if math.dist(pontos[i][:2], pontos[i + 1][:2]) < 1e-3
                                and abs(pontos[i + 1][2] - pontos[i][2]) > 1e-3]
    cortes = [0, *(i + 1 for i in em_pe), n]
    corridas = [pontos[a:b] for a, b in zip(cortes, cortes[1:])]
    saida = [([f for c in corridas if len(c) > 1 for f in M.varrer(c, fechado, perfil, 1, sob)], cor)]
    montantes = []
    for i in em_pe:
        a, b = pontos[i], pontos[i + 1]
        antes = pontos[i - 1] if i else (a[0] - 1.0, a[1], a[2])
        comp = math.dist(antes[:2], a[:2]) or 1.0
        ux, uy = (a[0] - antes[0]) / comp, (a[1] - antes[1]) / comp
        de, ate = sorted((a[2], b[2]))
        secao = [(a[0] + ux * (y - altura_perfil / 2) - uy * x, a[1] + uy * (y - altura_perfil / 2) + ux * x,
                  de + sob) for x, y in perfil]
        saida.append((G.extrusao(secao, (0.0, 0.0, ate - de + altura_perfil)), cor))
        if not corrimao:                        # o pilar do canto, do piso até o corrimão de cima
            chao = pisos[i](0.0) if pisos and pisos[i] else de
            meio = m["montante"] / 2
            saida.append((G.caixa(a[0] - meio, a[1] - meio, chao, a[0] + meio, a[1] + meio, ate + sob), cor))
            montantes.append((a[0], a[1]))
    for i in range(n if fechado else n - 1):
        a, b = pontos[i], pontos[(i + 1) % n]
        comp = math.hypot(b[0] - a[0], b[1] - a[1])
        if comp < 1e-3:
            continue
        ux, uy = (b[0] - a[0]) / comp, (b[1] - a[1]) / comp
        sobe = (b[2] - a[2]) / comp

        def barra(s0, s1, de, ate, espessura, a=a, ux=ux, uy=uy, sobe=sobe, desvio=0.0):
            """Peça inclinada como o trecho, de ``s0`` a ``s1``, entre as alturas ``de`` e ``ate`` sobre ele."""
            v = desvio - espessura / 2
            contorno = [(a[0] + ux * s - uy * v, a[1] + uy * s + ux * v, a[2] + sobe * s + alt)
                        for s, alt in ((s0, de), (s1, de), (s1, ate), (s0, ate))]
            return G.extrusao(contorno, (-uy * espessura, ux * espessura, 0.0))

        partes = max(1, math.ceil(comp / m["espacamento_montantes"] - 1e-6))
        meio = m["montante"] / 2
        if corrimao:                            # só os suportes, do corrimão até a parede
            braco = m["afastamento"] + largura / 2
            for j in range(partes):
                s = comp * (j + 0.5) / partes
                saida.append((barra(s - 0.01, s + 0.01, sob - 0.012, sob, braco, desvio=lado * braco / 2), "ferragem"))
            continue
        for j in range(partes + 1):
            f = j / partes
            x, y = a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f
            if any(math.hypot(x - p, y - q) < m["montante"] * 1.5 for p, q in montantes):
                continue
            montantes.append((x, y))
            z = a[2] + (b[2] - a[2]) * f
            chao = pisos[i](f) if pisos and pisos[i] else z
            contorno = [(x + ux * s - uy * v, y + uy * s + ux * v, chao)
                        for s, v in ((-meio, -meio), (meio, -meio), (meio, meio), (-meio, meio))]
            saida.append((G.extrusao(contorno, (0.0, 0.0, z + sob - chao)), cor))
        for j in range(partes):
            s0, s1 = comp * j / partes + meio, comp * (j + 1) / partes - meio
            if s1 - s0 < 0.02 or m["fechamento"] == "nenhum":
                continue
            folga = m["folga_base"]
            if m["fechamento"] == "vidro":
                saida.append((barra(s0 + 0.01, s1 - 0.01, folga, sob - 0.02, m["vidro_espessura"]), "vidro"))
            elif m["fechamento"] == "barras horizontais":
                for k in range(1, m["barras"] + 1):
                    z = folga + (sob - folga) * k / (m["barras"] + 1)
                    saida.append((barra(s0, s1, z - m["barra"] / 2, z + m["barra"] / 2, m["barra"]), cor))
            else:
                saida.append((barra(s0, s1, folga, folga + m["barra"], m["barra"]), cor))
                lado_b, vao = m["balaustre"], m["vao_balaustre"]
                quantos = max(0, math.ceil((s1 - s0 - vao) / (vao + lado_b) - 1e-6))
                entre = (s1 - s0 - quantos * lado_b) / (quantos + 1)
                for k in range(quantos):
                    s = s0 + entre * (k + 1) + lado_b * k
                    saida.append((barra(s, s + lado_b, folga + m["barra"], sob, lado_b), cor))
    return saida
