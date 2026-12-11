# SPDX-License-Identifier: GPL-3.0-or-later
"""Treliça (TrussMaker): criar a partir de um modelo e editar barras e nós.

A treliça é plana, num plano vertical sobre a reta entre dois apoios. ``malha`` devolve os nós e as
barras (com número fixo para cada uma): ``removidos`` e ``nos`` (deslocamentos) são as edições do
usuário sobre essa malha, como o «Edit Truss» do ArchiCAD.
"""
from __future__ import annotations

import math

from . import geometria as G

MODELOS = ("Pratt", "Howe", "Warren", "Warren com montantes", "Fink")
FORMAS = ("paralela", "duas águas", "uma água")
PAPEIS = ("banzo superior", "banzo inferior", "montante", "diagonal")
SECOES = ("retangular", "circular", G.PERFIL_I, "perfil U", "cantoneira L", G.TUBO_RET, G.TUBO_CIRC)
CORES = {"banzo superior": (0.58, 0.42, 0.28, 1.0), "banzo inferior": (0.58, 0.42, 0.28, 1.0),
         "montante": (0.48, 0.34, 0.22, 1.0), "diagonal": (0.66, 0.50, 0.34, 1.0)}
LIMITE_BARRAS = 600

TIPO = ("Treliça", "IfcMember", (0.58, 0.42, 0.28), {
    "sistema": "Pratt", "silhueta": "duas águas", "altura": 1.5, "altura_apoio": 0.0, "paineis": 6, "secao": "retangular",
    "banzo_largura": 0.06, "banzo_altura": 0.15, "montante_largura": 0.05, "montante_altura": 0.10,
    "diagonal_largura": 0.05, "diagonal_altura": 0.10, "alma": 0.005, "mesa": 0.008, "elevacao": 0.0,
    "removidos_texto": "", "nos_texto": "", "removidos": [], "nos": {}})
ESCOLHAS = {"sistema": MODELOS, "silhueta": FORMAS, "secao": SECOES}


def _vao(d):
    pts = d["pontos"]
    if len(pts) != 2:
        raise ValueError("a treliça tem dois apoios")
    return G._direcao(pts[0], pts[1])


def _altura(d, comprimento):
    """Altura do banzo superior sobre o inferior em função da distância ``x`` do 1º apoio."""
    h, ha, forma = d["altura"], d["altura_apoio"], d["silhueta"]
    if forma == "paralela":
        return lambda x: h
    if forma == "uma água":
        return lambda x: ha + (h - ha) * x / comprimento
    return lambda x: ha + (h - ha) * (1 - abs(x - comprimento / 2) / (comprimento / 2))


def malha_base(d):
    """(nós, barras) do modelo, sem as edições: nós [(x, z)], barras [(papel, i, j)]."""
    _, _, comp = _vao(d)
    G._positivo(altura=d["altura"])
    if d["altura_apoio"] < 0 or d["altura_apoio"] > 1e3:
        raise ValueError("a altura nos apoios não pode ser negativa")
    if d["sistema"] not in MODELOS or d["silhueta"] not in FORMAS:
        raise ValueError("modelo ou forma desconhecidos")
    alt, modelo, n = _altura(d, comp), d["sistema"], d["paineis"]
    if not (isinstance(n, int) and 2 <= n <= 40):
        raise ValueError("os painéis são um número inteiro entre 2 e 40")
    nos, barras = [], []
    if modelo == "Fink":
        base = [0.0, comp / 3, comp * 2 / 3, comp]
        topo = [0.0, comp / 4, comp / 2, comp * 3 / 4, comp]
        nos = [(x, 0.0) for x in base] + [(x, alt(x)) for x in topo]
        b, t = list(range(4)), list(range(4, 9))
        barras += [("banzo inferior", b[k], b[k + 1]) for k in range(3)]
        barras += [("banzo superior", t[k], t[k + 1]) for k in range(4)]
        barras += [("diagonal", b[1], t[1]), ("diagonal", b[1], t[2]), ("diagonal", b[2], t[2]), ("diagonal", b[2], t[3])]
        barras += [("montante", b[0], t[0]), ("montante", b[3], t[4])]
    else:
        xs = [comp * k / n for k in range(n + 1)]
        nos = [(x, 0.0) for x in xs] + [(x, alt(x)) for x in xs]
        b = lambda k: k                                   # noqa: E731
        t = lambda k: n + 1 + k                           # noqa: E731
        barras += [("banzo inferior", b(k), b(k + 1)) for k in range(n)]
        barras += [("banzo superior", t(k), t(k + 1)) for k in range(n)]
        com_vertical = modelo != "Warren"
        if modelo in ("Pratt", "Howe") and n % 2:
            raise ValueError(f"o modelo {modelo} pede um número par de painéis (há um montante central)")
        for k in range(n + 1):
            if com_vertical and (0 < k < n or alt(xs[k]) > 0.01):
                barras.append(("montante", b(k), t(k)))
        for k in range(n):
            if modelo in ("Pratt", "Howe"):
                esquerda = k < n // 2
                if modelo == "Pratt":                     # desce para o centro
                    barras.append(("diagonal", t(k), b(k + 1)) if esquerda else ("diagonal", t(k + 1), b(k)))
                else:                                     # sobe para o centro
                    barras.append(("diagonal", b(k), t(k + 1)) if esquerda else ("diagonal", b(k + 1), t(k)))
            else:
                barras.append(("diagonal", b(k), t(k + 1)) if k % 2 == 0 else ("diagonal", t(k), b(k + 1)))
    if len(barras) > LIMITE_BARRAS:
        raise ValueError("barras demais")
    return nos, barras


def _ler_removidos(texto, total):
    try:
        ids = sorted({int(v) for v in texto.replace(",", ";").split(";") if v.strip()})
    except ValueError:
        raise ValueError("as barras removidas são números separados por ponto e vírgula") from None
    if any(not 0 <= i < total for i in ids):
        raise ValueError(f"barra inexistente: a treliça tem barras de 0 a {total - 1}")
    return ids


def _ler_nos(texto, total):
    saida = {}
    for parte in (texto or "").split(";"):
        if not parte.strip():
            continue
        try:
            i, _, valores = parte.partition(":")
            ds, dz = [float(v) for v in valores.split(",")]
            i = int(i)
        except ValueError:
            raise ValueError("os nós se editam como «nó: ds, dz; nó: ds, dz»") from None
        if not 0 <= i < total:
            raise ValueError(f"nó inexistente: a treliça tem nós de 0 a {total - 1}")
        saida[str(i)] = [ds, dz]
    return saida


def preparar(d, pedidos=()):
    """Os textos editados viram as listas; os textos sempre refletem o que está gravado."""
    nos, barras = malha_base(d)
    if "removidos_texto" in pedidos:
        d["removidos"] = _ler_removidos(d["removidos_texto"], len(barras))
    if "nos_texto" in pedidos:
        d["nos"] = _ler_nos(d["nos_texto"], len(nos))
    d["removidos"] = [i for i in d.get("removidos", []) if i < len(barras)]
    d["nos"] = {k: v for k, v in d.get("nos", {}).items() if int(k) < len(nos)}
    d["removidos_texto"] = "; ".join(str(i) for i in d["removidos"])
    d["nos_texto"] = "; ".join(f"{k}: {v[0]:g}, {v[1]:g}" for k, v in sorted(d["nos"].items(), key=lambda kv: int(kv[0])))


def malha(d):
    """Os nós já com os deslocamentos e as barras que sobram: ([(x, z)], [(índice, papel, i, j)])."""
    nos, barras = malha_base(d)
    nos = [(x + d.get("nos", {}).get(str(k), (0.0, 0.0))[0], z + d.get("nos", {}).get(str(k), (0.0, 0.0))[1])
           for k, (x, z) in enumerate(nos)]
    fora = set(d.get("removidos", ()))
    return nos, [(k, *b) for k, b in enumerate(barras) if k not in fora]


def _barra(d, papel, a, b):
    """Sólido da barra entre dois nós (x, z); a seção tem a largura fora do plano e a altura no plano."""
    pa, pb = d["pontos"][0], d["pontos"][1]
    ux, uy, _comp = G._direcao(pa, pb)
    nx, ny = -uy, ux
    ds, dz = b[0] - a[0], b[1] - a[1]
    comp = math.hypot(ds, dz)
    if comp < 1e-3:
        return None
    ps, pz = -dz / comp, ds / comp                          # perpendicular dentro do plano
    z0 = d["z"] + d.get("elevacao", 0.0)
    chave = "banzo" if papel.startswith("banzo") else papel
    medidas = {"secao": d["secao"], "largura": d[chave + "_largura"], "profundidade": d[chave + "_altura"],
               "alma": d["alma"], "mesa": d["mesa"]}

    def ponto(u, v):
        s, z = a[0] + ps * v, a[1] + pz * v
        return (pa[0] + ux * s + nx * u, pa[1] + uy * s + ny * u, z0 + z)

    return G._barra(medidas, ponto, (ux * ds, uy * ds, dz))


def pecas(d):
    nos, barras = malha(d)
    por_papel = {}
    for _k, papel, i, j in barras:
        faces = _barra(d, papel, nos[i], nos[j])
        if faces:
            por_papel.setdefault(papel, []).extend(faces)
    if not por_papel:
        raise ValueError("todas as barras foram removidas")
    return [(f, CORES[papel]) for papel, f in por_papel.items()]


def tabelas(d):
    """Para a janela de edição: barras [(n, papel, comprimento, removida)] e nós [(n, x, z, ds, dz)]."""
    base_nos, base_barras = malha_base(d)
    desloc = d.get("nos", {})
    nos = [(x + desloc.get(str(k), (0.0, 0.0))[0], z + desloc.get(str(k), (0.0, 0.0))[1]) for k, (x, z) in enumerate(base_nos)]
    fora = set(d.get("removidos", ()))
    barras = [(k, papel, math.dist(nos[i], nos[j]), k in fora) for k, (papel, i, j) in enumerate(base_barras)]
    linhas_nos = [(k, *base_nos[k], *desloc.get(str(k), (0.0, 0.0))) for k in range(len(base_nos))]
    return barras, linhas_nos


def textos(removidas, deslocamentos):
    """Os dois textos de edição a partir da janela: removidas = [n], deslocamentos = {n: (ds, dz)}."""
    return ("; ".join(str(k) for k in sorted(removidas)),
            "; ".join(f"{k}: {ds:g}, {dz:g}" for k, (ds, dz) in sorted(deslocamentos.items()) if ds or dz))
