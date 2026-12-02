# Teste do microfone do Jarvis: escolhe o microfone certo e salva em mic.txt
import os
import speech_recognition as sr

PASTA = os.path.dirname(os.path.abspath(__file__))

print("Microfones encontrados:\n")
nomes = sr.Microphone.list_microphone_names()
vistos = set()
for i, nome in enumerate(nomes):
    if nome in vistos:
        continue
    vistos.add(nome)
    print(f"  [{i}] {nome}")

print("\nDigite o NUMERO do seu microfone (ou so aperte Enter para usar o padrao do Windows):")
escolha = input("> ").strip()
indice = int(escolha) if escolha.isdigit() else None

r = sr.Recognizer()
r.dynamic_energy_threshold = True
while True:
    try:
        with sr.Microphone(device_index=indice) as mic:
            print("\nMedindo o barulho do ambiente, fique em silencio 1 segundo...")
            r.adjust_for_ambient_noise(mic, duration=1)
            print(f"Nivel de ruido: {int(r.energy_threshold)}")
            print("Agora FALE: 'Jarvis, que horas sao?'")
            audio = r.listen(mic, timeout=8, phrase_time_limit=8)
        print("Entendendo...")
        texto = r.recognize_google(audio, language="pt-BR")
        print(f"\n>>> Eu ouvi: \"{texto}\"")
    except sr.WaitTimeoutError:
        print("\n[!] Nao ouvi nada. Esse microfone pode estar errado ou mudo.")
    except sr.UnknownValueError:
        print("\n[!] Ouvi som, mas nao entendi as palavras. Fale mais perto e mais claro.")
    except Exception as erro:
        print("\n[!] Erro com esse microfone:", erro)

    resp = input("\nFuncionou? (s = salvar este microfone / n = testar outro / Enter = testar de novo): ").strip().lower()
    if resp == "s":
        if indice is None:
            if os.path.exists(os.path.join(PASTA, "mic.txt")):
                os.remove(os.path.join(PASTA, "mic.txt"))
        else:
            with open(os.path.join(PASTA, "mic.txt"), "w") as f:
                f.write(str(indice))
        print("Salvo! Agora de dois cliques em ligar_jarvis.bat.")
        break
    if resp == "n":
        escolha = input("Numero do outro microfone: ").strip()
        indice = int(escolha) if escolha.isdigit() else None
