# Jarvis com janelinha no canto da tela (versao antiga/reserva, feita em Tkinter)
# A versao nova e mais bonita e o jarvis_hud.pyw.
# - Arraste com o botao esquerdo para mudar de lugar
# - Clique duplo: pausa / volta a ouvir
# - Botao direito: menu (fechar)
import os
import math
import queue
import tkinter as tk
from cerebro_voz import NOME, CORES, eventos, pausado, fechando, avisar, iniciar

# ---------------------------------------------------------------- tela
TAM = 170          # tamanho do circulo
LARG, ALT = 260, 250
FUNDO = "#010203"  # cor que fica transparente

janela = tk.Tk()
janela.title("Jarvis")
janela.overrideredirect(True)          # sem bordas
janela.attributes("-topmost", True)    # sempre por cima
try:
    janela.attributes("-transparentcolor", FUNDO)
except tk.TclError:
    pass
janela.configure(bg=FUNDO)
x = janela.winfo_screenwidth() - LARG - 20
y = janela.winfo_screenheight() - ALT - 60
janela.geometry(f"{LARG}x{ALT}+{x}+{y}")

tela = tk.Canvas(janela, width=LARG, height=TAM + 10, bg=FUNDO, highlightthickness=0)
tela.pack()
legenda = tk.Label(janela, text="Iniciando...", fg="#e6f7ff", bg="#0b1420",
                   font=("Segoe UI", 9), wraplength=LARG - 16, justify="center", padx=8, pady=4)
legenda.pack(fill="x")

estado = {"nome": "iniciando", "angulo": 0.0, "t": 0.0}

def desenhar():
    tela.delete("all")
    cx, cy = LARG / 2, TAM / 2 + 5
    cor = CORES.get(estado["nome"], "#00b4ff")
    estado["angulo"] = (estado["angulo"] + (9 if estado["nome"] == "pensando" else 3)) % 360
    estado["t"] += 0.15
    pulso = 1 + (0.08 * math.sin(estado["t"] * (3 if estado["nome"] == "falando" else 1)))
    a = estado["angulo"]
    # disco escuro de fundo
    r0 = TAM / 2
    tela.create_oval(cx - r0, cy - r0, cx + r0, cy + r0, fill="#06111c", outline="")
    # aneis externos girando
    for i, (r, larg, ext) in enumerate([(78, 3, 70), (66, 2, 110), (54, 4, 50)]):
        for k in range(3):
            ini = (a * (1 if i % 2 == 0 else -1.4)) + k * 120
            tela.create_arc(cx - r, cy - r, cx + r, cy + r, start=ini, extent=ext,
                            style="arc", outline=cor, width=larg)
    # nucleo pulsando
    rn = 26 * pulso
    tela.create_oval(cx - rn - 8, cy - rn - 8, cx + rn + 8, cy + rn + 8, outline=cor, width=1)
    tela.create_oval(cx - rn, cy - rn, cx + rn, cy + rn, fill=cor, outline="")
    tela.create_text(cx, cy, text="J", fill="#06111c", font=("Segoe UI", 18, "bold"))
    janela.after(40, desenhar)

def checar_eventos():
    try:
        while True:
            nome, texto = eventos.get_nowait()
            if nome == "fechar":
                fechar()
                return
            estado["nome"] = nome
            if texto:
                legenda.config(text=texto if len(texto) < 220 else texto[:217] + "...")
    except queue.Empty:
        pass
    janela.after(100, checar_eventos)

# arrastar
def inicio_arraste(e):
    janela._dx, janela._dy = e.x_root - janela.winfo_x(), e.y_root - janela.winfo_y()
def arrastar(e):
    janela.geometry(f"+{e.x_root - janela._dx}+{e.y_root - janela._dy}")
def alternar_pausa(e=None):
    if pausado.is_set():
        pausado.clear()
        avisar("ouvindo", f"Voltei, {NOME}.")
    else:
        pausado.set()
        avisar("pausado", "Pausado (clique duplo para voltar)")
def fechar():
    fechando.set()
    janela.destroy()
    os._exit(0)

menu = tk.Menu(janela, tearoff=0)
menu.add_command(label="Pausar / continuar", command=alternar_pausa)
menu.add_separator()
menu.add_command(label="Fechar o Jarvis", command=fechar)

for w in (tela, legenda):
    w.bind("<ButtonPress-1>", inicio_arraste)
    w.bind("<B1-Motion>", arrastar)
    w.bind("<Double-Button-1>", alternar_pausa)
    w.bind("<Button-3>", lambda e: menu.tk_popup(e.x_root, e.y_root))

iniciar()
desenhar()
checar_eventos()
janela.mainloop()
