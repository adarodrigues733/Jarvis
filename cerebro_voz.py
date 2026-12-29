# Cerebro do Jarvis: ouvir, entender, pensar e falar (roda em segundo plano).
# Usado pelas telas jarvis_hud.pyw (nova) e jarvis_tela.pyw (antiga).
# A tela le "eventos" (estado, texto) e "nivel" (volume do microfone/voz, de 0 a 1).
import os
import array
import math
import queue
import tempfile
import threading
import webbrowser
import datetime
import urllib.request
import subprocess
import nucleo
import clima
from nucleo import data_por_extenso

def ctypes_lock():
    import ctypes
    ctypes.windll.user32.LockWorkStation()

PASTA = os.path.dirname(os.path.abspath(__file__))
CONFIG = nucleo.carregar_config()    # mude o modelo, a voz etc. no arquivo config.json
NOME = nucleo.NOME                   # como o Jarvis chama voce ("nome_usuario" no config.json)
MODELO = CONFIG["modelo"]
VOZ = CONFIG["voz"]
VELOCIDADE, TOM = nucleo.ajuste_voz(CONFIG)   # voz mais lenta e grave: config.json
PRECISA_CHAMAR_JARVIS = CONFIG["precisa_chamar_jarvis"]   # False = responde tudo o que ouvir
NOMES = ["jarvis", "jarvas", "jarbas", "jarves", "javis", "jervis", "jarvi", "jarviz", "travis", "charles",
         "jarvys", "jarviss", "jarbis", "djarvis", "jarvic", "jarvik", "jarvês", "garvis",
         "jarbes", "jerves", "charvis", "jabis"]

def achar_nome(texto):
    """Acha o "Jarvis" no texto, mesmo escrito errado. Devolve o trecho encontrado ou None."""
    import difflib
    for n in NOMES:
        for palavra in texto.split():
            if n in palavra:
                return palavra            # a palavra inteira, para nao sobrar pedaco ("djarvis" -> "d")
    for palavra in texto.split():
        limpa = palavra.strip(" ,.!?")
        if len(limpa) >= 4 and difflib.SequenceMatcher(None, limpa, "jarvis").ratio() >= 0.8:
            return limpa
    return None

ARQ_CALIBRACAO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "calibracao.json")

def carregar_calibracao():
    """Ajuste feito pelo calibrar_voz.bat: {"mic": indice ou None, "limite": volume minimo da fala}."""
    import json
    try:
        with open(ARQ_CALIBRACAO, encoding="utf-8") as f:
            dados = json.load(f)
        return dados if float(dados.get("limite", 0)) > 0 else None
    except Exception:
        return None

def volume(dados):
    """Volume (RMS) de um pedaco de audio de 16 bits, na mesma escala que o reconhecedor usa."""
    amostras = array.array("h", dados)
    if not amostras:
        return 0.0
    return math.sqrt(sum(a * a for a in amostras) / len(amostras))

def amplificar(audio, alvo=9000, maximo=8.0):
    """Aumenta o volume de uma fala baixa antes de mandar para o Google (sem estourar)."""
    try:
        if audio.sample_width != 2:
            return audio
        amostras = array.array("h", audio.frame_data)
        pico = max((abs(a) for a in amostras), default=0)
        if pico == 0:
            return audio
        ganho = min(maximo, alvo / pico)
        if ganho <= 1.05:
            return audio
        alto = array.array("h", (max(-32768, min(32767, int(a * ganho))) for a in amostras))
        return type(audio)(alto.tobytes(), audio.sample_rate, audio.sample_width)
    except Exception:
        return audio

def duracao(audio):
    return len(audio.frame_data) / float(audio.sample_rate * audio.sample_width)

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
nivel = {"mic": 0.0, "falando": False}   # volume atual do microfone (0 a 1) e se o Jarvis esta falando

def medir_volume(dados):
    """Volume (0 a 1) de um pedaco de audio do microfone (16 bits)."""
    try:
        amostras = array.array("h", dados)
        if not amostras:
            return
        rms = math.sqrt(sum(a * a for a in amostras[::4]) / len(amostras[::4]))
        nivel["mic"] = max(nivel["mic"] * 0.6, min(1.0, rms / 6000))
    except Exception:
        pass

def ligar_medidor(mic):
    """Faz o microfone avisar o volume para a tela a cada pedaco de audio lido."""
    ler_original = mic.stream.read
    def ler(tamanho):
        dados = ler_original(tamanho)
        medir_volume(dados)
        return dados
    mic.stream.read = ler

def iniciar():
    """Liga o cerebro em segundo plano."""
    def rodar():
        try:
            cerebro()
        except Exception as erro:
            avisar("erro", f"Erro: {erro}")
    threading.Thread(target=rodar, daemon=True).start()

def registrar(texto):
    """Escreve so no jarvis_log.txt (sem mostrar na tela)."""
    try:
        with open(os.path.join(PASTA, "jarvis_log.txt"), "a", encoding="utf-8") as f:
            f.write(f"{datetime.datetime.now():%H:%M:%S} [tempo] {texto}\n")
    except Exception:
        pass

def avisar(estado, texto=None):
    eventos.put((estado, texto))
    if texto:
        try:
            with open(os.path.join(PASTA, "jarvis_log.txt"), "a", encoding="utf-8") as f:
                f.write(f"{datetime.datetime.now():%H:%M:%S} [{estado}] {texto}\n")
        except Exception:
            pass

# ---------------------------------------------------------------- cerebro (roda em segundo plano)
def cerebro():
    import speech_recognition as sr
    import pyttsx3
    import pygame

    pygame.mixer.init()
    arquivo_audio = os.path.join(tempfile.gettempdir(), "jarvis_fala.mp3")

    voz_reserva = pyttsx3.init()
    nucleo.escolher_voz_reserva(voz_reserva)
    aviso_voz = {"dado": False}

    ouvido = sr.Recognizer()
    ouvido.dynamic_energy_threshold = True
    ouvido.pause_threshold = 0.8          # segundos de silencio para entender que voce terminou
    ouvido.non_speaking_duration = 0.5    # guarda um pouco de audio antes da fala (nao corta o "Jarvis")
    ouvido.phrase_threshold = 0.2         # aceita falas curtas, como so "Jarvis"
    mic_index = None
    try:
        with open(os.path.join(PASTA, "mic.txt")) as f:
            mic_index = int(f.read().strip())
    except Exception:
        pass
    calibracao = carregar_calibracao()
    if calibracao:                        # calibrado para a sua voz: usa o volume medido, sem adivinhar
        mic_index = calibracao.get("mic", mic_index)
        ouvido.dynamic_energy_threshold = False
        ouvido.energy_threshold = float(calibracao["limite"])

    memoria = nucleo.Cerebro(
        ("Você é o Jarvis, assistente pessoal carinhoso, sábio e espirituoso. "
         f"Chame o usuário de '{NOME}' e trate-o por 'você', nunca por 'senhor' nem por 'filho'. "
         "Fale SOMENTE em português do Brasil, nunca em inglês, mesmo que a pergunta tenha palavras em inglês. "
         "Responda em no máximo 3 frases curtas, sem emojis nem markdown, pois a resposta será falada. "
         "IMPORTANTE: você NÃO consegue tocar músicas, abrir programas, mandar mensagens nem "
         "mexer no computador por conta própria. Se pedirem algo assim, diga honestamente que "
         "ainda não sabe fazer isso, nunca finja que fez."),
        CONFIG)

    def falar(texto):
        avisar("falando", texto)
        nivel["falando"] = True
        try:
            falar_de_verdade(texto)
        finally:
            nivel["falando"] = False

    def avisar_voz_falhou(erro):
        if not aviso_voz["dado"]:         # avisa uma vez por que caiu na voz robotica do Windows
            aviso_voz["dado"] = True
            avisar("erro", f"A voz natural falhou ({type(erro).__name__}: {erro}). Usando a voz do "
                           "Windows. Rode o atualizar_jarvis.bat para instalar a voz offline.")

    def tocar_mp3(arquivo):
        pygame.mixer.music.load(arquivo)
        pygame.mixer.music.play()
        while pygame.mixer.music.get_busy():
            pygame.time.wait(30)
        pygame.mixer.music.unload()

    def falar_de_verdade(texto):
        try:
            pygame.mixer.music.unload()
            tocar_mp3(nucleo.gerar_fala(texto, arquivo_audio, CONFIG))
        except Exception as erro:
            avisar_voz_falhou(erro)
            voz_reserva.say(texto)
            voz_reserva.runAndWait()

    def responder_falando(pedido):
        """Pensa e fala ao mesmo tempo: a primeira frase ja e falada enquanto a IA escreve o resto,
        e a voz da proxima frase e preparada enquanto a atual toca."""
        textos, audios, resultado = queue.Queue(), queue.Queue(), {}

        def pensar():
            try:
                resultado["resposta"] = memoria.perguntar(pedido, falar_frase=textos.put)
            except Exception as erro:
                resultado["erro"] = erro
            finally:
                textos.put(None)

        def preparar_voz():
            numero = 0
            while True:
                texto = textos.get()
                if texto is None:
                    audios.put(None)
                    return
                numero += 1
                arquivo = os.path.join(tempfile.gettempdir(), f"jarvis_frase_{numero}.mp3")
                try:
                    audios.put((texto, nucleo.gerar_fala(texto, arquivo, CONFIG)))
                except Exception as erro:
                    avisar_voz_falhou(erro)
                    audios.put((texto, None))

        threading.Thread(target=pensar, daemon=True).start()
        threading.Thread(target=preparar_voz, daemon=True).start()
        inicio, dito = datetime.datetime.now(), ""
        try:
            while True:
                item = audios.get()
                if item is None:
                    break
                texto, arquivo = item
                if not dito:
                    registrar(f"primeira fala em {(datetime.datetime.now() - inicio).total_seconds():.1f}s")
                dito = (dito + " " + texto).strip()
                avisar("falando", dito if len(dito) < 220 else "..." + dito[-215:])
                nivel["falando"] = True
                if arquivo:
                    try:
                        tocar_mp3(arquivo)
                    finally:
                        try:
                            os.remove(arquivo)
                        except OSError:
                            pass
                else:
                    voz_reserva.say(texto)
                    voz_reserva.runAndWait()
        finally:
            nivel["falando"] = False
        registrar(f"resposta completa em {(datetime.datetime.now() - inicio).total_seconds():.1f}s")
        if "erro" in resultado:
            raise resultado["erro"]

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
            return f"Abri {busca} no Spotify, {NOME}. É só clicar no play."
        tocar_no_youtube(busca)
        return f"Tocando {busca} no YouTube, {NOME}."
        return False

    def comando_local(pedido):
        if any(p in pedido for p in ["que dia", "qual dia", "que data", "qual a data", "qual é a data", "dia é hoje",
                                     "dia da semana", "data de hoje", "que mês", "qual mês", "que ano", "qual ano"]):
            falar("Hoje é " + data_por_extenso() + f", {NOME}.")
            return True
        if any(g in pedido for g in clima.GATILHOS_LOCAL + clima.GATILHOS_TEMPO + clima.GATILHOS_MORO
                                   + ["minha cidade", "minha localização"]):
            avisar("pensando", f"Você: {pedido}")
            resposta_clima = clima.comando_clima(pedido, CONFIG)
            if resposta_clima:
                falar(resposta_clima)
                return True
        try:
            resposta = comando_musica(pedido)
        except Exception as erro:
            avisar("erro", f"Erro ao tocar: {erro}")
            falar(f"Desculpe, {NOME}, não consegui tocar isso.")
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

    # O microfone fica aberto o tempo todo (antes ele era reaberto a cada frase e perdia o comeco da fala)
    fonte = None

    def abrir_microfone():
        nonlocal fonte
        if fonte is not None:
            try:
                fonte.__exit__(None, None, None)
            except Exception:
                pass
        fonte = sr.Microphone(device_index=mic_index).__enter__()
        ligar_medidor(fonte)
        if not calibracao:
            ouvido.adjust_for_ambient_noise(fonte, duration=1.5)
        ajustar_sensibilidade()

    def ajustar_sensibilidade():
        # evita que o ruido do ambiente deixe o microfone surdo (alto demais) ou sensivel demais
        if not calibracao:
            ouvido.energy_threshold = min(max(ouvido.energy_threshold, 120), 3000)

    def descartar_audio_velho():
        # joga fora o que o microfone captou enquanto o Jarvis falava (a propria voz dele)
        try:
            stream = fonte.stream.pyaudio_stream
            sobra = stream.get_read_available()
            while sobra > 0:
                stream.read(min(sobra, fonte.CHUNK), exception_on_overflow=False)
                sobra = stream.get_read_available()
        except Exception:
            pass

    def entender(audio):
        """Pede ao Google as possiveis transcricoes e prefere a que tem "Jarvis"."""
        resultado = ouvido.recognize_google(amplificar(audio), language="pt-BR", show_all=True)
        opcoes = [a.get("transcript", "").lower().strip() for a in (resultado or {}).get("alternative", [])]
        opcoes = [o for o in opcoes if o]
        if not opcoes:
            raise sr.UnknownValueError()
        if PRECISA_CHAMAR_JARVIS and not aguardando_comando:
            for o in opcoes:
                if achar_nome(o):
                    return o
        return opcoes[0]

    try:
        avisar("iniciando", "Calibrando o microfone, silêncio um instante...")
        abrir_microfone()
        avisar("iniciando", f"Microfone: {sr.Microphone.list_microphone_names()[mic_index] if mic_index is not None else 'padrão do Windows'} | "
                            + (f"calibrado para sua voz (limite {int(ouvido.energy_threshold)})" if calibracao
                               else f"ruído {int(ouvido.energy_threshold)} (rode calibrar_voz.bat para ajustar)"))
    except Exception as erro:
        avisar("erro", f"Não consegui abrir o microfone: {erro}")
        return

    avisar("iniciando", CONFIG.get("frase_inicio") or "Iniciando sistemas...")
    nucleo.tocar_abertura(CONFIG, falar_reserva=lambda frase: (voz_reserva.say(frase), voz_reserva.runAndWait()),
                          avisar=lambda texto: avisar("iniciando", texto))
    falar(f"Sistemas online. Olá, {NOME}.")
    problema = nucleo.verificar_ollama(MODELO)
    if problema:
        avisar("erro", problema)
        falar(problema)
    else:
        threading.Thread(target=nucleo.aquecer_ollama, args=(MODELO,), daemon=True).start()

    if not nucleo.voz_offline_pronta():    # baixa a voz offline (reserva natural) em segundo plano
        threading.Thread(target=nucleo.baixar_voz_offline, kwargs={"mostrar": registrar}, daemon=True).start()

    def descobrir_local():                 # a IA passa a saber em que cidade voce esta
        memoria.contexto_extra = clima.contexto_local(CONFIG)
    threading.Thread(target=descobrir_local, daemon=True).start()
    ultimo = f"Pode falar, {NOME}."
    aguardando_comando = False   # depois de "Jarvis" sozinho, a proxima frase nao precisa do nome
    falhas_microfone = 0
    while not fechando.is_set():
        if pausado.is_set():
            avisar("pausado", "Pausado (clique duplo para voltar)")
            while pausado.is_set() and not fechando.is_set():
                fechando.wait(0.3)
            continue

        avisar("ouvindo", f"Pode falar, {NOME}." if aguardando_comando else ultimo)
        descartar_audio_velho()
        try:
            audio = ouvido.listen(fonte, timeout=6, phrase_time_limit=15)
            nivel["mic"] = 0.0
            falhas_microfone = 0
            ajustar_sensibilidade()
        except sr.WaitTimeoutError:
            ajustar_sensibilidade()
            continue
        except Exception as erro:
            falhas_microfone += 1
            avisar("erro", f"Erro no microfone: {erro}")
            fechando.wait(3)
            if falhas_microfone >= 2:      # microfone desconectado/travado: tenta reabrir
                try:
                    abrir_microfone()
                except Exception as erro2:
                    avisar("erro", f"Não consegui reabrir o microfone: {erro2}")
            continue
        if pausado.is_set():
            continue

        avisar("entendendo", "...")
        try:
            pedido = entender(audio)
        except sr.UnknownValueError:
            if duracao(audio) > 1.2:       # barulhos curtos (tosse, porta) sao ignorados em silencio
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
        if PRECISA_CHAMAR_JARVIS and not aguardando_comando:
            nome = achar_nome(pedido)
            if not nome:
                ultimo = f'Ouvi: "{pedido}"\n(comece com "Jarvis" para eu responder)'
                continue
            pedido = pedido.replace(nome, "", 1).strip(" ,.!?")
            if not pedido:
                falar(f"Sim, {NOME}?")
                aguardando_comando = True
                continue
        aguardando_comando = False

        ultimo = f"Pode falar, {NOME}."
        pc = any(p in pedido for p in ["pc", "computador", "máquina", "notebook", "windows"])
        if pc and any(p in pedido for p in ["reinicia", "reiniciar", "reinicie"]):
            subprocess.run("shutdown /r /t 30", shell=True)
            falar(f"Reiniciando o computador em 30 segundos, {NOME}. Diga Jarvis, cancelar, se mudar de ideia.")
            continue
        if pc and any(p in pedido for p in ["desliga", "desligar", "desligue"]):
            subprocess.run("shutdown /s /t 30", shell=True)
            falar(f"Desligando o computador em 30 segundos, {NOME}. Diga Jarvis, cancelar, se mudar de ideia.")
            continue
        if "cancela" in pedido or "cancelar" in pedido:
            subprocess.run("shutdown /a", shell=True)
            falar(f"Cancelado, {NOME}. O computador continua ligado.")
            continue
        if pc and any(p in pedido for p in ["bloquear", "bloqueia", "bloqueie", "trancar", "tranca"]):
            falar("Bloqueando o computador.")
            ctypes_lock()
            continue
        if pedido in ["desligar", "desliga", "se desliga", "se desligue", "desligar jarvis", "desliga jarvis"] \
                or "pode ir dormir" in pedido or "fechar jarvis" in pedido or "se desligar" in pedido:
            falar(f"Desligando. Até logo, {NOME}.")
            avisar("fechar")
            return
        resposta_memoria = nucleo.comando_memoria(memoria, pedido)
        if resposta_memoria:
            falar(resposta_memoria)
            continue
        if comando_local(pedido):
            continue
        avisar("pensando", f"Você: {pedido}")
        try:
            responder_falando(pedido)
        except nucleo.CerebroIndisponivel as erro:
            avisar("erro", str(erro))
            falar(str(erro))
        except Exception as erro:
            avisar("erro", f"Erro na IA: {erro}")
            falar(f"Desculpe, {NOME}, meu cérebro não respondeu. Verifique se o Ollama está aberto.")

