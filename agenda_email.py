# Agenda e e-mails por voz, gratis e sem programa extra:
# - Agenda: o "endereco secreto no formato iCal" do Google Agenda (ou de outro calendario).
# - E-mails: Gmail pela "senha de app" (IMAP), so leitura.
# Configure com o configurar_agenda_email.bat; os dados ficam no config_pessoal.json (so no seu PC).
import re
import ssl
import imaplib
import datetime
import email.header
import email.utils
import urllib.request

DIAS = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]


# ---------------------------------------------------------------- agenda
def _hora_falada(momento):
    h, m = momento.hour, momento.minute
    if h == 0:
        base = "à meia-noite"
    elif h == 12:
        base = "ao meio-dia"
    elif h == 1:
        base = "à uma"
    else:
        base = f"às {h}"
    if m == 0:
        return base if h in (0, 1, 12) else base + " horas"
    if m == 30:
        return base + " e meia"
    return f"{base} e {m}"


def baixar_calendario(url):
    url = url.strip().replace("webcal://", "https://")
    req = urllib.request.Request(url, headers={"User-Agent": "Jarvis-assistente/1.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return resp.read()


def eventos_do_dia(dados_ics, dia):
    """Lista (inicio ou None se o dia todo, titulo) dos eventos do dia, ja com os repetidos."""
    import icalendar
    import recurring_ical_events
    calendario = icalendar.Calendar.from_ical(dados_ics)
    lista = []
    for ev in recurring_ical_events.of(calendario).at(dia):
        inicio = ev.get("DTSTART").dt
        titulo = str(ev.get("SUMMARY", "Compromisso sem título")).strip()
        if isinstance(inicio, datetime.datetime):
            if inicio.tzinfo is not None:
                inicio = inicio.astimezone().replace(tzinfo=None)     # para o horario do seu PC
            if inicio.date() != dia:
                continue
            lista.append((inicio, titulo))
        else:
            lista.append((None, titulo))
    lista.sort(key=lambda e: (e[0] is not None, e[0] or datetime.datetime.min))
    return lista


def frase_agenda(eventos, quando):
    if not eventos:
        return f"Você não tem compromissos {quando}."
    partes = []
    for inicio, titulo in eventos[:6]:
        partes.append(f"{titulo}, o dia todo" if inicio is None else f"{_hora_falada(inicio)}, {titulo}")
    total = len(eventos)
    inicio_frase = f"{quando.capitalize()} você tem " + ("um compromisso: " if total == 1 else f"{total} compromissos: ")
    if len(partes) > 1:
        texto = "; ".join(partes[:-1]) + "; e " + partes[-1]
    else:
        texto = partes[0]
    if total > 6:
        texto += f"; e mais {total - 6}"
    return inicio_frase + texto + "."


# ---------------------------------------------------------------- e-mails
def _decodificar(valor):
    partes = []
    for pedaco, codificacao in email.header.decode_header(valor or ""):
        if isinstance(pedaco, bytes):
            partes.append(pedaco.decode(codificacao or "utf-8", "replace"))
        else:
            partes.append(pedaco)
    return " ".join("".join(partes).split())


def emails_nao_lidos(endereco, senha_app, servidor="imap.gmail.com", quantos=3):
    """Devolve (total de nao lidos, [(remetente, assunto), ...] dos mais recentes). So le, nao marca como lido."""
    with imaplib.IMAP4_SSL(servidor, 993, ssl_context=ssl.create_default_context()) as caixa:
        caixa.login(endereco, senha_app.replace(" ", ""))
        caixa.select("INBOX", readonly=True)
        _, dados = caixa.search(None, "UNSEEN")
        ids = dados[0].split()
        recentes = []
        for num in reversed(ids[-quantos:]):
            _, partes = caixa.fetch(num, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT)])")
            cabecalho = email.message_from_bytes(partes[0][1])
            nome, endereco_de = email.utils.parseaddr(_decodificar(cabecalho.get("From")))
            assunto = _decodificar(cabecalho.get("Subject")) or "sem assunto"
            recentes.append((nome or endereco_de.split("@")[0], assunto))
        return len(ids), recentes


def _sem_prefixo(assunto):
    return re.sub(r"^((re|fwd?|enc|res)\s*:\s*)+", "", assunto, flags=re.I)


def frase_emails(total, recentes):
    if total == 0:
        return "Você não tem e-mails novos."
    inicio = "Você tem um e-mail novo" if total == 1 else f"Você tem {total} e-mails não lidos"
    if not recentes:
        return inicio + "."
    itens = [f"de {quem}, sobre {_sem_prefixo(assunto)[:80]}" for quem, assunto in recentes]
    if total == 1:
        return f"{inicio}, {itens[0]}."
    return f"{inicio}. Os mais recentes: " + "; ".join(itens) + "."


# ---------------------------------------------------------------- comando por voz
GATILHOS_AGENDA = ["agenda", "compromisso", "compromissos", "o que eu tenho hoje", "o que tenho hoje",
                   "o que eu tenho amanhã", "o que tenho amanhã", "tenho reunião", "tenho alguma reunião",
                   "minhas reuniões", "minha reunião", "calendário"]
GATILHOS_EMAIL = ["e-mail", "e-mails", "email", "emails", "e mail", "e mails", "caixa de entrada"]
_SOBRE_MEUS_EMAILS = re.compile(r"\b(meus?|novos?|tenho|ler|lê|leia|chegou|chegaram|caixa|lidos?|recebi|alguém)\b")


def quer_agenda(pedido):
    return any(g in pedido for g in GATILHOS_AGENDA)


def quer_emails(pedido):
    """Le os e-mails so quando o pedido e sobre os SEUS e-mails ("tenho e-mails novos?"), e nao,
    por exemplo, quando voce pede ajuda para escrever um e-mail."""
    return "caixa de entrada" in pedido or (any(g in pedido for g in GATILHOS_EMAIL)
                                            and bool(_SOBRE_MEUS_EMAILS.search(pedido))
                                            and not re.search(r"\b(escreve|escrever|escreva|manda|mandar|envia|enviar|responde|responder)\b", pedido))


def comando_agenda_email(pedido, config):
    """Devolve a frase para falar, ou None se o pedido nao for sobre agenda ou e-mail."""
    pede_agenda, pede_email = quer_agenda(pedido), quer_emails(pedido)
    if not (pede_agenda or pede_email):
        return None
    nome = config.get("nome_usuario", "")
    frases = []
    if pede_agenda:
        url = config.get("agenda_ical")
        if not url:
            frases.append(f"{nome}, sua agenda ainda não está ligada. Rode o configurar agenda email ponto bat.")
        else:
            hoje = datetime.date.today()
            if "amanhã" in pedido or "amanha" in pedido:
                dia, quando = hoje + datetime.timedelta(days=1), "amanhã"
            else:
                dia, quando = hoje, "hoje"
            try:
                frases.append(frase_agenda(eventos_do_dia(baixar_calendario(url), dia), quando))
            except Exception:
                frases.append(f"Não consegui ler sua agenda agora, {nome}. Confira a internet.")
    if pede_email:
        endereco, senha = config.get("email_endereco"), config.get("email_senha_app")
        if not (endereco and senha):
            frases.append(f"{nome}, seus e-mails ainda não estão ligados. Rode o configurar agenda email ponto bat.")
        else:
            try:
                total, recentes = emails_nao_lidos(endereco, senha, config.get("email_servidor") or "imap.gmail.com")
                frases.append(frase_emails(total, recentes))
            except imaplib.IMAP4.error:
                frases.append(f"O Gmail recusou a senha de app, {nome}. Rode o configurar agenda email de novo.")
            except Exception:
                frases.append(f"Não consegui ler seus e-mails agora, {nome}. Confira a internet.")
    return " ".join(frases)
