# Jarvis - versao gratis, IA rodando no seu proprio PC (Ollama)
import os
import webbrowser
import datetime
import tempfile
import speech_recognition as sr
import pyttsx3
import pygame
import nucleo
import clima
import programas
import agenda_email

CONFIG = nucleo.carregar_config()   # mude o modelo, a voz etc. no arquivo config.json
NOME = nucleo.NOME                  # como o Jarvis chama voce ("nome_usuario" no config.json)
MODELO = CONFIG["modelo"]
VOZ = CONFIG["voz"]
VELOCIDADE, TOM = nucleo.ajuste_voz(CONFIG)   # voz mais lenta e grave: config.json

pygame.mixer.init()
ARQUIVO_AUDIO = os.path.join(tempfile.gettempdir(), "jarvis_fala.mp3")

# Voz reserva (sem internet): tenta achar uma voz em portugues instalada no Windows
voz_reserva = pyttsx3.init()
nucleo.escolher_voz_reserva(voz_reserva)
ouvido = sr.Recognizer()
ouvido.dynamic_energy_threshold = True
ouvido.pause_threshold = 0.8          # segundos de silencio para entender que voce terminou

# Microfone escolhido no testar_microfone.bat (se existir)
MIC_INDEX = None
try:
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "mic.txt")) as f:
        MIC_INDEX = int(f.read().strip())
except Exception:
    pass

# Jeitos que o Google costuma escrever "Jarvis"
NOMES = ["jarvis", "jarvas", "jarbas", "jarves", "javis", "jervis", "jarvi", "jarviz", "travis", "charles"]
memoria = nucleo.Cerebro(
    ("Você é o Jarvis, assistente pessoal carinhoso, sábio e espirituoso. "
     f"Chame o usuário de '{NOME}' e trate-o por 'você', nunca por 'senhor' nem por 'filho'. "
     "Fale SOMENTE em português do Brasil, nunca em inglês, mesmo que a pergunta tenha palavras em inglês. "
     "Responda em no máximo 3 frases curtas, sem emojis nem markdown, pois a resposta será falada."),
    CONFIG)

def falar(texto):
    print("Jarvis:", texto)
    try:
        # Voz neural em portugues (gratis, precisa de internet)
        pygame.mixer.music.unload()
        pygame.mixer.music.load(nucleo.gerar_fala(texto, ARQUIVO_AUDIO, CONFIG))
        pygame.mixer.music.play()
        while pygame.mixer.music.get_busy():
            pygame.time.wait(50)
    except Exception as erro:
        print("(voz online falhou, usando voz do Windows:", erro, ")")
        voz_reserva.say(texto)
        voz_reserva.runAndWait()

def ouvir():
    with sr.Microphone(device_index=MIC_INDEX) as mic:
        ouvido.adjust_for_ambient_noise(mic, duration=1)
        print("Ouvindo... (fale agora)")
        try:
            audio = ouvido.listen(mic, timeout=8, phrase_time_limit=10)
        except sr.WaitTimeoutError:
            return ""
    print("Entendendo...")
    try:
        return ouvido.recognize_google(audio, language="pt-BR").lower()
    except sr.UnknownValueError:
        print("(nao entendi, fale de novo)")
        return ""
    except sr.RequestError as erro:
        print("(sem conexao com o reconhecimento de voz:", erro, ")")
        return ""

def comando_local(pedido):
    """Comandos que o Jarvis faz sozinho, sem precisar da IA."""
    resposta_clima = clima.comando_clima(pedido, CONFIG)
    if resposta_clima:
        falar(resposta_clima)
        return True
    if "que horas" in pedido:
        falar("Agora são " + datetime.datetime.now().strftime("%H:%M"))
        return True
    if "abrir youtube" in pedido:
        falar("Abrindo o YouTube.")
        webbrowser.open("https://youtube.com")
        return True
    if "abrir google" in pedido:
        falar("Abrindo o Google.")
        webbrowser.open("https://google.com")
        return True
    resposta_agenda = agenda_email.comando_agenda_email(pedido, CONFIG)
    if resposta_agenda:
        falar(resposta_agenda)
        return True
    resposta_programa = programas.comando_programa(pedido, NOME)
    if resposta_programa:
        falar(resposta_programa)
        return True
    return False

print("Jarvis:", CONFIG.get("frase_inicio", ""))
nucleo.tocar_abertura(CONFIG, falar_reserva=lambda frase: (voz_reserva.say(frase), voz_reserva.runAndWait()),
                      avisar=print)
falar(f"Sistemas online. Olá, {NOME}.")
problema = nucleo.verificar_ollama(MODELO)
if problema:
    falar(problema)
else:                                  # carrega o modelo ja, para a primeira resposta nao demorar
    import threading
    threading.Thread(target=nucleo.aquecer_ollama, args=(MODELO,), daemon=True).start()
while True:
    pedido = ouvir()
    if not pedido:
        continue
    print("Você:", pedido)

    if CONFIG["precisa_chamar_jarvis"]:
        nome = next((n for n in NOMES if n in pedido), None)
        if not nome:                # só responde quando você chama "Jarvis"
            print("(comece a frase com 'Jarvis')")
            continue
        pedido = pedido.replace(nome, "").strip(" ,.")

    if "desligar" in pedido:
        falar(f"Desligando. Até logo, {NOME}.")
        break
    resposta_memoria = nucleo.comando_memoria(memoria, pedido)
    if resposta_memoria:
        falar(resposta_memoria)
        continue
    if comando_local(pedido):
        continue
    if pedido:
        try:
            falar("Um momento.")
            falar(memoria.perguntar(pedido))
        except nucleo.CerebroIndisponivel as erro:
            falar(str(erro))
        except Exception as erro:
            print("Erro na IA:", erro)
            falar(f"Desculpe, {NOME}, meu cérebro não respondeu. Verifique se o Ollama está aberto.")
