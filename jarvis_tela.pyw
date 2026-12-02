# Jarvis com janelinha no canto da tela (sempre por cima das outras janelas)
# - Arraste com o botao esquerdo para mudar de lugar
# - Clique duplo: pausa / volta a ouvir
# - Botao direito: menu (fechar)
import os
import json
import math
import queue
import asyncio
import tempfile
import threading
import webbrowser
import datetime
import urllib.request
import subprocess
import tkinter as tk

def ctypes_lock():
    import ctypes
    ctypes.windll.user32.LockWorkStation()

PASTA = os.path.dirname(os.path.abspath(__file__))
MODELO = "gemma3:4b"                 # troque por "gemma3:1b" se o PC for fraco/lento
VOZ = "pt-BR-AntonioNeural"          # feminina: "pt-BR-FranciscaNeural"
PRECISA_CHAMAR_JARVIS = True         # False = responde tudo o que ouvir (sem dizer "Jarvis")
NOMES = ["jarvis", "jarvas", "jarbas", "jarves", "javis", "jervis", "jarvi", "jarviz", "travis", "charles"]

CORES = {  # cor do circulo em cada estado
    "iniciando": "#5a6a80",
    "ouvindo": "#00b4ff",
    "entendendo": "#7f6bff",
    "pensando": "#ffb000",
    "falando": "#00ffd0",
    "pausado": "#ff4d4d",
    "erro": "#ff4d4d",
}

eventos = queue.Queue()   # mensagens do "cerebro" para a tela
pausado = threading.Event()
fechando = threading.Event()

def avisar(estado, texto=None):
    eventos.put((estado, texto))
    if texto:
        try:
            with open(os.path.join(PASTA, "jarvis_log.txt"), "a", encoding="utf-8") as f:
                f.write(f"{datetime.datetime.now():%H:%M:%S} [{estado}] {texto}\n")
        except Exception:
            pass

DIAS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
         "setembro", "outubro", "novembro", "dezembro"]

def data_por_extenso(com_hora=False):
    d = datetime.datetime.now()
    texto = f"{DIAS[d.weekday()]}, {d.day} de {MESES[d.month - 1]} de {d.year}"
    return texto + (f", {d:%H:%M}" if com_hora else "")

# ---------------------------------------------------------------- cerebro (roda em segundo plano)
def cerebro():
    import speech_recognition as sr
    import pyttsx3
    import edge_tts
    import pygame

    pygame.mixer.init()
    arquivo_audio = os.path.join(tempfile.gettempdir(), "jarvis_fala.mp3")

    voz_reserva = pyttsx3.init()
    voz_reserva.setProperty("rate", 180)
    for v in voz_reserva.getProperty("voices"):
        if "portug" in v.name.lower() or "pt-br" in v.id.lower() or "pt_br" in v.id.lower():
            voz_reserva.setProperty("voice", v.id)
            break

    ouvido = sr.Recognizer()
    ouvido.dynamic_energy_threshold = True
    ouvido.pause_threshold = 0.8
    mic_index = None
    try:
        with open(os.path.join(PASTA, "mic.txt")) as f:
            mic_index = int(f.read().strip())
    except Exception:
        pass

    historico = [{
        "role": "system",
        "content": ("Você é o Jarvis, assistente pessoal educado e espirituoso. "
                    "Chame o usuário de 'senhor'. Responda sempre em português do Brasil, "
                    "em no máximo 3 frases curtas, sem emojis nem markdown, pois a resposta será falada. "
                    "IMPORTANTE: você NÃO consegue tocar músicas, abrir programas, mandar mensagens nem "
                    "mexer no computador por conta própria. Se pedirem algo assim, diga honestamente que "
                    "ainda não sabe fazer isso, nunca finja que fez."),
    }]

    def falar(texto):
        avisar("falando", texto)
        try:
            pygame.mixer.music.unload()
            asyncio.run(edge_tts.Communicate(texto, VOZ, rate="+5%").save(arquivo_audio))
            pygame.mixer.music.load(arquivo_audio)
            pygame.mixer.music.play()
            while pygame.mixer.music.get_busy():
                pygame.time.wait(50)
        except Exception:
            voz_reserva.say(texto)
            voz_reserva.runAndWait()

    def perguntar_ia(pedido):
        historico.append({"role": "user", "content": pedido})
        agora = {"role": "system", "content": "Informação real do computador agora: " + data_por_extenso(True)
                 + ". Use isso se perguntarem data, dia ou hora; você não sabe nada que aconteceu depois do seu treinamento."}
        dados = json.dumps({"model": MODELO, "messages": [historico[0], agora] + historico[1:][-20:],
                            "stream": False}).encode("utf-8")
        req = urllib.request.Request("http://localhost:11434/api/chat", data=dados,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=180) as resp:
            texto = json.loads(resp.read())["message"]["content"].strip()
        historico.append({"role": "assistant", "content": texto})
        return texto

    def tecla_midia(codigo, vezes=1):
        import ctypes
        for _ in range(vezes):
            ctypes.windll.user32.keybd_event(codigo, 0, 0, 0)
            ctypes.windll.user32.keybd_event(codigo, 0, 2, 0)

    def abrir_link(url):
        try:
            os.startfile(url)          # jeito mais confiavel no Windows
        except Exception:
            webbrowser.open(url)

    def tocar_no_youtube(busca):
        import re, urllib.parse
        url = "https://www.youtube.com/results?search_query=" + urllib.parse.quote(busca)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
                                                       "Accept-Language": "pt-BR"})
            html = urllib.request.urlopen(req, timeout=10).read().decode("utf-8", "ignore")
            achou = re.search(r'"videoId":"([\w-]{11})"', html)
            if achou:
                url = "https://www.youtube.com/watch?v=" + achou.group(1)
        except Exception as erro:
            avisar("erro", f"Não achei o vídeo direto ({erro}), abrindo a busca.")
        avisar("falando", f"Abrindo: {url}")
        abrir_link(url)

    def comando_musica(pedido):
        # controles: funcionam no Spotify, YouTube e qualquer player
        if any(p in pedido for p in ["pausar", "pausa a música", "pause", "parar a música", "para a música"]):
            tecla_midia(0xB3); return "Pausado."
        if any(p in pedido for p in ["continuar a música", "continua a música", "volta a tocar", "despausar"]):
            tecla_midia(0xB3); return "Continuando."
        if any(p in pedido for p in ["próxima", "pular música", "pula a música", "passa a música"]):
            tecla_midia(0xB0); return "Próxima."
        if any(p in pedido for p in ["música anterior", "voltar a música", "volta a música"]):
            tecla_midia(0xB1); return None
        if "aumentar o volume" in pedido or "aumenta o volume" in pedido:
            tecla_midia(0xAF, 10); return None
        if "diminuir o volume" in pedido or "diminui o volume" in pedido or "abaixa o volume" in pedido:
            tecla_midia(0xAE, 10); return None

        # "tocar metallica", "quero ouvir metallica", "põe metallica no youtube", "metallica no spotify"...
        gatilhos = ["quero ouvir ", "quero escutar ", "ouvir ", "escutar ", "tocar ", "toca ", "toque ",
                    "coloca ", "colocar ", "coloque ", "põe ", "poe ", "pôr ", "bota ", "botar ",
                    "reproduzir ", "reproduz ", "play ", "procura ", "procurar ", "pesquisa ", "pesquisar ",
                    "abre ", "abrir ", "abra "]
        texto = " " + pedido + " "
        quer_musica = any(" " + g in texto for g in gatilhos[:-3]) or "música" in pedido
        cita_app = "youtube" in pedido or "spotify" in pedido
        if not (quer_musica or cita_app):
            return False
        busca = texto
        for g in sorted(gatilhos, key=len, reverse=True):
            busca = busca.replace(" " + g, " ")
        for lixo in ["no spotify", "do spotify", "spotify", "no youtube", "do youtube", "youtube", "uma música do", "uma música da", "uma música de", "alguma música do", "alguma música da", "alguma música de",
                     "música de", "músicas do", "músicas da", "músicas de", "a música", "músicas", "música",
                     "pra mim", "para mim", "por favor", " o ", " a ", " e "]:
            busca = busca.replace(lixo, " ")
        busca = " ".join(busca.split())
        if not busca:
            if cita_app:
                return False          # so "abrir youtube"/"abrir spotify": deixa o comando de abrir cuidar
            tecla_midia(0xB3); return "Tocando."
        if "spotify" in pedido:
            import urllib.parse
            abrir_link("spotify:search:" + urllib.parse.quote(busca))
            return f"Abri {busca} no Spotify, senhor. É só clicar no play."
        tocar_no_youtube(busca)
        return f"Tocando {busca} no YouTube, senhor."
        return False

    def comando_local(pedido):
        if any(p in pedido for p in ["que dia", "qual dia", "que data", "qual a data", "qual é a data", "dia é hoje",
                                     "dia da semana", "data de hoje", "que mês", "qual mês", "que ano", "qual ano"]):
            falar("Hoje é " + data_por_extenso() + ", senhor.")
            return True
        try:
            resposta = comando_musica(pedido)
        except Exception as erro:
            avisar("erro", f"Erro ao tocar: {erro}")
            falar("Desculpe, senhor, não consegui tocar isso.")
            return True
        if resposta is not False:
            if resposta:
                falar(resposta)
            return True
        if "spotify" in pedido and ("abrir" in pedido or "abre" in pedido):
            falar("Abrindo o Spotify.")
            os.startfile("spotify:")
            return True
        if "que horas" in pedido:
            falar("Agora são " + datetime.datetime.now().strftime("%H:%M"))
            return True
        sites = {"youtube": "https://youtube.com", "google": "https://google.com",
                 "whatsapp": "https://web.whatsapp.com", "gmail": "https://mail.google.com"}
        if "abrir" in pedido or "abre" in pedido:
            for nome, url in sites.items():
                if nome in pedido:
                    falar(f"Abrindo o {nome}.")
                    abrir_link(url)
                    return True
            if "bloco de notas" in pedido:
                falar("Abrindo o bloco de notas.")
                os.startfile("notepad.exe")
                return True
            if "calculadora" in pedido:
                falar("Abrindo a calculadora.")
                os.startfile("calc.exe")
                return True
        return False

    try:
        with sr.Microphone(device_index=mic_index) as mic:
            avisar("iniciando", "Calibrando o microfone, silêncio um instante...")
            ouvido.adjust_for_ambient_noise(mic, duration=1.5)
        avisar("iniciando", f"Microfone: {sr.Microphone.list_microphone_names()[mic_index] if mic_index is not None else 'padrão do Windows'} | ruído {int(ouvido.energy_threshold)}")
    except Exception as erro:
        avisar("erro", f"Não consegui abrir o microfone: {erro}")
        return

    falar("Sistemas online. Olá, senhor.")
    ultimo = "Pode falar, senhor."
    while not fechando.is_set():
        if pausado.is_set():
            avisar("pausado", "Pausado (clique duplo para voltar)")
            while pausado.is_set() and not fechando.is_set():
                fechando.wait(0.3)
            continue

        avisar("ouvindo", ultimo)
        try:
            with sr.Microphone(device_index=mic_index) as mic:
                audio = ouvido.listen(mic, timeout=8, phrase_time_limit=10)
        except sr.WaitTimeoutError:
            continue
        except Exception as erro:
            avisar("erro", f"Erro no microfone: {erro}")
            fechando.wait(3)
            continue
        if pausado.is_set():
            continue

        avisar("entendendo", "...")
        try:
            pedido = ouvido.recognize_google(audio, language="pt-BR").lower()
        except sr.UnknownValueError:
            ultimo = "Ouvi um som, mas não entendi. Fale mais perto e mais claro."
            continue
        except sr.RequestError:
            avisar("erro", "Sem internet para entender a voz.")
            fechando.wait(3)
            continue

        avisar("entendendo", f"Você: {pedido}")
        try:
            with open(os.path.join(PASTA, "jarvis_log.txt"), "a", encoding="utf-8") as f:
                f.write(f"{datetime.datetime.now():%H:%M:%S} OUVI: {pedido}\n")
        except Exception:
            pass
        if PRECISA_CHAMAR_JARVIS:
            nome = next((n for n in NOMES if n in pedido), None)
            if not nome:
                ultimo = f'Ouvi: "{pedido}"\n(comece com "Jarvis" para eu responder)'
                continue
            pedido = pedido.replace(nome, "").strip(" ,.")
            if not pedido:
                falar("Sim, senhor?")
                continue

        ultimo = "Pode falar, senhor."
        pc = any(p in pedido for p in ["pc", "computador", "máquina", "notebook", "windows"])
        if pc and any(p in pedido for p in ["reinicia", "reiniciar", "reinicie"]):
            subprocess.run("shutdown /r /t 30", shell=True)
            falar("Reiniciando o computador em 30 segundos, senhor. Diga Jarvis, cancelar, se mudar de ideia.")
            continue
        if pc and any(p in pedido for p in ["desliga", "desligar", "desligue"]):
            subprocess.run("shutdown /s /t 30", shell=True)
            falar("Desligando o computador em 30 segundos, senhor. Diga Jarvis, cancelar, se mudar de ideia.")
            continue
        if "cancela" in pedido or "cancelar" in pedido:
            subprocess.run("shutdown /a", shell=True)
            falar("Cancelado, senhor. O computador continua ligado.")
            continue
        if pc and any(p in pedido for p in ["bloquear", "bloqueia", "bloqueie", "trancar", "tranca"]):
            falar("Bloqueando o computador.")
            ctypes_lock()
            continue
        if pedido in ["desligar", "desliga", "se desliga", "se desligue", "desligar jarvis", "desliga jarvis"] \
                or "pode ir dormir" in pedido or "fechar jarvis" in pedido or "se desligar" in pedido:
            falar("Desligando. Até logo, senhor.")
            avisar("fechar")
            return
        if comando_local(pedido):
            continue
        avisar("pensando", f"Você: {pedido}")
        try:
            falar(perguntar_ia(pedido))
        except Exception:
            falar("Desculpe, senhor, meu cérebro não respondeu. Verifique se o Ollama está aberto.")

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
        avisar("ouvindo", "Voltei, senhor.")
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

def iniciar_cerebro():
    try:
        cerebro()
    except Exception as erro:
        avisar("erro", f"Erro: {erro}")

threading.Thread(target=iniciar_cerebro, daemon=True).start()
desenhar()
checar_eventos()
janela.mainloop()
