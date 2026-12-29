# Nucleo do Jarvis: configuracao, memoria e conversa com a IA local (Ollama).
# Usado pelo jarvis.py (versao terminal) e pelo jarvis_tela.pyw (versao com circulo).
import os
import json
import re
import time
import datetime
import urllib.error
import urllib.request

PASTA = os.path.dirname(os.path.abspath(__file__))
ARQ_CONFIG = os.path.join(PASTA, "config.json")
ARQ_CONFIG_PESSOAL = os.path.join(PASTA, "config_pessoal.json")   # suas escolhas: a atualizacao nao apaga
PASTA_MEMORIA = os.path.join(PASTA, "memoria")
ARQ_HISTORICO = os.path.join(PASTA_MEMORIA, "historico.json")
ARQ_FATOS = os.path.join(PASTA_MEMORIA, "fatos.json")
OLLAMA = "http://localhost:11434"
MAX_HISTORICO_NO_ARQUIVO = 200   # o arquivo guarda no maximo isso; a IA so recebe as ultimas "mensagens_lembradas"

PADRAO = {
    "modelo": "gemma3:4b",
    "voz": "pt-BR-AntonioNeural",
    "precisa_chamar_jarvis": True,
    "mensagens_lembradas": 20,
    "visual": "rosto",
    "voz_velocidade": "-8%",
    "voz_tom": "-8Hz",
    "musica_inicio": "musica_inicio.mp3",
    "musica_inicio_segundos": 20,
    "frase_inicio": "Jarvis iniciando.",
    "nome_usuario": "Beto",
    "cidade": "",
    "voz_offline": "reserva",
    "musica_app": "youtube",
}

def ajuste_voz(config):
    """Velocidade e tom da voz (edge-tts). Valores negativos deixam a voz mais lenta e grave (mais velha)."""
    velocidade = str(config.get("voz_velocidade", "-8%")).replace(" ", "")
    tom = str(config.get("voz_tom", "-8Hz")).replace(" ", "")
    if not re.fullmatch(r"[+-]\d{1,3}%", velocidade):
        velocidade = "-8%"
    if not re.fullmatch(r"[+-]\d{1,3}Hz", tom):
        tom = "-8Hz"
    return velocidade, tom

# ---------------------------------------------------------------- configuracao
def carregar_config():
    config = dict(PADRAO)
    try:
        with open(ARQ_CONFIG, encoding="utf-8-sig") as f:
            config.update({k: v for k, v in json.load(f).items() if not k.startswith("_")})
    except FileNotFoundError:
        pass
    except Exception as erro:
        print("(config.json com erro, usando a configuracao padrao:", erro, ")")
    try:                                   # o que o Jarvis guardou para voce (cidade, voz...) vale por cima
        with open(ARQ_CONFIG_PESSOAL, encoding="utf-8-sig") as f:
            config.update({k: v for k, v in json.load(f).items() if not k.startswith("_")})
    except FileNotFoundError:
        pass
    except Exception as erro:
        print("(config_pessoal.json com erro, ignorando:", erro, ")")
    return config

def salvar_config_pessoal(**valores):
    """Guarda escolhas do usuario em config_pessoal.json (fora do GitHub; a atualizacao nao apaga)."""
    try:
        with open(ARQ_CONFIG_PESSOAL, encoding="utf-8-sig") as f:
            atual = json.load(f)
    except Exception:
        atual = {}
    atual.update(valores)
    temporario = ARQ_CONFIG_PESSOAL + ".tmp"
    with open(temporario, "w", encoding="utf-8") as f:
        json.dump(atual, f, ensure_ascii=False, indent=2)
    os.replace(temporario, ARQ_CONFIG_PESSOAL)

# ---------------------------------------------------------------- data
DIAS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
         "setembro", "outubro", "novembro", "dezembro"]

NOME = str(carregar_config().get("nome_usuario") or "Beto").strip()   # como o Jarvis chama o usuario

def data_por_extenso(com_hora=False):
    d = datetime.datetime.now()
    texto = f"{DIAS[d.weekday()]}, {d.day} de {MESES[d.month - 1]} de {d.year}"
    return texto + (f", {d:%H:%M}" if com_hora else "")

# ---------------------------------------------------------------- arquivos
def _ler_json(caminho, padrao):
    try:
        with open(caminho, encoding="utf-8-sig") as f:
            return json.load(f)
    except Exception:
        return padrao

def _gravar_json(caminho, dados):
    os.makedirs(PASTA_MEMORIA, exist_ok=True)
    temporario = caminho + ".tmp"
    with open(temporario, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=2)
    os.replace(temporario, caminho)   # grava de uma vez, sem corromper se o PC desligar no meio

# ---------------------------------------------------------------- voz natural (edge-tts)
ULTIMA_VOZ_OK = {}      # lembra qual tentativa funcionou, para nao repetir as que falham

def gerar_fala_online(texto, arquivo, config):
    """Grava em 'arquivo' o mp3 da fala com a voz natural (edge-tts).
    Se o servidor recusar o ajuste de tom/velocidade ("No audio was received"), tenta de novo
    sem os ajustes e, por fim, com a voz masculina padrao. Se tudo falhar, levanta o ultimo erro."""
    import asyncio
    import inspect
    import edge_tts
    if time.time() < ULTIMA_VOZ_OK.get("pausada_ate", 0):     # falhou agora ha pouco: nem tenta (economiza tempo)
        raise RuntimeError("voz natural em pausa depois de falhar")
    limites = {}
    parametros = inspect.signature(edge_tts.Communicate.__init__).parameters
    if "connect_timeout" in parametros:
        limites = {"connect_timeout": 5, "receive_timeout": 20}
    voz = config.get("voz", "pt-BR-AntonioNeural")
    velocidade, tom = ajuste_voz(config)
    tentativas = [(voz, {"rate": velocidade, "pitch": tom}), (voz, {"rate": velocidade}), (voz, {}),
                  ("pt-BR-AntonioNeural", {})]
    if ULTIMA_VOZ_OK.get("chave") in range(len(tentativas)):
        tentativas.insert(0, tentativas[ULTIMA_VOZ_OK["chave"]])
    ultimo_erro = None
    for n, (nome, ajustes) in enumerate(tentativas):
        try:
            asyncio.run(edge_tts.Communicate(texto, nome, **ajustes, **limites).save(arquivo))
            if os.path.getsize(arquivo) > 0:
                if n > 0 and "chave" not in ULTIMA_VOZ_OK:
                    ULTIMA_VOZ_OK["chave"] = n
                return
        except Exception as erro:
            ultimo_erro = erro
            if "connect" in type(erro).__name__.lower() or isinstance(erro, (OSError, TimeoutError)):
                break                            # sem internet: nao adianta tentar as outras
    ULTIMA_VOZ_OK["pausada_ate"] = time.time() + 120   # tenta a voz natural de novo daqui a 2 minutos
    raise ultimo_erro or RuntimeError("a voz natural nao gerou audio")

def _nome_simples(nome):
    import unicodedata
    nome = unicodedata.normalize("NFKD", nome.lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[\s\-]+", "_", nome)

# ---------------------------------------------------------------- voz natural offline (Piper)
# Voz neural masculina que roda no proprio PC, sem internet e sem depender da Microsoft.
# Entra quando a voz online falha (no lugar da voz robotica do Windows) ou sempre, se "voz_offline": "sempre".
PASTA_VOZES = os.path.join(PASTA, "vozes")
VOZ_OFFLINE = "pt_BR-faber-medium"
URL_VOZES = "https://huggingface.co/rhasspy/piper-voices/resolve/main/pt/pt_BR/faber/medium/"
_piper = {}

def baixar_voz_offline(mostrar=print):
    """Baixa o modelo da voz offline (uns 60 MB, so na primeira vez). Devolve True se ficou pronto."""
    os.makedirs(PASTA_VOZES, exist_ok=True)
    for extensao in (".onnx.json", ".onnx"):
        destino = os.path.join(PASTA_VOZES, VOZ_OFFLINE + extensao)
        if os.path.isfile(destino) and os.path.getsize(destino) > 0:
            continue
        mostrar(f"Baixando a voz offline ({VOZ_OFFLINE}{extensao})...")
        temporario = destino + ".baixando"
        try:
            req = urllib.request.Request(URL_VOZES + VOZ_OFFLINE + extensao, headers={"User-Agent": "Jarvis"})
            with urllib.request.urlopen(req, timeout=60) as resp, open(temporario, "wb") as f:
                while True:
                    bloco = resp.read(1 << 16)
                    if not bloco:
                        break
                    f.write(bloco)
            os.replace(temporario, destino)
        except Exception as erro:
            mostrar(f"Nao consegui baixar a voz offline: {erro}")
            try:
                os.remove(temporario)
            except OSError:
                pass
            return False
    return True

def voz_offline_pronta():
    return os.path.isfile(os.path.join(PASTA_VOZES, VOZ_OFFLINE + ".onnx"))

def gerar_fala_offline(texto, arquivo_wav, config):
    import wave
    if "voz" not in _piper:
        try:
            from piper_tts import PiperVoice, SynthesisConfig
        except ImportError:
            from piper import PiperVoice, SynthesisConfig
        modelo = os.path.join(PASTA_VOZES, VOZ_OFFLINE + ".onnx")
        if not os.path.isfile(modelo):
            raise RuntimeError("voz offline ainda nao baixada (rode o atualizar_jarvis.bat)")
        _piper["voz"] = PiperVoice.load(modelo)
        _piper["config"] = SynthesisConfig
    velocidade = ajuste_voz(config)[0]                     # "-8%" -> fala 8% mais devagar
    lenta = 1.0 - int(velocidade.rstrip("%")) / 100.0
    ajuste = _piper["config"](length_scale=max(0.7, min(1.5, lenta)))
    with wave.open(arquivo_wav, "wb") as wf:
        _piper["voz"].synthesize_wav(texto, wf, syn_config=ajuste)
    return arquivo_wav

def gerar_fala(texto, arquivo, config):
    """Gera a fala e devolve o caminho do audio (mp3 da voz online ou wav da voz offline).
    Ordem: voz online (Microsoft) -> voz offline (Piper). Se as duas falharem, levanta o erro."""
    modo = str(config.get("voz_offline", "reserva")).lower()
    wav = os.path.splitext(arquivo)[0] + ".wav"
    if modo == "sempre":
        return gerar_fala_offline(texto, wav, config)
    try:
        gerar_fala_online(texto, arquivo, config)
        return arquivo
    except Exception as erro_online:
        if modo in ("nao", "não", "desligado"):
            raise
        try:
            return gerar_fala_offline(texto, wav, config)
        except Exception as erro_offline:
            raise RuntimeError(f"voz online: {erro_online} | voz offline: {erro_offline}") from erro_online

def achar_musica_inicio(config):
    """A musica do usuario ou, se nao houver, o som de abertura proprio. Aceita variacoes do nome
    (Musica Inicio, música_inicio.mp3.mp3, .m4a, .wav...) porque o Windows costuma esconder a extensao."""
    nome = str(config.get("musica_inicio") or "").strip()
    if _nome_simples(nome) in ("nao", "desligado", "false"):
        return None
    if nome:
        caminho = nome if os.path.isabs(nome) else os.path.join(PASTA, nome)
        if os.path.isfile(caminho):
            return caminho
        procurado = _nome_simples(os.path.splitext(os.path.basename(caminho))[0])
        pasta = os.path.dirname(caminho) or PASTA
        try:
            achados = [n for n in os.listdir(pasta)
                       if _nome_simples(n).startswith(procurado) and os.path.isfile(os.path.join(pasta, n))]
        except OSError:
            achados = []
        achados.sort(key=lambda n: (not n.lower().endswith(".mp3"), len(n)))
        if achados:
            return os.path.join(pasta, achados[0])
    padrao = os.path.join(PASTA, "som_inicio.wav")
    return padrao if os.path.isfile(padrao) else None

class _TocadorPygame:
    def __init__(self, arquivo):
        import pygame
        if not pygame.mixer.get_init():
            pygame.mixer.init()
        self.m = pygame.mixer.music
        self.m.load(arquivo)
        self.m.set_volume(1.0)
        self.m.play()

    def tocando(self):
        return self.m.get_busy()

    def volume(self, v):
        self.m.set_volume(v)

    def parar(self, sumir=True):
        if sumir:
            self.m.fadeout(1500)
            time.sleep(1.6)
        self.m.stop()
        self.m.unload()
        self.m.set_volume(1.0)

class _TocadorWindows:
    """Reserva: o tocador do proprio Windows (MCI). Toca mp3, m4a, wma... que o pygame as vezes recusa."""
    def __init__(self, arquivo):
        import ctypes
        self.winmm = ctypes.windll.winmm
        self.ctypes = ctypes
        self._cmd("close jarvis_abertura", ignorar=True)
        self._cmd(f'open "{arquivo}" type mpegvideo alias jarvis_abertura')
        self._cmd("play jarvis_abertura")

    def _cmd(self, comando, ignorar=False):
        resposta = self.ctypes.create_unicode_buffer(256)
        erro = self.winmm.mciSendStringW(comando, resposta, 255, 0)
        if erro and not ignorar:
            texto = self.ctypes.create_unicode_buffer(256)
            self.winmm.mciGetErrorStringW(erro, texto, 255)
            raise RuntimeError(texto.value or f"erro {erro} do tocador do Windows")
        return resposta.value

    def tocando(self):
        return self._cmd("status jarvis_abertura mode", ignorar=True) == "playing"

    def volume(self, v):
        self._cmd(f"setaudio jarvis_abertura volume to {int(v * 1000)}", ignorar=True)

    def parar(self, sumir=True):
        if sumir:
            for passo in range(10, -1, -1):
                self.volume(passo / 10)
                time.sleep(0.15)
        self._cmd("stop jarvis_abertura", ignorar=True)
        self._cmd("close jarvis_abertura", ignorar=True)

def tocar_abertura(config, falar_reserva=None, avisar=None):
    """Toca a musica de abertura ao ligar e, por cima dela (com a musica mais baixa), fala a
    frase de abertura ("Jarvis iniciando."). A musica toca no maximo 'musica_inicio_segundos'.
    'avisar' recebe uma frase dizendo o que tocou ou o que deu errado (aparece na tela e no log)."""
    import tempfile
    avisar = avisar or (lambda texto: None)
    arquivo = achar_musica_inicio(config)
    frase = str(config.get("frase_inicio", "Jarvis iniciando.") or "").strip()
    voz = None
    try:
        import pygame
        if not pygame.mixer.get_init():
            pygame.mixer.init()
        if frase:
            try:                                 # prepara a voz antes, para entrar na hora certa
                mp3 = os.path.join(tempfile.gettempdir(), "jarvis_abertura.mp3")
                voz = pygame.mixer.Sound(gerar_fala(frase, mp3, config))
            except Exception:
                voz = None
    except Exception:
        pygame = None

    tocador, erros = None, []
    if arquivo:
        for Tocador in (_TocadorPygame, _TocadorWindows):
            try:
                tocador = Tocador(arquivo)
                time.sleep(0.3)
                if not tocador.tocando():           # abriu mas nao tocou: tenta o proximo tocador
                    tocador.parar(sumir=False)
                    tocador = None
                    raise RuntimeError("o arquivo abriu, mas não tocou")
                break
            except Exception as erro:
                tocador = None
                erros.append(f"{Tocador.__name__.strip('_')}: {erro}")
        if tocador:
            avisar(f"Tocando {os.path.basename(arquivo)}")
        else:
            avisar(f"Não consegui tocar {os.path.basename(arquivo)} ({'; '.join(erros)}). "
                   "Converta a música para MP3 e salve como musica_inicio.mp3.")
    else:
        avisar("Música de abertura desligada.")

    falou = False
    if tocador:
        try:
            limite = max(1.0, float(config.get("musica_inicio_segundos", 20)))
            inicio = time.time()
            while tocador.tocando():
                decorrido = time.time() - inicio
                if not falou and decorrido > 1.5 and voz is not None:   # a frase entra depois da introducao
                    falou = True
                    tocador.volume(0.3)
                    voz.play()
                    time.sleep(voz.get_length() + 0.15)
                    tocador.volume(1.0)
                    continue
                if decorrido > limite:
                    tocador.parar(sumir=True)
                    break
                time.sleep(0.05)
            else:
                tocador.parar(sumir=False)
        except Exception as erro:
            avisar(f"A música de abertura parou com erro: {erro}")
    if not falou and frase:
        if voz is not None:
            voz.play()
            time.sleep(voz.get_length() + 0.1)
        elif falar_reserva:
            falar_reserva(frase)

def escolher_voz_reserva(motor):
    """Voz do Windows (sem internet): prefere voz masculina em portugues, se existir."""
    vozes = motor.getProperty("voices")
    em_pt = [v for v in vozes if "portug" in v.name.lower() or "pt-br" in v.id.lower() or "pt_br" in v.id.lower()]
    masculinas = [v for v in em_pt if any(n in v.name.lower() for n in ("daniel", "male", "masculin"))]
    escolhida = (masculinas or em_pt or [None])[0]
    if escolhida is not None:
        motor.setProperty("voice", escolhida.id)
    motor.setProperty("rate", 165)

# ---------------------------------------------------------------- Ollama
class CerebroIndisponivel(Exception):
    """Erro com uma frase pronta para o Jarvis falar."""

def _frase_ollama_fechado():
    return f"{NOME}, o Ollama não está aberto. Abra o programa Ollama para eu conseguir pensar."

def _frase_modelo_ausente(modelo):
    return f"{NOME}, o modelo {modelo} não está baixado. Rode o instalar ponto bat para baixá-lo."

def verificar_ollama(modelo, tentativas=6):
    """Devolve None se esta tudo certo, ou uma frase explicando o problema."""
    for i in range(tentativas):           # o .bat acabou de abrir o Ollama: espera ele subir
        try:
            with urllib.request.urlopen(OLLAMA + "/api/tags", timeout=3) as resp:
                modelos = json.loads(resp.read()).get("models", [])
            break
        except Exception:
            if i == tentativas - 1:
                return _frase_ollama_fechado()
            time.sleep(2)
    nomes = {m.get("name") for m in modelos} | {m.get("model") for m in modelos}
    if modelo not in nomes and modelo + ":latest" not in nomes:
        return _frase_modelo_ausente(modelo)
    return None

OPCOES_OLLAMA = {"num_predict": 180, "num_ctx": 4096}   # respostas curtas = mais rapidas
MANTER_CARREGADO = "60m"     # o modelo fica na memoria; a primeira resposta nao demora para carregar

def _pedido_ollama(modelo, mensagens, stream):
    dados = json.dumps({"model": modelo, "messages": mensagens, "stream": stream,
                        "keep_alive": MANTER_CARREGADO, "options": OPCOES_OLLAMA}).encode("utf-8")
    req = urllib.request.Request(OLLAMA + "/api/chat", data=dados,
                                 headers={"Content-Type": "application/json"})
    try:
        return urllib.request.urlopen(req, timeout=180)
    except urllib.error.HTTPError as erro:
        if erro.code == 404:
            raise CerebroIndisponivel(_frase_modelo_ausente(modelo)) from erro
        raise CerebroIndisponivel(f"Desculpe, {NOME}, o Ollama teve um problema ao responder.") from erro
    except urllib.error.URLError as erro:
        if isinstance(erro.reason, TimeoutError):
            raise CerebroIndisponivel(f"Desculpe, {NOME}, demorei demais para pensar. Tente de novo.") from erro
        raise CerebroIndisponivel(_frase_ollama_fechado()) from erro
    except TimeoutError as erro:
        raise CerebroIndisponivel(f"Desculpe, {NOME}, demorei demais para pensar. Tente de novo.") from erro

def conversar_ollama(modelo, mensagens):
    try:
        with _pedido_ollama(modelo, mensagens, False) as resp:
            return json.loads(resp.read())["message"]["content"].strip()
    except TimeoutError as erro:
        raise CerebroIndisponivel(f"Desculpe, {NOME}, demorei demais para pensar. Tente de novo.") from erro

def conversar_ollama_aos_poucos(modelo, mensagens):
    """Devolve a resposta em pedacinhos, conforme a IA vai escrevendo."""
    try:
        with _pedido_ollama(modelo, mensagens, True) as resp:
            for linha in resp:
                if not linha.strip():
                    continue
                parte = json.loads(linha)
                pedaco = parte.get("message", {}).get("content", "")
                if pedaco:
                    yield pedaco
                if parte.get("done"):
                    return
    except TimeoutError as erro:
        raise CerebroIndisponivel(f"Desculpe, {NOME}, demorei demais para pensar. Tente de novo.") from erro

def aquecer_ollama(modelo):
    """Carrega o modelo na memoria logo ao ligar, para a primeira pergunta nao demorar."""
    try:
        dados = json.dumps({"model": modelo, "keep_alive": MANTER_CARREGADO}).encode("utf-8")
        req = urllib.request.Request(OLLAMA + "/api/generate", data=dados,
                                     headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=300).read()
    except Exception:
        pass

_FIM_DE_FRASE = re.compile(r"(.+?[.!?…:;])(\s+)", re.S)

def separar_frases(texto):
    """Separa as frases completas do texto. Devolve (frases_prontas, resto_incompleto)."""
    frases, inicio = [], 0
    for m in _FIM_DE_FRASE.finditer(texto):
        frases.append(m.group(1).strip())
        inicio = m.end()
    return [f for f in frases if f], texto[inicio:]

# ---------------------------------------------------------------- cerebro com memoria
INSTRUCOES_MEMORIA = (
    " Você tem memória: lembra das conversas anteriores e dos fatos sobre o usuário listados abaixo. "
    "Se ele contar algo importante sobre si, você pode sugerir que ele diga 'Jarvis, lembre que...' "
    "para você guardar para sempre."
)

LEMBRETE_IDIOMA = "\n\n(Responda somente em português do Brasil, nunca em inglês.)"

_PALAVRAS_EN = set("the you your is are and to of it what how can i'm i'll i've that this with for have "
                   "do does help today here there would will sure sorry hello hi please let me my "
                   "about be was were not don't it's".split())
_PALAVRAS_PT = set("o a os as é de que você senhor filho não um uma para com em do da no na eu posso ajudar "
                   "está isso como mais por se ao seu sua tem ser estou bem olá sim".split())

def parece_ingles(texto):
    """True se a resposta parece estar em ingles (o modelo pequeno as vezes troca de idioma)."""
    palavras = re.findall(r"[a-zà-ú']+", texto.lower())
    en = sum(p in _PALAVRAS_EN for p in palavras)
    pt = sum(p in _PALAVRAS_PT for p in palavras)
    return en >= 3 and en > pt * 2

def _limpar_historico(historico):
    """Tira do historico as trocas em que o Jarvis respondeu em ingles, para nao 'contaminar' as proximas."""
    limpo = []
    for m in historico:
        if m["role"] == "assistant" and parece_ingles(m["content"]):
            if limpo and limpo[-1]["role"] == "user":
                limpo.pop()
            continue
        limpo.append(m)
    return limpo

class Cerebro:
    def __init__(self, personalidade, config):
        self.personalidade = personalidade + INSTRUCOES_MEMORIA
        self.contexto_extra = ""             # ex.: em que cidade o usuario esta
        self.config = config
        self.historico = _limpar_historico(
            [m for m in _ler_json(ARQ_HISTORICO, [])
             if isinstance(m, dict) and m.get("role") in ("user", "assistant")
             and isinstance(m.get("content"), str)])
        self.fatos = [re.sub(r"^O nome do (senhor|meu filho) é ", "O nome do usuário é ", f)
                      for f in _ler_json(ARQ_FATOS, []) if isinstance(f, str)]
        for m in self.historico:             # conversas antigas: troca "senhor"/f"{NOME}" pelo nome, para ele nao imitar
            if m["role"] == "assistant":
                m["content"] = re.sub(r"\b([Ss]enhor|[Ff]ilho)\b", NOME, m["content"])

    # --- fatos permanentes
    def lembrar(self, fato):
        fato = fato.strip(" ,.")
        if fato and fato not in self.fatos:
            self.fatos.append(fato)
            _gravar_json(ARQ_FATOS, self.fatos)

    def esquecer_tudo(self):
        self.fatos, self.historico = [], []
        _gravar_json(ARQ_FATOS, self.fatos)
        _gravar_json(ARQ_HISTORICO, self.historico)

    # --- conversa
    def _sistema(self):
        texto = self.personalidade
        if self.fatos:
            texto += "\n\nFatos que o usuário pediu para você lembrar:\n- " + "\n- ".join(self.fatos)
        return texto

    def _mensagens(self, pedido):
        agora = ("Informação real do computador agora: " + data_por_extenso(True)
                 + ". Use isso se perguntarem data, dia ou hora; você não sabe nada que aconteceu depois do seu treinamento.")
        if self.contexto_extra:
            agora += " " + self.contexto_extra
        n = max(2, int(self.config.get("mensagens_lembradas", 20)))
        return ([{"role": "system", "content": self._sistema()}, {"role": "system", "content": agora}]
                + self.historico[-n:] + [{"role": "user", "content": pedido + LEMBRETE_IDIOMA}])

    def _guardar(self, pedido, resposta):
        self.historico += [{"role": "user", "content": pedido}, {"role": "assistant", "content": resposta}]
        self.historico = self.historico[-MAX_HISTORICO_NO_ARQUIVO:]
        _gravar_json(ARQ_HISTORICO, self.historico)

    def _corrigir_ingles(self, mensagens, resposta):
        mensagens = mensagens + [{"role": "assistant", "content": resposta},
                                 {"role": "user", "content": "Você respondeu em inglês. Repita a mesma resposta "
                                                             "traduzida para o português do Brasil, só a resposta."}]
        return conversar_ollama(self.config["modelo"], mensagens)

    def perguntar(self, pedido, falar_frase=None):
        """Pergunta a IA. Com falar_frase, cada frase e entregue assim que fica pronta (resposta mais rapida)."""
        nome = _extrair_nome(pedido)
        if nome:
            self.fatos = [f for f in self.fatos if not f.startswith(("O nome do senhor é ", "O nome do meu filho é ", "O nome do usuário é "))]
            self.lembrar(f"O nome do usuário é {nome}")
        mensagens = self._mensagens(pedido)
        modelo = self.config["modelo"]

        if falar_frase is None:
            resposta = conversar_ollama(modelo, mensagens)
            if parece_ingles(resposta):          # respondeu em ingles: pede de novo, em portugues
                resposta = self._corrigir_ingles(mensagens, resposta)
            self._guardar(pedido, resposta)
            return resposta

        completo, pendente, conferido = "", "", False
        for pedaco in conversar_ollama_aos_poucos(modelo, mensagens):
            completo += pedaco
            pendente += pedaco
            if not conferido:                    # espera umas palavras para ver se nao veio em ingles
                if len(completo.split()) < 8:
                    continue
                conferido = True
                if parece_ingles(completo):
                    break
            frases, pendente = separar_frases(pendente)
            for frase in frases:
                falar_frase(frase)
        if parece_ingles(completo):
            completo = self._corrigir_ingles(mensagens, completo)
            pendente = completo
        if pendente.strip():
            falar_frase(pendente.strip())
        resposta = completo.strip()
        self._guardar(pedido, resposta)
        return resposta

def _extrair_nome(pedido):
    for gatilho in ["meu nome é ", "me chamo ", "pode me chamar de "]:
        if gatilho in pedido:
            nome = pedido.split(gatilho, 1)[1].split(",")[0].split(".")[0].strip()
            if 0 < len(nome.split()) <= 3:
                return nome.title()
    return None

# ---------------------------------------------------------------- comandos de memoria por voz
GATILHOS_LEMBRAR = ["lembre-se de que ", "lembre-se que ", "lembre que ", "lembra que ",
                    "guarde que ", "guarda que ", "anote que ", "anota que "]

def comando_memoria(cerebro, pedido):
    """Devolve a frase para o Jarvis falar, ou None se o pedido nao for sobre memoria."""
    for gatilho in GATILHOS_LEMBRAR:
        if pedido.startswith(gatilho) or (" " + gatilho) in pedido:
            fato = pedido.split(gatilho, 1)[1]
            if fato.strip(" ,."):
                cerebro.lembrar(fato)
                return f"Anotado, {NOME}. Não vou esquecer."
    if any(p in pedido for p in ["esqueça tudo", "esquece tudo", "apague sua memória", "apaga sua memória",
                                 "apagar sua memória", "apaga a memória", "apague a memória"]):
        cerebro.esquecer_tudo()
        return f"Memória apagada, {NOME}. Começamos do zero."
    if any(p in pedido for p in ["o que você sabe sobre mim", "o que você lembra sobre mim",
                                 "o que você lembra de mim", "o que você sabe de mim"]):
        if not cerebro.fatos:
            return f"Ainda não guardei nenhum fato sobre você, {NOME}. Diga, Jarvis, lembre que, e o que quiser."
        return f"Você me pediu para lembrar disto, {NOME}: " + "; ".join(cerebro.fatos) + "."
    return None
