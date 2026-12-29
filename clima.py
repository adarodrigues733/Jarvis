# Localizacao e tempo (clima) para o Jarvis. Gratis e sem chave:
# - localizacao aproximada pela internet (IP) ou pela cidade escrita em "cidade" no config.json
# - temperatura e previsao do Open-Meteo (open-meteo.com)
import json
import time
import urllib.parse
import urllib.request

TEMPO_LIMITE = 8
_cache = {}

DESCRICAO = {
    0: "céu limpo", 1: "céu quase limpo", 2: "parcialmente nublado", 3: "nublado",
    45: "neblina", 48: "neblina com geada",
    51: "garoa fraca", 53: "garoa", 55: "garoa forte", 56: "garoa congelante", 57: "garoa congelante forte",
    61: "chuva fraca", 63: "chuva", 65: "chuva forte", 66: "chuva congelante", 67: "chuva congelante forte",
    71: "neve fraca", 73: "neve", 75: "neve forte", 77: "grãos de neve",
    80: "pancadas de chuva fracas", 81: "pancadas de chuva", 82: "pancadas de chuva fortes",
    85: "pancadas de neve", 86: "pancadas de neve fortes",
    95: "trovoadas", 96: "trovoadas com granizo", 97: "trovoadas fortes com granizo",
}


def _baixar_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Jarvis-assistente/1.0"})
    with urllib.request.urlopen(req, timeout=TEMPO_LIMITE) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _guardado(chave, validade, buscar):
    agora = time.time()
    if chave in _cache and agora - _cache[chave][0] < validade:
        return _cache[chave][1]
    valor = buscar()
    _cache[chave] = (agora, valor)
    return valor


def _por_cidade(cidade):
    url = ("https://geocoding-api.open-meteo.com/v1/search?count=1&language=pt&format=json&name="
           + urllib.parse.quote(cidade))
    achado = (_baixar_json(url).get("results") or [None])[0]
    if not achado:
        raise RuntimeError(f"não achei a cidade {cidade}")
    return {"cidade": achado.get("name", cidade), "regiao": achado.get("admin1", ""),
            "pais": achado.get("country", ""), "lat": achado["latitude"], "lon": achado["longitude"],
            "aproximada": False}


def _por_internet():
    """Localizacao aproximada pela conexao (IP). Tenta mais de um servico gratuito."""
    erros = []
    for url, ler in (
        ("https://ipwho.is/?lang=pt-BR",
         lambda d: (d.get("city"), d.get("region"), d.get("country"), d.get("latitude"), d.get("longitude"))),
        ("https://ipapi.co/json/",
         lambda d: (d.get("city"), d.get("region"), d.get("country_name"), d.get("latitude"), d.get("longitude"))),
        ("http://ip-api.com/json/?lang=pt-BR",
         lambda d: (d.get("city"), d.get("regionName"), d.get("country"), d.get("lat"), d.get("lon"))),
    ):
        try:
            cidade, regiao, pais, lat, lon = ler(_baixar_json(url))
            if lat is not None and lon is not None:
                return {"cidade": cidade or "", "regiao": regiao or "", "pais": pais or "",
                        "lat": float(lat), "lon": float(lon), "aproximada": True}
        except Exception as erro:
            erros.append(str(erro))
    raise RuntimeError("não consegui descobrir a localização (" + "; ".join(erros) + ")")


def localizar(config):
    cidade = str(config.get("cidade") or "").strip()
    if cidade:
        return _guardado("cidade:" + cidade.lower(), 24 * 3600, lambda: _por_cidade(cidade))
    return _guardado("ip", 30 * 60, _por_internet)


def tempo_em(lat, lon):
    url = ("https://api.open-meteo.com/v1/forecast?latitude={:.4f}&longitude={:.4f}"
           "&current=temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m"
           "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max"
           "&timezone=auto&forecast_days=2").format(lat, lon)
    return _guardado(f"tempo:{lat:.2f},{lon:.2f}", 10 * 60, lambda: _baixar_json(url))


def _graus(valor):
    n = round(valor)
    return "1 grau" if abs(n) == 1 else f"{n} graus"


def nome_do_local(local):
    partes = [local["cidade"]]
    if local["pais"] and local["pais"] not in partes:
        partes.append(local["pais"])
    return ", ".join(p for p in partes if p) or "um lugar que não consegui identificar"


def frase_local(local):
    frase = f"Você está em {nome_do_local(local)}"
    if local["regiao"] and local["regiao"] != local["cidade"]:
        frase += f", região de {local['regiao']}"
    if local.get("aproximada"):
        frase += ". É uma localização aproximada, pela sua internet"
    return frase + "."


def frase_tempo(local, dados, amanha=False):
    lugar = local["cidade"] or "aí"
    dia = dados.get("daily", {})
    if amanha:
        i = 1
        descricao = DESCRICAO.get(dia["weather_code"][i], "tempo variado")
        frase = (f"Amanhã em {lugar}: {descricao}, mínima de {_graus(dia['temperature_2m_min'][i])} "
                 f"e máxima de {_graus(dia['temperature_2m_max'][i])}")
    else:
        agora = dados["current"]
        descricao = DESCRICAO.get(agora.get("weather_code"), "tempo variado")
        frase = f"Agora em {lugar} faz {_graus(agora['temperature_2m'])}, {descricao}"
        sensacao = agora.get("apparent_temperature")
        if sensacao is not None and abs(sensacao - agora["temperature_2m"]) >= 2:
            frase += f", com sensação de {_graus(sensacao)}"
        frase += (f". Hoje a mínima é {_graus(dia['temperature_2m_min'][0])} "
                  f"e a máxima {_graus(dia['temperature_2m_max'][0])}")
        i = 0
    chuva = (dia.get("precipitation_probability_max") or [None, None])[i]
    if chuva is not None:
        if chuva >= 60:
            frase += f". Leve guarda-chuva: {round(chuva)}% de chance de chuva"
        elif chuva >= 25:
            frase += f", com {round(chuva)}% de chance de chuva"
        else:
            frase += ", sem previsão de chuva"
    return frase + "."


GATILHOS_LOCAL = ["onde estou", "onde eu estou", "onde que eu estou", "minha localização", "minha localizacao",
                  "qual cidade", "que cidade", "em que cidade", "minha cidade", "onde eu tô", "onde tô"]
GATILHOS_TEMPO = ["temperatura", "clima", "previsão", "previsao", "como está o tempo", "como tá o tempo",
                  "como esta o tempo", "vai chover", "está chovendo", "tá chovendo", "quantos graus",
                  "está frio", "tá frio", "faz frio", "está calor", "tá calor", "faz calor", "tempo lá fora",
                  "tempo hoje", "tempo amanhã", "tempo amanha"]


def comando_clima(pedido, config):
    """Devolve a frase para o Jarvis falar, ou None se o pedido nao for sobre local ou tempo."""
    quer_local = any(g in pedido for g in GATILHOS_LOCAL)
    quer_tempo = any(g in pedido for g in GATILHOS_TEMPO)
    if not (quer_local or quer_tempo):
        return None
    nome = config.get("nome_usuario", "")
    try:
        local = localizar(config)
    except Exception:
        return (f"Desculpe, {nome}, não consegui descobrir onde você está. Confira a internet "
                "ou escreva sua cidade em \"cidade\" no config.json.")
    frases = []
    if quer_local:
        frases.append(frase_local(local))
    if quer_tempo:
        try:
            frases.append(frase_tempo(local, tempo_em(local["lat"], local["lon"]),
                                      amanha="amanhã" in pedido or "amanha" in pedido))
        except Exception:
            frases.append(f"Não consegui ver a previsão do tempo agora, {nome}. Tente de novo em instantes.")
    return " ".join(frases)


def contexto_local(config):
    """Frase curta para a IA saber onde o usuario esta (ou '' se nao der)."""
    try:
        local = localizar(config)
        return f"O usuário está em {nome_do_local(local)}" + (" (localização aproximada)." if local.get("aproximada") else ".")
    except Exception:
        return ""
