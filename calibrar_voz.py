# Calibrar o Jarvis para a SUA voz.
# 1) escolhe o microfone  2) mede o silencio  3) mede a sua voz  4) salva o ajuste  5) testa
import os
import json
import time
import speech_recognition as sr
from cerebro_voz import ARQ_CALIBRACAO, volume, amplificar, achar_nome

PASTA = os.path.dirname(os.path.abspath(__file__))


def percentil(valores, p):
    v = sorted(valores)
    return v[min(len(v) - 1, int(len(v) * p))] if v else 0.0


def medir(fonte, segundos, mostrar=True):
    """Le o microfone por alguns segundos e devolve o volume de cada pedacinho, com uma barra na tela."""
    volumes = []
    fim = time.time() + segundos
    while time.time() < fim:
        dados = fonte.stream.read(fonte.CHUNK)
        v = volume(dados)
        volumes.append(v)
        if mostrar:
            barra = "#" * min(50, int(v / 60))
            print(f"\r  volume {int(v):5d} |{barra:<50}|", end="", flush=True)
    if mostrar:
        print()
    return volumes


def escolher_microfone():
    print("Microfones encontrados:\n")
    nomes = sr.Microphone.list_microphone_names()
    vistos = set()
    for i, nome in enumerate(nomes):
        if nome in vistos:
            continue
        vistos.add(nome)
        print(f"  [{i}] {nome}")
    atual = None
    try:
        with open(os.path.join(PASTA, "mic.txt")) as f:
            atual = int(f.read().strip())
    except Exception:
        pass
    dica = f" (Enter = manter o {atual})" if atual is not None else " (Enter = padrao do Windows)"
    escolha = input(f"\nDigite o NUMERO do microfone{dica}: ").strip()
    return int(escolha) if escolha.isdigit() else atual


def calibrar(indice):
    with sr.Microphone(device_index=indice) as fonte:
        print("\n[1/3] Fique em SILENCIO por 3 segundos...")
        time.sleep(0.8)
        silencio = medir(fonte, 3)
        ruido = percentil(silencio, 0.9)

        print("\n[2/3] Agora FALE normalmente, sem parar, por 5 segundos.")
        print('      Por exemplo: "Jarvis, que horas sao? Jarvis, abre o YouTube. Jarvis, qual e a data de hoje?"')
        input("      Aperte Enter e comece a falar...")
        fala = medir(fonte, 5)
        voz = percentil(fala, 0.8)

    print(f"\n  Barulho do ambiente: {int(ruido)}   |   Sua voz: {int(voz)}")
    if voz < ruido * 1.8 or voz < 80:
        print("\n[!] Sua voz chegou quase igual ao silencio: o microfone esta baixo demais ou e o microfone errado.")
        print("    - Confira se escolheu o microfone certo (o do headset costuma ser o melhor).")
        print("    - Aumente o volume do microfone: vou abrir as configuracoes de som do Windows.")
        print("      Em 'Entrada', escolha seu microfone e coloque o Volume em 100.")
        try:
            os.startfile("ms-settings:sound")
        except Exception:
            pass
        return None
    limite = ruido + (voz - ruido) * 0.3      # um pouco acima do barulho, bem abaixo da sua voz
    limite = max(limite, ruido * 1.3, 30)
    if voz < 600:
        print("\n  Seu microfone esta baixinho, mas da para usar: o Jarvis vai amplificar sua voz.")
        print("  Se puder, aumente o volume do microfone no Windows para ficar ainda melhor.")
    return round(limite)


def testar(indice, limite):
    ouvido = sr.Recognizer()
    ouvido.dynamic_energy_threshold = False
    ouvido.energy_threshold = limite
    ouvido.pause_threshold = 1.0
    ouvido.non_speaking_duration = 0.5
    ouvido.phrase_threshold = 0.2
    with sr.Microphone(device_index=indice) as fonte:
        for tentativa in range(3):
            print('\n[3/3] Teste: diga "Jarvis, que horas sao?"')
            try:
                audio = ouvido.listen(fonte, timeout=8, phrase_time_limit=10)
            except sr.WaitTimeoutError:
                print("  [!] Nao detectei sua voz. Fale um pouco mais alto ou mais perto.")
                continue
            print("  Entendendo...")
            try:
                resultado = ouvido.recognize_google(amplificar(audio), language="pt-BR", show_all=True)
            except sr.RequestError:
                print("  [!] Sem internet para entender a voz.")
                return False
            opcoes = [a.get("transcript", "") for a in (resultado or {}).get("alternative", [])]
            if not opcoes:
                print("  [!] Ouvi sua voz, mas o Google nao entendeu as palavras. Tente de novo, mais devagar.")
                continue
            print(f'  >>> Eu ouvi: "{opcoes[0]}"')
            if any(achar_nome(o.lower()) for o in opcoes):
                print("  Perfeito! Reconheci o nome Jarvis.")
                return True
            print('  Entendi a frase, mas nao achei o nome "Jarvis". Tente falar o nome mais claro.')
    return False


def main():
    print("===== Calibrar o Jarvis para a sua voz =====\n")
    print("Feche o Jarvis antes de continuar (ele usa o mesmo microfone).\n")
    indice = escolher_microfone()
    while True:
        try:
            limite = calibrar(indice)
        except Exception as erro:
            print(f"\n[!] Erro ao abrir esse microfone: {erro}")
            limite = None
        if limite:
            break
        resp = input("\nEnter = medir de novo / t = trocar de microfone / s = sair: ").strip().lower()
        if resp == "s":
            return
        if resp == "t":
            indice = escolher_microfone()

    with open(ARQ_CALIBRACAO, "w", encoding="utf-8") as f:
        json.dump({"mic": indice, "limite": limite}, f)
    if indice is None:
        if os.path.exists(os.path.join(PASTA, "mic.txt")):
            os.remove(os.path.join(PASTA, "mic.txt"))
    else:
        with open(os.path.join(PASTA, "mic.txt"), "w") as f:
            f.write(str(indice))
    print(f"\nCalibracao salva (limite {limite}).")

    testar(indice, limite)
    print("\nPronto! Ligue o Jarvis com ligar_jarvis_tela.bat.")
    print("Se mudar de microfone ou de lugar, rode este calibrador de novo.")
    print("Para voltar ao ajuste automatico, apague o arquivo calibracao.json.")


if __name__ == "__main__":
    main()
