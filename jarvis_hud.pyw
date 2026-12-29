# Jarvis - tela nova (HUD) feita com PySide6: brilho neon, bordas lisas e transparencia de verdade.
# - Arraste com o botao esquerdo para mudar de lugar
# - Clique duplo: pausa / volta a ouvir
# - Botao direito: menu (pausar, trocar entre rosto, circulo e imagem, fechar)
# - Modo "imagem": coloque a sua foto/imagem preferida como avatar.png na pasta do Jarvis
#   (ou indique outro arquivo em "imagem" no config.json) e ela aparece como holograma.
# A versao antiga (Tkinter) continua no jarvis_tela.pyw, caso precise.
import os
import sys
import math
import queue
import random
import datetime

from PySide6.QtCore import Qt, QTimer, QPointF, QRectF
from PySide6.QtGui import (QColor, QPainter, QPen, QBrush, QFont, QRadialGradient,
                           QPainterPath, QFontMetrics, QGuiApplication, QAction, QPixmap)
from PySide6.QtWidgets import QApplication, QWidget, QMenu

from cerebro_voz import CONFIG, NOME, CORES, eventos, pausado, fechando, avisar, iniciar, nivel

LARG, ALT = 320, 380        # tamanho da janela
CX, CY = LARG / 2, 140      # centro do circulo
RAIO = 112                  # raio do anel externo
PASTA = os.path.dirname(os.path.abspath(__file__))
VISUAIS = ["interface", "imagem", "rosto", "circulo"]
NOMES_VISUAL = {"interface": "interface", "rosto": "rosto", "circulo": "círculo", "imagem": "imagem (foto)"}
VERSAO = "30/12 - programas, musica, agenda e e-mail"
NOMES_ESTADO = {
    "iniciando": "INICIANDO", "ouvindo": "OUVINDO", "entendendo": "ENTENDENDO",
    "pensando": "PENSANDO", "falando": "FALANDO", "pausado": "PAUSADO", "erro": "ATENÇÃO",
}


def misturar(c1, c2, t):
    return QColor(int(c1.red() + (c2.red() - c1.red()) * t),
                  int(c1.green() + (c2.green() - c1.green()) * t),
                  int(c1.blue() + (c2.blue() - c1.blue()) * t))


def com_alfa(cor, alfa):
    c = QColor(cor)
    c.setAlpha(max(0, min(255, int(alfa))))
    return c


class Hud(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Jarvis")
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(LARG, ALT)
        tela = QGuiApplication.primaryScreen().availableGeometry()
        self.move(tela.right() - LARG - 10, tela.bottom() - ALT - 10)

        self.estado = "iniciando"
        self.cor = QColor(CORES["iniciando"])
        self.t = 0.0
        self.angulo = 0.0
        self.energia = 0.0                 # 0 a 1, suavizado: faz o circulo pulsar
        self.legenda = "Iniciando..."
        self.letras = 0.0                  # efeito de digitacao
        self.arraste = None
        self.ondas = [random.uniform(0, math.tau) for _ in range(6)]
        self.visual = CONFIG.get("visual", "rosto")   # "rosto", "circulo" ou "imagem" (config.json)
        self.imagem = self.carregar_imagem()
        self.boca = 0.0                    # abertura da boca da imagem (0 a 1)
        self.sobrancelha = 0.0             # 0 = normal, 1 = levantadas
        self.alvo_sobrancelha = 0.0
        self.proxima_enfase = 1.0          # quando levantar as sobrancelhas de novo ao falar
        self.aceno = 0.0                   # pequeno aceno de cabeca nas enfases
        if self.visual == "imagem" and self.imagem is None:
            self.visual = "rosto"
            self.legenda = "Imagem não encontrada: salve sua imagem como avatar.png (ou .jpg) na pasta do Jarvis."
        if self.visual not in VISUAIS:
            self.visual = "rosto"
        self.olho_aberto = 1.0             # 1 = aberto, 0 = fechado (piscar)
        self.proxima_piscada = 2.0
        self.olhar = QPointF(0, 0)         # para onde as pupilas olham
        self.alvo_olhar = QPointF(0, 0)
        self.proximo_olhar = 1.5

        self.fonte_legenda = QFont("Segoe UI", 9)
        self.fonte_estado = QFont("Segoe UI", 7, QFont.Bold)
        self.fonte_estado.setLetterSpacing(QFont.AbsoluteSpacing, 2)
        self.fonte_j = QFont("Segoe UI", 22, QFont.Bold)

        self.animacao = QTimer(self, timeout=self.passo)
        self.animacao.start(16)            # ~60 quadros por segundo
        self.leitor = QTimer(self, timeout=self.ler_eventos)
        self.leitor.start(50)

    # ------------------------------------------------------------ logica
    def ler_eventos(self):
        try:
            while True:
                nome, texto = eventos.get_nowait()
                if nome == "fechar":
                    self.fechar()
                    return
                self.estado = nome
                if texto and texto != self.legenda:
                    novo = texto if len(texto) < 220 else texto[:217] + "..."
                    if not novo.startswith(self.legenda):   # frase continuando: nao redigita do zero
                        self.letras = 0.0
                    self.legenda = novo
        except queue.Empty:
            pass

    def passo(self):
        self.t += 0.016
        alvo_cor = QColor(CORES.get(self.estado, "#00b4ff"))
        self.cor = misturar(self.cor, alvo_cor, 0.08)          # troca de cor suave

        velocidade = {"pensando": 2.6, "entendendo": 1.6, "falando": 1.0}.get(self.estado, 0.45)
        self.angulo = (self.angulo + velocidade) % 360

        if nivel.get("falando"):           # voz do Jarvis: onda animada
            alvo = 0.35 + 0.45 * abs(math.sin(self.t * 7.3) * math.sin(self.t * 2.1 + 1))
        elif self.estado == "ouvindo":     # sua voz: volume real do microfone
            alvo = nivel.get("mic", 0.0)
            nivel["mic"] = nivel.get("mic", 0.0) * 0.92
        elif self.estado == "pensando":
            alvo = 0.15 + 0.1 * math.sin(self.t * 4)
        else:
            alvo = 0.0
        self.energia += (alvo - self.energia) * 0.18

        # rosto: piscar e olhar ao redor de vez em quando
        if self.t >= self.proxima_piscada:
            fase = (self.t - self.proxima_piscada) / 0.16
            self.olho_aberto = abs(1 - 2 * min(fase, 1.0))
            if fase >= 1:
                self.olho_aberto = 1.0
                self.proxima_piscada = self.t + random.uniform(2.5, 6.0)
        if self.t >= self.proximo_olhar:
            if self.estado == "pensando":        # pensando: olha para cima, de lado
                self.alvo_olhar = QPointF(random.choice([-3.5, 3.5]), -3)
            else:
                self.alvo_olhar = QPointF(random.uniform(-3.5, 3.5), random.uniform(-1.5, 1.5))
            self.proximo_olhar = self.t + random.uniform(1.0, 3.5)
        self.olhar += (self.alvo_olhar - self.olhar) * 0.12

        # boca da imagem: abre e fecha em "silabas" enquanto o Jarvis fala
        if nivel.get("falando"):
            silaba = abs(math.sin(self.t * 9.1) * math.sin(self.t * 3.3 + 0.5)) ** 0.7
            alvo_boca = 0.15 + 0.85 * silaba if random.random() > 0.04 else 0.0
        else:
            alvo_boca = 0.0
        self.boca += (alvo_boca - self.boca) * 0.35

        # expressoes: sobrancelhas sobem nas enfases da fala e quando pensa; acena com a cabeca
        if self.t >= self.proxima_enfase:
            if nivel.get("falando"):
                self.alvo_sobrancelha = random.choice([0.0, 0.6, 1.0, 1.0])
                if random.random() < 0.5:
                    self.aceno = 1.0
                self.proxima_enfase = self.t + random.uniform(0.6, 2.0)
            else:
                self.alvo_sobrancelha = 0.0
                self.proxima_enfase = self.t + 0.5
        if self.estado == "pensando":
            self.alvo_sobrancelha = 0.8
        elif self.estado == "ouvindo" and nivel.get("mic", 0.0) > 0.25:   # ouvindo voce: fica atento
            self.alvo_sobrancelha = 0.6
        self.sobrancelha += (self.alvo_sobrancelha - self.sobrancelha) * 0.12
        self.aceno *= 0.93

        if self.letras < len(self.legenda):
            self.letras = min(len(self.legenda), self.letras + 1.6)
        self.update()

    # ------------------------------------------------------------ desenho
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        cor = self.cor
        centro = QPointF(CX, CY)
        e = self.energia

        if self.visual == "interface":
            self.desenhar_interface(p, cor, centro, e)
        elif self.visual == "rosto":
            self.desenhar_rosto(p, cor, e)
        elif self.visual == "imagem" and self.imagem is not None:
            self.desenhar_imagem(p, cor, centro, e)
        else:
            self.desenhar_circulo(p, cor, centro, e)

        # estado + relogio
        p.setFont(self.fonte_estado)
        p.setPen(com_alfa(cor, 230))
        texto = f"{NOMES_ESTADO.get(self.estado, '')}  ·  {datetime.datetime.now():%H:%M}"
        p.drawText(QRectF(0, CY + RAIO + 16, LARG, 14), Qt.AlignCenter, texto)

        # legenda com efeito de digitacao
        visivel = self.legenda[:int(self.letras)]
        if visivel:
            p.setFont(self.fonte_legenda)
            met = QFontMetrics(self.fonte_legenda)
            largura_texto = LARG - 36
            caixa_txt = met.boundingRect(0, 0, largura_texto, 200, Qt.TextWordWrap | Qt.AlignHCenter,
                                         self.legenda)
            altura = min(caixa_txt.height(), ALT - (CY + RAIO + 40) - 18)
            caixa = QRectF(10, CY + RAIO + 36, LARG - 20, altura + 16)
            p.setPen(QPen(com_alfa(cor, 120), 1))
            p.setBrush(QColor(6, 14, 24, 215))
            p.drawRoundedRect(caixa, 12, 12)
            p.setPen(QColor(230, 247, 255))
            p.drawText(caixa.adjusted(8, 8, -8, -8), Qt.TextWordWrap | Qt.AlignHCenter | Qt.AlignTop, visivel)
        p.end()

    def carregar_imagem(self):
        """Le a imagem do usuario (config.json "imagem", padrao avatar.png) ja recortada em quadrado."""
        nome = CONFIG.get("imagem") or "avatar.png"
        caminho = nome if os.path.isabs(nome) else os.path.join(PASTA, nome)
        if not os.path.isfile(caminho):                    # aceita avatar.jpg / .jpeg / .webp tambem
            base = os.path.splitext(caminho)[0]
            achados = [base + ext for ext in (".png", ".jpg", ".jpeg", ".webp", ".bmp") if os.path.isfile(base + ext)]
            if not achados:
                return None
            caminho = achados[0]
        foto = QPixmap(caminho)
        if foto.isNull():
            return None
        lado = int((RAIO - 16) * 2)
        foto = foto.scaled(lado, lado, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        x = (foto.width() - lado) // 2
        y = max(0, int((foto.height() - lado) * 0.2))      # prioriza a parte de cima (rosto)
        return foto.copy(x, y, lado, lado)

    def desenhar_imagem(self, p, cor, centro, e):
        """Imagem do usuario dentro do circulo, com brilho, linhas de holograma e pulso de voz."""
        t = self.t
        r = RAIO - 16
        falha = self.estado == "erro" and int(t * 6) % 7 == 0
        desvio = random.uniform(-4, 4) if falha else 0.0

        # brilho externo que pulsa com a voz
        brilho = QRadialGradient(centro, RAIO + 30)
        brilho.setColorAt(0.55, com_alfa(cor, 70 + 120 * e))
        brilho.setColorAt(1.0, com_alfa(cor, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(brilho)
        p.drawEllipse(centro, RAIO + 30, RAIO + 30)

        # a imagem, recortada em circulo
        p.save()
        recorte = QPainterPath()
        recorte.addEllipse(centro, r, r)
        p.setClipPath(recorte)
        p.fillPath(recorte, QColor(4, 10, 18))
        lado = self.imagem.width()
        # movimento da cabeca: respira parado, inclina e balanca ao falar, inclina pensando
        if nivel.get("falando"):
            angulo = 2.2 * math.sin(t * 1.1) + 1.0 * math.sin(t * 2.7)
            dy = 1.6 * math.sin(t * 2.3) + 2.5 * self.boca + 5 * self.aceno * math.sin(self.aceno * math.pi)
            dx = 1.5 * math.sin(t * 0.9)
        elif self.estado == "pensando":
            angulo, dx, dy = 4.0 + 0.8 * math.sin(t * 1.5), 2.0, -1.0
        elif self.estado == "ouvindo":                    # ouvindo: atento, acompanha a sua voz
            angulo = 1.5 * math.sin(t * 0.6) - 2.0 * e
            dx, dy = 1.0 * math.sin(t * 0.4), 1.2 * math.sin(t * 1.3) + 3.0 * e
        else:                                             # parado: respira e balanca devagar
            angulo, dx, dy = 1.5 * math.sin(t * 0.5), 0.8 * math.sin(t * 0.35), 1.5 * math.sin(t * 1.3)
        p.save()
        p.translate(centro.x() + dx, centro.y() + dy)
        p.rotate(angulo)
        p.scale(1.04, 1.04)                               # evita mostrar a borda ao inclinar
        p.translate(-centro.x(), -centro.y())
        topo_esq = QPointF(centro.x() - lado / 2 + desvio, centro.y() - lado / 2)
        p.drawPixmap(topo_esq, self.imagem)
        self.desenhar_olhos(p, topo_esq, lado)
        if self.boca > 0.02:
            self.desenhar_boca(p, topo_esq, lado)
        p.restore()
        p.fillPath(recorte, QColor(4, 10, 18, int(255 * max(0.0, 0.22 - 0.2 * e))))   # esmaece quando quieto
        # tom holografico da cor do estado
        p.setCompositionMode(QPainter.CompositionMode_Screen)
        tom = QRadialGradient(centro, r)
        tom.setColorAt(0.0, com_alfa(cor, 10))
        tom.setColorAt(1.0, com_alfa(cor, 85))
        p.fillPath(recorte, tom)
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        # linhas de varredura e uma faixa de luz que desce
        p.setPen(QPen(QColor(0, 0, 0, 40), 1))
        y = centro.y() - r
        while y < centro.y() + r:
            p.drawLine(QPointF(centro.x() - r, y), QPointF(centro.x() + r, y))
            y += 3
        faixa_y = centro.y() - r + ((t * 45) % (2 * r + 40)) - 20
        faixa = QRadialGradient(QPointF(centro.x(), faixa_y), r)
        faixa.setColorAt(0.0, com_alfa(cor, 70))
        faixa.setColorAt(0.12, com_alfa(cor, 0))
        p.fillRect(QRectF(centro.x() - r, faixa_y - 14, 2 * r, 28), faixa)
        p.restore()

        # anel em volta, com marcas girando
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(com_alfa(cor, 200), 2.2))
        p.drawEllipse(centro, r + 2, r + 2)
        p.setPen(QPen(com_alfa(cor, 150), 3, Qt.SolidLine, Qt.RoundCap))
        caixa = QRectF(centro.x() - RAIO, centro.y() - RAIO, 2 * RAIO, 2 * RAIO)
        for i in range(3):
            p.drawArc(caixa, int((self.angulo + i * 120) * 16), int(70 * 16))
        p.setPen(QPen(com_alfa(cor, 90), 1.2))
        for i in range(48):
            a = math.radians(i * 7.5 - self.angulo * 0.5)
            dentro = RAIO + 6
            fora = RAIO + (12 if i % 4 == 0 else 9) + 10 * e * abs(math.sin(t * 5 + i))
            p.drawLine(QPointF(centro.x() + math.cos(a) * dentro, centro.y() + math.sin(a) * dentro),
                       QPointF(centro.x() + math.cos(a) * fora, centro.y() + math.sin(a) * fora))

    def desenhar_olhos(self, p, topo_esq, lado):
        """Pisca os olhos e levanta as sobrancelhas da imagem.
        Posicao no config.json: "olhos": esquerdo [x, y], direito [x, y] e largura (0 a 1)."""
        conf = CONFIG.get("olhos") or {}
        largura = lado * float(conf.get("largura", 0.11))
        meia_alt = lado * 0.035
        fechado = 1.0 - self.olho_aberto
        subir = self.sobrancelha * lado * 0.022
        for chave, padrao in (("esquerdo", (0.37, 0.42)), ("direito", (0.63, 0.42))):
            x, y = conf.get(chave, padrao)
            ex, ey = topo_esq.x() + lado * float(x), topo_esq.y() + lado * float(y)
            if subir > 0.3:          # sobrancelha: a faixa acima do olho sobe (bordas suaves)
                for escala, parte in ((1.0, 0.35), (0.8, 0.65), (0.6, 1.0)):
                    faixa = QPainterPath()
                    faixa.addEllipse(QPointF(ex, ey - meia_alt * 2.0), largura * 0.85 * escala,
                                     meia_alt * 1.8 * escala)
                    p.save()
                    p.setClipPath(faixa, Qt.IntersectClip)
                    p.drawPixmap(QPointF(topo_esq.x(), topo_esq.y() - subir * parte), self.imagem)
                    p.restore()
            if fechado > 0.05:       # palpebra: a pele de cima desce sobre o olho
                olho = QPainterPath()
                olho.addEllipse(QPointF(ex, ey), largura * 0.6, meia_alt * 1.2)
                borda = ey - meia_alt * 1.2 + meia_alt * 2.4 * fechado
                cobre = QPainterPath()
                cobre.addRect(QRectF(ex - largura, ey - meia_alt * 1.3, largura * 2, borda - ey + meia_alt * 1.3))
                p.save()
                p.setClipPath(olho.intersected(cobre), Qt.IntersectClip)
                p.drawPixmap(QPointF(topo_esq.x(), topo_esq.y() + meia_alt * 1.3 * fechado), self.imagem)
                p.restore()
                p.save()
                p.setClipPath(olho, Qt.IntersectClip)
                sombra = QRadialGradient(QPointF(ex, ey), largura * 0.6)     # palpebra levemente sombreada
                sombra.setColorAt(0.0, QColor(40, 25, 15, int(70 * fechado)))
                sombra.setColorAt(1.0, QColor(40, 25, 15, int(110 * fechado)))
                p.fillPath(olho, sombra)
                p.setPen(QPen(QColor(25, 15, 10, int(170 * fechado)), max(1.0, lado * 0.008),
                              Qt.SolidLine, Qt.RoundCap))
                p.setBrush(Qt.NoBrush)
                p.drawLine(QPointF(ex - largura * 0.6, borda), QPointF(ex + largura * 0.6, borda))
                p.restore()

    def desenhar_boca(self, p, topo_esq, lado):
        """Mexe a boca da imagem: o queixo desce e aparece o escuro da boca aberta.
        A posicao da boca vem do config.json ("boca": x, y e largura, de 0 a 1 na imagem)."""
        conf = CONFIG.get("boca") or {}
        mx = topo_esq.x() + lado * float(conf.get("x", 0.5))
        my = topo_esq.y() + lado * float(conf.get("y", 0.68))
        largura = lado * float(conf.get("largura", 0.25))
        d = self.boca * lado * 0.045                      # quanto o queixo desce (em pixels)
        queixo_l = largura * 1.9                         # largura do queixo que se mexe
        queixo_a = lado * 0.2                            # altura do queixo

        # o escuro de dentro da boca
        interior = QRadialGradient(QPointF(mx, my + d * 0.5), largura * 0.5)
        interior.setColorAt(0.0, QColor(8, 3, 3, 245))
        interior.setColorAt(0.75, QColor(35, 14, 12, 225))
        interior.setColorAt(1.0, QColor(60, 30, 25, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(interior)
        p.drawEllipse(QPointF(mx, my + d * 0.5), largura * 0.5, d * 0.75 + 1)

        # o queixo (parte de baixo da imagem) deslocado para baixo
        queixo = QPainterPath()
        queixo.moveTo(mx - largura * 0.55, my + d)
        queixo.quadTo(QPointF(mx, my + d + d * 0.6), QPointF(mx + largura * 0.55, my + d))
        queixo.lineTo(mx + queixo_l / 2, my + d + queixo_a * 0.25)
        queixo.quadTo(QPointF(mx + queixo_l * 0.45, my + d + queixo_a),
                      QPointF(mx, my + d + queixo_a * 1.1))
        queixo.quadTo(QPointF(mx - queixo_l * 0.45, my + d + queixo_a),
                      QPointF(mx - queixo_l / 2, my + d + queixo_a * 0.25))
        queixo.closeSubpath()
        p.save()
        p.setClipPath(queixo, Qt.IntersectClip)
        p.drawPixmap(QPointF(topo_esq.x(), topo_esq.y() + d), self.imagem)
        p.restore()

    def desenhar_rosto(self, p, cor, e):
        """Rosto holografico: pisca, olha ao redor, mexe a boca ao falar."""
        t = self.t
        falando = nivel.get("falando", False)
        if self.estado == "erro" and int(t * 6) % 7 == 0:       # pequena falha de holograma
            p.translate(random.uniform(-3, 3), 0)
        y0 = CY + 2 * math.sin(t * 1.3)                          # flutua de leve
        x0 = CX

        def neon(caminho, largura=2.0, forca=1.0):
            p.setBrush(Qt.NoBrush)
            for extra, alfa in ((7, 35), (3.5, 80), (0, 240)):
                p.setPen(QPen(com_alfa(cor, alfa * forca), largura + extra, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.drawPath(caminho)

        def espelhado(pontos):
            """Monta um contorno simetrico a partir do lado direito (lista de curvas)."""
            c = QPainterPath(QPointF(x0, y0 + pontos[0][1]))
            for (c1x, c1y), (c2x, c2y), (px, py) in pontos[1:]:
                c.cubicTo(x0 + c1x, y0 + c1y, x0 + c2x, y0 + c2y, x0 + px, y0 + py)
            for (c1x, c1y), (c2x, c2y), (px, py) in reversed(list(zip(
                    [q[0] for q in pontos[1:]], [q[1] for q in pontos[1:]], [(0, pontos[0][1])] + [q[2] for q in pontos[1:-1]]))):
                c.cubicTo(x0 - c2x, y0 + c2y, x0 - c1x, y0 + c1y, x0 - px, y0 + py)
            return c

        # aura atras da cabeca
        aura = QRadialGradient(QPointF(x0, y0 - 5), 125)
        aura.setColorAt(0.35, com_alfa(cor, 60 + 80 * e))
        aura.setColorAt(1.0, com_alfa(cor, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(aura))
        p.drawEllipse(QPointF(x0, y0 - 5), 125, 125)

        # ombros e pescoco
        corpo = QPainterPath(QPointF(x0 - 118, y0 + 118))
        corpo.cubicTo(x0 - 100, y0 + 96, x0 - 60, y0 + 90, x0 - 30, y0 + 84)
        corpo.lineTo(x0 - 26, y0 + 58)
        corpo.moveTo(x0 + 26, y0 + 58)
        corpo.lineTo(x0 + 30, y0 + 84)
        corpo.cubicTo(x0 + 60, y0 + 90, x0 + 100, y0 + 96, x0 + 118, y0 + 118)
        neon(corpo, 1.6, 0.7)
        gola = QPainterPath(QPointF(x0 - 30, y0 + 84))
        gola.quadTo(x0, y0 + 104, x0 + 30, y0 + 84)
        neon(gola, 1.2, 0.5)

        # cabeca (preenchimento escuro translucido + contorno neon)
        cabeca = espelhado([
            (0, -92),
            ((40, -93), (63, -70), (63, -38)),     # testa -> tempora
            ((63, -8), (60, 20), (46, 46)),        # bochecha
            ((32, 66), (16, 76), (0, 77)),         # queixo
        ])
        preench = QRadialGradient(QPointF(x0, y0 - 20), 100)
        preench.setColorAt(0.0, QColor(16, 34, 52, 235))
        preench.setColorAt(1.0, QColor(4, 10, 18, 235))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(preench))
        p.drawPath(cabeca)

        # linhas de holograma dentro da cabeca + faixa de varredura descendo
        p.save()
        p.setClipPath(cabeca)
        p.setPen(QPen(com_alfa(cor, 28), 1))
        for i in range(-95, 80, 7):
            p.drawLine(QPointF(x0 - 70, y0 + i), QPointF(x0 + 70, y0 + i))
        for i in range(-60, 61, 15):                               # curvas de volume do rosto
            p.setPen(QPen(com_alfa(cor, 22), 1))
            p.drawArc(QRectF(x0 - abs(i) * 1.05 - 2, y0 - 92, 2 * abs(i) * 1.05 + 4, 170), 0, 360 * 16)
        varre = y0 - 95 + ((t * 70) % 190)
        faixa = QRadialGradient(QPointF(x0, varre), 70)
        faixa.setColorAt(0.0, com_alfa(cor, 70))
        faixa.setColorAt(1.0, com_alfa(cor, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(faixa))
        p.drawRect(QRectF(x0 - 70, varre - 3, 140, 6))
        p.restore()
        neon(cabeca, 2.2)

        # orelhas (acendem com o som do microfone)
        for lado in (-1, 1):
            orelha = QPainterPath(QPointF(x0 + lado * 62, y0 - 16))
            orelha.cubicTo(x0 + lado * 74, y0 - 20, x0 + lado * 74, y0 + 12, x0 + lado * 60, y0 + 16)
            neon(orelha, 1.6, 0.6 + (0.8 * e if self.estado == "ouvindo" else 0))
            if self.estado == "ouvindo" and e > 0.05:
                for k in range(1, 3):                              # ondas de som entrando
                    p.setPen(QPen(com_alfa(cor, 160 * e / k), 1.5))
                    r = 8 + k * 7
                    p.drawArc(QRectF(x0 + lado * 80 - r, y0 - r, 2 * r, 2 * r),
                              (90 if lado > 0 else -90) * 16 - 50 * 16, 100 * 16)

        # sobrancelhas (sobem quando pensa ou quando ha erro)
        sobe = {"pensando": 5, "entendendo": 3, "erro": -2}.get(self.estado, 0)
        for lado in (-1, 1):
            sb = QPainterPath(QPointF(x0 + lado * 12, y0 - 26 - sobe * (0.6 if lado < 0 else 1)))
            sb.quadTo(x0 + lado * 25, y0 - 34 - sobe, x0 + lado * 40, y0 - 27 - sobe * 0.5)
            neon(sb, 2.2, 0.9)

        # olhos: amendoa + iris brilhante + pupila; piscam e olham ao redor
        abre = self.olho_aberto * (1.0 + 0.15 * (e if self.estado == "ouvindo" else 0))
        for lado in (-1, 1):
            ex, ey = x0 + lado * 25, y0 - 8
            olho = QPainterPath(QPointF(ex - 14, ey))
            olho.cubicTo(ex - 8, ey - 9 * abre, ex + 8, ey - 9 * abre, ex + 14, ey)
            olho.cubicTo(ex + 8, ey + 7 * abre, ex - 8, ey + 7 * abre, ex - 14, ey)
            if abre > 0.15:
                p.save()
                p.setClipPath(olho)
                ix, iy = ex + self.olhar.x(), ey + self.olhar.y()
                iris = QRadialGradient(QPointF(ix, iy), 8)
                iris.setColorAt(0.0, misturar(cor, QColor("white"), 0.7))
                iris.setColorAt(0.55, cor)
                iris.setColorAt(1.0, com_alfa(cor, 60))
                p.setPen(Qt.NoPen)
                p.setBrush(QBrush(iris))
                p.drawEllipse(QPointF(ix, iy), 7, 7)
                p.setBrush(QColor(4, 10, 18))
                p.drawEllipse(QPointF(ix, iy), 2.6, 2.6)
                p.setBrush(QColor(255, 255, 255, 220))
                p.drawEllipse(QPointF(ix - 2, iy - 2), 1.3, 1.3)
                p.restore()
            neon(olho, 1.6)

        # nariz
        nariz = QPainterPath(QPointF(x0 - 2, y0 + 2))
        nariz.cubicTo(x0 - 4, y0 + 12, x0 - 9, y0 + 20, x0 - 6, y0 + 24)
        nariz.quadTo(x0, y0 + 27, x0 + 6, y0 + 24)
        neon(nariz, 1.3, 0.6)

        # boca: abre conforme a voz do Jarvis
        abertura = (3 + 11 * e) if falando else 0
        sorriso = 3 if self.estado in ("ouvindo", "iniciando") else (-1 if self.estado == "erro" else 1)
        my, mw = y0 + 42, 19 + (2 if falando else 0)
        boca = QPainterPath(QPointF(x0 - mw, my))
        boca.cubicTo(x0 - 8, my - 4 + sorriso * 0.3, x0 + 8, my - 4 + sorriso * 0.3, x0 + mw, my)
        if abertura > 0.5:
            boca.cubicTo(x0 + 8, my + abertura + sorriso, x0 - 8, my + abertura + sorriso, x0 - mw, my)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(2, 6, 12, 240))
            p.drawPath(boca)
        else:
            boca.moveTo(x0 - mw, my)
            boca.cubicTo(x0 - 8, my + sorriso + 2, x0 + 8, my + sorriso + 2, x0 + mw, my)
        neon(boca, 1.8)

        # pensando: pontinhos girando em volta da cabeca
        if self.estado in ("pensando", "entendendo"):
            for k in range(3):
                a = t * 3 + k * math.tau / 3
                pt = QPointF(x0 + 82 * math.cos(a), y0 - 10 + 30 * math.sin(a))
                p.setPen(Qt.NoPen)
                p.setBrush(com_alfa(cor, 220))
                p.drawEllipse(pt, 3, 3)
        p.resetTransform()

    def neon_arco(self, p, cor, raio, inicio, tamanho, largura, alfa=230):
        """Arco com brilho neon: traco largo e fraco por baixo, fino e forte por cima."""
        caixa = QRectF(-raio, -raio, 2 * raio, 2 * raio)
        p.setPen(QPen(com_alfa(cor, alfa * 0.22), largura + 5, Qt.SolidLine, Qt.FlatCap))
        p.drawArc(caixa, int(inicio * 16), int(tamanho * 16))
        p.setPen(QPen(com_alfa(cor, alfa), largura, Qt.SolidLine, Qt.FlatCap))
        p.drawArc(caixa, int(inicio * 16), int(tamanho * 16))

    def desenhar_interface(self, p, cor, centro, e):
        """Painel holografico: varios aneis segmentados girando em velocidades diferentes,
        linhas de circuito com nos, hexagonos flutuando e um nucleo que pulsa com a voz."""
        t, a = self.t, self.angulo
        R = RAIO + 10
        claro = misturar(cor, QColor(255, 255, 255), 0.35)

        # cabecalho
        p.setFont(self.fonte_estado)
        p.setPen(com_alfa(cor, 210))
        p.drawText(QRectF(0, 2, LARG, 12), Qt.AlignCenter, "J.A.R.V.I.S.  ·  INTERFACE PESSOAL")

        # fundo: brilho e disco escuro
        aura = QRadialGradient(centro, R + 14)
        aura.setColorAt(0.6, com_alfa(cor, 40 + 70 * e))
        aura.setColorAt(1.0, com_alfa(cor, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(aura)
        p.drawEllipse(centro, R + 14, R + 14)
        disco = QRadialGradient(centro, R)
        disco.setColorAt(0.0, QColor(10, 28, 44, 235))
        disco.setColorAt(1.0, QColor(4, 12, 22, 235))
        p.setBrush(disco)
        p.drawEllipse(centro, R, R)

        # hexagonos em volta
        p.setBrush(Qt.NoBrush)
        for i, (ang, dist, tam) in enumerate([(-62, 1.06, 9), (-118, 1.0, 7), (205, 1.04, 8), (160, 1.08, 6),
                                              (25, 1.05, 7), (-15, 1.1, 5)]):
            brilho = 60 + 50 * (0.5 + 0.5 * math.sin(t * 1.3 + i))
            hx = centro.x() + math.cos(math.radians(ang)) * R * dist
            hy = centro.y() + math.sin(math.radians(ang)) * R * dist
            hexa = QPainterPath()
            for k in range(7):
                ak = math.radians(60 * k + 30)
                ponto = QPointF(hx + math.cos(ak) * tam, hy + math.sin(ak) * tam)
                hexa.moveTo(ponto) if k == 0 else hexa.lineTo(ponto)
            p.setPen(QPen(com_alfa(cor, brilho), 1.3))
            p.drawPath(hexa)

        p.save()
        p.translate(centro)
        p.setBrush(Qt.NoBrush)

        # linhas de circuito saindo do centro, com dobras e nos
        for i, ang in enumerate([-80, -20, 35, 100, 150, 215, 260]):
            r1, r2 = R * 0.3, R * (0.98 if i % 2 else 0.86)
            rad = math.radians(ang)
            dobra = math.radians(ang + (8 if i % 3 else -8))
            p1 = QPointF(math.cos(rad) * r1, math.sin(rad) * r1)
            p2 = QPointF(math.cos(rad) * r2 * 0.7, math.sin(rad) * r2 * 0.7)
            p3 = QPointF(math.cos(dobra) * r2, math.sin(dobra) * r2)
            p.setPen(QPen(com_alfa(cor, 110), 1.2))
            p.drawPolyline([p1, p2, p3])
            pulso = (t * 0.6 + i * 0.37) % 1.0                 # luz correndo pela linha
            luz = p1 + (p2 - p1) * pulso
            p.setPen(Qt.NoPen)
            p.setBrush(com_alfa(claro, 200))
            p.drawEllipse(luz, 1.6, 1.6)
            p.setBrush(com_alfa(cor, 230))
            p.drawEllipse(p3, 2.4, 2.4)
            p.setBrush(Qt.NoBrush)

        # anel externo: fino + segmentos grossos
        p.setPen(QPen(com_alfa(cor, 150), 1))
        p.drawEllipse(QPointF(0, 0), R - 2, R - 2)
        for k, (ini, tam) in enumerate([(10, 70), (115, 40), (190, 95), (305, 35)]):
            self.neon_arco(p, cor, R - 7, ini + a * 0.3, tam, 3.5, 200 + 40 * e)

        # marcas finas (como regua)
        p.save()
        p.rotate(-a * 0.15)
        for i in range(120):
            longa = i % 10 == 0
            p.setPen(QPen(com_alfa(cor, 170 if longa else 70), 1.4 if longa else 0.8))
            p.drawLine(QPointF(0, -(R - 13)), QPointF(0, -(R - (20 if longa else 16))))
            p.rotate(3)
        p.restore()

        # aneis do meio: segmentos girando em sentidos opostos
        aneis = [  # raio, largura, segmentos (inicio, tamanho), velocidade
            (R * 0.80, 6, [(0, 50), (70, 25), (120, 80), (230, 60), (305, 30)], -0.5),
            (R * 0.71, 2, [(20, 120), (170, 40), (240, 90)], 0.9),
            (R * 0.62, 4, [(0, 30), (45, 30), (90, 30), (135, 30), (180, 30), (225, 30), (270, 30), (315, 30)], -1.3),
            (R * 0.50, 7, [(30, 100), (160, 50), (250, 80)], 0.4),
        ]
        for raio, largura, segmentos, vel in aneis:
            for ini, tam in segmentos:
                self.neon_arco(p, cor, raio, ini + a * vel, tam, largura, 150 + 100 * e)

        # anel pontilhado
        p.save()
        p.rotate(a * 0.7)
        p.setPen(Qt.NoPen)
        p.setBrush(com_alfa(claro, 170))
        for i in range(48):
            p.drawEllipse(QPointF(0, -R * 0.56), 1.1, 1.1)
            p.rotate(7.5)
        p.restore()

        # barras de voz em volta do nucleo
        p.save()
        for i in range(40):
            onda = abs(math.sin(t * 6 + i * 0.7) * math.sin(t * 2.3 + i * 0.3))
            altura = 2 + 14 * e * onda
            p.setPen(QPen(com_alfa(cor, 120 + 120 * e), 1.6, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(0, -R * 0.38), QPointF(0, -R * 0.38 - altura))
            p.rotate(9)
        p.restore()

        # nucleo
        p.setPen(QPen(com_alfa(cor, 160), 1))
        p.drawEllipse(QPointF(0, 0), R * 0.34, R * 0.34)
        nucleo_r = R * (0.2 + 0.04 * e + 0.01 * math.sin(t * 3))
        brilho = QRadialGradient(QPointF(0, 0), nucleo_r * 1.8)
        brilho.setColorAt(0.0, com_alfa(claro, 160 + 90 * e))
        brilho.setColorAt(0.4, com_alfa(cor, 90 + 80 * e))
        brilho.setColorAt(1.0, com_alfa(cor, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(brilho)
        p.drawEllipse(QPointF(0, 0), nucleo_r * 1.8, nucleo_r * 1.8)
        p.setBrush(Qt.NoBrush)
        for k, fator in enumerate([1.0, 0.72, 0.48]):
            self.neon_arco(p, claro, nucleo_r * fator, a * (2 - k) * (1 if k % 2 else -1), 300, 2, 230)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(235, 252, 255))
        p.drawEllipse(QPointF(0, 0), 3 + 3 * e, 3 + 3 * e)
        p.restore()

    def desenhar_circulo(self, p, cor, centro, e):
        # brilho externo (aura)
        aura = QRadialGradient(centro, RAIO + 30)
        aura.setColorAt(0.55, com_alfa(cor, 70 + 90 * e))
        aura.setColorAt(1.0, com_alfa(cor, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(aura))
        p.drawEllipse(centro, RAIO + 30, RAIO + 30)

        # disco escuro
        disco = QRadialGradient(centro, RAIO + 6)
        disco.setColorAt(0.0, QColor(14, 30, 46, 245))
        disco.setColorAt(1.0, QColor(4, 10, 18, 245))
        p.setBrush(QBrush(disco))
        p.drawEllipse(centro, RAIO + 6, RAIO + 6)

        # marcacoes em volta (como um relogio), girando devagar
        p.save()
        p.translate(centro)
        p.rotate(-self.angulo * 0.25)
        for i in range(72):
            longa = i % 6 == 0
            p.setPen(QPen(com_alfa(cor, 220 if longa else 90), 2 if longa else 1, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(0, -RAIO), QPointF(0, -RAIO + (9 if longa else 4)))
            p.rotate(5)
        p.restore()

        # aneis girando, com brilho neon (traco largo e fraco + traco fino e forte)
        aneis = [  # raio, largura, tamanho do arco, quantos arcos, velocidade
            (RAIO - 18, 3, 60, 3, 1.0),
            (RAIO - 30, 2, 100, 2, -1.5),
            (RAIO - 42, 4, 35, 4, 0.7),
        ]
        for r, larg, ext, qtd, vel in aneis:
            ret = QRectF(CX - r, CY - r, 2 * r, 2 * r)
            for k in range(qtd):
                ini = int((self.angulo * vel + k * 360 / qtd) * 16)
                for largura, alfa in ((larg + 7, 45), (larg + 3, 90), (larg, 255)):
                    p.setPen(QPen(com_alfa(cor, alfa), largura, Qt.SolidLine, Qt.RoundCap))
                    p.drawArc(ret, ini, int(ext * 16))

        # onda circular que reage a voz
        if e > 0.02:
            caminho = QPainterPath()
            base = RAIO - 58
            for i in range(121):
                a = math.tau * i / 120
                ond = sum(math.sin(a * (3 + j) + self.t * (2 + j) + self.ondas[j]) for j in range(4)) / 4
                r = base + 4 + ond * 14 * e
                ponto = QPointF(CX + r * math.cos(a), CY + r * math.sin(a))
                caminho.moveTo(ponto) if i == 0 else caminho.lineTo(ponto)
            p.setBrush(Qt.NoBrush)
            for largura, alfa in ((6, 50), (2, 230)):
                p.setPen(QPen(com_alfa(cor, alfa * min(1, e * 3)), largura))
                p.drawPath(caminho)

        # nucleo pulsando
        rn = 26 + 10 * e + 1.5 * math.sin(self.t * 2)
        brilho = QRadialGradient(centro, rn + 22)
        brilho.setColorAt(0.0, com_alfa(cor, 160))
        brilho.setColorAt(1.0, com_alfa(cor, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(brilho))
        p.drawEllipse(centro, rn + 22, rn + 22)
        nucleo = QRadialGradient(QPointF(CX - rn * 0.3, CY - rn * 0.3), rn * 1.4)
        nucleo.setColorAt(0.0, misturar(cor, QColor("white"), 0.55))
        nucleo.setColorAt(1.0, cor)
        p.setBrush(QBrush(nucleo))
        p.drawEllipse(centro, rn, rn)
        p.setPen(QPen(com_alfa(cor, 200), 1))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(centro, rn + 8, rn + 8)
        p.setPen(QColor(6, 17, 28))
        p.setFont(self.fonte_j)
        p.drawText(QRectF(CX - 30, CY - 30, 60, 60), Qt.AlignCenter, "J")

    # ------------------------------------------------------------ mouse
    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            self.arraste = ev.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, ev):
        if self.arraste is not None and ev.buttons() & Qt.LeftButton:
            self.move(ev.globalPosition().toPoint() - self.arraste)

    def mouseReleaseEvent(self, _):
        self.arraste = None

    def mouseDoubleClickEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            self.alternar_pausa()

    def contextMenuEvent(self, ev):
        menu = QMenu(self)
        menu.setStyleSheet("QMenu{background:#0b1420;color:#e6f7ff;border:1px solid #1f3a52;padding:4px}"
                           "QMenu::item{padding:6px 18px;border-radius:4px}"
                           "QMenu::item:selected{background:#123049}")
        pausar = QAction("Pausar / continuar", menu, triggered=self.alternar_pausa)
        menu.addAction(pausar)
        for v in VISUAIS:
            if v == self.visual:
                continue
            acao = QAction(f"Mostrar {NOMES_VISUAL[v]}", menu)
            acao.triggered.connect(lambda _=False, v=v: self.trocar_visual(v))
            menu.addAction(acao)
        versao = QAction(f"Versão: {VERSAO}", menu)
        versao.setEnabled(False)
        fechar = QAction("Fechar o Jarvis", menu, triggered=self.fechar)
        menu.addSeparator()
        menu.addAction(versao)
        menu.addAction(fechar)
        menu.exec(ev.globalPos())

    def trocar_visual(self, visual):
        if visual == "imagem":
            self.imagem = self.carregar_imagem()       # relê: o usuario pode ter trocado o arquivo
            if self.imagem is None:
                avisar(self.estado, "Salve sua imagem como avatar.png na pasta do Jarvis e tente de novo.")
                return
        self.visual = visual

    def alternar_pausa(self):
        if pausado.is_set():
            pausado.clear()
            avisar("ouvindo", f"Voltei, {NOME}.")
        else:
            pausado.set()
            avisar("pausado", "Pausado (clique duplo para voltar)")

    def fechar(self):
        fechando.set()
        QApplication.quit()
        os._exit(0)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    hud = Hud()
    hud.show()
    iniciar()
    sys.exit(app.exec())
