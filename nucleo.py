# Nucleo do Jarvis: configuracao, memoria e conversa com a IA local (Ollama).
# Usado pelo jarvis.py (versao terminal) e pelo jarvis_tela.pyw (versao com circulo).
import os
import json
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
}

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

# ---------------------------------------------------------------- Ollama
class CerebroIndisponivel(Exception):
    """Erro com uma frase pronta para o Jarvis falar."""

def _frase_ollama_fechado():
    return "Senhor, o Ollama não está aberto. Abra o programa Ollama para eu conseguir pensar."

def _frase_modelo_ausente(modelo):
    return f"Senhor, o modelo {modelo} não está baixado. Rode o instalar ponto bat para baixá-lo."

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
        raise CerebroIndisponivel("Desculpe, senhor, o Ollama teve um problema ao responder.") from erro
    except urllib.error.URLError as erro:
        if isinstance(erro.reason, TimeoutError):
            raise CerebroIndisponivel("Desculpe, senhor, demorei demais para pensar. Tente de novo.") from erro
        raise CerebroIndisponivel(_frase_ollama_fechado()) from erro
    except TimeoutError as erro:
        raise CerebroIndisponivel("Desculpe, senhor, demorei demais para pensar. Tente de novo.") from erro

# ---------------------------------------------------------------- cerebro com memoria
INSTRUCOES_MEMORIA = (
    " Você tem memória: lembra das conversas anteriores e dos fatos sobre o senhor listados abaixo. "
    "Se o senhor contar algo importante sobre si, você pode sugerir que ele diga 'Jarvis, lembre que...' "
    "para você guardar para sempre."
)

class Cerebro:
    def __init__(self, personalidade, config):
        self.personalidade = personalidade + INSTRUCOES_MEMORIA
        self.config = config
        self.historico = [m for m in _ler_json(ARQ_HISTORICO, [])
                          if isinstance(m, dict) and m.get("role") in ("user", "assistant")
                          and isinstance(m.get("content"), str)]
        self.fatos = [f for f in _ler_json(ARQ_FATOS, []) if isinstance(f, str)]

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
            texto += "\n\nFatos que o senhor pediu para você lembrar:\n- " + "\n- ".join(self.fatos)
        return texto

    def perguntar(self, pedido):
        nome = _extrair_nome(pedido)
        if nome:
            self.fatos = [f for f in self.fatos if not f.startswith("O nome do senhor é ")]
            self.lembrar(f"O nome do senhor é {nome}")
        agora = ("Informação real do computador agora: " + data_por_extenso(True)
                 + ". Use isso se perguntarem data, dia ou hora; você não sabe nada que aconteceu depois do seu treinamento.")
        n = max(2, int(self.config.get("mensagens_lembradas", 20)))
        mensagens = ([{"role": "system", "content": self._sistema()}, {"role": "system", "content": agora}]
                     + self.historico[-n:] + [{"role": "user", "content": pedido}])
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
                return "Anotado, senhor. Não vou esquecer."
    if any(p in pedido for p in ["esqueça tudo", "esquece tudo", "apague sua memória", "apaga sua memória",
                                 "apagar sua memória", "apaga a memória", "apague a memória"]):
        cerebro.esquecer_tudo()
        return "Memória apagada, senhor. Começamos do zero."
    if any(p in pedido for p in ["o que você sabe sobre mim", "o que você lembra sobre mim",
                                 "o que você lembra de mim", "o que você sabe de mim"]):
        if not cerebro.fatos:
            return "Ainda não guardei nenhum fato sobre o senhor. Diga, Jarvis, lembre que, e o que quiser."
        return "O senhor me pediu para lembrar disto: " + "; ".join(cerebro.fatos) + "."
    return None
