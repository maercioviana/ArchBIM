# SPDX-License-Identifier: GPL-3.0-or-later
"""Aba e menu «Massa e terreno»: estudo de massa, prédio a partir da massa, terreno, platôs e implantação."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QApplication, QFileDialog, QInputDialog, QMessageBox
from PySide6.QtCore import Qt

from . import elementos as E, massas as MA, terreno as TE

#: o próximo platô desenhado com o mouse
PLATO = {"cota": 0.0, "talude": 1.5}
_AUXILIARES = "Desenhar/Terreno/"


def _n(v, casas=2):
    return f"{v:,.{casas}f}".translate(str.maketrans(",.", ".,"))


def _ligar(c, tipo, **parametros):
    c.parametros[tipo].update(parametros)
    c.cena.selection.clear()
    c._visto = None
    c.ferramenta(tipo)


def _tentar(c, fn):
    """Roda ``fn`` com a ampulheta; ValueError vira aviso e devolve None."""
    QApplication.setOverrideCursor(Qt.WaitCursor)
    try:
        saida = fn()
    except ValueError as erro:
        falha = str(erro)
    else:
        c._visto = None
        c.atualizar()
        c.janela.viewport.update()
        return saida
    finally:
        QApplication.restoreOverrideCursor()
    c._avisar(falha[:1].upper() + falha[1:] + ".")
    return None


# ---- massa ------------------------------------------------------------------------------------
def massa(c, escala=1.0, giro=0.0):
    _ligar(c, "massa", escala_topo=escala, giro_topo=giro)


def da_massa(c, partes):
    alvo = MA.massas(c.cena, so_selecao=True) or MA.massas(c.cena)
    if not alvo:
        c._avisar("O projeto não tem massas. Desenhe uma com «Massa reta» e tente de novo.")
        return None
    r = _tentar(c, lambda: MA.construir(c.cena, c.historia, alvo, partes))
    if r is not None:
        grupos, novos = r
        c.janela.viewport.flash_status(f"{len(grupos)} elemento(s) criados" + (f" e {novos} pavimento(s) novos" if novos else "")
                                       + ". A massa continua no lugar: oculte ou apague quando quiser", 8000)
    return r


def mostrar_massas(c):
    """Esconde todas as massas; se já estão escondidas, mostra."""
    from .vinculos import Mudar
    from core.history import CompoundCommand
    alvo = [g for g, _d in MA.massas(c.cena)]
    if not alvo:
        c.janela.viewport.flash_status("O projeto não tem massas", 4000)
        return
    esconder = any(not g.hidden for g in alvo)
    _tentar(c, lambda: E._executar(c.historia, CompoundCommand([Mudar(g, hidden=esconder) for g in alvo])))


def texto_dos_indices(cena):
    i = MA.indices(cena)
    linhas = [f"Projeção das massas: {_n(i['projecao'])} m²", f"Área construída: {_n(i['construida'])} m²"]
    if i["lote"]:
        linhas = [f"Lote: {_n(i['lote'])} m²", *linhas, f"Taxa de ocupação: {_n(i['taxa'], 1)} %",
                  f"Coeficiente de aproveitamento: {_n(i['coeficiente'])}"]
    else:
        linhas.append("\nDesenhe a linha de divisa fechada do lote para ter a taxa de ocupação e o coeficiente de aproveitamento.")
    return "\n".join(linhas)


def indices(c):
    QMessageBox.information(c.janela, "Índices do lote", texto_dos_indices(c.cena)
                            + "\n\nContam todas as massas do projeto, mesmo escondidas, com a área inteira de cada andar. Compare com a lei do município.")


# ---- terreno -----------------------------------------------------------------------------------
def resumo(d):
    return f"Corte {_n(d['corte_m3'], 1)} m³, aterro {_n(d['aterro_m3'], 1)} m³"


def _terreno(c):
    """O terreno selecionado, ou o único do projeto; None (com aviso) se não houver ou se faltar escolher."""
    todos = TE.terrenos(c.cena)
    alvo = [g for g, _d in todos if g in c.cena.selection] or [g for g, _d in todos]
    if len(alvo) == 1:
        return alvo[0]
    c._avisar("Selecione o terreno." if alvo else "O projeto não tem terreno do ArchBIM. Crie um com «Terreno por pontos» ou a partir de um arquivo.")
    return None


def _pedir_plato(c, titulo, *campos):
    """Pergunta cota e talude, que ficam para o próximo platô desenhado."""
    r = c._perguntar(titulo, [("cota", "Altura do platô no projeto (m)", float(E.pavimento(c.cena)["cota"])),
                              ("talude", "Talude, horizontal para 1 vertical (0 = a prumo)", float(PLATO["talude"])), *campos])
    if r is not None:
        PLATO.update(cota=r["cota"], talude=r["talude"])
    return r


def plato(c, metodo="platô retangular"):
    """Pergunta as medidas e liga o desenho do contorno."""
    if not TE.terrenos(c.cena):
        return _terreno(c)
    if _pedir_plato(c, "Platô no terreno") is None:
        return None
    return _ligar(c, "malha", metodo=metodo)


def plato_desenhado(viewport, contorno):
    g = TE.criar_plato(viewport.scene, viewport.history, contorno, PLATO["cota"], PLATO["talude"])
    viewport.flash_status("Platô: " + resumo(E.dados(g)), 8000)
    return g


def plato_da_selecao(c):
    """Platô sob a laje, a massa, o ambiente ou as paredes selecionadas."""
    try:
        TE.contornos_da_selecao(c.cena)
    except ValueError as erro:
        c._avisar(str(erro).capitalize() + ".")
        return None
    r = _pedir_plato(c, "Platô sob a seleção", ("folga", "Folga em volta (m)", 1.0))
    if r is None:
        return None

    def fazer():
        g = None
        for contorno in TE.contornos_da_selecao(c.cena, r["folga"]):
            g = TE.criar_plato(c.cena, c.historia, contorno, r["cota"], r["talude"])
        return g
    g = _tentar(c, fazer)
    if g is not None:
        c.janela.viewport.flash_status("Platô: " + resumo(E.dados(g)), 8000)
    return g


def editar_platos(c):
    """Muda ou tira um platô do terreno."""
    g = _terreno(c)
    if g is None:
        return None
    platos = [dict(p) for p in E.dados(g).get("platos") or []]
    if not platos:
        c._avisar("Este terreno não tem platôs.")
        return None
    from shapely.geometry import Polygon
    base = E._matriz(g).column(3).z()
    nomes = [f"{i}: {_n(Polygon(p['pontos']).area, 1)} m² na altura {_n(p['cota'] + base)}" for i, p in enumerate(platos, 1)]
    i = 0
    if len(platos) > 1:
        nome, ok = QInputDialog.getItem(c.janela, "Platôs do terreno", "Qual platô?", nomes, 0, False)
        if not ok:
            return None
        i = nomes.index(nome)
    r = c._perguntar("Platô " + nomes[i], [("cota", "Altura no projeto (m)", float(platos[i]["cota"] + base)),
                                           ("talude", "Talude, horizontal para 1 vertical (0 = a prumo)", float(platos[i]["talude"])),
                                           ("tirar", "Tirar este platô", False)])
    if r is None:
        return None
    if r["tirar"]:
        del platos[i]
    else:
        platos[i].update(cota=r["cota"] - base, talude=r["talude"])
    novo = _tentar(c, lambda: E.editar(c.cena, c.historia, g, platos=platos))
    if novo is not None:
        c.janela.viewport.flash_status(resumo(E.dados(novo)), 8000)
    return novo


def curvas(c):
    g = _terreno(c)
    if g is None:
        return None
    r = c._perguntar("Curvas de nível", [("curvas", "Uma curva a cada (m; 0 = sem curvas)", float(E.dados(g).get("curvas") or 1.0))])
    return None if r is None else _tentar(c, lambda: E.editar(c.cena, c.historia, g, **r))


def _cotar_curvas(c):
    from . import aba_anotar
    aba_anotar.anotar(c, "cota_curva")


def _criar_terreno(c, pontos, origem):
    """Pergunta a altitude que vira 0,00 e as curvas, e cria o terreno."""
    menor = min(p[2] for p in pontos)
    r = c._perguntar(f"Terreno de {origem}", [
        ("zero", "Altitude que será o nível 0,00 do projeto (m)", float(int(menor)) if abs(menor) > 30 else 0.0),
        ("curvas", "Curvas de nível a cada (m; 0 = sem)", 1.0), ("fundo", "Espessura do sólido abaixo do ponto mais baixo (m)", 1.0)])
    if r is None:
        return None

    def fazer():
        dados, desloca = TE.dados_da_malha(pontos, r["zero"])
        return E.criar(c.cena, c.historia, "malha", curvas=r["curvas"], fundo=r["fundo"], **dados), desloca
    feito = _tentar(c, fazer)
    if feito is None:
        return None
    g, desloca = feito
    c._enquadrar()
    usados = len(E.dados(g)["pontos"])
    texto = f"Terreno com {usados} ponto(s), {_n(E.dados(g)['area_m2'], 1)} m²"
    if usados < len({(round(p[0], 3), round(p[1], 3)) for p in pontos}):
        texto += f" (de {len(pontos)}; os demais foram resumidos)"
    if any(desloca):
        texto += f". A origem do projeto ficou em X {_n(desloca[0], 0)} e Y {_n(desloca[1], 0)}"
    c.janela.viewport.flash_status(texto, 10000)
    return g


def de_arquivo(c, caminho=None):
    if caminho is None:
        caminho, _ = QFileDialog.getOpenFileName(c.janela, "Pontos do levantamento", "", "Pontos X, Y e cota (*.csv *.txt *.xyz *.pts);;Todos os arquivos (*)")
        if not caminho:
            return None
    try:
        pontos = TE.ler_pontos(caminho)
    except (ValueError, OSError) as erro:
        c._avisar(f"Não foi possível ler {Path(caminho).name}: {erro}")
        return None
    return _criar_terreno(c, pontos, Path(caminho).name)


def da_selecao(c):
    """Terreno pelas curvas de nível ou pontos cotados de um desenho importado ou vinculado."""
    pontos = TE.pontos_da_selecao(c.cena)
    if len(pontos) < 3:
        c._avisar("Selecione as curvas de nível do levantamento: linhas soltas, ou o desenho importado ou vinculado inteiro. "
                  "As linhas precisam estar cada uma na sua altura.")
        return None
    return _criar_terreno(c, pontos, "curvas selecionadas")


def corte_e_aterro(c):
    c.lista("Terreno: corte e aterro")


def divisa(c):
    """Havendo terreno, a linha fica logo acima do ponto mais alto, para não sumir dentro dele."""
    topos = [max(E.N.relevo_de(d)["alturas"]) + E._matriz(g).column(3).z() for g, d in TE.terrenos(c.cena)]
    piso = E.pavimento(c.cena)["cota"]
    _ligar(c, "divisa", elevacao=round(max(max(topos) + 0.05 - piso, 0.0), 2) if topos else 0.0)


def _objeto(c, peca):
    _nome, larg, prof, alt = E.O.PECAS[peca][4][0]
    return lambda: _ligar(c, "objeto", peca=peca, largura=larg, profundidade=prof, altura=alt)


def grupos(c):
    B = _AUXILIARES
    return [
        ("Massa", [
            ("Massa reta", "Massa\nreta", "massa", lambda: massa(c)),
            ("Outras formas de massa", "Outras\nformas", "massa_torcida", [
                ("Massa afunilada", lambda: massa(c, 0.5)), ("Massa em ponta (pirâmide)", lambda: massa(c, 0.0)),
                ("Massa torcida", lambda: massa(c, 1.0, 45.0)), ("Morph (volume livre)", lambda: _ligar(c, "morph"))]),
            ("Mostrar ou esconder as massas", "Mostrar\nmassas", "olho", lambda: mostrar_massas(c)),
            ("Índices do lote (taxa de ocupação e coeficiente)", "Índices\ndo lote", "indices", lambda: indices(c)),
            ("Quadro das massas", "Quadro", "lista", lambda: c.lista("Massas"))]),
        ("Criar a partir da massa", [
            ("Lajes em cada andar da massa", "Lajes", "laje", lambda: da_massa(c, ("lajes",))),
            ("Paredes em cada andar da massa", "Paredes", "parede", lambda: da_massa(c, ("paredes",))),
            ("Fachada de vidro em cada andar da massa", "Fachada", "cortina", lambda: da_massa(c, ("fachada",))),
            ("Cobertura plana no topo da massa", "Cobertura", "telhado", lambda: da_massa(c, ("cobertura",))),
            ("Prédio completo: lajes, paredes e cobertura", "Prédio\ncompleto", "predio",
             lambda: da_massa(c, ("lajes", "paredes", "cobertura")))]),
        ("Terreno", [
            ("Terreno por pontos (clicando)", "Por\npontos", "malha", lambda: _ligar(c, "malha", metodo="por pontos")),
            ("Terreno de arquivo de pontos (CSV, TXT, XYZ)…", "De\narquivo", "terreno_arquivo", lambda: de_arquivo(c)),
            ("Terreno pelas curvas de nível selecionadas…", "Pelas\ncurvas", "terreno_curvas", lambda: da_selecao(c)),
            ("Curvas de nível no terreno…", "Curvas\nde nível", "curvas", lambda: curvas(c)),
            ("Cotas das curvas de nível (dois cliques na planta)", "Cotar as\ncurvas", "cota_curva", lambda: _cotar_curvas(c)),
            ("Terreno livre (malha para esculpir)", "Terreno\nlivre", "subregiao", [
                (n, B + n) for n in ("Terreno do zero", "Terreno a partir de curvas de nível", "Terreno a partir de pontos",
                                     "Definir altura", "Deformar terreno", "Estampar plataforma", "Projetar no terreno",
                                     "Adicionar detalhe", "Inverter aresta")])]),
        ("Platôs", [
            ("Platô com talude (corte e aterro)", "Platô", "plato", [
                ("Platô retangular…", lambda: plato(c)), ("Platô com contorno livre…", lambda: plato(c, "platô poligonal")),
                ("Platô sob o que está selecionado…", lambda: plato_da_selecao(c))]),
            ("Mudar ou tirar um platô…", "Editar\nplatô", "editar_plato", lambda: editar_platos(c)),
            ("Volumes de corte e aterro", "Corte e\naterro", "corte_aterro", lambda: corte_e_aterro(c))]),
        ("Implantação", [
            ("Linha de divisa do lote", "Divisa", "divisa", lambda: divisa(c)),
            ("Subregião do terreno (grama, água, asfalto…)", "Subregião", "subregiao", [
                (m.capitalize(), lambda m=m: _ligar(c, "subregiao", camada=m)) for m in ("grama", "água", "areia", "brita", "asfalto", "concreto")]),
            ("Vagas de estacionamento", "Vagas", "estacionamento", lambda: _ligar(c, "estacionamento")),
            ("Vegetação e carro", "Entorno", "arvore", [(p.capitalize(), _objeto(c, p)) for p in ("árvore", "arbusto", "carro")])])]
