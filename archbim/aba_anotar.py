# SPDX-License-Identifier: GPL-3.0-or-later
"""Menu e aba «Documentação»: a ferramenta de anotar por cliques, as etiquetas em lote e os quadros."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QVector3D as V

from tools.base import Tool, ToolContext

from . import anotacao as AN
from . import anotacao_desenho as AD
from . import chamadas_cota
from . import elementos as E
from .ferramentas import PONTOS

#: conjuntos de «Etiquetar todos»
CONJUNTOS = {"portas e janelas": ("porta", "janela", "janela_canto"), "ambientes": ("ambiente",), "luminárias": ("luminaria",),
             "paredes": ("parede",), "pilares e vigas": ("pilar", "viga"), "lajes": ("laje",)}


def plano_da_vista(c):
    """(base, profundidade) do plano onde a vista aberta recebe anotações."""
    camera, cena = c.janela.viewport.camera, c.cena
    if camera.perspective or c.barra_vistas.currentIndex() < 0:
        raise ValueError("abra uma planta, uma elevação ou um corte (pelo navegador) antes de anotar")
    base = AN.base_da_camera(camera)
    frente, corte = V(*base[2]), cena.active_section()
    if corte is not None and abs(V.dotProduct(corte.normal, frente)) > 0.99:
        return base, V.dotProduct(corte.point, frente) + 0.01                # logo atrás do plano de corte
    caixas = [AN._caixa(g) for g, _d in E.todos(cena) if g.mesh.vertices]
    quinas = [V(x, y, z) for lo, hi in caixas for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
    return base, min((V.dotProduct(q, frente) for q in quinas), default=0.0) - 0.05


def camada(c):
    return AN.PREFIXO + c.barra_vistas.tabText(c.barra_vistas.currentIndex())


def estilo(c, especie):
    """O que foi mudado em «Estilo das anotações» e vale para a espécie."""
    p, padrao = c.parametros["anotacao"], E.TIPOS["anotacao"][3]
    return {k: p[k] for k in AD.campos(especie) if k != "texto" and p.get(k) != padrao[k]} | (
        {"cor": p["cor"]} if p.get("cor") else {})


class Anotar(Tool):
    uses_snap = True

    def __init__(self, casca, especie):
        self.casca, self.especie = casca, especie
        self.rotulo, _icone, self.cliques, self.dica, self.pede = AD.ESPECIES[especie]
        self.name = self.rotulo
        self.pontos, self.cursor, self.alvo, self.plano = [], None, None, None

    def on_activate(self, viewport):
        try:
            self.plano = plano_da_vista(self.casca)
        except ValueError as erro:
            viewport.flash_status(f"{self.rotulo}: {erro}", 8000)
            return
        viewport.flash_status(f"{self.rotulo}: {self.dica}", 10000)

    def on_deactivate(self, viewport):
        self._limpar()

    def on_cancel(self, viewport):
        self._limpar()
        viewport.update()

    def _limpar(self):
        self.pontos, self.cursor, self.alvo = [], None, None

    @property
    def start_point(self):
        return self.pontos[-1] if self.pontos else None

    def drag_plane(self, viewport):
        if self.plano is None:
            return None
        (_d, _c, frente), prof = self.plano
        return V(*frente) * prof, V(*frente) * -1

    def _ponto(self, ctx):
        p = AN.no_plano(V(ctx.world), V(*self.plano[0][2]), self.plano[1])
        kind = ctx.snap.kind if ctx.snap is not None else "none"
        if self.pontos and kind not in PONTOS and (self.casca.orto or ctx.modifiers & Qt.ShiftModifier):
            a, d, c = self.pontos[-1], V(*self.plano[0][0]), V(*self.plano[0][1])       # ortogonal no papel
            u, v = V.dotProduct(p - a, d), V.dotProduct(p - a, c)
            p = a + (d * u if abs(u) >= abs(v) else c * v)
        return p

    def _pronta(self, viewport):
        """O plano da vista de agora: trocar de aba com a ferramenta ligada não anota na vista errada."""
        try:
            plano = plano_da_vista(self.casca)
        except ValueError as erro:
            viewport.flash_status(f"{self.rotulo}: {erro}", 6000)
            self._limpar()
            return False
        if plano != self.plano:
            self._limpar()
        self.plano = plano
        return True

    def on_hover(self, ctx: ToolContext):
        if self.plano is not None:
            self.cursor = self._ponto(ctx)

    def on_click(self, ctx: ToolContext):
        vp = ctx.viewport
        if not self._pronta(vp):
            return
        p = self._ponto(ctx)
        if self.pontos and (p - self.pontos[-1]).length() < 1e-4 and self.especie not in (*AN.COM_ALVO, "chamada", "coordenada"):
            return
        if self.especie in AN.COM_ALVO and not self.pontos:
            achado = AN.elemento_sob(vp.scene, p, self.plano[0][2])
            if achado is None:
                vp.flash_status("Etiqueta: clique sobre um elemento do ArchBIM", 5000)
                return
            self.alvo = achado[1]["id"]
        self.pontos.append(p)
        if self.cliques and len(self.pontos) == self.cliques:
            self.terminar(vp)
        vp.update()

    def on_double_click(self, ctx: ToolContext):
        self.terminar(ctx.viewport) if not self.cliques else self.on_click(ctx)

    def on_key(self, viewport, key, modifiers):
        if key in (Qt.Key_Return, Qt.Key_Enter) and not self.cliques and self.pontos:
            self.terminar(viewport)
            return True
        return False

    def terminar(self, viewport):
        dados = dict(ancoras=[p.toTuple() for p in self.pontos], base=self.plano[0], escala=self.casca.escala_da_vista(),
                     camada=camada(self.casca), **estilo(self.casca, self.especie))
        if self.alvo:
            dados["alvo"] = self.alvo
        self._limpar()
        if self.pede or self.especie == "inclinacao":       # a janela abre depois que o clique termina
            QTimer.singleShot(0, lambda: self._com_texto(viewport, dados))
        else:
            self.criar(viewport, dados)

    def _com_texto(self, viewport, dados):
        if self.especie == "inclinacao":
            try:                                            # só pergunta se o modelo não responde
                provisorio = E.dados(AN.novo_grupo(viewport.scene, self.especie, **dados))
            except ValueError as erro:
                viewport.flash_status(f"{self.rotulo}: {erro}", 6000)
                return
            if provisorio.get("texto_calculado"):
                self.criar(viewport, dados)
                return
        r = self.casca._perguntar(self.rotulo, [("texto", "Texto ( | quebra a linha)",
                                                 {"seta": "SOBE", "inclinacao": "i = 2 %"}.get(self.especie, ""))])
        if r and r["texto"].strip():
            self.criar(viewport, {**dados, "texto": r["texto"].strip()})

    def criar(self, viewport, dados):
        try:
            novo = AN.novo_grupo(viewport.scene, self.especie, **dados)
            if self.especie == "cota_curva" and not E.dados(novo)["cruzamentos"]:
                raise ValueError("a linha não cruzou nenhuma curva: na planta, passe por um terreno com curvas abaixo da altura de corte")
            AN.inserir(viewport.scene, viewport.history, [novo])
        except ValueError as erro:
            viewport.flash_status(f"{self.rotulo}: {erro}", 6000)
            return
        self.casca._mostrar_cotas_da_aba()
        viewport.update()

    def rubber_band_lines(self):
        if not self.pontos or self.cursor is None:
            return []
        pts = [*self.pontos, self.cursor]
        if self.especie in ("nuvem", "detalhe"):
            a, b = pts[0], pts[-1]
            d = V(*self.plano[0][0])
            q = a + d * V.dotProduct(b - a, d)
            r = a + (b - q)
            return [(a, q), (q, b), (b, r), (r, a)]
        if self.especie in ("angular", "arco"):
            return [(pts[0], p) for p in pts[1:]]
        linhas = list(zip(pts, pts[1:]))
        return linhas + ([(pts[-1], pts[0])] if self.especie in ("regiao", "mascara") and len(pts) > 2 else [])


# ---- comandos ------------------------------------------------------------------
def anotar(c, especie):
    c.cena.selection.clear()
    c.janela.viewport.set_active_tool(Anotar(c, especie))
    c.janela.viewport.setFocus()
    c.atualizar()


def _feito(c, texto):
    c._mostrar_cotas_da_aba()
    c.janela.viewport.flash_status(texto, 6000)
    c.janela.viewport.update()


def etiquetar_todos(c, quais=None):
    if quais is None:
        r = c._perguntar("Etiquetar todos", [("quais", "Elementos", list(CONJUNTOS))])
        if r is None:
            return 0
        quais = r["quais"]
    try:
        base, prof = plano_da_vista(c)
        novas = AN.etiquetar_todos(c.cena, c.historia, CONJUNTOS[quais], prof, base, c.escala_da_vista(), camada(c))
    except ValueError as erro:
        c._avisar(str(erro).capitalize() + ".")
        return 0
    _feito(c, f"{len(novas)} etiquetas criadas")
    return len(novas)


def numerar(c):
    from . import documentacao as DOC
    alvo = {g for g in c.cena.selection if E.dados(g)}
    r = c._perguntar("Numerar por regra", [
        ("quais", "Elementos", list(DOC.NUMERAVEIS)), ("prefixo", "Prefixo (ex.: P, J, A-)", ""), ("inicio", "Começar em", 1),
        ("algarismos", "Algarismos", 2), ("ordem", "Ordem na planta", list(DOC.ORDENS)), ("contagem", "Contagem", list(DOC.CONTAGENS)),
        *([("so", "Só os selecionados", True)] if alvo else [])])
    if r is None:
        return
    r["so"] = alvo if r.pop("so", False) else None
    try:
        n = DOC.numerar(c.cena, c.historia, **r)
    except ValueError as erro:
        c._avisar(str(erro).capitalize() + ".")
        return
    _feito(c, f"{n} {r['quais']} numerados")


def cores_dos_ambientes(c):
    r = c._perguntar("Cores dos ambientes", [("por", "Uma cor para cada", [*AN.ESQUEMAS, "nenhum (voltar ao verde)"])])
    if r is None:
        return
    try:
        n = AN.colorir_ambientes(c.cena, c.historia, r["por"] if r["por"] in AN.ESQUEMAS else "")
    except ValueError as erro:
        c._avisar(str(erro).capitalize() + ".")
        return
    _feito(c, f"{n} cores aplicadas. Para a legenda: Documentação, Cores e legenda" if n else "Ambientes de volta à cor de sempre")


def simbolos_das_luminarias(c):
    try:
        base, prof = plano_da_vista(c)
        if abs(base[2][2]) < 0.9:
            raise ValueError("abra a planta do pavimento ou a planta de forro")
        AN.simbolos_das_luminarias(c.cena, c.historia, prof, base, c.escala_da_vista(), camada(c))
    except ValueError as erro:
        c._avisar(str(erro).capitalize() + ".")
        return
    _feito(c, "Símbolos das luminárias criados nesta vista (também saem na prancha)")


def atualizar(c):
    try:
        n = AN.atualizar(c.cena, c.historia)
    except ValueError as erro:
        c._avisar(str(erro).capitalize() + ".")
        return
    _feito(c, f"{n} anotações atualizadas com os dados do modelo" if n else "As anotações já estão em dia com o modelo")


def substituir(c):
    r = c._perguntar("Localizar e substituir texto", [("de", "Localizar", ""), ("para", "Substituir por", "")])
    if r is None:
        return
    try:
        n = AN.substituir(c.cena, c.historia, r["de"], r["para"])
    except ValueError as erro:
        c._avisar(str(erro).capitalize() + ".")
        return
    _feito(c, f"{n} textos mudados")


def mudar_caixa(c):
    so = [x for x in c.cena.selection if (E.dados(x) or {}).get("tipo") == "anotacao" or x in c.cena.text_labels]
    r = c._perguntar("Maiúsculas e minúsculas: " + (f"{len(so)} texto(s) selecionado(s)" if so else "todos os textos do projeto"),
                     [("caixa", "Passar para", list(AN.CAIXAS))])
    if r is not None:
        _feito(c, f"{AN.mudar_caixa(c.cena, c.historia, r['caixa'], so or None)} textos mudados")


def mudar_estilo(c):
    """Altura do texto, traço e cor das próximas anotações."""
    p = c.parametros["anotacao"]

    def lista(chave):
        return sorted(E.ESCOLHAS[chave], key=lambda v: v != p[chave])
    r = c._perguntar("Estilo das próximas anotações", [
        ("altura_texto", "Altura do texto (mm na prancha)", float(p["altura_texto"])),
        ("espessura_linha", "Espessura da linha (mm)", float(p["espessura_linha"])),
        ("tipo_linha", "Linha de detalhe e contorno", lista("tipo_linha")), ("hachura", "Hachura", lista("hachura")),
        ("moldura_texto", "Moldura do texto", lista("moldura_texto")), ("ponta", "Ponta da chamada", lista("ponta")),
        ("medida", "Espessura da manta de isolamento (m)", float(p["medida"])), ("cor", "Cor (#rrggbb; vazio = padrão)", p["cor"])])
    if r is None:
        return
    if min(r["altura_texto"], r["espessura_linha"], r["medida"]) <= 0:
        c._avisar("As medidas precisam ser maiores que zero.")
        return
    p.update(r)


def grupos(c):
    def um(especie, curto):
        rotulo, icone, *_ = AD.ESPECIES[especie]
        return rotulo, curto, icone, lambda: anotar(c, especie)

    def varios(*especies):
        return [(AD.ESPECIES[e][0], lambda e=e: anotar(c, e)) for e in especies]
    from . import documentacao as DOC
    return [
        ("Cotas", [
            ("Cota linear", "Linear", "cota", "Ferramentas/Dimensão"),
            ("Cotas automáticas (planta, elevação ou corte)…", "Auto-\nmáticas", "cotas_auto", c.cotas_automaticas),
            ("Cotar paredes automaticamente", "Paredes", "parede", c.cotar_paredes),
            ("Cotas de ângulo, raio, diâmetro e arco", "Ângulo\ne raio", "angulo", varios("angular", "raio", "diametro", "arco")),
            ("Linhas de chamada das cotas…", "Linhas de\nchamada", "chamada", lambda: chamadas_cota.abrir(c)),
            um("nivel", "Nível"), ("Coordenada e inclinação", "Ponto", "coordenada", varios("coordenada", "inclinacao"))]),
        ("Texto", [um("texto", "Texto"), um("chamada", "Chamada"),
                   ("Localizar e substituir texto…", "Localizar", "localizar", lambda: substituir(c)),
                   ("Maiúsculas e minúsculas…", "Maiúsculas", "texto", lambda: mudar_caixa(c))]),
        ("Etiquetas", [um("etiqueta", "Etiqueta"), um("etiqueta_material", "Etiqueta de\nmaterial"), ("Etiquetar todos…", "Etiquetar\ntodos", "etiquetas", lambda: etiquetar_todos(c)),
                       ("Atualizar etiquetas, níveis e símbolos", "Atualizar", "girar", lambda: atualizar(c)),
                       ("Numerar por regra…", "Numerar", "numerar", lambda: numerar(c))]),
        ("Ambientes", [("Cores dos ambientes…", "Cores", "cores_ambientes", lambda: cores_dos_ambientes(c)),
                       um("legenda", "Legenda\nde cores")]),
        ("Detalhe", [um("linha", "Linha"),
                     ("Regiões: hachura e máscara", "Região", "hachura", varios("regiao", "mascara")),
                     ("Isolamento e linha de quebra", "Manta e\nquebra", "isolamento", varios("isolamento", "quebra", "quebra_canto", "prego")),
                     um("detalhe", "Detalhe"), um("nuvem", "Nuvem")]),
        ("Símbolos", [
            ("Símbolos", "Símbolos", "norte", [*varios("titulo", "norte", "grafica", "eixo", "seta"),
                                               (AD.ESPECIES["luminaria"][0], lambda: simbolos_das_luminarias(c))]),
            ("Estilo das anotações…", "Estilo", "parametros", lambda: mudar_estilo(c))]),
        ("Quadros e revisões", [
            ("Listas (quadros)", "Listas", "lista", [(n, lambda n=n: c.lista(n)) for n in DOC.LISTAS]),
            ("Orçamento e cronograma…", "Orçamento", "orcamento", lambda: c.orcamento()),
            ("Cronograma em gráfico de Gantt…", "Cronograma\n(Gantt)", "gantt", c.cronograma),
            ("Modelos de vista…", "Modelos\nde vista", "planta", c.modelos_de_vista),
            ("Revisões…", "Revisões", "revisoes", c.revisoes),
            ("Publicar o projeto…", "Publicar", "exportar", c.publicar)])]
