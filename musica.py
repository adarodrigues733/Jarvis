# Musica por voz: tocar no YouTube ou no Spotify e controlar (pausar, continuar, proxima, volume).
# "Jarvis, toca Back in Black", "toca Coldplay no Spotify", "pausa", "proxima", "aumenta o volume".
# Spotify: sem configurar, abre a busca; com "spotify_client_id" e "spotify_client_secret" no
# config_pessoal.json (gratis em developer.spotify.com), acha a musica exata e manda tocar.
import os
import re
import json
import time
import base64
import urllib.parse
import urllib.request

TECLA = {"play_pausa": 0xB3, "proxima": 0xB0, "anterior": 0xB1, "mais": 0xAF, "menos": 0xAE, "mudo": 0xAD}


def tecla_midia(nome, vezes=1):
    import ctypes
    for _ in range(vezes):
        ctypes.windll.user32.keybd_event(TECLA[nome], 0, 0, 0)
        ctypes.windll.user32.keybd_event(TECLA[nome], 0, 2, 0)
        time.sleep(0.02)


def abrir(url):
    try:
        os.startfile(url)
    except Exception:
        import webbrowser
        webbrowser.open(url)


def _tem(pedido, *frases):
    texto = " " + pedido + " "
    return any(re.search(r"(?<![a-zà-ú])" + re.escape(f) + r"(?![a-zà-ú])", texto) for f in frases)


# ---------------------------------------------------------------- controles
def comando_controle(pedido):
    """Pausar, continuar, proxima, anterior, volume. Devolve a frase ('' = sem falar) ou None."""
    fala_de_musica = _tem(pedido, "música", "musica", "som", "spotify", "youtube", "vídeo", "video")
    curto = len([p for p in pedido.split() if p != "jarvis"]) <= 3     # "Jarvis, próxima": comando curto
    ok = fala_de_musica or curto
    if (ok and _tem(pedido, "pausa", "pausar", "pause", "silêncio", "silencio")) or \
            (fala_de_musica and _tem(pedido, "para", "parar", "pare")):
        tecla_midia("play_pausa")
        return "Pausado."
    if ok and _tem(pedido, "continua", "continuar", "continue", "despausa", "despausar", "volta a tocar",
                   "retoma", "dá play", "da play", "aperta play"):
        tecla_midia("play_pausa")
        return "Continuando."
    if ok and _tem(pedido, "próxima", "proxima", "pula", "pular", "pule", "passa", "passar", "avança", "avançar"):
        tecla_midia("proxima")
        return ""
    if ok and _tem(pedido, "anterior", "volta a música", "voltar a música", "música de antes", "repete a música"):
        tecla_midia("anterior")
        tecla_midia("anterior")              # o primeiro volta ao comeco da musica, o segundo vai para a anterior
        return ""
    if _tem(pedido, "volume"):
        if _tem(pedido, "máximo", "maximo", "no talo", "todo"):
            tecla_midia("mais", 50)
            return ""
        if _tem(pedido, "mínimo", "minimo", "zero"):
            tecla_midia("menos", 50)
            return ""
        if _tem(pedido, "aumenta", "aumentar", "sobe", "subir", "mais alto", "aumente"):
            tecla_midia("mais", 5)
            return ""
        if _tem(pedido, "diminui", "diminuir", "abaixa", "abaixar", "baixa", "mais baixo", "diminua"):
            tecla_midia("menos", 5)
            return ""
    if _tem(pedido, "mudo", "tira o som", "tira o mudo", "sem som"):
        tecla_midia("mudo")
        return ""
    return None


# ---------------------------------------------------------------- tocar
GATILHOS = ["quero ouvir", "quero escutar", "ouvir", "escutar", "tocar", "toca", "toque", "coloca", "colocar",
            "coloque", "põe", "poe", "pôr", "bota", "botar", "reproduzir", "reproduz", "play", "mete"]
LIXO = ["no spotify", "do spotify", "pelo spotify", "spotify", "no youtube", "do youtube", "pelo youtube", "youtube",
        "uma música do", "uma música da", "uma música de", "alguma música do", "alguma música da",
        "alguma música de", "músicas do", "músicas da", "músicas de", "música do", "música da", "música de",
        "a música", "músicas", "música", "pra mim", "para mim", "por favor", "aí", "jarvis"]


def _busca(pedido):
    texto = " " + pedido + " "
    achou = False
    for g in sorted(GATILHOS, key=len, reverse=True):
        if re.search(r"(?<![a-zà-ú])" + re.escape(g) + r"(?![a-zà-ú])", texto):
            texto = re.split(r"(?<![a-zà-ú])" + re.escape(g) + r"(?![a-zà-ú])", texto, 1)[1]
            achou = True
            break
    if not achou:
        return None
    for lixo in LIXO:
        texto = re.sub(r"(?<![a-zà-ú])" + re.escape(lixo) + r"(?![a-zà-ú])", " ", texto)
    texto = re.sub(r"^\s*(o|a|os|as|um|uma)\s+", " ", texto)
    return " ".join(texto.split())


def _tipo_spotify(busca):
    for palavra, tipo in (("playlist", "playlist"), ("álbum", "album"), ("album", "album"), ("disco", "album"),
                          ("artista", "artist"), ("banda", "artist")):
        if re.search(r"\b" + palavra + r"\b", busca):
            return tipo, " ".join(re.sub(r"\b" + palavra + r"\b", " ", busca).replace(" do ", " ").split())
    return "track", busca


def _spotify_token(config):
    cid, segredo = config.get("spotify_client_id"), config.get("spotify_client_secret")
    if not (cid and segredo):
        return None
    chave = base64.b64encode(f"{cid}:{segredo}".encode()).decode()
    req = urllib.request.Request("https://accounts.spotify.com/api/token",
                                 data=b"grant_type=client_credentials",
                                 headers={"Authorization": "Basic " + chave,
                                          "Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=8) as resp:
        return json.loads(resp.read())["access_token"]


def tocar_no_spotify(busca, config):
    """Devolve a frase para falar. Com a chave do Spotify, abre a musica exata; sem, abre a busca."""
    tipo, termo = _tipo_spotify(busca)
    try:
        token = _spotify_token(config)
    except Exception:
        token = None
    if token:
        url = ("https://api.spotify.com/v1/search?limit=1&type=" + tipo + "&q=" + urllib.parse.quote(termo))
        req = urllib.request.Request(url, headers={"Authorization": "Bearer " + token})
        with urllib.request.urlopen(req, timeout=8) as resp:
            itens = json.loads(resp.read()).get(tipo + "s", {}).get("items", [])
        if itens:
            item = itens[0]
            abrir(item["uri"])
            quem = ", ".join(a["name"] for a in item.get("artists", [])[:2])
            return f"Tocando {item['name']}" + (f", de {quem}" if quem else "") + ", no Spotify."
    abrir("spotify:search:" + urllib.parse.quote(termo))
    return f"Abri {termo} no Spotify. É só clicar no play."


def achar_video_youtube(busca):
    url = "https://www.youtube.com/results?search_query=" + urllib.parse.quote(busca)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
                                               "Accept-Language": "pt-BR,pt;q=0.9"})
    html = urllib.request.urlopen(req, timeout=10).read().decode("utf-8", "ignore")
    # o primeiro resultado de video de verdade (pula anuncios, shorts e playlists)
    achou = re.search(r'"videoRenderer":\{"videoId":"([\w-]{11})"', html) or \
        re.search(r'"videoId":"([\w-]{11})"', html)
    titulo = re.search(r'"videoRenderer":\{"videoId":"[\w-]{11}".*?"title":\{"runs":\[\{"text":"(.*?)"\}', html)
    if not achou:
        return None, None
    return "https://www.youtube.com/watch?v=" + achou.group(1), (titulo.group(1) if titulo else None)


def tocar_no_youtube(busca):
    try:
        url, titulo = achar_video_youtube(busca)
    except Exception:
        url, titulo = None, None
    if url:
        abrir(url)
        return f"Tocando {titulo or busca} no YouTube."
    abrir("https://www.youtube.com/results?search_query=" + urllib.parse.quote(busca))
    return f"Abri a busca de {busca} no YouTube."


def comando_musica(pedido, config):
    """Devolve a frase para falar ('' = so faz, sem falar) ou None se o pedido nao for de musica."""
    controle = comando_controle(pedido)
    if controle is not None:
        return controle
    busca = _busca(pedido)
    if busca is None:
        return None
    if not busca:                            # so "toca", "play": continua o que estava tocando
        tecla_midia("play_pausa")
        return "Tocando."
    no_spotify = "spotify" in pedido or (str(config.get("musica_app", "youtube")).lower() == "spotify"
                                         and "youtube" not in pedido)
    return tocar_no_spotify(busca, config) if no_spotify else tocar_no_youtube(busca)
