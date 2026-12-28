# SPDX-License-Identifier: GPL-3.0-or-later
"""Parâmetros -> faces. Sem cena e sem janela; metros, Z para cima, faces para fora."""
from __future__ import annotations

import math

from .formas_parede import CURVA, POLIGONAL, forma as _forma_planta

PERFIL_I = "perfil I"
TUBO_RET, TUBO_CIRC = "tubo retangular", "tubo circular"
SECOES = ("retangular", "circular", PERFIL_I, "perfil U", "cantoneira L", "perfil T", TUBO_RET, TUBO_CIRC)
REDONDAS = ("circular", TUBO_CIRC)
TELHADOS = ("duas águas", "quatro águas", "uma água", "plana")
REFERENCIAS = ("eixo", "face esquerda", "face direita")
ESTRUTURAS = ("básica", "composta", "perfil complexo")
ESTRUTURAS_LAJE = ESTRUTURAS[:2]
FORMAS_TOPO = ("reto", "inclinado", "oitão")
PLANOS = ("topo", "base", "núcleo do topo", "núcleo da base")

_REBOCO, _BLOCO, _GESSO = (0.90, 0.88, 0.83, 1.0), (0.78, 0.44, 0.30, 1.0), (0.95, 0.95, 0.93, 1.0)
_LA, _CONCRETO, _CERAMICA = (0.93, 0.80, 0.35, 1.0), (0.70, 0.70, 0.70, 1.0), (0.62, 0.34, 0.22, 1.0)
_PRETO, _MADEIRA, _MADEIRA2 = (0.20, 0.20, 0.22, 1.0), (0.72, 0.52, 0.30, 1.0), (0.60, 0.42, 0.24, 1.0)
#: camadas (nome, espessura, cor, é núcleo): parede de fora para dentro, laje de cima para baixo
COMPOSICOES = {
    "parede": {
        "alvenaria rebocada 15": (("reboco externo", .025, _REBOCO, False), ("bloco", .115, _BLOCO, True),
                                  ("reboco interno", .010, _REBOCO, False)),
        "alvenaria rebocada 20": (("reboco externo", .030, _REBOCO, False), ("bloco", .145, _BLOCO, True),
                                  ("reboco interno", .025, _REBOCO, False)),
        "drywall 10": (("chapa de gesso", .0125, _GESSO, False), ("lã mineral", .075, _LA, True),
                       ("chapa de gesso", .0125, _GESSO, False)),
        "externa com isolamento 25": (("reboco externo", .025, _REBOCO, False), ("isolante", .050, _LA, False),
                                      ("bloco", .140, _BLOCO, True), ("reboco interno", .035, _REBOCO, False)),
    },
    "laje": {
        "piso + contrapiso + concreto 17": (("cerâmica", .010, _CERAMICA, False), ("contrapiso", .040, _REBOCO, False),
                                            ("concreto", .120, _CONCRETO, True)),
        "cobertura impermeabilizada 19": (("proteção", .030, _REBOCO, False), ("manta", .005, _PRETO, False),
                                          ("regularização", .030, _REBOCO, False), ("concreto", .120, _CONCRETO, True),
                                          ("forro", .005, _GESSO, False)),
    },
    # na viga as camadas são partes iguais da altura: (nome, proporção, cor, núcleo)
    "viga": {
        "laminada 3 lamelas": (("lamela", 1, _MADEIRA, True), ("lamela", 1, _MADEIRA2, True), ("lamela", 1, _MADEIRA, True)),
        "concreto com capa": (("capa", 1, _REBOCO, False), ("concreto", 8, _CONCRETO, True), ("capa", 1, _REBOCO, False)),
    },
}


def camadas(tipo, p):
    if p.get("camadas_def"):                                # montagem própria (``montagem.py``)
        return tuple((c["nome"], c["espessura"], c.get("receita") or tuple(c["cor"]), c["nucleo"]) for c in p["camadas_def"])
    nomes = COMPOSICOES[tipo]
    return nomes.get(p.get("composicao")) or next(iter(nomes.values()))


def _com_rodape(t, h):
    u, v = t / 2, min(0.10, h / 4)
    return [(-u - .015, 0), (-u - .015, v), (-u, v), (-u, h), (u, h), (u, v), (u + .015, v), (u + .015, 0)]


def _talude(t, h):
    return [(-t, 0), (-t / 2, h), (t / 2, h), (t, 0)]


def _com_capa(t, h):
    u, v = t / 2, h - min(0.08, h / 4)
    return [(-u, 0), (-u, v), (-u - .04, v), (-u - .04, h), (u + .04, h), (u + .04, v), (u, v), (u, 0)]


#: perfis complexos de parede: (t, h) -> contorno (u para a esquerda do traçado, v a partir da base)
PERFIS_PAREDE = {"com rodapé": _com_rodape, "talude (base larga)": _talude, "com capa no topo": _com_capa}


def _contorno_proprio(p):
    """O contorno desenhado na janela de montagem: o que está acima do meio sobe junto com o topo da parede."""
    ref = p["perfil_def"]["altura"] / 1000
    pts = [(x / 1000, y / 1000) for x, y in p["perfil_def"]["pontos"]]
    meio = max(x for x, _y in pts) / 2

    def desenho(_t, h):
        novos = [(x - meio, y + h - ref if y > ref / 2 else y) for x, y in pts]
        if max((y for _x, y in novos if y <= ref / 2), default=0.0) >= min(y for (_x, y), (_z, v) in zip(novos, pts) if v > ref / 2):
            raise ValueError("a altura é pequena demais para este contorno")
        return novos if sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(novos, novos[1:] + novos[:1])) < 0 else novos[::-1]
    return desenho


def _com_saliencias(p, t, alturas, corpo):
    """(perfis por estação, cores e partes das arestas, tampas) da seção ``corpo`` com as saliências e os frisos.

    ``corpo``: [(contorno, cor)] na altura da primeira estação. Os pontos que sobram do contorno, no fim de cada
    perfil, só servem às tampas, que são [(índices, cor)].
    """
    from shapely import set_precision, union_all
    from shapely.geometry import Point, Polygon
    h, fino = alturas[0], 1e-6
    regioes = [(set_precision(Polygon(c), fino), cor, True) for c, cor in corpo]
    sobem = {round(v, 6) for c, _cor in corpo for _u, v in c if v > h / 2}
    for s in p["saliencias"]:
        fundo, alto = s["profundidade"], s["altura"]
        _positivo(altura_da_saliencia=alto, profundidade_da_saliencia=fundo)
        lado = 1 if s["lado"] == "externa" else -1
        v0 = s["distancia"] if s["de"] == "base" else h - s["distancia"] - alto
        if v0 < -fino or v0 + alto > h + fino:
            raise ValueError(f"{s['tipo']} fora da altura da parede: confira a distância e a altura")
        contorno = s.get("contorno") or [(0, 0), (1, 0), (1, 1), (0, 1)]
        if s["tipo"] == "friso":
            if fundo > t - 0.005:
                raise ValueError("o friso precisa ser mais raso que a parede")
            u = lado * (t / 2 - fundo)
            fora = set_precision(Polygon([(u, v0), (lado * 10, v0), (lado * 10, v0 + alto), (u, v0 + alto)]), fino)
            regioes = [(r.difference(fora, grid_size=fino), cor, seu) for r, cor, seu in regioes]
        else:
            chapa = Polygon([(lado * (t / 2 + x * fundo), v0 + y * alto) for x, y in contorno])
            miolo = Polygon([(0, v0), (lado * t / 2, v0), (lado * t / 2, v0 + alto), (0, v0 + alto)])
            nova = union_all([chapa, miolo], grid_size=fino).difference(
                union_all([r for r, *_ in regioes], grid_size=fino), grid_size=fino)
            cor = s.get("receita")
            regioes.append((nova, cor or corpo[0 if lado > 0 else -1][1], not cor))
        if s["de"] == "topo":
            sobem |= {round(v0 + y * alto, 6) for y in (0, 1, *(y for _x, y in contorno))}
    todo = union_all([r for r, *_ in regioes], grid_size=fino)
    if todo.geom_type != "Polygon" or todo.interiors:
        raise ValueError("as saliências e os frisos deixam um pedaço solto ou um vazio dentro da parede")
    regioes = [(q, cor, seu) for r, cor, seu in regioes for q in getattr(r, "geoms", [r])
               if q.geom_type == "Polygon" and q.area > 1e-8]
    pontos = {(round(u, 6), round(v, 6)) for q in (todo, *(r for r, *_ in regioes)) for u, v in q.exterior.coords}

    def anel(q):
        """O contorno, no sentido das outras seções, com os cantos dos vizinhos que caem nas suas arestas."""
        c = [(round(u, 6), round(v, 6)) for u, v in q.exterior.coords[:-1]]
        if q.exterior.is_ccw:
            c = c[::-1]
        saida = []
        for a, b in zip(c, c[1:] + c[:1]):
            d = math.dist(a, b)
            no_meio = []
            for k in pontos:
                ao_longo = ((k[0] - a[0]) * (b[0] - a[0]) + (k[1] - a[1]) * (b[1] - a[1])) / d
                fora = abs((k[0] - a[0]) * (b[1] - a[1]) - (k[1] - a[1]) * (b[0] - a[0])) / d
                if 2 * fino < ao_longo < d - 2 * fino and fora < 2 * fino:
                    no_meio.append((ao_longo, k))
            saida += [a, *(k for _d, k in sorted(no_meio))]
        return saida

    fora = anel(todo)
    lista = fora + sorted(pontos - set(fora))
    onde = {k: i for i, k in enumerate(lista)}
    tampas = [([onde[k] for k in anel(q)], cor) for q, cor, _seu in regioes]
    cores, partes = [], []
    for a, b in zip(fora, fora[1:] + fora[:1]):
        meio = Point((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        _q, cor, seu = min(regioes, key=lambda r: r[0].distance(meio))
        deitada = abs(a[1] - b[1]) < 1e-9 and (a[1] < 1e-9 or a[1] > h - 1e-9)
        cores.append(cor)
        partes.append(None if deitada or not seu else "externa" if meio.x > 0 else "interna")
    alturas_v = sorted({v for _u, v in lista})
    perfis = []
    for a in alturas:
        novo = {v: v + (a - h if v in sobem else 0.0) for v in alturas_v}
        if any(novo[y] - novo[x] < 1e-6 for x, y in zip(alturas_v, alturas_v[1:])):
            raise ValueError("a saliência ou o friso não cabe na parte mais baixa da parede")
        perfis.append([(u, novo[v]) for u, v in lista])
    return perfis, cores, partes, tampas


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _mais(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


class Faces(list):
    """Faces de um lado do elemento: ``parte`` diz qual, para o material dele."""

    def __init__(self, faces, parte):
        super().__init__(faces)
        self.parte = parte


class FaceFurada(list):
    """Contorno de face (lista de pontos) com ``furos``: laços de sentido contrário ao contorno."""

    def __init__(self, pontos, furos):
        super().__init__(pontos)
        self.furos = furos


def _sentido(contorno, vetor):
    n = [0.0, 0.0, 0.0]
    for a, b in zip(contorno, contorno[1:] + contorno[:1]):
        n[0] += (a[1] - b[1]) * (a[2] + b[2])
        n[1] += (a[2] - b[2]) * (a[0] + b[0])
        n[2] += (a[0] - b[0]) * (a[1] + b[1])
    return sum(i * j for i, j in zip(n, vetor))


def extrusao(contorno, vetor, furos=()):
    """Prisma de um contorno plano 3D ao longo de ``vetor``; ``furos`` vazam o prisma de ponta a ponta."""
    if _sentido(contorno, vetor) < 0:
        contorno = contorno[::-1]
    furos = [h[::-1] if _sentido(h, vetor) > 0 else list(h) for h in furos]
    topo = [_mais(p, vetor) for p in contorno]
    topos = [[_mais(p, vetor) for p in h] for h in furos]
    if furos:
        faces = [FaceFurada(contorno[::-1], [h[::-1] for h in furos]), FaceFurada(topo, topos)]
    else:
        faces = [contorno[::-1], topo]
    for anel, alto in ((contorno, topo), *zip(furos, topos)):
        for i, a in enumerate(anel):
            j = (i + 1) % len(anel)
            faces.append([a, anel[j], alto[j], alto[i]])
    return faces


def caixa(x0, y0, z0, x1, y1, z1):
    return extrusao([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)], (0.0, 0.0, z1 - z0))


def _positivo(**valores):
    for nome, v in valores.items():
        if not (isinstance(v, (int, float)) and math.isfinite(v) and v > 0):
            raise ValueError(f"{nome} precisa ser maior que zero")


def _direcao(a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    comp = math.hypot(dx, dy)
    if not comp > 1e-3:
        raise ValueError("os pontos são coincidentes")
    return dx / comp, dy / comp, comp


def _meias_esquadrias(pts, fechada, distancia):
    """Vetor de deslocamento de cada vértice para a esquerda do traçado, com meia-esquadria."""
    n = len(pts)
    normais = []
    for i in range(n if fechada else n - 1):
        ux, uy, _ = _direcao(pts[i], pts[(i + 1) % n])
        normais.append((-uy, ux))
    saida = []
    for i in range(n):
        a = normais[i - 1] if (i > 0 or fechada) else normais[0]
        b = normais[i] if i < len(normais) else normais[-1]
        k = 1.0 + a[0] * b[0] + a[1] * b[1]
        if k < 0.05:
            raise ValueError("a parede volta sobre si mesma")
        saida.append(((a[0] + b[0]) / k * distancia, (a[1] + b[1]) / k * distancia))
    return saida


def desenhado_ao_contrario(pts):
    """True se o traçado deve ser invertido para a linha de referência dar o mesmo lado em qualquer sentido.

    Traçado que contorna uma área fica horário (a face externa, à esquerda, é a de fora); o reto vai da
    esquerda para a direita e, na vertical, de baixo para cima.
    """
    (ax, ay), (bx, by) = pts[0][:2], pts[-1][:2]
    area = sum((p[0] - ax) * (q[1] - ay) - (q[0] - ax) * (p[1] - ay) for p, q in zip(pts, pts[1:])) / 2
    comp = sum(math.dist(p[:2], q[:2]) for p, q in zip(pts, pts[1:]))
    if abs(area) > 1e-3 * comp * comp:
        return area > 0
    dx, dy = bx - ax, by - ay
    return dy < 0 if abs(dx) <= 0.01 * abs(dy) else dx < 0


def eixo(p):
    """Os pontos do eixo central: o traçado desenhado, deslocado conforme a linha de referência."""
    ref, pts = p.get("referencia", "eixo"), p["pontos"]
    if ref == "eixo" or _forma_planta(p) == POLIGONAL:
        return pts
    s = -0.5 if ref == "face esquerda" else 0.5
    if p.get("espessura_fim"):                              # trapezoidal: cada ponta com a sua meia espessura
        n = _meias_esquadrias(pts, False, s)
        return [(x + dx * t, y + dy * t) for (x, y), (dx, dy), t in zip(pts, n, (p["espessura"], p["espessura_fim"]))]
    return [(x + dx, y + dy) for (x, y), (dx, dy) in
            zip(pts, _meias_esquadrias(pts, bool(p.get("fechada")), p["espessura"] * s))]


def _ate_a_reta(q, a, b, reta):
    """``q`` levado, na direção ``a``-``b``, até a ``reta`` (dois pontos)."""
    (rx, ry), (sx, sy) = reta
    ux, uy = b[0] - a[0], b[1] - a[1]
    vx, vy = sx - rx, sy - ry
    k = ((rx - q[0]) * vy - (ry - q[1]) * vx) / (ux * vy - uy * vx)
    return q[0] + ux * k, q[1] + uy * k


def cotas(p):
    """Altura de cada ponto do traçado em relação a ``z``; zeros quando é nivelado."""
    c = p.get("cotas") or ()
    return [float(c[i]) if i < len(c) else 0.0 for i in range(len(p["pontos"]))]


def _planas(face):
    """A face, ou dois triângulos quando a inclinação com meia-esquadria a empena."""
    if len(face) != 4:
        return [face]
    a, b, c, d = face
    u, v, w = _sub(b, a), _sub(c, a), _sub(d, a)
    fora = (w[0] * (u[1] * v[2] - u[2] * v[1]) + w[1] * (u[2] * v[0] - u[0] * v[2])
            + w[2] * (u[0] * v[1] - u[1] * v[0]))
    return [face] if abs(fora) < 1e-7 else [[a, b, c], [a, c, d]]


def pecas_parede(p):
    """[(faces, cor ou None)] da parede: um perfil varrido pelo traçado, com meia-esquadria."""
    t, h = p["espessura"], p["altura"]
    z = p["z"] + p.get("elevacao", 0.0)
    fechada = bool(p.get("fechada"))
    _positivo(espessura=t, altura=h)
    n = len(p["pontos"])
    if n < (3 if fechada else 2):
        raise ValueError("pontos insuficientes para a parede")
    if _forma_planta(p) == POLIGONAL:
        return _parede_poligonal(p, z)
    fim = p.get("espessura_fim") or 0.0
    if fim and (n != 2 or p.get("estrutura", "básica") != "básica"):
        raise ValueError("a parede trapezoidal é básica e de um trecho só")
    pts, sobe = list(eixo(p)), cotas(p)
    alturas = [h] * n
    forma = p.get("forma_topo", "reto")
    if forma != "reto":
        if fechada or n != 2:
            raise ValueError("topo inclinado e oitão valem para parede de um trecho só")
        pico = p.get("altura_pico") or 0.0
        _positivo(altura_do_pico=pico)
        if forma == "oitão":
            a, b = pts
            pts = [a, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), b]
            sobe = [sobe[0], (sobe[0] + sobe[1]) / 2, sobe[1]]
            alturas, n = [h, pico, h], 3
        else:
            alturas = [h, pico]

    estrutura = p.get("estrutura", "básica")
    cores = []           # uma por aresta do perfil
    partes = None
    if fim and p.get("saliencias"):
        raise ValueError("a parede trapezoidal não recebe saliências nem frisos")
    if estrutura == "perfil complexo":
        desenho = _contorno_proprio(p) if p.get("perfil_def") else PERFIS_PAREDE.get(p.get("perfil")) or _com_rodape
        perfis = [desenho(t, a) for a in alturas]
        cores = [None] * len(perfis[0])
        tampas = None
        if p.get("saliencias"):
            if forma != "reto":
                raise ValueError("saliências em perfil complexo valem para parede de topo reto")
            perfis, cores, partes, tampas = _com_saliencias(p, t, alturas, [(perfis[0], None)])
    else:
        lista = camadas("parede", p) if estrutura == "composta" else (("", t, None, True),)
        # u cresce para a esquerda; a 1ª camada (externa) fica na face esquerda
        cortes, tintas = [-t / 2], []
        for _nome, e, cor, _n in reversed(lista):
            cortes.append(cortes[-1] + e)
            tintas.append(cor)
        cortes[-1] = t / 2
        meio = cortes[1:-1]
        perfis = [[(-t / 2, 0), (-t / 2, a)] + [(u, a) for u in meio] + [(t / 2, a), (t / 2, 0)]
                  + [(u, 0) for u in reversed(meio)] for a in alturas]
        if fim:                                             # a espessura muda por igual de uma ponta à outra
            perfis = [[(u * (1 + (fim / t - 1) * i / (n - 1)), v) for u, v in q] for i, q in enumerate(perfis)]
        cores = [tintas[0]] + tintas + [tintas[-1]] + tintas[::-1]
        tampas = (cortes, tintas)
        if p.get("saliencias"):
            perfis, cores, partes, tampas = _com_saliencias(p, t, alturas, [
                ([(a, 0), (a, h), (b, h), (b, 0)], cor) for a, b, cor in zip(cortes, cortes[1:], tintas)][::-1])

    desvios = {}
    # ponta unida a outra parede: em vez do esquadro, termina na reta do encontro (ver ``juntas``)
    cortes_das_pontas = {(0 if ponta == 0 else n - 1): reta for ponta, reta in (p.get("pontas") or {}).items()}

    def ponto(i, k):
        u, v = perfis[i][k]
        chave = round(u, 9)
        if chave not in desvios:
            # na trapezoidal as pontas são perpendiculares ao traçado, e não ao eixo
            desvios[chave] = ([_meias_esquadrias(p["pontos"], False, u)[0]] * n if fim
                              else _meias_esquadrias(pts, fechada, u))
        dx, dy = desvios[chave][i]
        x, y = pts[i][0] + dx, pts[i][1] + dy
        if i in cortes_das_pontas:
            a, b = pts[i], pts[1 if i == 0 else i - 1]
            if fim:                                         # segue a própria face, que não é paralela ao eixo
                j = n - 1 if i == 0 else 0
                v = desvios.setdefault(round(perfis[j][k][0], 9),
                                       [_meias_esquadrias(p["pontos"], False, perfis[j][k][0])[0]] * n)[j]
                a, b = (x, y), (pts[j][0] + v[0], pts[j][1] + v[1])
            x, y = _ate_a_reta((x, y), a, b, cortes_das_pontas[i])
        return (x, y, z + sobe[i] + v)

    pecas = []
    m = len(cores)
    for k in range(m):
        q = (k + 1) % m
        lateral = forma != "reto" and abs(perfis[0][k][0] - perfis[0][q][0]) < 1e-9
        if lateral:            # face inteira num polígono só, para porta e janela recortarem
            faces = [[ponto(i, k) for i in range(n)] + [ponto(i, q) for i in reversed(range(n))]]
        else:
            faces = []
            for i in range(n if fechada else n - 1):
                j = (i + 1) % n
                faces += _planas([ponto(i, k), ponto(j, k), ponto(j, q), ponto(i, q)])
        (u0, v0), (u1, v1) = perfis[0][k], perfis[0][q]
        deitada = abs(v0 - v1) < 1e-9 and (v0 < 1e-9 or v0 > alturas[0] - 1e-9)         # a base ou o topo da parede
        parte = partes[k] if partes else None if deitada else "externa" if u0 + u1 > 0 else "interna"
        pecas.append((Faces(faces, parte), cores[k]))

    if not fechada:
        if tampas is None:
            pecas.append(([[ponto(0, k) for k in range(m)], [ponto(n - 1, k) for k in reversed(range(m))]], None))
        elif partes:
            for quais, cor in tampas:
                pecas.append(([[ponto(0, k) for k in quais], [ponto(n - 1, k) for k in reversed(quais)]], cor))
        else:
            cortes, tintas = tampas
            # índices do perfil em cada corte: topo e base
            topo = [1] + list(range(2, 2 + len(cortes) - 2)) + [len(cortes)]
            base = [0] + [m - 1 - i for i in range(len(cortes) - 2)] + [len(cortes) + 1]
            for c, cor in enumerate(tintas):
                quad = [base[c], topo[c], topo[c + 1], base[c + 1]]
                pecas.append(([[ponto(0, k) for k in quad], [ponto(n - 1, k) for k in reversed(quad)]], cor))
    return pecas


def _parede_poligonal(p, z):
    """O contorno em planta levantado até a altura."""
    from shapely.geometry import Polygon
    pts, plano = [q[:2] for q in p["pontos"]], p.get("forma_topo", "reto") == "reto" and not any(cotas(p))
    if p.get("estrutura", "básica") != "básica" or p.get("espessura_fim") or p.get("saliencias") or not plano:
        raise ValueError("a parede poligonal é básica, nivelada e de topo reto")
    if not Polygon(pts).is_valid or Polygon(pts).area < 1e-4:
        raise ValueError("o contorno da parede se cruza ou não tem área")
    return [(extrusao([(x, y, z) for x, y in pts], (0.0, 0.0, p["altura"])), None)]


def alisar_curva(malha):
    """Os encontros entre as facetas da parede curva deixam de aparecer como arestas."""
    for a in malha.edges:
        if len(a.faces) == 2 and abs(a.v0.position.x() - a.v1.position.x()) + abs(a.v0.position.y() - a.v1.position.y()) < 1e-4:
            n, m = (f.normal() for f in a.faces)
            if n.x() * m.x() + n.y() * m.y() + n.z() * m.z() > 0.7:
                a.soft = True


def parede(p):
    """Todas as faces da parede (ver ``pecas_parede``)."""
    return [f for faces, _cor in pecas_parede(p) for f in faces]


def _camadas_laje(p):
    if p.get("estrutura") == "composta":
        return camadas("laje", p)
    return (("", p["espessura"], None, True),)


def pecas_laje(p):
    """[(faces, cor)] da laje, uma caixa por camada, posicionada pelo plano de referência."""
    _positivo(espessura=p["espessura"])
    if len(p["pontos"]) < 3:
        raise ValueError("a laje precisa de 3 pontos ou mais")
    furos = furos_validos(p)
    lista = _camadas_laje(p)
    nucleo = [i for i, c in enumerate(lista) if c[3]] or list(range(len(lista)))
    acima = sum(c[1] for c in lista[:nucleo[0]])
    miolo = sum(lista[i][1] for i in nucleo)
    total = sum(c[1] for c in lista)
    topo = p["z"] + p["nivel"] + {"topo": 0.0, "base": total, "núcleo do topo": acima,
                                   "núcleo da base": acima + miolo}[p.get("plano", "topo")]
    pecas = []
    for _nome, e, cor, _n in lista:
        topo -= e
        pecas.append((extrusao([(x, y, topo) for x, y, *_ in p["pontos"]], (0.0, 0.0, e),
                               [[(x, y, topo) for x, y in h] for h in furos]), cor))
    return pecas


def furos_validos(p):
    """Os furos da laje (``p["furos"]``) conferidos: cada um dentro do contorno e sem tocar os outros."""
    furos = [[(float(q[0]), float(q[1])) for q in h] for h in p.get("furos") or []]
    if not furos:
        return []
    from shapely.geometry import Polygon
    laje = Polygon([q[:2] for q in p["pontos"]]).buffer(0)
    vistos = []
    for h in furos:
        f = Polygon(h)
        if len(h) < 3 or not f.is_valid or f.area < 1e-6:
            raise ValueError("furo inválido: o contorno precisa de 3 pontos e não pode se cruzar")
        if not laje.buffer(-1e-4).contains(f):
            raise ValueError("o furo precisa ficar inteiro dentro da laje")
        if any(f.intersects(v) for v in vistos):
            raise ValueError("os furos não podem se tocar")
        vistos.append(f)
    return furos


def area_laje(p):
    """Área da laje em planta, já descontados os furos."""
    def area(pts):
        return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))) / 2
    return area([q[:2] for q in p["pontos"]]) - sum(area(h) for h in p.get("furos") or [])


def laje(p):
    return [f for faces, _cor in pecas_laje(p) for f in faces]


def _circulo(r, n=24):
    return [(r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n)) for i in range(n)]


def _secao(p):
    """(contorno, furo) da seção em (u, v), centrada; ``furo`` só nos tubos."""
    secao, b, h = p["secao"], p["largura"], p["profundidade"]
    _positivo(largura=b, profundidade=h)
    x, y = b / 2, h / 2
    if secao == "circular":
        return _circulo(x), None
    if secao == "retangular":
        return [(-x, -y), (x, -y), (x, y), (-x, y)], None
    a, m = p["alma"], p["mesa"]
    _positivo(alma=a, mesa=m)
    if secao in (TUBO_RET, TUBO_CIRC):
        if 2 * a >= min(b, h if secao == TUBO_RET else b):
            raise ValueError("a parede do tubo é grossa demais")
        if secao == TUBO_CIRC:
            return _circulo(x), _circulo(x - a)
        i, j = x - a, y - a
        return [(-x, -y), (x, -y), (x, y), (-x, y)], [(-i, -j), (i, -j), (i, j), (-i, j)]
    if a >= b or (2 * m if secao in (PERFIL_I, "perfil U") else m) >= h:
        raise ValueError("alma ou mesa maiores que o perfil")
    if secao == "perfil U":
        return [(-x, -y), (x, -y), (x, -y + m), (-x + a, -y + m), (-x + a, y - m), (x, y - m), (x, y), (-x, y)], None
    if secao == "cantoneira L":
        return [(-x, -y), (x, -y), (x, -y + m), (-x + a, -y + m), (-x + a, y), (-x, y)], None
    a /= 2
    if secao == "perfil T":
        return [(-a, -y), (a, -y), (a, y - m), (x, y - m), (x, y), (-x, y), (-x, y - m), (-a, y - m)], None
    return [(-x, -y), (x, -y), (x, -y + m), (a, -y + m), (a, y - m), (x, y - m), (x, y), (-x, y),
            (-x, y - m), (-a, y - m), (-a, -y + m), (-x, -y + m)], None


def _barra(p, ponto3d, vetor):
    """Extrusão da seção; ``ponto3d`` leva (u, v) ao espaço."""
    fora, furo = _secao(p)
    base = [ponto3d(u, v) for u, v in fora]
    faces = extrusao(base, vetor)
    if furo is None:
        return faces
    dentro = extrusao([ponto3d(u, v) for u, v in furo], vetor)
    laterais = [f[::-1] for f in dentro[2:]]               # a parede interna olha para dentro do furo
    n = len(fora)
    # tampas em anel: um quadrilátero por lado, no sentido da tampa maciça
    for tampa_f, tampa_d, invertida in ((faces[0], dentro[0], True), (faces[1], dentro[1], False)):
        e = tampa_f[::-1] if invertida else tampa_f
        i_ = tampa_d[::-1] if invertida else tampa_d
        for k in range(n):
            q = [e[k], e[(k + 1) % n], i_[(k + 1) % n], i_[k]]
            laterais.append(q[::-1] if invertida else q)
    return faces[2:] + laterais


#: por onde o pilar se encaixa no ponto clicado: (lado em X, lado em Y) da seção, antes de girar
ENCAIXES = {"canto superior esquerdo": (-1, 1), "meio da face superior": (0, 1), "canto superior direito": (1, 1),
            "meio da face esquerda": (-1, 0), "centro": (0, 0), "meio da face direita": (1, 0),
            "canto inferior esquerdo": (-1, -1), "meio da face inferior": (0, -1), "canto inferior direito": (1, -1)}


def do_encaixe_ao_centro(p):
    """(dx, dy) do ponto de inserção do pilar ao centro da seção."""
    lx, ly = ENCAIXES[p.get("encaixe") or "centro"]
    fundo = p["largura"] if p["secao"] in REDONDAS else p["profundidade"]
    u, v = -lx * p["largura"] / 2, -ly * fundo / 2
    c, s = math.cos(math.radians(p["angulo"])), math.sin(math.radians(p["angulo"]))
    return u * c - v * s, u * s + v * c


def pilar(p):
    _positivo(altura=p["altura"])
    c, s = math.cos(math.radians(p["angulo"])), math.sin(math.radians(p["angulo"]))
    x, y = (a + b for a, b in zip(p["ponto"], do_encaixe_ao_centro(p)))
    z = p["z"] + p.get("elevacao", 0.0)

    def em(u, v, h=z):
        return (x + u * c - v * s, y + u * s + v * c, h)

    faces = _barra(p, em, (0.0, 0.0, p["altura"]))
    chapa = p.get("chapa", 0.0)
    if chapa > 0:                                           # chapa de base sob o pilar
        i, j = p["largura"] * 0.8, (p["largura"] if p["secao"] in REDONDAS else p["profundidade"]) * 0.8
        faces += extrusao([em(-i, -j, z - chapa), em(i, -j, z - chapa), em(i, j, z - chapa), em(-i, j, z - chapa)],
                          (0.0, 0.0, chapa))
    return faces


def pecas_viga(p):
    """[(faces, cor)] da viga entre dois pontos, com linha de referência e camadas na altura."""
    a, b = p["pontos"]
    ux, uy, comp = _direcao(a, b)
    redonda = p["secao"] in REDONDAS
    alto = p["largura"] if redonda else p["profundidade"]
    meio = p["z"] + p["topo"] - alto / 2
    z0, z1 = cotas(p)
    lado = {"face esquerda": -1, "face direita": 1}.get(p.get("referencia", "eixo"), 0) * p["largura"] / 2

    def em(u, v):
        return (a[0] - uy * (u + lado), a[1] + ux * (u + lado), meio + z0 + v)

    # inclinada: a seção continua a prumo, com cortes verticais nas pontas
    vetor = (ux * comp, uy * comp, z1 - z0)
    if p.get("estrutura") != "composta":
        return [(_barra(p, em, vetor), None)]
    _positivo(largura=p["largura"], profundidade=p["profundidade"])
    lista = camadas("viga", p)
    total = sum(c[1] for c in lista)
    x, v = p["largura"] / 2, p["profundidade"] / 2
    pecas = []
    for _nome, parte, cor, _n in lista:
        e = p["profundidade"] * parte / total
        v -= e
        pecas.append((extrusao([em(-x, v), em(x, v), em(x, v + e), em(-x, v + e)], vetor), cor))
    return pecas


def viga(p):
    return [f for faces, _cor in pecas_viga(p) for f in faces]


def planta_do_telhado(p):
    """(x0, y0, z, cumeeira em x?, comprimento ao longo dela, vão transversal), já com o beiral."""
    (ax, ay), (bx, by) = p["pontos"]
    o = p["beiral"]
    if o < 0:
        raise ValueError("o beiral não pode ser negativo")
    if abs(bx - ax) < 1e-3 or abs(by - ay) < 1e-3:
        raise ValueError("o telhado precisa de largura e comprimento")
    x0, x1 = min(ax, bx) - o, max(ax, bx) + o
    y0, y1 = min(ay, by) - o, max(ay, by) + o
    z = p["z"] + p["base"]
    if p["forma"] != "plana" and not 0 < p["inclinacao"] < 85:
        raise ValueError("inclinação entre 0 e 85 graus")
    cumeeira = p.get("cumeeira", "automática")
    ao_longo_x = (x1 - x0) >= (y1 - y0) if cumeeira == "automática" else cumeeira == "em x"
    comp = (x1 - x0) if ao_longo_x else (y1 - y0)
    vao = (y1 - y0) if ao_longo_x else (x1 - x0)
    return x0, y0, z, ao_longo_x, comp, vao


def telhado(p):
    """O telhado como um volume só."""
    x0, y0, z, ao_longo_x, comp, vao = planta_do_telhado(p)
    if p["forma"] == "plana":
        _positivo(espessura=p["espessura"])
        x1, y1 = (x0 + comp, y0 + vao) if ao_longo_x else (x0 + vao, y0 + comp)
        return caixa(x0, y0, z, x1, y1, z + p["espessura"])
    sobe = (vao if p["forma"] == "uma água" else vao / 2) * math.tan(math.radians(p["inclinacao"]))

    def v(l, t, h):                     # l ao longo da cumeeira, t transversal
        return (x0 + l, y0 + t, z + h) if ao_longo_x else (x0 + t, y0 + l, z + h)

    recuo = 0.0 if p["forma"] == "duas águas" else vao / 2
    a, b, c, d = v(0, 0, 0), v(comp, 0, 0), v(comp, vao, 0), v(0, vao, 0)
    if p["forma"] == "uma água":
        e, f = v(0, vao, sobe), v(comp, vao, sobe)
        faces = [[a, d, c, b], [a, b, f, e], [d, e, f, c], [b, c, f], [d, a, e]]
    else:
        e, f = v(recuo, vao / 2, sobe), v(comp - recuo, vao / 2, sobe)
        faces = [[a, d, c, b], [a, b, f, e], [c, d, e, f], [b, c, f], [d, a, e]]
    if not ao_longo_x:                  # trocar x por y espelha: inverte o sentido
        faces = [q[::-1] for q in faces]
    return [[pt for i, pt in enumerate(q) if pt != q[i - 1]] for q in faces]


# Vãos em coordenadas locais: x ao longo da parede, y para cima, z para fora (a parede está em z < 0).
def _girar_y(faces, hx, hz, graus):
    """Gira em torno do eixo vertical (dobradiça) que passa por (hx, hz); positivo abre para +z."""
    c, s = math.cos(math.radians(graus)), math.sin(math.radians(graus))
    return [[(hx + (x - hx) * c - (z - hz) * s, y, hz + (x - hx) * s + (z - hz) * c) for x, y, z in f]
            for f in faces]


def _tombar(faces, hy, hz, graus):
    """Gira em torno do eixo horizontal no topo da folha (maxim-ar); a base sai para +z."""
    c, s = math.cos(math.radians(graus)), math.sin(math.radians(graus))
    return [[(x, hy + (y - hy) * c + (z - hz) * s, hz - (y - hy) * s + (z - hz) * c) for x, y, z in f]
            for f in faces]


def _quadro(x0, y0, x1, y1, z0, z1, borda, miolo="vidro"):
    """Moldura com um painel no meio."""
    meio = (z0 + z1) / 2
    return [(caixa(x0, y0, z0, x0 + borda, y1, z1), "batente"), (caixa(x1 - borda, y0, z0, x1, y1, z1), "batente"),
            (caixa(x0 + borda, y0, z0, x1 - borda, y0 + borda, z1), "batente"),
            (caixa(x0 + borda, y1 - borda, z0, x1 - borda, y1, z1), "batente"),
            (caixa(x0 + borda, y0 + borda, meio - 0.003, x1 - borda, y1 - borda, meio + 0.003), miolo)]


def _guarnicao(w, h, g, baixo, lado="frente", t=0.0):
    """Guarnição na face da frente (z = 0), na de trás (z = -t) ou nas duas."""
    if g <= 0:
        return []
    y0 = -g if baixo else 0.0
    pecas = []
    for z0 in {"frente": (0.0,), "verso": (-t - 0.012,), "os dois": (0.0, -t - 0.012)}.get(lado, (0.0,)):
        z1 = z0 + 0.012
        pecas += [caixa(-g, y0, z0, 0.0, h + g, z1), caixa(w, y0, z0, w + g, h + g, z1), caixa(0.0, h, z0, w, h + g, z1)]
        if baixo:
            pecas.append(caixa(0.0, -g, z0, w, 0.0, z1))
    return [(f, "batente") for f in pecas]


def _recuar(pecas, recuo, t, folga):
    """Empurra as folhas para dentro da parede, sem passar da face de trás."""
    r = min(max(recuo, 0.0), max(t - folga, 0.0))
    return pecas if not r else [([[(x, y, z - r) for x, y, z in f] for f in faces], cor) for faces, cor in pecas]


def porta(p):
    w, h, t = p["largura"], p["altura"], p["espessura_parede"]
    _positivo(largura=w, altura=h)
    q, fundo = p.get("batente", 0.04), -t + 0.002
    ef, bandeira = p.get("espessura_folha", 0.035), max(0.0, p.get("bandeira", 0.0))
    _positivo(batente=q, espessura_folha=ef)
    modelo, graus = p.get("abertura", "de abrir"), min(max(p.get("graus", 0.0), 0.0), 170.0)
    topo = h - q - (bandeira + q if bandeira else 0.0)
    if w <= 3 * q or topo <= 2 * q:
        raise ValueError("porta pequena demais para o batente e a bandeira")
    pecas = [(caixa(0, 0, fundo, q, h, -0.002), "batente"), (caixa(w - q, 0, fundo, w, h, -0.002), "batente"),
             (caixa(q, h - q, fundo, w - q, h, -0.002), "batente")]
    pecas += _guarnicao(w, h, p.get("guarnicao", 0.0), False, p.get("guarnicao_lado", "frente"), t)
    soleira = max(0.0, p.get("soleira", 0.0))
    if soleira:                                        # pedra no piso do vão, avançando nas duas faces
        pecas.append((caixa(0.0, 0.0, -t - soleira, w, 0.02, soleira), "pedra"))
    if bandeira:
        pecas.append((caixa(q, topo, fundo, w - q, topo + q, -0.002), "batente"))
        pecas.append((caixa(q, topo + q, -0.031, w - q, h - q, -0.025), "vidro"))
    if modelo == "vão livre":
        return pecas
    folhas = max(1, int(p.get("folhas", 1)))
    vao, fixas = (w - 2 * q) / folhas, len(pecas)
    direita = p.get("sentido", "esquerda") == "direita"
    for i in range(folhas):
        x0, x1 = q + i * vao + 0.003, q + (i + 1) * vao - 0.003
        z1 = -0.01 - ((i % 2) * (ef + 0.008) if modelo == "de correr" and folhas > 1 else 0.0)
        z0, y1 = z1 - ef, topo - 0.003
        if p.get("visor") and x1 - x0 > 0.3:
            folha = _quadro(x0, 0.005, x1, y1, z0, z1, 0.11)
            folha = [(f, "vidro" if cor == "vidro" else "folha") for f, cor in folha]
        else:
            folha = [(caixa(x0, 0.005, z0, x1, y1, z1), "folha")]
        # dobradiça: folha única segue o «sentido»; com várias, cada metade abre para o seu lado
        na_direita = direita if folhas == 1 else i >= folhas / 2
        if p.get("puxador", True):
            px = x0 + 0.06 if na_direita else x1 - 0.06
            folha.append((caixa(px - 0.015, 1.00, z1, px + 0.015, 1.12, z1 + 0.045), "ferragem"))
            folha.append((caixa(px - 0.015, 1.00, z0 - 0.045, px + 0.015, 1.12, z0), "ferragem"))
        if modelo == "de correr":
            # com várias folhas, as pares ficam e as ímpares passam por cima da vizinha
            rumo = (1 if na_direita else -1) if folhas == 1 else (-1 if i % 2 else 0)
            passo = (x1 - x0) * min(graus, 90.0) / 90.0 * rumo
            folha = [([[(x + passo, y, z) for x, y, z in f] for f in faces], cor) for faces, cor in folha]
        elif graus:
            hx, ang = (x1, -graus) if na_direita else (x0, graus)
            folha = [(_girar_y(faces, hx, z1, ang), cor) for faces, cor in folha]
        pecas += folha
    return pecas[:fixas] + _recuar(pecas[fixas:], p.get("recuo_folha", 0.0), t, ef + 0.06)


def janela(p):
    w, h, t = p["largura"], p["altura"], p["espessura_parede"]
    _positivo(largura=w, altura=h)
    q, fundo = p.get("batente", 0.04), -t + 0.002
    _positivo(batente=q)
    folhas = max(1, int(p.get("folhas", 2)))
    travessas = max(0, int(p.get("travessas", 0)))
    modelo, graus = p.get("esquadria", "de correr"), min(max(p.get("graus", 0.0), 0.0), 90.0)
    if w <= (2 * folhas + 2) * q or h <= (travessas + 4) * q:
        raise ValueError("janela pequena demais para o batente, as folhas e as travessas")
    meio = -t / 2
    pecas = [(caixa(0, 0, fundo, q, h, -0.002), "batente"), (caixa(w - q, 0, fundo, w, h, -0.002), "batente"),
             (caixa(q, 0, fundo, w - q, q, -0.002), "batente"), (caixa(q, h - q, fundo, w - q, h, -0.002), "batente")]
    pecas += _guarnicao(w, h, p.get("guarnicao", 0.0), True, p.get("guarnicao_lado", "frente"), t)
    soleira = p.get("pingadeira", 0.0)
    if soleira > 0:
        pecas.append((caixa(-0.02, -0.03, -0.002, w + 0.02, 0.0, soleira), "pedra"))
    folhas = 1 if modelo == "maxim-ar" else folhas
    vao = (w - 2 * q) / folhas
    if p.get("recuo_folha") is not None:                   # sem recuo, o caixilho fica no meio da parede
        meio = min(max(-p["recuo_folha"], -t + 0.06), -0.06)
    for i in range(folhas):
        x0, x1 = q + i * vao, q + (i + 1) * vao
        z = meio - (0.036 if modelo == "de correr" and i % 2 else 0.0)
        if modelo == "fixa":
            folha = [(caixa(x0, q, meio - 0.003, x1, h - q, meio + 0.003), "vidro")]
            if i:
                folha.append((caixa(x0 - q / 2, q, meio - 0.02, x0 + q / 2, h - q, meio + 0.02), "batente"))
        else:
            folha = _quadro(x0, q, x1, h - q, z - 0.018, z + 0.018, q)
        for k in range(1, travessas + 1):
            y = q + (h - 2 * q) * k / (travessas + 1)
            folha.append((caixa(x0 + q, y - q / 4, z - 0.018, x1 - q, y + q / 4, z + 0.018), "batente"))
        if modelo == "de correr":
            passo = vao * graus / 90.0 * (1 if i < folhas / 2 else -1) if folhas > 1 and i % 2 else 0.0
            folha = [([[(x + passo, y, zz) for x, y, zz in f] for f in faces], cor) for faces, cor in folha]
        elif modelo == "de abrir" and graus:
            na_direita = i >= folhas / 2 and folhas > 1 or folhas == 1 and p.get("sentido") == "direita"
            hx, ang = (x1, -graus) if na_direita else (x0, graus)
            folha = [(_girar_y(faces, hx, z + 0.018, ang), cor) for faces, cor in folha]
        elif modelo == "maxim-ar" and graus:
            folha = [(_tombar(faces, h - q, z + 0.018, graus), cor) for faces, cor in folha]
        pecas += folha
    return pecas
