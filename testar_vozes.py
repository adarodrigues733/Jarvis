# Ouve vozes masculinas (portugues do Brasil e multilingues) com jeito de pessoa mais velha e salva a escolhida no config.json.
import os
import json
import asyncio
import tempfile
import sys

import edge_tts
import pygame

PASTA = os.path.dirname(os.path.abspath(__file__))
ARQ_CONFIG = os.path.join(PASTA, "config.json")
sys.path.insert(0, PASTA)
import nucleo  # noqa: E402
FRASE = f"Olá, {nucleo.NOME}. Sou eu, o Jarvis. Como você está hoje?"

# (velocidade, tom): quanto mais negativo, mais lenta e grave fica a voz
ESTILOS = [("Normal", "+0%", "+0Hz"), ("Senhor de 66 anos", "-8%", "-8Hz"), ("Mais velho ainda", "-14%", "-14Hz")]
# Vozes masculinas "multilingues": muito naturais, falam portugues (com leve sotaque); vale ouvir.
MULTILINGUES = ["en-US-AndrewMultilingualNeural", "en-US-BrianMultilingualNeural",
                "it-IT-GiuseppeMultilingualNeural", "fr-FR-RemyMultilingualNeural"]


def tocar(voz, velocidade, tom):
    arquivo = os.path.join(tempfile.gettempdir(), "jarvis_teste_voz.mp3")
    pygame.mixer.music.unload()
    sys.path.insert(0, PASTA)
    import nucleo
    nucleo.gerar_fala(FRASE, arquivo, {"voz": voz, "voz_velocidade": velocidade, "voz_tom": tom})
    pygame.mixer.music.load(arquivo)
    pygame.mixer.music.play()
    while pygame.mixer.music.get_busy():
        pygame.time.wait(100)


def salvar(voz, velocidade, tom):
    with open(ARQ_CONFIG, encoding="utf-8-sig") as f:
        config = json.load(f)
    config.update({"voz": voz, "voz_velocidade": velocidade, "voz_tom": tom})
    with open(ARQ_CONFIG, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)


def main():
    pygame.mixer.init()
    print("Procurando as vozes em portugues do Brasil...")
    try:
        vozes = asyncio.run(edge_tts.list_voices())
    except Exception as erro:
        print("Nao consegui buscar as vozes (precisa de internet):", erro)
        input("Enter para sair.")
        return
    vozes = ([v for v in vozes if v["Locale"] == "pt-BR" and v["Gender"] == "Male"]
             + [v for v in vozes if v["ShortName"] in MULTILINGUES])     # so vozes de homem
    opcoes = [(v["ShortName"], v["Gender"], *e) for v in vozes for e in ESTILOS]

    for i, (voz, genero, estilo, velocidade, tom) in enumerate(opcoes, 1):
        nome = voz.replace("pt-BR-", "").replace("Neural", "")
        sexo = "masculina" if genero == "Male" else "feminina"
        print(f"\n{i}. {nome} ({sexo}) - {estilo}")
        try:
            tocar(voz, velocidade, tom)
        except Exception as erro:
            print("   (nao consegui tocar esta voz:", erro, ")")

    print("\nDigite o numero da voz que voce gostou (ou Enter para nao mudar nada):")
    escolha = input("> ").strip()
    if escolha.isdigit() and 1 <= int(escolha) <= len(opcoes):
        voz, _, estilo, velocidade, tom = opcoes[int(escolha) - 1]
        salvar(voz, velocidade, tom)
        print(f"\nPronto! Voz salva: {voz} ({estilo}). Reinicie o Jarvis para ouvir a voz nova.")
    else:
        print("Nada foi mudado.")
    input("Enter para sair.")


if __name__ == "__main__":
    main()
