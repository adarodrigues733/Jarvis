# Jarvis - versao gratis, IA rodando no seu proprio PC (Ollama)
import os
import json
import webbrowser
import datetime
import urllib.request
import asyncio
import tempfile
import speech_recognition as sr
import pyttsx3
import edge_tts
import pygame

MODELO = "gemma3:4b"   # troque por "gemma3:1b" se o PC for fraco/lento
VOZ = "pt-BR-AntonioNeural"   # voz masculina. Feminina: "pt-BR-FranciscaNeural"

pygame.mixer.init()
ARQUIVO_AUDIO = os.path.join(tempfile.gettempdir(), "jarvis_fala.mp3")

# Voz reserva (sem internet): tenta achar uma voz em portugues instalada no Windows
voz_reserva = pyttsx3.init()
voz_reserva.setProperty("rate", 180)
for v in voz_reserva.getProperty("voices"):
    if "portug" in v.name.lower() or "pt-br" in v.id.lower() or "pt_br" in v.id.lower():
        voz_reserva.setProperty("voice", v.id)
        break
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
historico = [{
    "role": "system",
    "content": ("Você é o Jarvis, assistente pessoal educado e espirituoso. "
                "Chame o usuário de 'senhor'. Responda sempre em português do Brasil, "
                "em no máximo 3 frases curtas, sem emojis nem markdown, pois a resposta será falada."),
}]

def falar(texto):
    print("Jarvis:", texto)
    try:
        # Voz neural em portugues (gratis, precisa de internet)
        pygame.mixer.music.unload()
        asyncio.run(edge_tts.Communicate(texto, VOZ, rate="+5%").save(ARQUIVO_AUDIO))
        pygame.mixer.music.load(ARQUIVO_AUDIO)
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
    if "abrir bloco de notas" in pedido:
        falar("Abrindo o bloco de notas.")
        os.system("notepad")
        return True
    return False

def perguntar_ia(pedido):
    historico.append({"role": "user", "content": pedido})
    dados = json.dumps({
        "model": MODELO,
        "messages": [historico[0]] + historico[1:][-20:],
        "stream": False,
    }).encode("utf-8")
    req = urllib.request.Request("http://localhost:11434/api/chat", data=dados,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as resp:
        texto = json.loads(resp.read())["message"]["content"].strip()
    historico.append({"role": "assistant", "content": texto})
    return texto

falar("Sistemas online. Olá, senhor.")
while True:
    pedido = ouvir()
    if not pedido:
        continue
    print("Você:", pedido)

    nome = next((n for n in NOMES if n in pedido), None)
    if not nome:                    # só responde quando você chama "Jarvis"
        print("(comece a frase com 'Jarvis')")
        continue
    pedido = pedido.replace(nome, "").strip(" ,.")

    if "desligar" in pedido:
        falar("Desligando. Até logo, senhor.")
        break
    if comando_local(pedido):
        continue
    if pedido:
        try:
            falar("Um momento.")
            falar(perguntar_ia(pedido))
        except Exception as erro:
            print("Erro na IA:", erro)
            falar("Desculpe, senhor, meu cérebro não respondeu. Verifique se o Ollama está aberto.")
