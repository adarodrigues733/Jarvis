# Jarvis - tela nova (HUD) feita com PySide6: brilho neon, bordas lisas e transparencia de verdade.
# - Arraste com o botao esquerdo para mudar de lugar
# - Clique duplo: pausa / volta a ouvir
# - Botao direito: menu (pausar, fechar)
# A versao antiga (Tkinter) continua no jarvis_tela.pyw, caso precise.
import os
import sys
import math
import queue
import random
import datetime

from PySide6.QtCore import Qt, QTimer, QPointF, QRectF
from PySide6.QtGui import (QColor, QPainter, QPen, QBrush, QFont, QRadialGradient,
                           QPainterPath, QFontMetrics, QGuiApplication, QAction)
from PySide6.QtWidgets import QApplication, QWidget, QMenu

from cerebro_voz import CORES, eventos, pausado, fechando, avisar, iniciar, nivel

LARG, ALT = 320, 380        # tamanho da janela
CX, CY = LARG / 2, 140      # centro do circulo
RAIO = 112                  # raio do anel externo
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
                    self.legenda = texto if len(texto) < 220 else texto[:217] + "..."
                    self.letras = 0.0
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
        fechar = QAction("Fechar o Jarvis", menu, triggered=self.fechar)
        menu.addAction(pausar)
        menu.addSeparator()
        menu.addAction(fechar)
        menu.exec(ev.globalPos())

    def alternar_pausa(self):
        if pausado.is_set():
            pausado.clear()
            avisar("ouvindo", "Voltei, senhor.")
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
