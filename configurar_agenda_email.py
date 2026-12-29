# Liga a agenda (Google Agenda), os e-mails (Gmail) e, se quiser, o Spotify ao Jarvis.
# Tudo fica guardado no config_pessoal.json, so no seu PC (nao vai para o GitHub).
import os
import sys
import getpass
import datetime
import webbrowser

PASTA = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, PASTA)
import nucleo  # noqa: E402
import agenda_email  # noqa: E402


def titulo(texto):
    print()
    print("=" * 60)
    print("  " + texto)
    print("=" * 60)


def configurar_email():
    titulo("1. E-MAILS (Gmail)")
    print("O Jarvis so LE seus e-mails (nao apaga nem marca como lido).")
    print("Ele precisa de uma 'senha de app' do Google (nao e a sua senha normal):")
    print("  - Sua conta Google precisa ter a verificacao em 2 passos ligada.")
    print("  - Vou abrir a pagina; crie uma senha de app com o nome 'Jarvis' e copie as 16 letras.")
    if input("\nConfigurar os e-mails agora? (s/n) ").strip().lower() != "s":
        return
    webbrowser.open("https://myaccount.google.com/apppasswords")
    endereco = input("Seu Gmail (ex.: nome@gmail.com): ").strip()
    senha = getpass.getpass("Cole a senha de app (nao aparece enquanto digita) e Enter: ").strip()
    print("Testando...")
    try:
        total, _ = agenda_email.emails_nao_lidos(endereco, senha)
        nucleo.salvar_config_pessoal(email_endereco=endereco, email_senha_app=senha.replace(" ", ""))
        print(f"OK! Voce tem {total} e-mails nao lidos. Guardado.")
    except Exception as erro:
        print("Nao funcionou:", erro)
        print("Confira o endereco e a senha de app e rode este programa de novo.")


def configurar_agenda():
    titulo("2. AGENDA (Google Agenda)")
    print("No Google Agenda (no computador):")
    print("  Configuracoes (engrenagem) > clique na sua agenda, a esquerda >")
    print("  'Integrar agenda' > copie o 'Endereco secreto no formato iCal'.")
    if input("\nConfigurar a agenda agora? (s/n) ").strip().lower() != "s":
        return
    webbrowser.open("https://calendar.google.com/calendar/r/settings")
    url = input("Cole o endereco secreto (termina em .ics) e Enter: ").strip()
    print("Testando...")
    try:
        eventos = agenda_email.eventos_do_dia(agenda_email.baixar_calendario(url), datetime.date.today())
        nucleo.salvar_config_pessoal(agenda_ical=url)
        print("OK!", agenda_email.frase_agenda(eventos, "hoje"), "Guardado.")
    except Exception as erro:
        print("Nao funcionou:", erro)
        print("Confira se colou o endereco secreto inteiro e rode este programa de novo.")


def configurar_spotify():
    titulo("3. SPOTIFY (opcional)")
    print("Sem isto, 'toca X no Spotify' abre a busca e voce clica no play.")
    print("Com isto, o Jarvis acha a musica exata. E gratis:")
    print("  developer.spotify.com > Dashboard > Create app (qualquer nome,")
    print("  Redirect URI: http://127.0.0.1:8888) > copie o Client ID e o Client secret.")
    if input("\nConfigurar o Spotify agora? (s/n) ").strip().lower() != "s":
        return
    webbrowser.open("https://developer.spotify.com/dashboard")
    cid = input("Client ID: ").strip()
    segredo = getpass.getpass("Client secret (nao aparece enquanto digita): ").strip()
    import musica
    try:
        if musica._spotify_token({"spotify_client_id": cid, "spotify_client_secret": segredo}):
            nucleo.salvar_config_pessoal(spotify_client_id=cid, spotify_client_secret=segredo)
            print("OK! Spotify ligado. Guardado.")
    except Exception as erro:
        print("Nao funcionou:", erro)


if __name__ == "__main__":
    print("Configurar agenda, e-mails e Spotify do Jarvis")
    print("(os dados ficam so no seu PC, no arquivo config_pessoal.json)")
    configurar_email()
    configurar_agenda()
    configurar_spotify()
    print("\nPronto! Reinicie o Jarvis e pergunte: 'Jarvis, qual a minha agenda?' ou 'tenho e-mails novos?'")
    input("Enter para sair.")
