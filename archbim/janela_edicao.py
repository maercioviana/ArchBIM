# SPDX-License-Identifier: GPL-3.0-or-later
"""Janela flutuante de edição dos itens da coluna Projeto: todos os parâmetros, por assunto, com um desenho
que mostra o que cada medida é. O campo mudado fica marcado até aplicar.
"""
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QGroupBox, QHBoxLayout,
                               QLabel, QLineEdit, QListWidget, QPushButton, QScrollArea, QStackedWidget, QVBoxLayout, QWidget)

from . import cotas
from . import elementos as E
from .formulario import NOMES, ROTULOS, campo, campo_cota, campo_de_busca, campos_de, extras_de, filtrar
from .icones import icone
from .painel_propriedades import GRUPOS, PERSONALIZADO, grupo_de, item_igual, itens_do_tipo

MUDADO = "background: #fff3b0;"
_TRACO, _COTA, _REF = QColor("#37474f"), QColor("#1565c0"), QColor("#c62828")


def _m(v):
    return "do pavimento" if v is None else f"{v:.2f} m"


class Desenho(QWidget):
    """O esquema do elemento com as medidas atuais (as do formulário, enquanto se edita)."""

    def __init__(self, tipo, ler):
        super().__init__()
        self.tipo, self.ler = tipo, ler
        self.setMinimumHeight(210)

    def paintEvent(self, _evento):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("#fafafa"))
        v = self.ler()
        desenhar = getattr(self, "_" + self.tipo, None)
        if desenhar is None:
            p.drawPixmap(int(self.width() / 2 - 32), 20, icone(self.tipo, 64).pixmap(64, 64))
            p.setPen(_TRACO)
            linhas = [f"{ROTULOS[k]}: {_m(x)}" for k, x in v.items()
                      if isinstance(x, (int, float)) and not isinstance(x, bool) and k in ROTULOS][:4]
            p.drawText(QRectF(0, 92, self.width(), 80), Qt.AlignHCenter, "\n".join(linhas))
        else:
            desenhar(p, v)
        p.end()

    # ---- ajudantes --------------------------------------------------------
    @staticmethod
    def _cota(p, a, b, texto, lado=12):
        """Linha de cota de ``a`` a ``b`` com o texto, afastada ``lado`` pixels."""
        dx, dy = b.x() - a.x(), b.y() - a.y()
        comp = (dx * dx + dy * dy) ** 0.5 or 1
        n = QPointF(-dy / comp * lado, dx / comp * lado)
        p.setPen(QPen(_COTA, 1))
        p.drawLine(a + n, b + n)
        for q in (a, b):
            p.drawLine(q + n * 0.6, q + n * 1.3)
        meio = (a + b) / 2 + n * 1.4
        if abs(dx) < 1:                                    # cota vertical: o texto começa ao lado da linha
            esq = n.x() > 0
            p.drawText(QRectF(meio.x() - (0 if esq else 150), meio.y() - 9, 150, 18),
                       (Qt.AlignLeft if esq else Qt.AlignRight) | Qt.AlignVCenter, texto)
        else:
            meio = (a + b) / 2 + n * 2.1
            p.drawText(QRectF(meio.x() - 75, meio.y() - 9, 150, 18), Qt.AlignCenter, texto)

    @staticmethod
    def _caixa(p, r, cor="#d7ccc8"):
        p.setPen(QPen(_TRACO, 1.5))
        p.setBrush(QColor(cor))
        p.drawRect(r)
        p.setBrush(Qt.NoBrush)

    def _titulo(self, p, texto):
        p.setPen(_TRACO)
        f = QFont(p.font())
        f.setBold(True)
        p.setFont(f)
        p.drawText(QRectF(6, 4, self.width() - 12, 16), Qt.AlignLeft, texto)
        f.setBold(False)
        p.setFont(f)

    # ---- um esquema por tipo ---------------------------------------------
    def _parede(self, p, v):
        self._titulo(p, "Corte da parede e linha de referência")
        e, h = v.get("espessura") or 0.15, v.get("altura")
        x0, base = self.width() * 0.38, self.height() - 40
        larg, alto = 46, self.height() - 90
        r = QRectF(x0, base - alto, larg, alto)
        self._caixa(p, r)
        self._cota(p, r.bottomLeft(), r.bottomRight(), f"espessura {e:.2f} m", 14)
        self._cota(p, r.bottomRight(), r.topRight(), f"altura {_m(h)}", 14)
        if v.get("elevacao"):
            p.drawText(QRectF(x0 - 120, base - 4, 116, 18), Qt.AlignRight, f"elevação {v['elevacao']:.2f} m")
        ref = v.get("referencia", "eixo")
        x = {"face esquerda": r.left(), "face direita": r.right()}.get(ref, r.center().x())
        p.setPen(QPen(_REF, 2, Qt.DashLine))
        p.drawLine(QPointF(x, r.top() - 8), QPointF(x, base + 6))
        p.drawText(QRectF(x - 90, r.top() - 26, 180, 16), Qt.AlignCenter,
                   "referência " + NOMES["referencia"].get(ref, ref))
        p.setPen(_TRACO)
        p.drawText(QRectF(r.left() - 74, r.center().y(), 64, 16), Qt.AlignRight, "externa")
        p.drawText(QRectF(r.right() + 22, r.top(), 70, 16), Qt.AlignLeft, "interna")

    def _laje(self, p, v):
        self._titulo(p, "Corte da laje")
        e = v.get("espessura") or 0.12
        r = QRectF(30, self.height() * 0.45, self.width() - 110, 28)
        self._caixa(p, r, "#cfd8dc")
        self._cota(p, r.topRight(), r.bottomRight(), f"espessura {e:.2f} m", 16)
        p.setPen(QPen(_REF, 2, Qt.DashLine))
        y = {"base": r.bottom(), "núcleo do topo": r.top() + 6, "núcleo da base": r.bottom() - 6}.get(v.get("plano"), r.top())
        p.drawLine(QPointF(14, y), QPointF(r.right() + 4, y))
        p.drawText(QRectF(14, y - 20, 300, 16), Qt.AlignLeft,
                   f"plano {v.get('plano', 'topo')}, nível {v.get('nivel') or 0:+.2f} m")

    def _pilar(self, p, v):
        self._titulo(p, f"Pilar em planta (seção {v.get('secao', 'retangular')}), altura {_m(v.get('altura'))}")
        b, d = v.get("largura") or 0.2, v.get("profundidade") or 0.3
        k = (self.height() - 70) / max(b, d, 0.1)
        r = QRectF(self.width() / 2 - b * k / 2, 40, b * k, d * k)
        self._caixa(p, r, "#cfd8dc")
        self._cota(p, r.bottomLeft(), r.bottomRight(), f"largura {b:.2f} m", 14)
        self._cota(p, r.bottomRight(), r.topRight(), f"profundidade {d:.2f} m", 14)
        lx, ly = E.G.ENCAIXES[v.get("encaixe") or "centro"]
        q = QPointF(r.center().x() + lx * r.width() / 2, r.center().y() - ly * r.height() / 2)
        p.setPen(QPen(_REF, 2))
        p.drawLine(q - QPointF(6, 6), q + QPointF(6, 6))
        p.drawLine(q - QPointF(6, -6), q + QPointF(6, -6))

    def _viga(self, p, v):
        self._titulo(p, f"Seção da viga; topo {_m(v.get('topo'))}")
        b, d = v.get("largura") or 0.15, v.get("profundidade") or 0.4
        k = (self.height() - 70) / max(b, d, 0.1)
        r = QRectF(self.width() / 2 - b * k / 2, 40, b * k, d * k)
        self._caixa(p, r, "#cfd8dc")
        self._cota(p, r.bottomLeft(), r.bottomRight(), f"largura {b:.2f} m", 14)
        self._cota(p, r.bottomRight(), r.topRight(), f"profundidade {d:.2f} m", 14)


# organização das configurações de porta e janela nos programas BIM: um painel de posição com a vista prévia,
# um de configurações com páginas em árvore (setas para passar) e um de identidade
POSICAO_VAO = ("largura", "altura", "peitoril", "cota_base", "cota_topo")
PAGINAS_VAO = {
    "porta": (("Porta e abertura", "Marco e folha", ("batente", "espessura_folha")),
              ("Vão na parede", "Recuo da folha", ("recuo_folha",)),
              ("Acessórios", "Soleira", ("soleira",)),
              ("Porta e abertura", "Tipo de folha", ("folhas", "visor", "bandeira", "puxador")),
              ("Porta e abertura", "Tipo e ângulo de abertura", ("abertura", "sentido", "graus")),
              ("Acessórios", "Guarnição", ("guarnicao", "guarnicao_lado")),
              ("Materiais", "Materiais", ("mat_folha", "mat_batente", "mat_vidro", "mat_ferragem", "mat_pedra"))),
    "janela": (("Janela e abertura", "Caixilho e folhas", ("batente", "folhas", "travessas")),
               ("Janela e abertura", "Tipo e ângulo de abertura", ("esquadria", "sentido", "graus")),
               ("Vão na parede", "Recuo do caixilho", ("recuo_folha",)),
               ("Acessórios", "Peitoril e pingadeira", ("pingadeira",)),
               ("Acessórios", "Guarnição", ("guarnicao", "guarnicao_lado")),
               ("Materiais", "Materiais", ("mat_batente", "mat_vidro", "mat_pedra")))}


class VistasVao(QWidget):
    """Planta, vista de frente e corte da porta ou janela, com as medidas atuais e as linhas de abertura."""

    def __init__(self, tipo, ler):
        super().__init__()
        self.tipo, self.ler = tipo, ler
        self.setMinimumHeight(220)

    def paintEvent(self, _evento):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("#fafafa"))
        v = {**E.TIPOS[self.tipo][3], **{k: x for k, x in self.ler().items() if x is not None}}
        larg = self.width() / 3
        for i, (titulo, fn) in enumerate((("Planta", self._planta), ("Vista de frente", self._frente),
                                          ("Corte", self._corte))):
            r = QRectF(i * larg + 6, 22, larg - 12, self.height() - 30)
            p.setPen(QPen(QColor("#cfd8dc"), 1))
            p.drawRect(r)
            p.setPen(_TRACO)
            p.drawText(QRectF(r.left(), 4, r.width(), 16), Qt.AlignHCenter, titulo)
            p.save()
            p.setClipRect(r)
            fn(p, r.adjusted(8, 8, -8, -8), v)
            p.restore()
        p.end()

    @staticmethod
    def _modelo(v):
        return v.get("abertura") or v.get("esquadria") or ""

    def _planta(self, p, r, v):
        w, folhas, modelo = v["largura"], max(1, int(v.get("folhas") or 1)), self._modelo(v)
        k = r.width() / (w + 0.8)
        esp = max(0.15 * k, 8)
        y0, x0 = r.top() + r.height() * (0.62 if self.tipo == "porta" else 0.45), r.center().x() - w * k / 2
        x1 = x0 + w * k
        p.setPen(QPen(_TRACO, 1.2))
        p.setBrush(QColor("#d7ccc8"))
        p.drawRect(QRectF(r.left(), y0, x0 - r.left(), esp))
        p.drawRect(QRectF(x1, y0, r.right() - x1, esp))
        p.setBrush(Qt.NoBrush)
        q = max((v.get("batente") or 0.04) * k, 2)
        p.drawRect(QRectF(x0, y0, q, esp))
        p.drawRect(QRectF(x1 - q, y0, q, esp))
        parede_y = y0
        y0 += esp * self._fundo(v) if self.tipo == "porta" else 0      # a folha recuada abre de dentro da parede
        vao = (x1 - x0 - 2 * q) / folhas
        direita = v.get("sentido") == "direita"
        p.setPen(QPen(_REF, 1.4))
        for i in range(folhas):
            a, b = x0 + q + i * vao, x0 + q + (i + 1) * vao
            if modelo in ("de correr",):
                y = y0 + esp * (0.35 if i % 2 else 0.65)
                p.drawLine(QPointF(a, y), QPointF(b + (vao * 0.15 if i % 2 == 0 and i + 1 < folhas else 0), y))
                seta = 1 if (i % 2 == 0) != direita else -1
                m = QPointF((a + b) / 2, y0 - 6)
                p.drawLine(m - QPointF(8 * seta, 0), m + QPointF(8 * seta, 0))
                p.drawLine(m + QPointF(8 * seta, 0), m + QPointF(4 * seta, -3))
            elif modelo in ("de abrir", "maxim-ar"):
                na_direita = direita if folhas == 1 else i >= folhas / 2
                eixo, livre = (b, a) if na_direita else (a, b)
                raio = abs(livre - eixo)
                p.drawLine(QPointF(eixo, y0), QPointF(eixo, y0 - raio))
                ret = QRectF(eixo - raio, y0 - raio, 2 * raio, 2 * raio)
                p.setPen(QPen(_REF, 1, Qt.DashLine))
                p.drawArc(ret, (0 if not na_direita else 90) * 16, 90 * 16)
                p.setPen(QPen(_REF, 1.4))
            elif modelo == "fixa":
                p.drawLine(QPointF(a, y0 + esp / 2), QPointF(b, y0 + esp / 2))
        if modelo == "vão livre":
            p.setPen(QPen(_TRACO, 1, Qt.DashLine))
            p.drawLine(QPointF(x0, parede_y), QPointF(x1, parede_y))
            p.drawLine(QPointF(x0, parede_y + esp), QPointF(x1, parede_y + esp))
        Desenho._cota(p, QPointF(x0, parede_y + esp), QPointF(x1, parede_y + esp), f"{w:.2f}", 12)

    def _frente(self, p, r, v):
        w, h, pe = v["largura"], v["altura"], v.get("peitoril") or 0.0
        folhas, modelo = max(1, int(v.get("folhas") or 1)), self._modelo(v)
        k = min(r.width() / (w + 0.9), r.height() / (h + pe + 0.3))
        chao = r.bottom() - 4
        x0 = r.center().x() - w * k / 2
        caixa = QRectF(x0, chao - (pe + h) * k, w * k, h * k)
        p.setPen(QPen(_TRACO, 1))
        p.drawLine(QPointF(r.left(), chao), QPointF(r.right(), chao))
        g = (v.get("guarnicao") or 0) * k
        if g:
            p.setPen(QPen(_TRACO, 0.8, Qt.DotLine))
            p.drawRect(caixa.adjusted(-g, -g, g, 0 if self.tipo == "porta" else g))
        Desenho._caixa(p, caixa, "#d7b98e" if self.tipo == "porta" else "#bbdefb")
        q = max((v.get("batente") or 0.04) * k, 2)
        dentro = caixa.adjusted(q, q, -q, 0 if self.tipo == "porta" else -q)
        ban = (v.get("bandeira") or 0) * k
        if ban:
            p.setBrush(QColor("#bbdefb"))
            p.drawRect(QRectF(dentro.left(), dentro.top(), dentro.width(), ban))
            p.setBrush(Qt.NoBrush)
            dentro.setTop(dentro.top() + ban + q)
        vao = dentro.width() / folhas
        direita = v.get("sentido") == "direita"
        for i in range(folhas):
            f = QRectF(dentro.left() + i * vao, dentro.top(), vao, dentro.height())
            p.setPen(QPen(_TRACO, 1))
            p.drawRect(f)
            if v.get("visor") and self.tipo == "porta":
                p.setBrush(QColor("#bbdefb"))
                p.drawRect(f.adjusted(f.width() * 0.3, f.height() * 0.1, -f.width() * 0.3, -f.height() * 0.55))
                p.setBrush(Qt.NoBrush)
            for t in range(int(v.get("travessas") or 0)):
                y = f.top() + f.height() * (t + 1) / (int(v["travessas"]) + 1)
                p.drawLine(QPointF(f.left(), y), QPointF(f.right(), y))
            na_direita = direita if folhas == 1 else i >= folhas / 2
            p.setPen(QPen(_REF, 1, Qt.DashLine))
            if modelo == "de abrir":                   # linhas de abertura: o bico aponta para a dobradiça
                bico = QPointF(f.right() if na_direita else f.left(), f.center().y())
                livre = f.left() if na_direita else f.right()
                p.drawLine(QPointF(livre, f.top()), bico)
                p.drawLine(QPointF(livre, f.bottom()), bico)
            elif modelo == "maxim-ar":
                p.drawLine(QPointF(f.left(), f.bottom()), QPointF(f.center().x(), f.top()))
                p.drawLine(QPointF(f.right(), f.bottom()), QPointF(f.center().x(), f.top()))
            elif modelo == "de correr":
                s = 1 if (i % 2 == 0) != direita else -1
                m = f.center()
                p.drawLine(m - QPointF(10 * s, 0), m + QPointF(10 * s, 0))
                p.drawLine(m + QPointF(10 * s, 0), m + QPointF(5 * s, -4))
            if v.get("puxador") and self.tipo == "porta" and modelo != "vão livre":
                p.setPen(QPen(_TRACO, 2))
                px = f.left() + 5 if na_direita else f.right() - 5
                p.drawLine(QPointF(px, chao - 1.0 * k), QPointF(px, chao - 1.12 * k))
        Desenho._cota(p, caixa.topLeft(), caixa.topRight(), f"{w:.2f}", -10)
        Desenho._cota(p, caixa.bottomRight(), caixa.topRight(), f"{h:.2f}", 8)
        if pe:
            Desenho._cota(p, QPointF(caixa.left(), chao), caixa.bottomLeft(), f"{pe:.2f}", 8)

    def _corte(self, p, r, v):
        h, pe = v["altura"], v.get("peitoril") or 0.0
        k = r.height() / (h + pe + 0.5)
        chao, esp = r.bottom() - 4, max(0.15 * k, 36)            # a parede sai larga para caberem as peças
        x0 = r.center().x() - esp / 2
        topo_vao, base_vao = chao - (pe + h) * k, chao - pe * k
        p.setPen(QPen(_TRACO, 1.2))
        p.setBrush(QColor("#d7ccc8"))
        p.drawRect(QRectF(x0, r.top(), esp, topo_vao - r.top()))         # verga
        if pe:
            p.drawRect(QRectF(x0, base_vao, esp, chao - base_vao))       # peitoril
        p.setBrush(Qt.NoBrush)
        p.drawLine(QPointF(r.left(), chao), QPointF(r.right(), chao))
        q = max((v.get("batente") or 0.04) * k, 2)
        p.setBrush(QColor("#a1887f"))
        p.drawRect(QRectF(x0, topo_vao, esp, q))                          # marco
        if self.tipo == "janela":
            p.drawRect(QRectF(x0, base_vao - q, esp, q))
        p.setBrush(Qt.NoBrush)
        ef = max((v.get("espessura_folha") or 0.03) * k, 2)
        p.setPen(QPen(_REF, 1.4))
        xf = x0 + esp * self._fundo(v) - (ef if self.tipo == "porta" else 0)
        p.drawLine(QPointF(xf, topo_vao + q), QPointF(xf, base_vao - (q if pe else 0)))
        if self.tipo == "porta":
            p.drawRect(QRectF(xf, topo_vao + q, ef, base_vao - topo_vao - q))
        g = (v.get("guarnicao") or 0) * k
        if g:
            p.setPen(QPen(_TRACO, 1))
            lados = {"frente": (x0 - 3,), "verso": (x0 + esp,)}.get(v.get("guarnicao_lado"), (x0 - 3, x0 + esp))
            for x in lados:
                p.drawRect(QRectF(x, topo_vao - g, 3, g + q))
        sol = (v.get("soleira") or 0) * k
        if sol and self.tipo == "porta":
            p.setBrush(QColor("#9e9e9e"))
            p.drawRect(QRectF(x0 - sol, chao - 4, esp + 2 * sol, 4))
            p.setBrush(Qt.NoBrush)
        pin = (v.get("pingadeira") or 0) * k
        if pin and pe:
            p.setBrush(QColor("#9e9e9e"))
            p.drawRect(QRectF(x0 - pin - 3, base_vao, esp + pin + 3, 4))
            p.setBrush(Qt.NoBrush)
        p.setPen(_TRACO)
        p.drawText(QRectF(r.left(), chao - 18, x0 - r.left(), 14), Qt.AlignLeft, "frente")
        p.drawText(QRectF(x0 + esp + 4, chao - 18, 50, 14), Qt.AlignLeft, "verso")

    def _fundo(self, v):
        """Onde fica a folha na espessura da parede (0 = face da frente, 1 = de trás), numa parede de 15 cm."""
        r = v.get("recuo_folha")
        if r is None:
            return 0.5
        return min(max(r / 0.15, 0.0), 1.0)


def _por(w, valor):
    """Põe ``valor`` no campo, do tipo que ele for."""
    if isinstance(w, QComboBox):
        i = w.findData(valor)
        w.setCurrentIndex(i if i >= 0 else w.findText(str(valor)))
    elif isinstance(w, QCheckBox):
        w.setChecked(bool(valor))
    elif isinstance(w, QLineEdit):
        w.setText(str(valor))
    elif hasattr(w, "setValue"):
        w.setValue(w.minimum() if valor is None else valor)        # o mínimo mostra «no meio», «do pavimento»


class JanelaEdicao(QDialog):
    """Flutua sobre o programa sem roubar o foco; Aplicar muda só os selecionados."""

    def __init__(self, casca):
        super().__init__(casca.janela, Qt.Tool)
        self.casca = casca
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setObjectName("janela_edicao")
        self.resize(560, 640)
        self.leitores, self.iniciais, self.widgets, self.chave = {}, {}, {}, None
        self.v = QVBoxLayout(self)
        self.corpo = QWidget()
        self.v.addWidget(self.corpo)
        botoes = QDialogButtonBox()
        botoes.addButton("Aplicar", QDialogButtonBox.AcceptRole)
        botoes.addButton("Fechar", QDialogButtonBox.RejectRole)
        botoes.accepted.connect(self.aplicar)
        botoes.rejected.connect(self.hide)
        self.v.addWidget(botoes)

    def mostrar(self, grupos):
        """Monta para ``grupos`` (todos do mesmo tipo); refaz quando a seleção ou os dados deles mudam."""
        chave = tuple(sorted((E.dados(g)["id"], repr(E.dados(g)), repr(cotas.cotas(g))) for g in grupos))
        d = E.dados(grupos[0])
        if chave == self.chave and self.isVisible():
            return
        self.chave, tipo = chave, d["tipo"]
        nome = E.TIPOS[tipo][0]
        self.setWindowTitle(f"Editar: {nome}" if len(grupos) == 1 else f"Editar: {len(grupos)} × {nome} (vale para todos)")
        novo = QWidget()
        lay = QVBoxLayout(novo)
        lay.setContentsMargins(0, 0, 0, 0)
        self.leitores, self.iniciais, self.widgets = {}, {}, {}
        vao = tipo in E.VAOS
        if vao:                                            # porta e janela: tipo da biblioteca, vistas e páginas
            itens = itens_do_tipo(tipo)
            self.tipo_lib = QComboBox()
            self.tipo_lib.addItem(PERSONALIZADO)
            self.tipo_lib.addItems(sorted(itens))
            self.tipo_lib.setCurrentText(item_igual(tipo, d, itens))
            self.tipo_lib.textActivated.connect(lambda n, it=itens: self._do_tipo(it.get(n), tipo))
            linha = QHBoxLayout()
            linha.addWidget(QLabel("Modelo da biblioteca:"))
            linha.addWidget(self.tipo_lib, 1)
            lay.addLayout(linha)
            self.desenho = VistasVao(tipo, self.valores)
        else:
            self.desenho = Desenho(tipo, self.valores)
            lay.addWidget(self.desenho)
            if tipo in ("parede", "laje"):
                montar = QPushButton("Editar montagem… (camadas, contorno, saliências e frisos)", autoDefault=False)
                montar.clicked.connect(lambda _=False: self.casca.editar_montagem())
                lay.addWidget(montar)
        aviso = QLabel("Os campos mudados ficam em amarelo até Aplicar.")
        aviso.setStyleSheet("color: #666;")
        lay.addWidget(aviso)
        busca = campo_de_busca(self._procurar)
        lay.addWidget(busca)
        pagina = QWidget()
        coluna = QVBoxLayout(pagina)
        caixas = {}
        medidas = extras_de(d) if len(grupos) == 1 and tipo in ("parede", "viga") else {}
        for chave_, padrao in {**medidas, **campos_de(tipo, d)}.items():
            if chave_ == "fechada":
                continue
            w, ler, sinal = campo(chave_, padrao, medidas.get(chave_, d.get(chave_, padrao)), tipo)
            grupo = grupo_de(chave_)
            if grupo not in caixas:
                caixa = QGroupBox(grupo, pagina)
                caixas[grupo] = (caixa, QFormLayout(caixa))
            caixas[grupo][1].addRow(ROTULOS.get(chave_, chave_) + ":", w)
            self.widgets[chave_] = w
            self.leitores[chave_], self.iniciais[chave_] = ler, ler()
            sinal.connect(lambda *_, k=chave_: self._mudou(k))
        for chave_, valor in zip(("cota_base", "cota_topo"), cotas.cotas(grupos[0])):
            w, ler, sinal = campo_cota(valor)
            if "Restrições" not in caixas:
                caixa = QGroupBox("Restrições", pagina)
                caixas["Restrições"] = (caixa, QFormLayout(caixa))
            caixas["Restrições"][1].addRow(ROTULOS[chave_] + ":", w)
            self.widgets[chave_], self.leitores[chave_], self.iniciais[chave_] = w, ler, ler()
            sinal.connect(lambda *_, k=chave_: self._mudou(k))
        self.caixas = caixas
        if vao:
            lay.addLayout(self._paineis_vao(tipo, self.desenho), 1)
        else:
            for g in GRUPOS:
                if g in caixas:
                    coluna.addWidget(caixas[g][0])
            coluna.addStretch(1)
            rolagem = QScrollArea()
            rolagem.setWidgetResizable(True)
            rolagem.setWidget(pagina)
            lay.addWidget(rolagem, 1)
        self.v.replaceWidget(self.corpo, novo)
        self.corpo.deleteLater()
        self.corpo = novo
        if not self.isVisible():
            self.show()

    @staticmethod
    def _painel(titulo, corpo, aberto=True):
        """Painel com título em barra que abre e fecha com um clique."""
        from PySide6.QtWidgets import QToolButton
        caixa = QWidget()
        v = QVBoxLayout(caixa)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(2)
        barra = QToolButton(text=titulo.upper(), checkable=True, checked=aberto)
        barra.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        barra.setArrowType(Qt.DownArrow if aberto else Qt.RightArrow)
        barra.setStyleSheet("QToolButton{border:none;background:#e3e6e8;font-weight:bold;padding:3px;text-align:left}")
        barra.setSizePolicy(barra.sizePolicy().horizontalPolicy().Expanding, barra.sizePolicy().verticalPolicy())
        corpo.setVisible(aberto)
        barra.toggled.connect(lambda sim: (corpo.setVisible(sim), barra.setArrowType(Qt.DownArrow if sim else Qt.RightArrow)))
        v.addWidget(barra)
        v.addWidget(corpo)
        return caixa

    def _paineis_vao(self, tipo, previa):
        """Posição (com a prévia), configurações em páginas e identidade, como nos programas BIM."""
        from PySide6.QtWidgets import QToolButton
        coluna = QVBoxLayout()
        pos = QWidget()
        h = QHBoxLayout(pos)
        form = QFormLayout()
        for k in POSICAO_VAO:
            if k in self.widgets:
                form.addRow(ROTULOS.get(k, k) + ":", self.widgets[k])
        h.addLayout(form)
        h.addWidget(previa, 1)
        coluna.addWidget(self._painel("Prévia e posição", pos))
        conf = QWidget()
        cv = QVBoxLayout(conf)
        nav = QHBoxLayout()
        voltar, avancar = QToolButton(arrowType=Qt.LeftArrow), QToolButton(arrowType=Qt.RightArrow)
        self.paginas, pilha = QComboBox(), QStackedWidget()
        self.pilha = pilha
        for grupo, nome, chaves in PAGINAS_VAO[tipo]:
            pag = QWidget()
            f = QFormLayout(pag)
            for k in chaves:
                if k in self.widgets:
                    f.addRow(ROTULOS.get(k, k) + ":", self.widgets[k])
            self.paginas.addItem(f"{grupo} › {nome}")
            pilha.addWidget(pag)
        self.paginas.currentIndexChanged.connect(pilha.setCurrentIndex)
        n = self.paginas.count()
        voltar.clicked.connect(lambda: self.paginas.setCurrentIndex((self.paginas.currentIndex() - 1) % n))
        avancar.clicked.connect(lambda: self.paginas.setCurrentIndex((self.paginas.currentIndex() + 1) % n))
        for w in (voltar, avancar):
            nav.addWidget(w)
        nav.addWidget(self.paginas, 1)
        cv.addLayout(nav)
        cv.addWidget(pilha)
        coluna.addWidget(self._painel(f"Configurações da {E.TIPOS[tipo][0].lower()}", conf))
        usados = set(POSICAO_VAO) | {k for *_x, ks in PAGINAS_VAO[tipo] for k in ks}
        ident = QWidget()
        fi = QFormLayout(ident)
        for k in self.widgets:
            if k not in usados:
                fi.addRow(ROTULOS.get(k, k) + ":", self.widgets[k])
        coluna.addWidget(self._painel("Identidade e propriedades", ident, aberto=False))
        coluna.addStretch(1)
        return coluna

    def _procurar(self, texto):
        """Só os parâmetros com o texto; nas portas e janelas, abre a página do primeiro achado."""
        if E.dados(self.casca.selecionado)["tipo"] not in E.VAOS:
            for caixa, form in self.caixas.values():
                caixa.setVisible(bool(filtrar(form, texto)))
            return
        achou = None
        for i in range(self.pilha.count()):
            if filtrar(self.pilha.widget(i).layout(), texto) and achou is None:
                achou = i
        if texto and achou is not None:
            self.paginas.setCurrentIndex(achou)

    def _do_tipo(self, params, tipo):
        """Modelo da biblioteca escolhido: os campos recebem as medidas dele (vale ao Aplicar)."""
        if params is None:
            return
        for k, x in {**E.TIPOS[tipo][3], **params}.items():
            if k in self.widgets and k not in ("nome", "camada", "reforma", "cor"):
                _por(self.widgets[k], x)

    def valores(self):
        return {k: f() for k, f in self.leitores.items()}

    def _mudou(self, chave):
        self.widgets[chave].setStyleSheet(MUDADO if self.leitores[chave]() != self.iniciais[chave] else "")
        self.desenho.update()

    def mudancas(self):
        return {k: f() for k, f in self.leitores.items() if f() != self.iniciais[k] and f() is not None}

    def aplicar(self):
        mudancas = self.mudancas()
        if mudancas:
            QTimer.singleShot(0, lambda: self._editar(cotas.passos(mudancas)))

    def _editar(self, passos):
        with E.um_passo(self.casca.historia):
            for p in passos:
                self.casca._editar_selecionados(p)
