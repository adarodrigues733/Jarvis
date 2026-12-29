# Abrir e fechar programas e pastas por voz.
# "Jarvis, abre o Excel", "abre o Google Chrome", "abre a pasta Downloads", "fecha o Word".
# Programas que nao estao na lista sao procurados nos atalhos do Menu Iniciar.
import os
import re
import difflib
import subprocess
import unicodedata

PASTA_JARVIS = os.path.dirname(os.path.abspath(__file__))


def simples(texto):
    texto = unicodedata.normalize("NFKD", texto.lower()).encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", texto).split())


# nome falado -> (nome bonito, o que abrir, processo para fechar)
PROGRAMAS = {
    "google chrome": ("Google Chrome", "chrome.exe", "chrome.exe"),
    "chrome": ("Google Chrome", "chrome.exe", "chrome.exe"),
    "navegador": ("Google Chrome", "chrome.exe", "chrome.exe"),
    "edge": ("Microsoft Edge", "msedge.exe", "msedge.exe"),
    "firefox": ("Firefox", "firefox.exe", "firefox.exe"),
    "word": ("Word", "winword.exe", "winword.exe"),
    "excel": ("Excel", "excel.exe", "excel.exe"),
    "powerpoint": ("PowerPoint", "powerpnt.exe", "powerpnt.exe"),
    "power point": ("PowerPoint", "powerpnt.exe", "powerpnt.exe"),
    "outlook": ("Outlook", "outlook.exe", "outlook.exe"),
    "bloco de notas": ("Bloco de Notas", "notepad.exe", "notepad.exe"),
    "notepad": ("Bloco de Notas", "notepad.exe", "notepad.exe"),
    "calculadora": ("Calculadora", "calc.exe", "CalculatorApp.exe"),
    "paint": ("Paint", "mspaint.exe", "mspaint.exe"),
    "explorador de arquivos": ("Explorador de Arquivos", "explorer.exe", None),
    "explorador de ficheiros": ("Explorador de Arquivos", "explorer.exe", None),
    "meus arquivos": ("Explorador de Arquivos", "explorer.exe", None),
    "configuracoes": ("Configurações", "ms-settings:", "SystemSettings.exe"),
    "definicoes": ("Configurações", "ms-settings:", "SystemSettings.exe"),
    "gerenciador de tarefas": ("Gerenciador de Tarefas", "taskmgr.exe", "Taskmgr.exe"),
    "gestor de tarefas": ("Gerenciador de Tarefas", "taskmgr.exe", "Taskmgr.exe"),
    "visual studio code": ("VS Code", "code", "Code.exe"),
    "vs code": ("VS Code", "code", "Code.exe"),
    "vscode": ("VS Code", "code", "Code.exe"),
    "prompt de comando": ("Prompt de Comando", "cmd.exe", None),
    "terminal": ("Terminal", "wt.exe", "WindowsTerminal.exe"),
    "spotify": ("Spotify", "spotify:", "Spotify.exe"),
}

# nome falado -> pasta do Windows
PASTAS = {
    "downloads": "shell:Downloads", "transferencias": "shell:Downloads",
    "documentos": "shell:Personal", "meus documentos": "shell:Personal",
    "area de trabalho": "shell:Desktop", "ambiente de trabalho": "shell:Desktop",
    "imagens": "shell:My Pictures", "fotos": "shell:My Pictures",
    "musicas": "shell:My Music", "videos": "shell:My Video",
    "jarvis": PASTA_JARVIS, "do jarvis": PASTA_JARVIS,
}

VERBOS_ABRIR = ["abre", "abrir", "abra", "abri", "inicia", "iniciar", "inicie", "executa", "executar", "execute",
                "liga", "ligar", "entra no", "entra na", "entrar no"]
VERBOS_FECHAR = ["fecha", "fechar", "feche", "encerra", "encerrar", "encerre", "sai do", "sair do"]


ARTIGO = {"Calculadora": "a", "Configurações": "as"}


def com_artigo(bonito):
    return f"{ARTIGO.get(bonito, 'o')} {bonito}"


def _resto_depois(pedido, verbos):
    """'jarvis abre o google chrome por favor' -> 'google chrome'."""
    texto = " " + simples(pedido) + " "
    for verbo in sorted(verbos, key=len, reverse=True):
        marca = " " + simples(verbo) + " "
        if marca in texto:
            resto = texto.split(marca, 1)[1]
            resto = re.sub(r"\b(por favor|pra mim|para mim|agora|ai)\b", " ", resto)
            resto = re.sub(r"^(o|a|os|as|um|uma|meu|minha|programa|aplicativo|app)\s+", "", resto.strip())
            resto = re.sub(r"^(o|a)\s+", "", resto.strip())
            return " ".join(resto.split())
    return None


def _atalhos_menu_iniciar():
    pastas = [os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs"),
              os.path.join(os.environ.get("PROGRAMDATA", ""), r"Microsoft\Windows\Start Menu\Programs")]
    atalhos = {}
    for pasta in pastas:
        for raiz, _, arquivos in os.walk(pasta):
            for nome in arquivos:
                if nome.lower().endswith((".lnk", ".url")):
                    chave = simples(os.path.splitext(nome)[0])
                    if "uninstall" in chave or "desinstalar" in chave:
                        continue
                    atalhos.setdefault(chave, os.path.join(raiz, nome))
    return atalhos


def _achar_atalho(nome, atalhos):
    if not nome:
        return None
    if nome in atalhos:
        return atalhos[nome]
    contem = [a for a in atalhos if nome in a.split() or (len(nome) > 3 and nome in a)]
    if contem:
        return atalhos[min(contem, key=len)]
    parecido = difflib.get_close_matches(nome, list(atalhos), n=1, cutoff=0.75)
    return atalhos[parecido[0]] if parecido else None


def _abrir(alvo):
    if alvo.startswith("shell:") or os.path.isdir(alvo):
        subprocess.Popen(["explorer", alvo])
    else:
        os.startfile(alvo)


def _pasta_por_nome(nome):
    """Procura uma pasta com esse nome na sua pasta de usuario, Area de Trabalho e Documentos."""
    casa = os.path.expanduser("~")
    lugares = [casa] + [os.path.join(casa, p) for p in ("Desktop", "Documents", "OneDrive", "OneDrive\\Desktop",
                                                         "OneDrive\\Documents", "OneDrive\\Ambiente de Trabalho")]
    candidatas = {}
    for lugar in lugares:
        try:
            for item in os.listdir(lugar):
                caminho = os.path.join(lugar, item)
                if os.path.isdir(caminho) and not item.startswith("."):
                    candidatas.setdefault(simples(item), caminho)
        except OSError:
            pass
    if nome in candidatas:
        return candidatas[nome]
    parecido = difflib.get_close_matches(nome, list(candidatas), n=1, cutoff=0.75)
    return candidatas[parecido[0]] if parecido else None


def comando_programa(pedido, nome_usuario=""):
    """Devolve a frase para o Jarvis falar, ou None se o pedido nao for para abrir/fechar programa ou pasta."""
    fechar = _resto_depois(pedido, VERBOS_FECHAR)
    if fechar:
        for falado, (bonito, _, processo) in sorted(PROGRAMAS.items(), key=lambda x: -len(x[0])):
            if falado in fechar and processo:
                resultado = subprocess.run(["taskkill", "/IM", processo], capture_output=True, text=True)
                if resultado.returncode == 0:
                    return f"Fechando {com_artigo(bonito)}."
                return f"{com_artigo(bonito).capitalize()} não está aberto, {nome_usuario}."
        return None

    nome = _resto_depois(pedido, VERBOS_ABRIR)
    if not nome:
        return None

    # pastas: "abre a pasta downloads", "abre os documentos"
    sem_pasta = re.sub(r"^(?:as?\s+)?pastas?\b(?:\s+(?:de|do|da|dos|das)\b)?\s*", "", nome).strip()
    eh_pasta = sem_pasta != nome
    for falado, alvo in PASTAS.items():
        if sem_pasta == falado or (eh_pasta and falado in sem_pasta):
            _abrir(alvo)
            return f"Abrindo a pasta {sem_pasta}."
    if eh_pasta:
        caminho = _pasta_por_nome(sem_pasta)
        if caminho:
            _abrir(caminho)
            return f"Abrindo a pasta {os.path.basename(caminho)}."
        return f"Não encontrei a pasta {sem_pasta}, {nome_usuario}."

    # programas conhecidos
    for falado, (bonito, alvo, _) in sorted(PROGRAMAS.items(), key=lambda x: -len(x[0])):
        if re.search(r"\b" + re.escape(falado) + r"\b", nome):
            try:
                _abrir(alvo)
                return f"Abrindo {com_artigo(bonito)}."
            except OSError:
                atalho = _achar_atalho(simples(bonito), _atalhos_menu_iniciar())
                if atalho:
                    os.startfile(atalho)
                    return f"Abrindo {com_artigo(bonito)}."
                return f"Não encontrei {com_artigo(bonito)} instalado neste computador, {nome_usuario}."

    # qualquer outro programa: procura no Menu Iniciar
    atalho = _achar_atalho(nome, _atalhos_menu_iniciar())
    if atalho:
        os.startfile(atalho)
        return f"Abrindo o {os.path.splitext(os.path.basename(atalho))[0]}."
    return None
