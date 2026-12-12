# SPDX-License-Identifier: GPL-3.0-or-later
"""Menu e aba «Telhados»: criar cada forma, telhado e platibanda pelas paredes, estrutura e edição."""
from . import elementos as E
from . import laje_paredes as LP
from . import telhado as T

CURVAS = ("abóbada", "cúpula")


def desenhar(c, forma, metodo="retangular"):
    """Liga a ferramenta Telhado já na forma pedida."""
    p = c.parametros["telhado"]
    p.update(forma=forma, metodo=metodo)
    if forma == "plana":
        p["inclinacao"] = 1.0
    elif (p.get("inclinacao") or 0) <= 1:
        p["inclinacao"] = E.TIPOS["telhado"][3]["inclinacao"]
    _ligar(c, "telhado")


def curvo(c, curvatura):
    c.parametros["membrana"].update(curvatura=curvatura, metodo="retangular", elevacao=E.pavimento(c.cena)["altura"])
    _ligar(c, "membrana")


def _ligar(c, tipo):
    c.cena.selection.clear()
    c._visto = None
    c.ferramenta(tipo)


def paredes_de_apoio(c):
    """As paredes selecionadas; sem seleção, todas as do pavimento ativo."""
    escolhidas = [(g, E.dados(g)) for g in c.cena.selection if (E.dados(g) or {}).get("tipo") == "parede"]
    cota = E.pavimento(c.cena)["cota"]
    return escolhidas or [(g, d) for g, d in E.todos(c.cena) if d["tipo"] == "parede" and not g.hidden
                          and abs(d["z"] - cota) < 0.5]


def telhado_nas_paredes(cena, historia, paredes, **extra):
    """O telhado apoiado no topo das paredes, com o contorno externo delas."""
    pontos = LP.contorno(paredes)
    z = min(d["z"] for _g, d in paredes)
    extra = {k: v for k, v in extra.items() if v is not None and k not in ("metodo", "fechada", "angulo", "empenas",
                                                                           "inclinacoes", "base", "pontos", "z")}
    return E.criar(cena, historia, "telhado", **extra, pontos=[list(p) for p in pontos], z=z, base=LP._topo(paredes) - z)


def platibanda_nas_paredes(cena, historia, paredes, altura, espessura):
    pontos = LP.contorno(paredes, "eixo")
    z = min(d["z"] for _g, d in paredes)
    return E.criar(cena, historia, "parede", pontos=[list(p) for p in pontos], fechada=True, nome="Platibanda", z=z,
                   elevacao=LP._topo(paredes) - z, altura=altura, espessura=espessura)


def pelas_paredes(c):
    p = c.parametros["telhado"]
    formas = sorted(E.ESCOLHAS["forma"], key=lambda f: f != "quatro águas")
    r = c._perguntar("Telhado pelas paredes", [
        ("forma", "Forma", formas), ("inclinacao", "Inclinação °", float(p.get("inclinacao") or 30)),
        ("beiral", "Beiral (m)", float(p.get("beiral", 0.4))), ("telha", "Telha", list(T.TELHAS))])
    if r is None:
        return None
    if r["forma"] == "plana":
        r["inclinacao"] = 1.0
    return _tentar(c, lambda: telhado_nas_paredes(c.cena, c.historia, paredes_de_apoio(c), **{**p, **r}))


def platibanda(c):
    paredes = paredes_de_apoio(c)
    r = c._perguntar("Platibanda sobre as paredes", [
        ("altura", "Altura (m)", 0.6), ("espessura", "Espessura (m)", float(paredes[0][1]["espessura"] if paredes else 0.15))])
    if r is None:
        return None
    return _tentar(c, lambda: platibanda_nas_paredes(c.cena, c.historia, paredes, r["altura"], r["espessura"]))


def _tentar(c, criar):
    try:
        novo = criar()
    except ValueError as erro:
        c._avisar(str(erro).capitalize() + ".")
        return None
    c.cena.selection.clear()
    c.cena.selection.add(novo)
    c._visto = None
    c.atualizar()
    c.janela.viewport.update()
    return novo


def mudar(c, **mudancas):
    """Nos telhados selecionados; sem nenhum, nos próximos que forem desenhados."""
    alvo = [g for g in c.cena.selection if (E.dados(g) or {}).get("tipo") == "telhado"]
    if alvo:
        c.selecionados = alvo
        c._editar_selecionados(mudancas)
        return
    c.parametros["telhado"].update(mudancas)
    c._visto = None
    c.atualizar()
    c.janela.viewport.flash_status("Nenhum telhado selecionado: vale para os próximos", 5000)


def medidas(c):
    """Inclinação, beiral e apoio do telhado selecionado."""
    alvo = [g for g in c.cena.selection if (E.dados(g) or {}).get("tipo") == "telhado"]
    d = E.dados(alvo[0]) if alvo else c.parametros["telhado"]
    r = c._perguntar("Inclinação, beiral e apoio", [
        ("inclinacao", "Inclinação °", float(d["inclinacao"])), ("beiral", "Beiral (m)", float(d["beiral"])),
        ("base", "Altura do apoio sobre o piso (m)", float(d.get("base") or E.pavimento(c.cena)["altura"]))])
    if r is not None:
        mudar(c, **r)


def grupos(c):
    """[(grupo, [(rótulo, texto do botão, ícone, ação)])] para a faixa e para o menu."""
    return [
        ("Criar", [
            ("Telhado de uma água", "Uma\nágua", "uma_agua", lambda: desenhar(c, "uma água")),
            ("Telhado de duas águas", "Duas\náguas", "duas_aguas", lambda: desenhar(c, "duas águas")),
            ("Telhado de quatro águas", "Quatro\náguas", "aguas", lambda: desenhar(c, "quatro águas")),
            ("Telhado em planta irregular (poligonal)", "Planta\nirregular", "telhado_poligonal",
             lambda: desenhar(c, "quatro águas", "poligonal")),
            ("Cobertura plana", "Plana", "laje", lambda: desenhar(c, "plana")),
            ("Abóbada", "Abóbada", "abobada", lambda: curvo(c, "abóbada")),
            ("Cúpula", "Cúpula", "cupula", lambda: curvo(c, "cúpula"))]),
        ("Pelas paredes", [
            ("Telhado pelas paredes…", "Telhado", "telhado_paredes", lambda: pelas_paredes(c)),
            ("Platibanda sobre as paredes…", "Platibanda", "platibanda", lambda: platibanda(c))]),
        ("Estrutura", [
            ("Montagem do telhado", "Montagem", "caibros", [
                ("Completa (tesouras, terças, caibros, ripas e telhas)", lambda: mudar(c, montagem="completo")),
                ("Só o volume", lambda: mudar(c, montagem="volume"))]),
            ("Tesoura", "Tesoura", "trelica", [(t.capitalize(), lambda t=t: mudar(c, tesoura=t)) for t in T.TESOURAS]),
            ("Telha", "Telha", "telha", [(t.capitalize(), lambda t=t: mudar(c, telha=t)) for t in T.TELHAS]),
            ("Treliça avulsa", "Treliça", "trelica", lambda: c.ferramenta("trelica")),
            ("Lista de materiais do telhado…", "Lista de\nmateriais", "lista", c.lista_de_materiais)]),
        ("Editar", [
            ("Águas do telhado selecionado…", "Águas e\nempenas", "aguas", c.aguas_do_telhado),
            ("Inclinação, beiral e apoio…", "Inclinação\ne beiral", "inclinacao", lambda: medidas(c)),
            ("Unir com os telhados vizinhos", "Unir", "juncoes", lambda: mudar(c, unir=True)),
            ("Separar dos telhados vizinhos", "Separar", "dividir", lambda: mudar(c, unir=False)),
            ("Atualizar junções dos telhados", "Atualizar\njunções", "girar", c.atualizar_telhados)])]
