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
    return config

# ---------------------------------------------------------------- data
DIAS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
         "setembro", "outubro", "novembro", "dezembro"]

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

def gerar_fala(texto, arquivo, config):
    """Grava em 'arquivo' o mp3 da fala com a voz natural (edge-tts).
    Se o servidor recusar o ajuste de tom/velocidade ("No audio was received"), tenta de novo
    sem os ajustes e, por fim, com a voz masculina padrao. Se tudo falhar, levanta o ultimo erro."""
    import asyncio
    import edge_tts
    voz = config.get("voz", "pt-BR-AntonioNeural")
    velocidade, tom = ajuste_voz(config)
    tentativas = [(voz, {"rate": velocidade, "pitch": tom}), (voz, {"rate": velocidade}), (voz, {}),
                  ("pt-BR-AntonioNeural", {})]
    if ULTIMA_VOZ_OK.get("chave") in range(len(tentativas)):
        tentativas.insert(0, tentativas[ULTIMA_VOZ_OK["chave"]])
    ultimo_erro = None
    for n, (nome, ajustes) in enumerate(tentativas):
        try:
            asyncio.run(edge_tts.Communicate(texto, nome, **ajustes).save(arquivo))
            if os.path.getsize(arquivo) > 0:
                if n > 0 and "chave" not in ULTIMA_VOZ_OK:
                    ULTIMA_VOZ_OK["chave"] = n
                return
        except Exception as erro:
            ultimo_erro = erro
    raise ultimo_erro or RuntimeError("a voz natural nao gerou audio")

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
    return "Filho, o Ollama não está aberto. Abra o programa Ollama para eu conseguir pensar."

def _frase_modelo_ausente(modelo):
    return f"Filho, o modelo {modelo} não está baixado. Rode o instalar ponto bat para baixá-lo."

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

def conversar_ollama(modelo, mensagens):
    dados = json.dumps({"model": modelo, "messages": mensagens, "stream": False}).encode("utf-8")
    req = urllib.request.Request(OLLAMA + "/api/chat", data=dados,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            return json.loads(resp.read())["message"]["content"].strip()
    except urllib.error.HTTPError as erro:
        if erro.code == 404:
            raise CerebroIndisponivel(_frase_modelo_ausente(modelo)) from erro
        raise CerebroIndisponivel("Desculpe, filho, o Ollama teve um problema ao responder.") from erro
    except urllib.error.URLError as erro:
        if isinstance(erro.reason, TimeoutError):
            raise CerebroIndisponivel("Desculpe, filho, demorei demais para pensar. Tente de novo.") from erro
        raise CerebroIndisponivel(_frase_ollama_fechado()) from erro
    except TimeoutError as erro:
        raise CerebroIndisponivel("Desculpe, filho, demorei demais para pensar. Tente de novo.") from erro

# ---------------------------------------------------------------- cerebro com memoria
INSTRUCOES_MEMORIA = (
    " Você tem memória: lembra das conversas anteriores e dos fatos sobre o seu filho (o usuário) listados abaixo. "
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
        self.config = config
        self.historico = _limpar_historico(
            [m for m in _ler_json(ARQ_HISTORICO, [])
             if isinstance(m, dict) and m.get("role") in ("user", "assistant")
             and isinstance(m.get("content"), str)])
        self.fatos = [f.replace("O nome do senhor é ", "O nome do meu filho é ")
                      for f in _ler_json(ARQ_FATOS, []) if isinstance(f, str)]
        for m in self.historico:             # conversas antigas: troca "senhor" por "filho" para ele nao imitar
            if m["role"] == "assistant":
                m["content"] = re.sub(r"\b[Ss]enhor\b", lambda x: "Filho" if x.group()[0] == "S" else "filho",
                                      m["content"])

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
            texto += "\n\nFatos que o seu filho pediu para você lembrar:\n- " + "\n- ".join(self.fatos)
        return texto

    def perguntar(self, pedido):
        nome = _extrair_nome(pedido)
        if nome:
            self.fatos = [f for f in self.fatos if not f.startswith(("O nome do senhor é ", "O nome do meu filho é "))]
            self.lembrar(f"O nome do meu filho é {nome}")
        agora = ("Informação real do computador agora: " + data_por_extenso(True)
                 + ". Use isso se perguntarem data, dia ou hora; você não sabe nada que aconteceu depois do seu treinamento.")
        n = max(2, int(self.config.get("mensagens_lembradas", 20)))
        mensagens = ([{"role": "system", "content": self._sistema()}, {"role": "system", "content": agora}]
                     + self.historico[-n:] + [{"role": "user", "content": pedido + LEMBRETE_IDIOMA}])
        resposta = conversar_ollama(self.config["modelo"], mensagens)
        if parece_ingles(resposta):          # respondeu em ingles: pede de novo, em portugues
            mensagens += [{"role": "assistant", "content": resposta},
                          {"role": "user", "content": "Você respondeu em inglês. Repita a mesma resposta "
                                                      "traduzida para o português do Brasil, só a resposta."}]
            resposta = conversar_ollama(self.config["modelo"], mensagens)
        self.historico += [{"role": "user", "content": pedido}, {"role": "assistant", "content": resposta}]
        self.historico = self.historico[-MAX_HISTORICO_NO_ARQUIVO:]
        _gravar_json(ARQ_HISTORICO, self.historico)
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
                return "Anotado, filho. Não vou esquecer."
    if any(p in pedido for p in ["esqueça tudo", "esquece tudo", "apague sua memória", "apaga sua memória",
                                 "apagar sua memória", "apaga a memória", "apague a memória"]):
        cerebro.esquecer_tudo()
        return "Memória apagada, filho. Começamos do zero."
    if any(p in pedido for p in ["o que você sabe sobre mim", "o que você lembra sobre mim",
                                 "o que você lembra de mim", "o que você sabe de mim"]):
        if not cerebro.fatos:
            return "Ainda não guardei nenhum fato sobre você, filho. Diga, Jarvis, lembre que, e o que quiser."
        return "Você me pediu para lembrar disto, filho: " + "; ".join(cerebro.fatos) + "."
    return None
