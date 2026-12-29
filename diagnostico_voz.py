# Descobre problemas de som do Jarvis: testa a voz natural (edge-tts) e a musica de abertura.
import os
import sys
import tempfile
import traceback
import subprocess

PASTA = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, PASTA)
linhas = []


def mostrar(texto=""):
    print(texto)
    linhas.append(str(texto))


def main():
    mostrar("=== Diagnostico da voz do Jarvis ===")
    mostrar(f"Python: {sys.version.split()[0]}")
    try:
        versao = subprocess.run(["git", "log", "-1", "--format=%cd %s", "--date=format:%d/%m %H:%M"],
                                cwd=PASTA, capture_output=True, text=True).stdout.strip()
        mostrar(f"Versao do Jarvis: {versao or '(sem git)'}")
    except Exception:
        mostrar("Versao do Jarvis: (git nao encontrado)")
    try:
        from importlib.metadata import version
        mostrar(f"edge-tts instalado: {version('edge-tts')}")
    except Exception:
        mostrar("edge-tts instalado: NAO ESTA INSTALADO")

    import nucleo
    config = nucleo.carregar_config()
    mostrar(f"Voz no config: {config.get('voz')}  velocidade {config.get('voz_velocidade')}  tom {config.get('voz_tom')}")
    mostrar()
    mostrar("Testando a voz online (Microsoft, precisa de internet)...")
    arquivo = os.path.join(tempfile.gettempdir(), "jarvis_diagnostico.mp3")
    try:
        nucleo.gerar_fala_online(f"Olá, {nucleo.NOME}. Esta é a minha voz natural.", arquivo, config)
        mostrar(f"OK: a voz natural funcionou ({os.path.getsize(arquivo)} bytes). Tocando agora...")
        import pygame
        pygame.mixer.init()
        pygame.mixer.music.load(arquivo)
        pygame.mixer.music.play()
        while pygame.mixer.music.get_busy():
            pygame.time.wait(100)
    except Exception as erro:
        mostrar(f"FALHOU: {type(erro).__name__}: {erro}")
        mostrar(traceback.format_exc())

    mostrar()
    mostrar("Testando a voz offline (natural, sem internet)...")
    try:
        if not nucleo.voz_offline_pronta():
            nucleo.baixar_voz_offline(mostrar)
        wav = nucleo.gerar_fala_offline("Olá, " + nucleo.NOME + ". Esta é a minha voz offline.",
                                        os.path.join(tempfile.gettempdir(), "jarvis_diag_offline.wav"), config)
        mostrar("OK: a voz offline funcionou. Tocando agora...")
        import pygame
        pygame.mixer.init()
        pygame.mixer.music.load(wav)
        pygame.mixer.music.play()
        while pygame.mixer.music.get_busy():
            pygame.time.wait(100)
        pygame.mixer.music.unload()
    except Exception as erro:
        mostrar(f"FALHOU: {type(erro).__name__}: {erro}")

    mostrar()
    mostrar("Musica de abertura:")
    parecidos = [n for n in os.listdir(PASTA) if "musica" in nucleo._nome_simples(n) or n.lower().endswith((".mp3", ".m4a"))]
    mostrar("  Arquivos de musica na pasta: " + (", ".join(parecidos) if parecidos else "nenhum"))
    escolhida = nucleo.achar_musica_inicio(config)
    mostrar(f"  O Jarvis vai tocar: {os.path.basename(escolhida) if escolhida else '(desligada)'}")
    mostrar(f"  Tempo: {config.get('musica_inicio_segundos')} segundos. Testando 5 segundos...")
    teste = dict(config, musica_inicio_segundos=5, frase_inicio="")
    nucleo.tocar_abertura(teste, avisar=lambda texto: mostrar("  " + texto))

    mostrar()
    log = os.path.join(PASTA, "jarvis_log.txt")
    if os.path.exists(log):
        with open(log, encoding="utf-8", errors="replace") as f:
            avisos = [l.rstrip() for l in f if "voz natural falhou" in l]
        mostrar("Ultimos avisos de voz no jarvis_log.txt:" if avisos else "Nenhum aviso de voz no jarvis_log.txt.")
        for l in avisos[-3:]:
            mostrar("  " + l)

    with open(os.path.join(PASTA, "diagnostico_voz.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(linhas))
    mostrar()
    mostrar("Resultado salvo em diagnostico_voz.txt. Tire um print desta janela e mande para o Claude.")


if __name__ == "__main__":
    main()
    input("Enter para sair.")
