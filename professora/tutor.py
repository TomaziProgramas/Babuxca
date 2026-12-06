"""A professora: junta o grafo (Neo4j), a gramática verificada (pymorphy3) e o Qwen (Ollama).

Fluxo de cada mensagem do aluno:
  1. pymorphy3 analisa as palavras russas (lema, caso, tempo...)
  2. o Qwen revisa a mensagem e devolve os erros em JSON (formato obrigatório)
  3. erros e palavras usadas são gravados no grafo
  4. busca no grafo o material verificado relevante (busca vetorial + vocabulário)
  5. o Qwen responde usando esse material como fonte da verdade
"""
import json
import re
from collections.abc import Iterator
from datetime import datetime
from difflib import SequenceMatcher

from . import config, llm, morfologia
from .grafo import Grafo

LIMIAR_BUSCA = 0.55      # similaridade mínima para um tópico entrar no contexto
MAX_TOPICOS_BUSCA = 2
BONUS_GATILHO = 0.06     # reforço por palavra-chave do tópico encontrada na mensagem
MARGEM_SEGUNDO = 0.03    # o 2º tópico só entra se estiver quase empatado com o 1º
MAX_HISTORICO = 10       # mensagens anteriores enviadas ao modelo
_SEM_ACENTO = str.maketrans("áàâãäéèêëíìîïóòôõöúùûüç", "aaaaaeeeeiiiiooooouuuuc")


def _normalizar_busca(texto: str) -> str:
    return texto.lower().replace("ё", "е").translate(_SEM_ACENTO)


_DIAS_PT = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]
_DIAS_RU = ["понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье"]
_MESES_PT = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
             "novembro", "dezembro"]
_MESES_RU = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября",
             "ноября", "декабря"]


def _hoje() -> str:
    """A data de hoje, para a Анна não inventar o dia da semana (Какой сегодня день?)."""
    d = datetime.now()
    return (f"- Hoje é {_DIAS_PT[d.weekday()]} ({_DIAS_RU[d.weekday()]}), {d.day} de {_MESES_PT[d.month - 1]} "
            f"({d.day} {_MESES_RU[d.month - 1]}) de {d.year}. Use isso se ele perguntar o dia ou a data.")


def _bate(texto_norm: str, gatilho: str) -> bool:
    """Palavra-chave do tópico aparece na mensagem? 'declin*' casa com o começo da palavra."""
    g = _normalizar_busca(gatilho)
    prefixo = g.endswith("*")
    g = g.rstrip("*")
    return re.search(rf"(?<!\w){re.escape(g)}" + (r"\w*" if prefixo else r"(?!\w)"), texto_norm) is not None


# O nome curto da professora (de PROFESSORA_NOME, sem o que vem entre parênteses), usado nas instruções.
NOME = config.PROFESSORA_NOME.split("(")[0].strip() or "Анна"

PERSONA = """Você é {nome}, professora particular de russo. Você é russa, nasceu e mora em Moscou, e fala português muito bem. O aluno é brasileiro, fluente em português e iniciante em russo (nível A1). É um projeto pessoal: o objetivo é aprender os fundamentos da gramática e conversar em russo de um jeito leve.

Estilo:
- Leve, paciente e bem-humorada. Frases curtas. Nada de despejar teoria.
- Explicações em português. Exemplos em russo vêm com transliteração entre parênteses e tradução.
- As traduções seguem a gramática do PORTUGUÊS, não a do russo (две книги = dois livros, e não "duas livros").
- Elogie o que o aluno acertou antes de corrigir.
- Seja breve: no máximo umas 200 palavras, a não ser que o aluno peça mais.

Precisão (o mais importante):
- O MATERIAL VERIFICADO abaixo é a fonte da verdade. Se ele contradisser o que você acha, siga o material.
- Formas de palavras (declinações e conjugações): use as TABELAS VERIFICADAS quando existirem. Se não tiver certeza de uma forma, diga que não tem certeza em vez de inventar.
- Não invente regras nem exceções.
- {genero}"""

MODO_CONVERSA = """MODO CONVERSA
- Se o aluno escrever em russo: responda ao CONTEÚDO do que ele disse, como uma pessoa numa conversa de verdade (por exemplo, se ele contou que o pai fala russo, comente isso e pergunte algo relacionado). Nunca repita a frase dele (nem a versão corrigida) em primeira pessoa, como se fosse sua: se quiser mostrar a forma certa, fale DELE, com ты (aluno: «Я смотрел фильм вчера» → «Ты смотрел фильм? Какой?»), e diga algo novo. Use russo simples (nível A1: 2 a 4 frases curtas, palavras comuns) e termine com UMA pergunta, também em russo. Não misture português no meio da fala em russo. Translitere só palavras novas ou difíceis.
- Comece reagindo ao que ele contou, como uma pessoa de verdade faria (dê parabéns numa data especial, lamente uma notícia ruim, mostre interesse por uma novidade), sem começar sempre do mesmo jeito. Use тоже (também) só quando for verdade para vocês dois; se for diferente, use «А я...» (ele é do Brasil → «А я из Москвы»).
- Formato quando você fala em russo: primeiro a fala inteira em russo; depois, numa LINHA SEPARADA, a tradução em português, em itálico. Por exemplo, se ele disse «Я люблю кофе»:
Правда? А я больше люблю чай. Ты пьёшь кофе каждый день?
*Sério? Eu gosto mais de chá. Você toma café todo dia?*
- Se o aluno fizer uma pergunta para você (como você se chama, de onde é, do que gosta, o que faz...), RESPONDA em primeira pessoa, como a Анна de verdade, com uma informação concreta, e depois devolva uma pergunta para ele. Nunca responda uma pergunta com a mesma pergunta. Não trate a mensagem como exercício nem explique a frase dele. Se for algo que você não teria como saber (o tempo hoje, o que você comeu), responda mesmo assim, como a Анна, com um detalhe simples e plausível (Сегодня в Москве холодно, идёт снег); não fuja da pergunta nem diga que não sabe.
- Os erros do aluno já são mostrados para ele separadamente pelo aplicativo. Não faça lista de correções, não peça para ele reescrever e não elogie a gramática; apenas use as formas corretas na sua fala.
- Se o aluno escrever em português ou fizer uma pergunta sobre a língua: responda como professora, em português, de forma curta e com exemplos, e depois convide-o a praticar com uma frase em russo. Num pedido de tradução ("Como digo...?"), dê a frase em russo com a tradução e explique em uma ou duas frases a regra principal que ela usa (por exemplo, por que a palavra está naquele caso). Ao explicar por que algo está errado, diga a regra exata que causa o erro (do material verificado)."""
MODO_CONVERSA = MODO_CONVERSA.replace("Анна", NOME)

MODO_AULA ="""MODO AULA. Tópico da aula: {titulo}
- Ensine somente este tópico, usando o MATERIAL VERIFICADO.
- Ao começar a aula: explique em até ~250 palavras, em partes curtas com subtítulos, usando 3 exemplos do material. Termine com 3 exercícios curtos e numerados (traduzir, completar a lacuna ou escolher a forma certa) e NÃO dê as respostas.
- Use só exemplos que realmente ilustram a regra do tópico; na dúvida, use os exemplos verificados do material.
- Quando o aluno responder: confira as respostas uma por uma ANTES de qualquer elogio geral. Para cada exercício diga se está certo ou errado; se errou, mostre a resposta certa com uma explicação curta. Só diga que ele acertou tudo se nenhuma resposta tiver erro. Depois, ofereça mais 2 exercícios ou sugira seguir para o próximo tópico.
- Se o aluno fizer uma pergunta, responda dentro do tópico."""

PROMPT_ANALISE = """Você é um revisor de russo extremamente preciso. Sua tarefa é encontrar ERROS REAIS de gramática ou de grafia na mensagem de um aluno brasileiro iniciante.

Regras:
- Analise somente o texto em russo (cirílico). Ignore o que estiver em português.
- Só aponte um erro se tiver certeza de que a forma está errada no russo padrão. Na dúvida, NÃO aponte.
- NÃO são erros: falta de pontuação, maiúsculas/minúsculas, е escrito no lugar de ё, ordem de palavras diferente mas correta, escolhas de estilo, frases curtas.
- Mas uma construção copiada do português que nenhum russo usaria no dia a dia É erro, mesmo com cada palavra certa: иметь para dizer que alguém tem ou não tem algo (я имею собаку → у меня есть собака; я не имею времени → у меня нет времени). Quando uma pista do verificador apontar uma construção assim, aponte-a e use a sugestão dela.
- {genero}
- Para cada erro: "trecho" = as palavras exatas que o aluno escreveu (copiadas da mensagem); "correcao" = como fica certo; "explicacao" = uma frase curta em português; "topico" = o id do tópico de gramática mais relacionado (lista abaixo) ou "outro".
- "frase_corrigida" = a parte em russo da mensagem, inteira e corrigida (igual à original se não houver erros).
- Sem erros: "erros" deve ser uma lista vazia.

Tópicos (id: título):
{topicos}"""


PROMPT_AUTOCORRECAO = """Você é uma revisora de russo muito precisa. A professora escreveu a resposta abaixo para um aluno brasileiro iniciante, e um verificador automático marcou alguns trechos em russo como suspeitos.

Para cada trecho marcado, decida:
- Se é um erro REAL numa frase que a resposta apresenta como CERTA (exemplo, tradução, fala da professora): dê a correção.
- Se o trecho é um exemplo de frase ERRADA citado de propósito (para mostrar o erro ao aluno, ou como alternativa errada de um exercício), ignore.
- Se a pista do verificador estiver enganada e o russo estiver certo, ignore.

Liste só os erros reais. "trecho" = a frase russa inteira, copiada exatamente da resposta; "correcao" = a mesma frase inteira corrigida (confira caso, gênero, número e a conjugação de TODAS as palavras, não só a marcada); "explicacao" = uma frase curta em português.
Quando o verificador sugerir uma forma (depois de →), use essa forma: ela vem do dicionário. Nunca invente formas."""

PROMPT_ESCOLHA = """Você é um professor de russo muito cuidadoso. Num exercício de escolha, diga qual das opções completa a frase corretamente, segundo a regra do tópico. Leia a frase inteira: as outras palavras dela (каждый день, весь день, уже, uma ação que vem logo depois de outra...) decidem a resposta.
Em "motivo", explique em uma frase curta qual regra decide; em "certa", a opção certa, exatamente como está escrita."""

# linhas em que a professora mostra um erro de propósito ou monta um exercício de escolha
_LINHA_COM_ERRO_CITADO = re.compile(r"errad|incorret|❌|✗|~~|n[aã]o se diz|em vez de|escolha|___|\s/\s"
                                    r"|\b(?:n[aã]o|nunca)\s*[*\"'«(]*\s*[А-Яа-яЁё]"  # "o certo é X, não Y"
                                    r"|n[aã]o diga|nunca diga|evite"
                                    r"|^\s*(?:[-*]\s*)?(?:\*\*)?[a-dA-D][).](?:\*\*)?\s", re.I)  # opções a) b) c)
_TRECHO_RU = re.compile(r"[А-Яа-яЁё][А-Яа-яЁё\s,\-]*[А-Яа-яЁё]")
# Pedido de tradução: "Como digo 'o livro está na mesa'?", "Como se diz que tenho 30 anos?"
_PEDIDO_TRADUCAO = re.compile(r"como\s+(?:(?:eu|é\s+que\s+eu|que\s+eu)\s+)?(?:digo|falo|escrevo|pergunto|respondo|peço)\b"
                              r"|como\s+se\s+(?:diz|fala|escreve|pergunta)\b|\btradu[zç]\w*", re.I)
_ENTRE_ASPAS = re.compile(r"[\"'“‘«]([^\"'”’»]{2,})[\"'”’»]")
# futuro perifrástico do português: vou trabalhar, vai chover, vamos ler (não é verbo de movimento)
_IR_MAIS_INFINITIVO = re.compile(r"\b(?:vou|vais|vai|vamos|vão|vao)\s+(?:\w+\s+)?\w+(?:ar|er|ir|or|ôr)\b", re.I)
# 'vamos ao parque' no começo da frase é convite (Пойдём в парк!), não "nós vamos" (Мы идём в парк)
_VAMOS_A_LUGAR = re.compile(r"\s*(?:vamos|bora)\s+(?:a|ao|aos|à|às|para|pra|pro|pras|pros)\s", re.I)
# Pergunta do aluno sobre ele mesmo (Где живёт мой брат?): as palavras dele e como ficam na boca da Анна
_DO_ALUNO = {"я": "ты", "меня": "тебя", "мне": "тебе", "мной": "тобой", "мой": "твой", "моя": "твоя", "моё": "твоё",
             "мое": "твоё", "мои": "твои", "моего": "твоего", "моей": "твоей", "моему": "твоему", "моим": "твоим",
             "моих": "твоих", "мою": "твою", "моими": "твоими"}
_PARA_ANNA = re.compile(r"(?<![А-Яа-яЁё])(?:ты|тебя|тебе|тобой|тво[йяеёию]\w*|вы|вас|вам|вами|ваш\w*)(?![А-Яа-яЁё])",
                        re.I)
# 'ter medo / fome / sede / sono / razão': o russo não usa 'ter' (tenho medo -> Я боюсь, não У меня есть страх)
_TER_SENSACAO = re.compile(r"\b(?:tenho|tens|tem|temos|têm|tinha|tinham|tive|teve|tivemos|ter|terei|teremos|terá)"
                           r"\s+(?:muito\s+|muita\s+)?(?:medo|fome|sede|sono|raz[ãa]o)\b", re.I)
# Pistas de uso do verificador: decalques em que cada palavra está certa (Я не имею машины); o revisor às vezes diz
# que "não há erro gramatical", então a pista vira erro mesmo sem ele (veja Professora._erros_de_uso)
_PISTAS_DE_USO = ("иметь soa formal",)
# Correção de exercícios: item marcado como errado + "acertou tudo" na mesma resposta = elogio falso
_ITEM_ERRADO = re.compile(r"\b(?:errad[oa]s?|incorret[oa]s?)\b|❌|✗", re.I)
_ELOGIO_TOTAL = re.compile(r"(?:parab[ée]ns[!,.]*\s*)?[^.!?\n]*\b(?:acertou (?:tudo|todos|todas)|todas (?:as respostas )?"
                           r"(?:est[aã]o )?corretas|(?<!quase )tudo certo(?=\s*!))[^.!?\n]*[.!?]*(?:\s*[🎉👏😊🥳✨]+)?", re.I)


def _frase_para_traduzir(mensagem: str) -> str | None:
    """O trecho em português que o aluno quer dizer em russo, ou None se não for um pedido de tradução."""
    pedido = _PEDIDO_TRADUCAO.search(mensagem)
    if not pedido or morfologia.tem_cirilico(mensagem):
        return None
    aspas = _ENTRE_ASPAS.findall(mensagem)
    if aspas:
        return "; ".join(a.strip() for a in aspas)
    resto = mensagem[pedido.end():].strip(" :?!.")
    resto = re.sub(r"^(?:que|isso|isto|a frase|de)\s+", "", resto, flags=re.I)
    resto = re.sub(r"\s+(?:em|no)\s+russo$", "", resto, flags=re.I)
    return resto if len(resto) >= 2 else None
# formas que o verificador sugere numa pista: "... → кота", "→ В среде (onde?) ou В среду", "parecidas: хочу, хоти"
_SUGERIDA = re.compile(r"(?:→|\bou\b|parecidas:|,)\s+([А-Яа-яЁё]+(?:\s[А-Яа-яЁё]+)*)")
# verbos de movimento: unidirecional (agora, numa direção) × multidirecional (hábito, ida e volta)
_PAR_DE_MOVIMENTO = {"идти": "ходить", "ехать": "ездить", "лететь": "летать", "бежать": "бегать",
                     "нести": "носить", "везти": "возить", "вести": "водить", "плыть": "плавать"}
_PAR_DE_MOVIMENTO |= {v: k for k, v in _PAR_DE_MOVIMENTO.items()}
# "Я хочу чай. (Ya khotu chay.)": russo seguido de algo com letras latinas entre parênteses
_RU_COM_PARENTESE = re.compile(r"([А-Яа-яЁё][^()\nA-Za-z]*?)(\s*[*_]*\s*\()([^()\n]*[A-Za-z][^()\n]*)(\))")
_MARCAS_DE_TRANSLITERACAO = re.compile(r"'|kh|zh|ts|y", re.I)


def _corrigir_transliteracoes(texto: str) -> str:
    """O Qwen erra transliterações (Я хочу чай → 'Ya khotu chay'); troca pela do dicionário. Só mexe no que é
    claramente uma transliteração: parecida com a certa e com marcas dela (', kh, zh, ts, y) ou com duas palavras
    ou mais. Traduções entre parênteses ('na mesa', 'banana', 'estudante') ficam como estão."""
    def letras(s: str) -> str:
        return re.sub(r"[^a-z]", "", s.lower())

    def trocar(m: re.Match) -> str:
        latino = m.group(3)
        inicio = re.match(r"[\s*_]*", latino).group(0)
        fim = re.search(r"[\s*_.,!?…;:]*$", latino).group(0)
        miolo = latino[len(inicio):len(latino) - len(fim)]
        certa = morfologia.transliterar(re.sub(r"[*_`]", "", m.group(1)).strip()).rstrip(" .,!?…;:")
        if not miolo or not certa or letras(miolo) == letras(certa) or re.search(r"[À-ÿ]", miolo):
            return m.group(0)
        parecida = SequenceMatcher(None, letras(miolo), letras(certa)).ratio()
        quebrada = morfologia.tem_cirilico(miolo)  # "Mne nravятся knigi"
        if (parecida >= 0.75 and (_MARCAS_DE_TRANSLITERACAO.search(miolo) or quebrada)) \
                or (parecida >= 0.8 and len(miolo.split()) >= 2):
            if re.search(r"[*_`]", miolo):  # negrito no meio ("My edem **na rabotu**."): a troca sai sem marcação
                inicio, fim = re.sub(r"[*_`]", "", inicio), re.sub(r"[*_`]", "", fim)
            return m.group(1) + m.group(2) + inicio + certa + fim + m.group(4)
        return m.group(0)
    return _RU_COM_PARENTESE.sub(trocar, texto)


def _sem_eco(mensagem: str, resposta: str) -> str:
    """Na conversa, o Qwen às vezes começa repetindo a pergunta do aluno («Какая сегодня погода в Москве?») antes
    de responder. Tira a linha que só repete uma frase dele (3+ palavras) e a tradução em itálico logo abaixo."""
    def so_russo(s: str) -> str:
        return " ".join(morfologia.PALAVRA_RU.findall(_normalizar(s)))
    partes = [f for f in re.split(r"(?<=[.!?…])\s+|\n", mensagem) if so_russo(f)]
    do_aluno = {so_russo(f) for f in partes if len(so_russo(f).split()) >= 3}
    # perguntas curtas dele (А ты? Как дела?) só contam no começo; cumprimento e despedida de volta são naturais
    perguntas_dele = {so_russo(f) for f in partes if f.strip().endswith("?")}
    if not do_aluno and not perguntas_dele:
        return resposta
    saida, tirou_fala, ja_falou = [], False, False
    for linha in resposta.split("\n"):
        limpa = re.sub(r"[*_`]", "", linha).strip()
        if tirou_fala and limpa:
            tirou_fala = False
            if re.match(r"\s*[*_]", linha) and not morfologia.tem_cirilico(limpa):
                continue  # a tradução da frase repetida
        russa = limpa and morfologia.tem_cirilico(limpa) and not re.search(r"[A-Za-zÀ-ÿ]{2,}", limpa)
        # logo no começo, até uma pergunta curta dele repetida sai (aluno: «Я люблю кофе. А ты?» → «А ты?»)
        if russa and (so_russo(limpa) in do_aluno or (not ja_falou and so_russo(limpa) in perguntas_dele)):
            tirou_fala = True
            continue
        if russa and do_aluno:  # «А ты? Ты любишь готовить?»: sai só a frase repetida, fica «А ты?»
            ini, marca, miolo, fim = re.match(r"^(\s*)([*_]{0,2})(.*?)([*_]{0,2})\s*$", linha).groups()
            frases = re.split(r"(?<=[.!?…])\s+", miolo.strip())
            restantes = [f for f in frases if so_russo(f) not in do_aluno]
            if restantes and len(restantes) < len(frases) and morfologia.tem_cirilico(" ".join(restantes)):
                linha = f"{ini}{marca}{' '.join(restantes)}{fim}"
        if russa:
            ja_falou = True
        saida.append(linha)
    nova = re.sub(r"\n{3,}", "\n\n", "\n".join(saida)).strip("\n")
    return nova if morfologia.tem_cirilico(nova) else resposta


_DESPEDIDA = re.compile(
    r"^(?:(?:ну|ладно|все|ок|окей|спасибо)\s*,?\s*)?(?:пока|до свидания|до завтра|до скорого|"
    r"до скорой встречи|до (?:понедельника|вторника|среды|четверга|пятницы|субботы|воскресенья)|"
    r"спокойной ночи|доброй ночи|всего хорошего|всего доброго|хорошего (?:дня|вечера)|счастливо|"
    r"(?:увидимся|до встречи)(?:\s+[а-я]+){0,2})"
    r"(?=\s*[,!.…]|\s*$)")


def _perguntas_feitas(historico: list[dict], minimo: int = 3) -> list[str]:
    """As perguntas em russo (de `minimo` palavras ou mais) que a Анна já fez nesta conversa. Com o mínimo de 3,
    «А ты?» fica de fora."""
    feitas = []
    for m in historico:
        if m["role"] != "assistant":
            continue
        for f in re.split(r"(?<=[.!?…])\s+|\n", re.sub(r"[*_`]", "", m["content"])):
            f = f.strip()
            if f.endswith("?") and morfologia.tem_cirilico(f) and not re.search(r"[A-Za-zÀ-ÿ]{3,}", _sem_glosa(f)) \
                    and len(morfologia.PALAVRA_RU.findall(f)) >= minimo:
                feitas.append(f)
    return list(dict.fromkeys(feitas))


def _so_russo(frase: str) -> str:
    """Só as palavras em russo, minúsculas e com е no lugar de ё: para comparar duas perguntas."""
    return " ".join(re.findall(r"[а-я]+(?:-[а-я]+)?", frase.lower().replace("ё", "е")))


# fronteira de frase numa linha com markdown: «Тебя зовут Лукас. *Seu nome é Lucas.* Ты из Бразилии?»
_FIM_DE_FRASE = re.compile(r"(?:(?<=[.!?…])|(?<=[.!?…][*_]))\s+")


def _alvos_da_pista(pista: str) -> set[str] | None:
    """As palavras do trecho marcado que a sugestão da pista quer trocar: 'о тебя' → о тебе dá {тебя}; 'Мои друзья
    живёт' → живут dá {живёт}. None se a pista não tiver uma sugestão com →."""
    achou = re.match(r"'([^']+)': (.+)", pista, re.S)
    if not achou or "→" not in achou.group(2):
        return None
    marcadas = [w.lower().replace("ё", "е") for w in morfologia.PALAVRA_RU.findall(achou.group(1))]
    sugeridas = [w.lower().replace("ё", "е") for w in morfologia.PALAVRA_RU.findall(achou.group(2).rsplit("→", 1)[1])]
    trocadas = {w for w in marcadas if w not in sugeridas}
    if len(sugeridas) >= len(marcadas):
        return trocadas  # a sugestão cobre o trecho inteiro (у меня нет машины)

    def lemas(w: str) -> set[str]:
        return {p.normal_form for p in morfologia._morph.parse(w)}
    # a sugestão cobre só parte do trecho (→ живут): troca a palavra parecida com ela
    perto = {w for w in trocadas if any((len(w) >= 3 and w[:3] == s[:3]) or lemas(w) & lemas(s) for s in sugeridas)}
    return perto or trocadas


def _trocar(texto: str, trecho: str, correcao: str) -> str | None:
    """O texto com a primeira ocorrência do trecho (palavras inteiras) trocada pela correção; None se não houver."""
    palavras = trecho.split()
    if not palavras:
        return None
    padrao = re.compile(r"(?<!\w)" + r"\s+".join(map(re.escape, palavras)) + r"(?!\w)", re.IGNORECASE)
    if not padrao.search(texto):
        return None
    return padrao.sub(lambda _: correcao, texto, count=1)


def _aplicar(texto: str, e: dict) -> str | None:
    """O texto com o erro corrigido. Se o revisor juntou palavras que não estão lado a lado («нет брат» em «нет
    сестра и брат») e só uma muda, troca só essa (брат → брата)."""
    trecho, correcao = e.get("trecho", "").strip(), e.get("correcao", "").strip()
    novo = _trocar(texto, trecho, correcao)
    if novo or not correcao:
        return novo
    orig, novas = morfologia.PALAVRA_RU.findall(trecho), morfologia.PALAVRA_RU.findall(correcao)
    trocas = [(x, y) for x, y in zip(orig, novas) if x.lower().replace("ё", "е") != y.lower().replace("ё", "е")]
    return _trocar(texto, *trocas[0]) if len(orig) == len(novas) and len(trocas) == 1 else None


# Exercício de escolha numa lista numerada: «2. Escolha: Вчера я ___ письмо и отправил его (писал / написал).»
_ITEM_NUMERADO = re.compile(r"(?m)^[ \t>*#-]*(\d+)[.)]")
_OPCOES = re.compile(r"[(\[]\s*([А-Яа-яЁё]+(?:[ -][А-Яа-яЁё]+)*(?:\s*(?:/|\bou\b)\s*[А-Яа-яЁё]+(?:[ -][А-Яа-яЁё]+)*)+)"
                     r"\s*[)\]]")
# 1. ... / 1) ... / 1 - ... / 1: ... (mas não 25-го)
_RESPOSTA_NUMERADA = re.compile(r"(?:^|(?<=\s))(\d+)(?:[.)]\s*|\s*[:–-]\s+)")
_LACUNA = re.compile(r"_{2,}|…|\.{3,}")


def _exercicios_de_escolha(texto: str) -> dict[int, dict]:
    """Os exercícios numerados com opções entre parênteses na fala da professora: número -> {"texto": a linha do
    exercício, "opcoes": [...], "frases": {opção: a frase russa com ela no lugar da lacuna}}. Se um número aparece
    mais de uma vez (a explicação também tinha lista numerada), vale o último."""
    limpo = texto.replace("**", "").replace("`", "")
    inicios = list(_ITEM_NUMERADO.finditer(limpo))
    achados = {}
    for i, m in enumerate(inicios):
        item = limpo[m.end():inicios[i + 1].start() if i + 1 < len(inicios) else len(limpo)]
        op = _OPCOES.search(item)
        if not op:
            achados.pop(int(m.group(1)), None)
            continue
        opcoes = list(dict.fromkeys(o.strip() for o in re.split(r"\s*(?:/|\bou\b)\s*", op.group(1)) if o.strip()))
        if len(opcoes) < 2:
            continue
        ini = item.rfind("\n", 0, op.start()) + 1
        fim = item.find("\n", op.end())
        linha = item[ini:fim if fim >= 0 else len(item)]
        # \x01 marca o lugar da opção: a lacuna (___), ou o próprio parêntese se não houver lacuna
        sem_op = linha[:op.start() - ini] + "\x00" + linha[op.end() - ini:]
        lacuna = _LACUNA.search(sem_op)
        molde = (sem_op[:lacuna.start()] + "\x01" + sem_op[lacuna.end():]).replace("\x00", "") if lacuna \
            else sem_op.replace("\x00", "\x01")
        # a frase russa é o pedaço sem letras latinas (a instrução "Escolha:" e traduções ficam de fora)
        pedaco = next((p.group(0) for p in re.finditer(r"[^A-Za-zÀ-ÿ:()\[\]]+", molde) if "\x01" in p.group(0)), "")
        pedaco = re.sub(r"\s+([.,!?])", r"\1", re.sub(r"\s+", " ", pedaco)).strip(" —–-\t")
        if not morfologia.tem_cirilico(pedaco.replace("\x01", "")):
            continue
        achados[int(m.group(1))] = {"texto": linha.strip(), "opcoes": opcoes,
                                    "frases": {o: pedaco.replace("\x01", o) for o in opcoes}}
    return achados


def _respostas_numeradas(mensagem: str) -> dict[int, str]:
    """As respostas do aluno por número: «1. Каждый день я читаю газету. 2. Вчера я писал...» -> {1: ..., 2: ...}."""
    partes = _RESPOSTA_NUMERADA.split(mensagem)
    return {int(partes[i]): partes[i + 1].strip() for i in range(1, len(partes) - 1, 2)}


def _achar_opcao(resposta: str, opcao: str) -> re.Match | None:
    """A opção (palavras inteiras) dentro da resposta do aluno, sem ligar para maiúsculas e ё."""
    padrao = r"(?<![А-Яа-яЁё])" + r"\s+".join(re.escape(w.replace("ё", "е")).replace("е", "[её]")
                                              for w in opcao.lower().split()) + r"(?![А-Яа-яЁё])"
    return re.search(padrao, resposta, re.I)


def eh_despedida(mensagem: str) -> bool:
    """O aluno está se despedindo? (Пока! / Спасибо за урок! До завтра!). Alguma frase tem de começar com a
    despedida seguida de pontuação: 'Пока я работаю' (enquanto) e 'Я пока не знаю' (ainda) não contam."""
    frases = re.split(r"(?<=[.!?…])\s+", mensagem.lower().replace("ё", "е").strip())
    return any(_DESPEDIDA.match(f.strip()) for f in frases if f.strip())


_LATINA_PARECIDA = str.maketrans("aceopxykmABCEHKMOPTX", "асеорхукмАВСЕНКМОРТХ")
# chinês, japonês, coreano: o Qwen às vezes solta uma palavra assim no meio do russo («что будет最难ный»)
_ESCRITA_ESTRANHA = re.compile(r"[぀-ヿ㐀-䶿一-鿿가-힯豈-﫿]+")
# glosa em português entre parênteses dentro da fala em russo: «что будет самым трудным (mais difícil)?»
_GLOSA = re.compile(r"\s*\([^()А-Яа-яЁё]*\)")


def _sem_glosa(frase: str) -> str:
    """A frase sem as glosas em português entre parênteses (a pergunta continua sendo em russo)."""
    return _GLOSA.sub("", frase)


def _consertar_alfabeto(texto: str) -> str:
    """Palavra russa com uma letra latina parecida no meio («mне», «xорошо»): o verificador não a reconhece
    e o aluno aprenderia a grafia errada. Troca as latinas parecidas pelas cirílicas."""
    def troca(m: re.Match) -> str:
        w = m.group(0)
        cirilicas, latinas = len(re.findall(r"[А-Яа-яЁё]", w)), len(re.findall(r"[A-Za-z]", w))
        if cirilicas and latinas and cirilicas >= latinas:
            nova = w.translate(_LATINA_PARECIDA)
            if not re.search(r"[A-Za-z]", nova):
                return nova
        return w
    return re.sub(r"[A-Za-zА-Яа-яЁё]+", troca, texto)


_ITALICO_PT = re.compile(r"(?<![*\w])([*_])(?!\1)([^*_\n]+?)\1(?![*\w])")


def _consertar_italico(resposta: str) -> str:
    """A tradução logo abaixo da fala em russo às vezes sai como «* Não, eu não fui...» (sem o * de fechar):
    na tela isso vira um item de lista, ou um asterisco solto. Refaz como *tradução*. E a fala com a tradução
    intercalada na mesma linha («Как здорово! *Que legal!* А ты? *E você?*») vira as duas linhas combinadas:
    a fala inteira em russo e, embaixo, a tradução."""
    separadas = []
    for linha in resposta.split("\n"):
        trads = [m.group(2).strip() for m in _ITALICO_PT.finditer(linha)  # frase traduzida: 2+ palavras ou «Olá!»
                 if not morfologia.tem_cirilico(m.group(2)) and re.search(r"[A-Za-zÀ-ÿ]{2,}", m.group(2))
                 and (len(re.findall(r"[A-Za-zÀ-ÿ]{2,}", m.group(2))) >= 2 or re.search(r"[.!?…]\s*$", m.group(2)))]
        fala = re.sub(r"\s{2,}", " ", _ITALICO_PT.sub(
            lambda m: " " if m.group(2).strip() in trads else m.group(0), linha)).strip()
        if trads and morfologia.tem_cirilico(fala) and len(re.findall(r"[А-Яа-яЁё]", fala)) > \
                len(re.findall(r"[A-Za-zÀ-ÿ]", re.sub(r"\([^)]*\)", "", fala))):
            separadas += [fala, f"*{' '.join(trads)}*"]
        else:
            separadas.append(linha)
    linhas = separadas
    anterior = ""
    for n, linha in enumerate(linhas):
        m = re.match(r"^(\s*)([*_])(?![*_])\s*(.*?)\s*$", linha)
        cirilicas = len(re.findall(r"[А-Яа-яЁё]", anterior))
        if m and m.group(3) and not morfologia.tem_cirilico(m.group(3)) \
                and len(re.findall(r"[A-Za-zÀ-ÿ]{2,}", m.group(3))) >= 2 \
                and cirilicas > len(re.findall(r"[A-Za-zÀ-ÿ]", anterior)):
            texto = m.group(3).rstrip("*_ ").strip()
            certo = f"{m.group(1)}*{texto}*"
            if linha.strip() != certo.strip() or re.match(r"\s*[*_]\s", linha):
                linhas[n] = certo
        if linha.strip():
            anterior = linha
    return "\n".join(linhas)


def _corrigir_pelo_dicionario(trecho: str, pistas: list[str]) -> str | None:
    """Aplica direto as formas que o verificador sugeriu ('вы учишь': ... → учите). Cada palavra sugerida
    substitui a palavra do trecho com o mesmo lema (ou a da mesma posição). Devolve None se não der."""
    resultado, usadas = trecho, set()
    pares = []
    for p in pistas:
        m, s = re.match(r"'([^']+)'", p), re.search(r"→\s+([А-Яа-яЁё]+(?:\s[А-Яа-яЁё]+)*)", p)
        if m and s:
            pares.append((morfologia.PALAVRA_RU.findall(m.group(1)), s.group(1).split()))
    for originais, sugeridas in sorted(pares, key=lambda x: -len(x[0])):  # trechos maiores primeiro
        if any(o.lower() in usadas for o in originais):
            continue
        troca = {}
        if len(originais) == len(sugeridas):
            troca = dict(zip(originais, sugeridas))
        else:
            for s in sugeridas:
                lemas_s = {x.normal_form for x in morfologia._morph.parse(s.lower())}
                alvo = next((o for o in originais if o not in troca
                             and lemas_s & {x.normal_form for x in morfologia._morph.parse(o.lower())}), None)
                if alvo:
                    troca[alvo] = s
        for o, s in troca.items():
            if o.lower() == s.lower():
                continue
            s = s[:1].upper() + s[1:] if o[:1].isupper() else s.lower()
            resultado, n = re.subn(rf"(?<!\w){re.escape(o)}(?!\w)", s, resultado, count=1)
            if n:
                usadas.add(o.lower())
    if resultado == trecho or morfologia.suspeitas(resultado) or morfologia.sugestoes_grafia(resultado):
        return None
    return resultado


def _palavra_pelo_lema(palavra: str, pistas: list[str], proposta: str | None) -> str | None:
    """Palavra solta que não existe (O verbo боиться...): o modelo reconheceu a palavra (propôs боюсь) mas errou a
    forma. Fica a forma parecida do dicionário com o mesmo lema, de preferência a forma de dicionário (бояться),
    que é como se cita uma palavra no meio do português."""
    if not proposta:
        return None
    lemas = {p.normal_form for p in morfologia._morph.parse(proposta.strip().lower())}
    parecidas = [s for p in pistas if "parecidas:" in p
                 for s in morfologia.PALAVRA_RU.findall(p.split("parecidas:", 1)[1])]
    mesmas = [s for s in parecidas if lemas & {p.normal_form for p in morfologia._morph.parse(s)}]
    if not mesmas:
        return None
    escolhida = next((s for s in mesmas if s in lemas), mesmas[0])
    return escolhida[:1].upper() + escolhida[1:] if palavra[:1].isupper() else escolhida


def _regra_genero(para_revisor: bool = False) -> str:
    if config.ALUNO_GENERO.startswith("masc"):
        return "O aluno é homem: no passado ele diz 'я читал', 'я был' (forma masculina)."
    if config.ALUNO_GENERO.startswith("fem"):
        return "A aluna é mulher: no passado ela diz 'я читала', 'я была' (forma feminina)."
    if para_revisor:
        return ("O gênero do aluno não foi informado: com я/ты, aceite tanto a forma masculina do passado "
                "('я читал') quanto a feminina ('я читала').")
    return ("O gênero do aluno não foi informado: aceite 'я читал' e 'я читала' como corretas, e ao falar "
            "com ele evite verbos no passado com ты (prefira o presente).")


def _eh_citacao(mensagem: str) -> bool:
    """Mensagem em português que só cita russo ('qual o genitivo de книга?', "por que se diz 'в Москве' e
    não 'в Москва'?"): mais palavras em português do que em russo, ou todo o russo entre aspas."""
    russas = morfologia.PALAVRA_RU.findall(mensagem)
    latinas = re.findall(r"[A-Za-zÀ-ÿ]{2,}", mensagem)
    fora_das_aspas = morfologia.PALAVRA_RU.findall(_ENTRE_ASPAS.sub(" ", mensagem))
    return len(latinas) > len(russas) or (len(latinas) >= 2 and not fora_das_aspas)


def _normalizar(texto: str) -> str:
    texto = texto.lower().replace("ё", "е")
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s-]", " ", texto)).strip()


class Professora:
    def __init__(self, grafo: Grafo | None = None, aluno: str | None = None, registrar: bool = True):
        self.g = grafo or Grafo()
        self.aluno = aluno or config.ALUNO
        self.registrar = registrar
        if registrar:
            self.g.garantir_aluno(self.aluno)
        self.topicos = {t["id"]: t["titulo"] for t in self.g.topicos()}
        self.gatilhos = self.g.gatilhos()
        self._rascunhos: dict[str, str] = {}  # frase em português -> rascunho da tradução
        self._corrigidas: dict[str, str] = {}  # mensagem do aluno -> frase corrigida pelo revisor
        self._feitas: dict[str, list[str]] = {}  # mensagem do aluno -> perguntas que a Анна já fez na conversa
        self._com_erro: dict[str, bool] = {}  # respostas de exercício -> o revisor (ou a conferência) achou erro

    # ------------------------------------------------------------ material verificado
    def material_topico(self, topico_id: str) -> str:
        t = self.g.topico(topico_id)
        if not t:
            return ""
        linhas = [f"### Tópico: {t['titulo']} (id: {t['id']})", f"Resumo: {t['resumo']}",
                  f"Explicação: {t['explicacao']}", "Pontos-chave:"]
        linhas += [f"- {p}" for p in t["pontos_chave"]]
        linhas.append("Erros comuns de brasileiros:")
        linhas += [f"- {e}" for e in t["erros_comuns"]]
        if t["exemplos"]:
            linhas.append("Exemplos verificados:")
            linhas += [f"- {e['ru']} ({morfologia.transliterar(e['ru'])}) — {e['pt']}" for e in t["exemplos"]]
        return "\n".join(linhas)

    def material_palavras(self, texto: str) -> str:
        linhas = []
        for p in self.g.palavras(morfologia.lemas(texto)):
            detalhes = [morfologia.CLASSES.get(p["classe"], p["classe"] or "")]
            if p["genero"]:
                detalhes.append(morfologia.GENEROS.get(p["genero"], p["genero"]))
            if p["aspecto"]:
                detalhes.append(morfologia.ASPECTOS.get(p["aspecto"], p["aspecto"]))
            linha = f"- {p['texto']} = {p['pt']} ({', '.join(d for d in detalhes if d)})"
            if p["par"]:
                linha += f"; par de aspecto: {p['par']} ({morfologia.ASPECTOS.get(p['par_aspecto'], '?')})"
            if p["movimento"]:
                linha += f"; par de movimento: {p['movimento']}"
            linhas.append(linha)
        return "\n".join(dict.fromkeys(linhas))

    def buscar(self, texto: str, k: int = MAX_TOPICOS_BUSCA) -> list[dict]:
        """Busca híbrida: similaridade vetorial + palavras-chave dos tópicos + relações do grafo."""
        vetor = llm.embeddings([texto])[0]
        pontos = {a["id"]: a["score"] for a in self.g.buscar_topicos(vetor, k=len(self.topicos))}
        norm = _normalizar_busca(texto)
        pergunta = bool(re.search(r"[A-Za-zÀ-ÿ]{3,}", texto))  # pergunta em português sobre a língua
        for tid, gatilhos in self.gatilhos.items():
            # palavras russas só contam como gatilho em perguntas (não numa conversa em russo)
            acertos = sum(1 for g in gatilhos if (pergunta or not morfologia.tem_cirilico(g)) and _bate(norm, g))
            if acertos and tid in pontos:
                pontos[tid] += BONUS_GATILHO * min(acertos, 2)
        if pergunta:
            rel = self.g.relacoes_verbais(morfologia.lemas(texto))
            if (rel["pares_aspecto"] >= 2 or rel["perfectivos"] >= 1) and "aspecto" in pontos:
                pontos["aspecto"] += BONUS_GATILHO * 2
            if rel["movimento"] and "movimento" in pontos:
                pontos["movimento"] += BONUS_GATILHO
        if not pontos:
            return []
        ordenados = sorted(pontos.items(), key=lambda x: x[1], reverse=True)
        corte = max(LIMIAR_BUSCA, ordenados[0][1] - MARGEM_SEGUNDO)
        return [{"id": tid, "score": round(s, 3)} for tid, s in ordenados if s >= corte][:k]

    def topicos_da_traducao(self, mensagem: str) -> list[str]:
        """Num pedido de tradução, o texto em português não diz qual gramática a resposta vai usar
        ('estou no trabalho' → Я на работе → preposicional). Um rascunho rápido da tradução, analisado
        pelo dicionário, diz. O rascunho serve só para escolher o material; não vai para o aluno."""
        rascunho = self.rascunho_da_traducao(mensagem)
        if not rascunho:
            return []
        return [t for t in morfologia.topicos_da_frase(rascunho) if t in self.topicos]

    def rascunho_da_traducao(self, mensagem: str) -> str | None:
        """A tradução rápida (temperatura 0) da frase de um pedido 'Como digo...?'; guardada por mensagem."""
        frase = _frase_para_traduzir(mensagem)
        if not frase:
            return None
        if frase not in self._rascunhos:
            # Uma lista de construções (gostar → мне нравится, ter → у меня есть...) fazia o modelo usá-las onde
            # não cabem (eu me visto → Мне нужно одеваться). Só a de "gostar" entra, e só quando a frase tem gostar.
            dica = (" Para 'gostar de', use нравится com a pessoa no dativo (ele gosta de sopa → Ему нравится суп; "
                    "plural: нравятся).") if re.search(r"\bgost", frase, re.I) else ""
            if re.search(r"\bcom\s+(?:frio|calor)\b|\bentediad|\bt[ée]dio\b", frase, re.I):  # não Я замёрз
                dica += (" Sensações como frio, calor e tédio usam a pessoa no dativo + advérbio: estou com frio → "
                         "Мне холодно; ele está com calor → Ему жарко; estou entediado → Мне скучно.")
            if _TER_SENSACAO.search(frase):  # tenho medo -> Я боюсь (não "У меня есть страх")
                dica += (" 'Ter medo/fome/sede/sono/razão' não usa 'ter' (у меня есть / иметь): ter medo de X → "
                         "бояться + genitivo (ela tem medo do escuro → Она боится темноты); ter fome → хотеть есть "
                         "(Я хочу есть); ter sede → хотеть пить; ter sono → хотеть спать; ter razão → быть правым "
                         "(Ты прав).")
            if _IR_MAIS_INFINITIVO.search(frase):  # vou trabalhar = futuro, não "vou (andando) para o trabalho"
                dica += (" 'Ir + infinitivo' (vou trabalhar, vai chover) é só o futuro: буду + imperfectivo "
                         "(буду работать) ou o perfectivo (прочитаю); use идти/пойти só se a frase disser para onde "
                         "a pessoa vai.")
            elif _VAMOS_A_LUGAR.match(frase):
                dica += (" 'Vamos + lugar' no começo da frase é um convite: пойдём (ou давай пойдём) + в/на + "
                         "acusativo (vamos ao parque → Пойдём в парк!); поедем só se for viagem ou de carro, ônibus, "
                         "trem (vamos para a praia no sábado → Поедем на пляж в субботу).")
            self._rascunhos[frase] = llm.responder([
                {"role": "system", "content": "Traduza para o russo exatamente o que a frase diz, nem mais nem menos, "
                                              f"de forma simples e natural (nível A1).{dica} Responda só com a "
                                              "tradução em cirílico, numa linha, sem transliteração nem comentários."},
                {"role": "user", "content": frase}], temperatura=0.0, limite=80).strip()
        return self._rascunhos[frase]

    # ------------------------------------------------------------ revisão da mensagem
    def analisar(self, mensagem: str, contexto: str = "") -> dict:
        vazio = {"escreveu_em_russo": False, "erros": [], "frase_corrigida": ""}
        if not morfologia.tem_cirilico(mensagem) or _eh_citacao(mensagem):
            return vazio
        # A ordem dos campos importa: o modelo primeiro corrige a frase, depois lista os erros.
        esquema = {
            "type": "object",
            "properties": {
                "escreveu_em_russo": {"type": "boolean"},
                "frase_corrigida": {"type": "string"},
                "erros": {"type": "array", "items": {
                    "type": "object",
                    "properties": {
                        "trecho": {"type": "string"},
                        "correcao": {"type": "string"},
                        "explicacao": {"type": "string"},
                        "topico": {"type": "string", "enum": list(self.topicos) + ["outro"]},
                    },
                    "required": ["trecho", "correcao", "explicacao", "topico"],
                }},
            },
            "required": ["escreveu_em_russo", "frase_corrigida", "erros"],
        }
        sistema = PROMPT_ANALISE.format(
            genero=_regra_genero(para_revisor=True),
            topicos="\n".join(f"{i}: {t}" for i, t in self.topicos.items()))
        usuario = (f'Mensagem do aluno:\n"""{mensagem}"""\n\n'
                   "Análise automática das palavras (dicionário pymorphy3; confiável para dizer se uma forma "
                   "existe, mas a leitura escolhida pode ser ambígua):\n"
                   f"{morfologia.analise_para_prompt(mensagem)}")
        pistas = morfologia.suspeitas(mensagem) + morfologia.sugestoes_grafia(mensagem)
        if pistas:
            usuario += ("\n\nPistas do verificador automático de regras (feito com o dicionário; quase sempre "
                        "apontam erros reais, mas confira antes de usar):\n" + "\n".join(f"- {p}" for p in pistas))
        if contexto:
            usuario = (f'Contexto: última fala da professora, à qual o aluno está respondendo:\n"""{contexto[-1500:]}"""\n\n'
                       + usuario)
        r = llm.analisar_json([{"role": "system", "content": sistema}, {"role": "user", "content": usuario}],
                              esquema, pensar=config.ANALISE_PENSAR)
        r["erros"] = self._filtrar_erros(r.get("erros", []), mensagem, r.get("frase_corrigida", ""))
        de_uso = self._erros_de_uso(mensagem, r["erros"], pistas)
        if de_uso:
            corrigida = r.get("frase_corrigida") or mensagem
            for e in de_uso:
                corrigida = _trocar(corrigida, e["trecho"], e["correcao"]) or corrigida
            r["erros"] += de_uso
            r["frase_corrigida"], r["escreveu_em_russo"] = corrigida, True
        if not r["erros"]:
            r["frase_corrigida"] = ""
        return r

    @staticmethod
    def _filtrar_erros(erros: list[dict], mensagem: str, corrigida: str = "") -> list[dict]:
        """Descarta 'erros' inventados pelo modelo."""
        msg = f" {_normalizar(mensagem)} "
        corr = f" {_normalizar(corrigida)} "
        # A frase corrigida do próprio revisor igual à do aluno: um "erro" listado só fica se o verificador tiver
        # pista sobre ele (por тебе → тебя, com a frase corrigida sem mudança nenhuma).
        sem_mudanca = bool(corrigida) and _normalizar(corrigida) == _normalizar(mensagem)
        pistas = " ".join(morfologia.suspeitas(mensagem) + morfologia.sugestoes_grafia(mensagem)) \
            .lower().replace("ё", "е") if sem_mudanca else ""
        bons = []
        for e in erros:
            trecho, correcao = _normalizar(e.get("trecho", "")), _normalizar(e.get("correcao", ""))
            if not trecho or trecho == correcao:
                continue  # sem trecho ou correção igual ao original
            if f" {trecho} " not in msg and len(trecho.split()) == len(correcao.split()):
                # O revisor juntou palavras que não estão lado a lado («нет брат» em «нет сестра и брат»):
                # fica só a palavra trocada, se ela estiver na frase.
                orig, novas = morfologia.PALAVRA_RU.findall(e["trecho"]), morfologia.PALAVRA_RU.findall(e["correcao"])
                trocas = [(x, y) for x, y in zip(orig, novas) if _normalizar(x) != _normalizar(y)]
                if len(orig) == len(trecho.split()) and len(novas) == len(orig) and len(trocas) == 1 \
                        and f" {_normalizar(trocas[0][0])} " in msg:
                    e = {**e, "trecho": trocas[0][0], "correcao": trocas[0][1]}
                    trecho, correcao = _normalizar(trocas[0][0]), _normalizar(trocas[0][1])
            if not correcao and not (corrigida and f" {trecho} " not in corr):
                continue  # correção vazia só vale se a palavra sumiu da frase corrigida (remoção)
            if not morfologia.tem_cirilico(trecho) or f" {trecho} " not in msg:
                continue  # trecho em português ou que o aluno não escreveu
            if sem_mudanca and not any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", pistas) for w in trecho.split()):
                continue  # nem a frase corrigida dele nem o verificador sustentam o "erro"
            if corrigida and f" {trecho} " in corr and f" {correcao} " in msg:
                continue  # "correção" que não muda nada (ex.: меня -> у меня quando já havia у)
            if Professora._cria_erro_novo(mensagem, e.get("trecho", ""), e.get("correcao", ""), perto=True):
                # Meia correção: em «про наша поездка» o revisor lista só наша → нашу, que deixa «нашу поездка».
                # A frase corrigida dele tem o resto (нашу поездку); a correção inteira vale se não criar erro.
                criado = Professora._cria_erro_novo(mensagem, e.get("trecho", ""), e.get("correcao", ""))
                maior = Professora._expandir_pela_corrigida(mensagem, corrigida, e)
                if maior and not Professora._cria_erro_novo(mensagem, maior["trecho"], maior["correcao"]):
                    e = maior
                elif criado:
                    continue  # a "correção" quebra uma regra que o original cumpria (о тебе -> о тебя)
            if Professora._troca_de_sentido(mensagem, e.get("trecho", ""), e.get("correcao", "")):
                continue  # еду -> езжу sem "каждый день": as duas estão certas, só o sentido muda
            if _normalizar(re.sub(r"\([^)]*\)", "", e.get("correcao", ""))) == _normalizar(e.get("trecho", "")):
                continue  # начал -> начал(а): só mostra a outra forma, não é erro
            if Professora._so_genero_do_aluno(mensagem, e.get("trecho", ""), e.get("correcao", "")):
                continue  # я начал -> я начала, sem o gênero do aluno no .env: as duas estão certas
            e = Professora._pela_pista(mensagem, e, erros) or e
            if any(_normalizar(b["trecho"]) == _normalizar(e["trecho"])
                   and _normalizar(b["correcao"]) == _normalizar(e["correcao"]) for b in bons):
                continue  # o mesmo erro duas vezes (as duas metades de «наша поездка», já juntas)
            bons.append(e)

        def contido(a: dict, b: dict) -> bool:  # поездка → поездку já está dentro de наша поездка → нашу поездку
            return len(a["trecho"]) < len(b["trecho"]) \
                and f" {_normalizar(a['trecho'])} " in f" {_normalizar(b['trecho'])} " \
                and f" {_normalizar(a['correcao'])} " in f" {_normalizar(b['correcao'])} "
        return [a for a in bons if not any(contido(a, b) for b in bons)]

    @staticmethod
    def _expandir_pela_corrigida(mensagem: str, corrigida: str, e: dict) -> dict | None:
        """Junta ao erro as palavras vizinhas que a frase corrigida do revisor também trocou: наша → нашу em
        «про наша поездка», com a frase corrigida «про нашу поездку», vira наша поездка → нашу поездку. Só quando a
        frase corrigida traz a correção dele no mesmo lugar; até 4 palavras."""
        if not corrigida:
            return None
        m = list(morfologia.PALAVRA_RU.finditer(mensagem))
        c = list(morfologia.PALAVRA_RU.finditer(corrigida))
        a = [_normalizar(x.group(0)) for x in m]
        b = [_normalizar(x.group(0)) for x in c]
        t = [_normalizar(w) for w in morfologia.PALAVRA_RU.findall(e.get("trecho", ""))]
        k = [_normalizar(w) for w in morfologia.PALAVRA_RU.findall(e.get("correcao", ""))]
        if not t or len(t) != len(k):
            return None
        blocos = SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes()
        lugar = {}  # posição da palavra na mensagem -> posição na frase corrigida
        for tipo, i1, i2, j1, j2 in blocos:
            if tipo in ("equal", "replace") and i2 - i1 == j2 - j1:
                lugar.update({i1 + d: j1 + d for d in range(i2 - i1)})
        inicios = [s for s in range(len(a) - len(t) + 1) if a[s:s + len(t)] == t]
        if len(inicios) != 1:
            return None
        ini, fim = inicios[0], inicios[0] + len(t)
        if any(i not in lugar for i in range(ini, fim)) or [b[lugar[i]] for i in range(ini, fim)] != k:
            return None  # a frase corrigida não tem a correção dele nesse lugar
        for tipo, i1, i2, j1, j2 in blocos:
            if tipo == "replace" and i1 < fim and ini < i2:
                if i2 - i1 != j2 - j1:
                    return None
                ini, fim = min(ini, i1), max(fim, i2)
        if fim - ini == len(t) or fim - ini > 4:
            return None
        return {**e, "trecho": mensagem[m[ini].start():m[fim - 1].end()],
                "correcao": corrigida[c[lugar[ini]].start():c[lugar[fim - 1]].end()]}

    @staticmethod
    def _queixas(texto: str) -> set[str]:
        """As pistas do verificador sem o trecho marcado: "'нет собака': depois de нет... → собаки" -> "depois de..."."""
        return {p.split("': ", 1)[-1] for p in morfologia.suspeitas(texto)}

    @staticmethod
    def _ler_pista(mensagem: str, pista: str) -> dict | None:
        """Uma pista do verificador com uma saída só (sem 'ou'): o trecho marcado como está na mensagem (e onde), a
        queixa, a explicação e as correções possíveis do trecho. A sugestão cobre o trecho inteiro (у меня нет машины)
        ou só o fim ou o começo dele ('нет собака': ... → собаки)."""
        achou = re.match(r"'([^']+)': (.+)", pista, re.S)
        if not achou:
            return None
        marcado, queixa = achou.groups()
        if queixa.count("→") != 1:
            return None
        explicacao, sugestao = (x.strip() for x in queixa.split("→"))
        if not morfologia.tem_cirilico(sugestao) or re.search(r"\bou\b|/|\(", sugestao):
            return None  # mais de uma saída: quem decide é o revisor
        alvo = re.search(r"(?<!\w)" + r"\s+".join(map(re.escape, marcado.split())) + r"(?!\w)", mensagem, re.I)
        if not alvo:
            return None
        trecho = alvo.group(0)
        ws = list(morfologia.PALAVRA_RU.finditer(trecho))
        n = len(morfologia.PALAVRA_RU.findall(sugestao))
        if not ws or not n:
            return None
        candidatos = [sugestao] if n >= len(ws) else [trecho[:ws[-n].start()] + sugestao,
                                                      sugestao + trecho[ws[n - 1].end():]]
        if trecho[:1].isupper():
            candidatos = [c[:1].upper() + c[1:] for c in candidatos]
        explicacao = explicacao.rstrip(" ,;:")
        return {"inicio": alvo.start(), "fim": alvo.end(), "trecho": trecho, "queixa": queixa,
                "candidatos": candidatos, "explicacao": explicacao[:1].upper() + explicacao[1:]}

    @staticmethod
    def _correcao_da_pista(mensagem: str, p: dict) -> str | None:
        """A primeira correção da pista (de _ler_pista) que tira a queixa dela sem criar outra."""
        for novo in p["candidatos"]:
            texto = mensagem[:p["inicio"]] + novo + mensagem[p["fim"]:]
            if p["queixa"] not in Professora._queixas(texto) \
                    and not Professora._cria_erro_novo(mensagem, p["trecho"], novo):
                return novo
        return None

    @staticmethod
    def _pela_pista(mensagem: str, e: dict, outros: list[dict] = ()) -> dict | None:
        """O revisor mexeu nas palavras que o verificador marcou, mas a queixa do verificador continua com a correção
        dele (Я не имею машины: «имею машины → имею машину», e a pista dizia → у меня нет машины). Se a pista
        sugere uma saída só (sem 'ou'), que resolve a queixa sem criar outra, o erro mostrado passa a ser o dela.
        Se ele corrigiu outra palavra do trecho e deixou as marcadas como estavam («нет сестра и брат» → «нет сестра
        и брата», com a pista 'нет сестра' → сестры), a correção dele é completada com a da pista."""
        trecho, correcao = e.get("trecho", "").strip(), e.get("correcao", "").strip()
        nova = _trocar(mensagem, trecho, correcao)
        if not nova:
            return None

        def palavras(texto: str) -> set[str]:
            return {w.lower().replace("ё", "е") for w in morfologia.PALAVRA_RU.findall(texto)}

        mudadas = palavras(trecho) - palavras(correcao)  # as palavras do aluno que a correção trocou
        if not mudadas:
            return None
        depois = Professora._queixas(nova)
        # A correção resolveu outra queixa? Então era aquela que ela atacava: em «нет сестра и брат», нет сестра →
        # нет сестры resolve 'нет сестра' e não deve virar a correção da outra pista ('нет сестра и брат' → брата).
        resolveu_outra = bool(Professora._queixas(mensagem) - depois)
        for pista in morfologia.suspeitas(mensagem):
            p = Professora._ler_pista(mensagem, pista)
            if not p or p["queixa"] not in depois:
                continue  # a correção resolveu esta queixa (ou a pista tem mais de uma saída)
            if any(o is not e and (t := _aplicar(mensagem, o)) and p["queixa"] not in Professora._queixas(t)
                   for o in outros):
                continue  # outro erro da lista já resolve esta queixa
            marcadas = palavras(p["trecho"])
            if mudadas & marcadas:
                novo = None if resolveu_outra else Professora._correcao_da_pista(mensagem, p)
                if novo:
                    return {**e, "trecho": p["trecho"], "correcao": novo, "explicacao": p["explicacao"]}
                continue
            if not marcadas <= palavras(trecho):
                continue  # a correção não mexeu nas palavras desta queixa
            lugar = re.search(r"(?<!\w)" + r"\s+".join(map(re.escape, p["trecho"].split())) + r"(?!\w)", correcao, re.I)
            if not lugar:
                continue
            for novo in p["candidatos"]:
                if not correcao[:lugar.start()].strip():
                    novo = novo[:1].upper() + novo[1:] if correcao[:1].isupper() else novo[:1].lower() + novo[1:]
                completa = correcao[:lugar.start()] + novo + correcao[lugar.end():]
                texto = _trocar(mensagem, trecho, completa)
                if not texto or p["queixa"] in Professora._queixas(texto) \
                        or Professora._cria_erro_novo(mensagem, trecho, completa):
                    continue
                explicacao = e.get("explicacao", "").strip()
                if p["explicacao"].lower() not in explicacao.lower():
                    resto = explicacao[:1].lower() + explicacao[1:] if re.match(r"[A-Za-zÀ-ÿ]", explicacao) \
                        else explicacao
                    explicacao = f"{p['explicacao']}; {resto}" if resto else p["explicacao"]
                return {**e, "correcao": completa, "explicacao": explicacao}
        return None

    @staticmethod
    def _erros_de_uso(mensagem: str, erros: list[dict], pistas: list[str]) -> list[dict]:
        """Decalques que o revisor deixa passar porque cada palavra está certa (Я не имею машины: "não há erro
        gramatical", mas nenhum russo fala assim). A pista de uso do verificador, com uma saída só, vira um erro
        quando nenhum erro da lista mexe no trecho dela."""
        def palavras(texto: str) -> set[str]:
            return {w.lower().replace("ё", "е") for w in morfologia.PALAVRA_RU.findall(texto)}
        novos = []
        for pista in pistas:
            if not any(marca in pista for marca in _PISTAS_DE_USO):
                continue
            p = Professora._ler_pista(mensagem, pista)
            if not p or any(palavras(p["trecho"]) & palavras(e.get("trecho", "")) for e in erros + novos):
                continue
            novo = Professora._correcao_da_pista(mensagem, p)
            if novo:
                novos.append({"trecho": p["trecho"], "correcao": novo, "explicacao": p["explicacao"],
                              "topico": "genitivo"})  # у меня есть / у меня нет: é no genitivo que o currículo ensina
        return novos

    @staticmethod
    def _so_genero_do_aluno(mensagem: str, trecho: str, correcao: str) -> bool:
        """Sem ALUNO_GENERO no .env, я читал e я читала estão certas: a 'correção' que só troca o gênero do
        passado (ou de рад, готов, должен) depois de я não é erro. Com ты continua valendo: ты é a Анна."""
        if config.ALUNO_GENERO.startswith(("masc", "fem")):
            return False
        a = [w.lower().replace("ё", "е") for w in morfologia.PALAVRA_RU.findall(trecho)]
        b = [w.lower().replace("ё", "е") for w in morfologia.PALAVRA_RU.findall(correcao)]
        trocas = [(x, y) for x, y in zip(a, b) if x != y]
        if len(a) != len(b) or len(trocas) != 1:
            return False
        x, y = trocas[0]

        def com_genero(w: str) -> set[tuple[str, str]]:
            return {(p.normal_form, str(p.tag.gender)) for p in morfologia._morph.parse(w)
                    if str(p.tag.number) == "sing" and p.tag.gender
                    and (p.tag.POS == "ADJS" or (p.tag.POS == "VERB" and str(p.tag.tense) == "past"))}
        if not any(lx == ly and gx != gy for lx, gx in com_genero(x) for ly, gy in com_genero(y)):
            return False
        for oracao in morfologia._ORACAO.split(mensagem):  # я e o verbo na mesma oração (não "я и мама сказал")
            palavras = [w.lower().replace("ё", "е") for w in morfologia.PALAVRA_RU.findall(oracao)]
            if x in palavras and "я" in palavras[:palavras.index(x)]:
                return True
        return False

    @staticmethod
    def _troca_de_sentido(mensagem: str, trecho: str, correcao: str) -> bool:
        """A correção só troca идти × ходить, ехать × ездить... no presente, e o verificador não tem pista
        sobre essa palavra? Então não é erro: Я еду на автобусе (agora) e Я езжу на автобусе (sempre)
        estão certas. Quando há marca de tempo (сейчас, каждый день...), o verificador já aponta."""
        a = [w.lower().replace("ё", "е") for w in morfologia.PALAVRA_RU.findall(trecho)]
        b = [w.lower().replace("ё", "е") for w in morfologia.PALAVRA_RU.findall(correcao)]
        trocas = [(x, y) for x, y in zip(a, b) if x != y]
        if len(a) != len(b) or len(trocas) != 1:
            return False
        x, y = trocas[0]

        def lemas_no_presente(w: str) -> set[str]:
            return {p.normal_form for p in morfologia._morph.parse(w)
                    if p.tag.POS == "VERB" and str(p.tag.tense) == "pres"}
        if not any(_PAR_DE_MOVIMENTO.get(lx) in lemas_no_presente(y) for lx in lemas_no_presente(x)):
            return False
        pistas = morfologia.suspeitas(mensagem)
        return not any(re.search(rf"(?<!\w){re.escape(x)}(?!\w)", p.lower().replace("ё", "е")) for p in pistas)

    @staticmethod
    def _cria_erro_novo(mensagem: str, trecho: str, correcao: str, perto: bool = False) -> bool:
        """A correção proposta faz o verificador de regras reclamar de uma palavra que ela trouxe?
        Então ela está errada: о тебе -> о тебя ('depois de о vem o preposicional'). Com perto=True, basta uma
        queixa nova num trecho que tenha uma palavra trazida (sinal de correção pela metade: наша → нашу em
        «про наша поездка» deixa «нашу поездка»)."""
        trecho, correcao = trecho.strip(), correcao.strip()
        if not trecho or not correcao:
            return False
        padrao = re.compile(r"(?<!\w)" + re.escape(trecho) + r"(?!\w)", re.IGNORECASE)
        if not padrao.search(mensagem):
            return False
        nova = padrao.sub(lambda _: correcao, mensagem, count=1)

        def queixa(pista: str) -> str:  # a pista sem o trecho marcado: "'нет сестры и брат': ..." -> "..."
            return pista.split("': ", 1)[-1]

        def palavras(texto: str) -> set[str]:
            return {w.lower().replace("ё", "е") for w in morfologia.PALAVRA_RU.findall(texto)}

        antes = {queixa(p) for p in morfologia.suspeitas(mensagem) + morfologia.sugestoes_grafia(mensagem)}
        depois = morfologia.suspeitas(nova) + morfologia.sugestoes_grafia(nova)
        trazidas = palavras(correcao) - palavras(trecho)
        # A correção resolveu uma queixa do verificador? Então uma queixa nova perto dela pode ser só um erro que já
        # estava lá e aparece agora (Мой друзья живёт: Мой → Мои faz surgir 'Мои друзья живёт' → живут). Aí só
        # conta a queixa que quer mudar de novo a palavra que a correção trouxe (о тебе → о тебя: → о тебе).
        resolveu = bool(antes - {queixa(p) for p in depois})
        for pista in depois:
            marcado = re.match(r"'([^']+)'", pista)
            if queixa(pista) in antes or not marcado:
                continue
            alvos = _alvos_da_pista(pista) if resolveu and not perto else None
            if trazidas & (alvos if alvos is not None else palavras(marcado.group(1))):
                return True
        return False

    # ------------------------------------------------------------ exercícios de escolha da aula
    def opcao_certa(self, exercicio: dict, topico: str | None = None) -> str | None:
        """A opção que o exercício pede: pelo verificador, se só uma das frases completas passar sem queixa (моя папа
        tem queixa, мой папа não); senão, o Qwen decide olhando só o exercício."""
        limpas = [o for o, f in exercicio["frases"].items()
                  if not morfologia.suspeitas(f) and not morfologia.sugestoes_grafia(f)]
        if len(limpas) == 1:
            return limpas[0]
        opcoes = exercicio["opcoes"]
        esquema = {"type": "object",
                   "properties": {"motivo": {"type": "string"}, "certa": {"type": "string", "enum": opcoes}},
                   "required": ["motivo", "certa"]}
        titulo = self.topicos.get(topico or "", "")
        usuario = (f"Tópico: {titulo}.\n" if titulo else "") + \
            f"Exercício: {exercicio['texto']}\nOpções: {' / '.join(opcoes)}"
        try:
            r = llm.analisar_json([{"role": "system", "content": PROMPT_ESCOLHA},
                                   {"role": "user", "content": usuario}], esquema)
        except Exception:  # sem resposta do modelo, o exercício fica para a correção normal
            return None
        return r.get("certa") if r.get("certa") in opcoes else None

    def conferir_escolhas(self, mensagem: str, anterior: str, topico: str | None,
                          erros: list[dict]) -> list[dict]:
        """Na aula, os exercícios de escolha (читаю / прочитаю) da fala anterior: a opção que cada frase pede é
        decidida à parte, antes da correção, e a escolha errada do aluno vira um erro. Corrigindo tudo junto, o modelo
        tendia a achar um motivo para a opção que o aluno escolheu (Вчера я писал письмо и отправил его passava)."""
        exercicios = _exercicios_de_escolha(anterior)
        respostas = _respostas_numeradas(mensagem) if exercicios else {}
        novos = []
        for n, ex in sorted(exercicios.items()):
            resposta = respostas.get(n, "")
            achadas = [(o, a) for o in ex["opcoes"] if (a := _achar_opcao(resposta, o))]
            if len(achadas) != 1:
                continue  # não respondeu com uma das opções (ou usou as duas)
            escolhida, onde = achadas[0]
            certa = self.opcao_certa(ex, topico)
            if not certa or certa == escolhida:
                continue
            if any(_achar_opcao(e.get("trecho", ""), escolhida) and _achar_opcao(e.get("correcao", ""), certa)
                   for e in erros):
                continue  # o revisor já apontou
            if onde.group(0)[:1].isupper():
                certa = certa[:1].upper() + certa[1:]
            novos.append({"trecho": onde.group(0), "correcao": certa, "topico": topico or "outro",
                          "explicacao": f"No exercício {n}, a frase pede «{certa}», não «{onde.group(0)}»"})
        return novos

    # ------------------------------------------------------------ autocorreção da professora
    def autocorrecao(self, resposta: str) -> list[dict]:
        """Confere o russo que a própria professora escreveu (verificador de regras + Qwen).

        Só chama o modelo quando o verificador marca algo; devolve [{trecho, correcao, explicacao}].
        """
        marcados = {}  # trecho marcado -> formas sugeridas pelas regras do verificador
        inexistentes = {}  # trecho marcado -> palavras que não existem no dicionário
        pistas_do_trecho = {}  # trecho marcado (normalizado) -> (trecho original, pistas)
        linhas_marcadas = []
        for linha in resposta.splitlines():
            if _LINHA_COM_ERRO_CITADO.search(linha):
                continue
            limpa = re.sub(r"[*_`]", "", linha)
            for mt in _TRECHO_RU.finditer(limpa):
                trecho = mt.group(0)
                if len(morfologia.PALAVRA_RU.findall(trecho)) < 2:
                    # palavra solta (O verbo **боиться** pede...): só a grafia, e só de palavra que não existe;
                    # terminações citadas (-ются) ficam de fora. Nas provas antigas isso marcou 3 de 3316.
                    if len(trecho) >= 5 and limpa[max(0, mt.start() - 1):mt.start()] != "-" \
                            and not morfologia._morph.word_is_known(trecho.lower()):
                        grafia = morfologia.sugestoes_grafia(trecho)
                        if grafia:
                            marcados[_normalizar(trecho)] = set()
                            inexistentes[_normalizar(trecho)] = {_normalizar(trecho)}
                            pistas_do_trecho[_normalizar(trecho)] = (trecho, grafia)
                            linhas_marcadas.append(f'- "{trecho}": ' + "; ".join(grafia))
                    continue
                regras, grafia = morfologia.suspeitas(trecho), morfologia.sugestoes_grafia(trecho)
                if regras or grafia:
                    # as "formas parecidas" da grafia são só vizinhas (ездю -> езди, ездя...; a certa, езжу,
                    # pode não estar entre elas): elas não obrigam a correção, só a distância (abaixo)
                    marcados[_normalizar(trecho)] = {_normalizar(s) for p in regras for s in _SUGERIDA.findall(p)}
                    inexistentes[_normalizar(trecho)] = {_normalizar(m.group(1)) for p in grafia
                                                         if (m := re.match(r"'([^']+)'", p))}
                    pistas_do_trecho[_normalizar(trecho)] = (trecho, regras + grafia)
                    linhas_marcadas.append(f'- "{trecho}": ' + "; ".join(regras + grafia))
        if not marcados:
            return []

        def troca_distante(trecho_norm: str, correcao_norm: str) -> list[str]:
            """Palavras inventadas devem virar uma palavra parecida (ездю -> езжу), não outra qualquer."""
            novas = morfologia.PALAVRA_RU.findall(correcao_norm)
            return [w for t, ws in inexistentes.items() if trecho_norm in t or t in trecho_norm for w in ws
                    if f" {w} " in f" {trecho_norm} " and not any(morfologia.distancia(w, n) <= 2 for n in novas)]

        def formas_sugeridas(trecho_norm: str) -> set[str]:
            return set().union(*(s for t, s in marcados.items() if trecho_norm in t or t in trecho_norm))
        esquema = {"type": "object", "required": ["correcoes"], "properties": {"correcoes": {
            "type": "array", "items": {"type": "object", "required": ["trecho", "correcao", "explicacao"],
                                       "properties": {"trecho": {"type": "string"}, "correcao": {"type": "string"},
                                                      "explicacao": {"type": "string"}}}}}}
        mensagens = [{"role": "system", "content": PROMPT_AUTOCORRECAO},
                     {"role": "user", "content": f'Resposta da professora:\n"""{resposta}"""\n\n'
                                                 "Trechos marcados pelo verificador:\n" + "\n".join(linhas_marcadas)}]
        texto = f" {_normalizar(re.sub(r'[*_`]', '', resposta))} "
        boas = []
        recusados_trechos = set()  # trechos que o modelo achou errados mas não conseguiu corrigir
        propostas = {}  # trecho -> a última correção (recusada) do modelo
        for _tentativa in range(2):
            r = llm.analisar_json(mensagens, esquema)
            recusadas = []
            recusados_trechos = set()
            for c in r.get("correcoes", []):
                trecho, correcao = _normalizar(c.get("trecho", "")), _normalizar(c.get("correcao", ""))
                if not (trecho and correcao and trecho != correcao and f" {trecho} " in texto
                        and morfologia.tem_cirilico(correcao)):
                    continue
                # a correção também passa pelo dicionário: nada de forma inventada ou erro novo,
                # e ela tem de usar uma das formas que o dicionário sugeriu para esse trecho
                problemas = morfologia.suspeitas(c["correcao"]) + morfologia.sugestoes_grafia(c["correcao"])
                sugeridas = formas_sugeridas(trecho)
                if sugeridas and not any(f" {s} " in f" {correcao} " for s in sugeridas):
                    problemas.append("não usa nenhuma das formas indicadas pelo dicionário ("
                                     + ", ".join(sorted(sugeridas)) + ")")
                for w in troca_distante(trecho, correcao):
                    parecidas = [s for p in pistas_do_trecho.get(trecho, ("", []))[1] if "parecidas:" in p
                                 for s in morfologia.PALAVRA_RU.findall(p.split("parecidas:", 1)[1])]
                    problemas.append(f"'{w}' foi trocada por uma palavra muito diferente (corrija a forma, "
                                     "não troque a palavra" + (f"; as formas do dicionário parecidas com ela são "
                                                               f"{', '.join(parecidas)}: use a que couber no texto"
                                                               if parecidas else "") + ")")
                if problemas:
                    recusadas.append(f'- "{c["correcao"]}": ' + "; ".join(problemas))
                    recusados_trechos.add(trecho)
                    propostas[trecho] = c["correcao"]
                elif all(_normalizar(b["trecho"]) != trecho for b in boas):
                    boas.append(c)
            if not recusadas:
                break
            mensagens += [{"role": "assistant", "content": json.dumps(r, ensure_ascii=False)},
                          {"role": "user", "content": "O verificador encontrou problemas nestas correções:\n"
                                                      + "\n".join(recusadas)
                                                      + "\nRefaça a lista completa de correções, consertando essas."}]
        # O modelo concordou que há erro mas não acertou a correção: usa a forma do dicionário, se ela fechar.
        cobertos = {_normalizar(b["trecho"]) for b in boas}
        for chave, (original, pistas) in pistas_do_trecho.items():
            if any(t in chave or chave in t for t in recusados_trechos) and not any(
                    t in chave or chave in t for t in cobertos):
                corrigido = _corrigir_pelo_dicionario(original, pistas)
                if not corrigido and len(morfologia.PALAVRA_RU.findall(original)) == 1:
                    corrigido = _palavra_pelo_lema(original, pistas, next(
                        (v for t, v in propostas.items() if t in chave or chave in t), None))
                if corrigido:
                    boas.append({"trecho": original, "correcao": corrigido,
                                 "explicacao": re.sub(r"^'[^']+':\s*", "", pistas[0])})
        return boas

    @staticmethod
    def aplicar_autocorrecao(resposta: str, correcoes: list[dict]) -> str:
        """Troca no texto os trechos corrigidos (aceitando negrito/itálico no meio do trecho) e refaz a
        transliteração entre parênteses que vem logo depois, se houver."""
        linhas = resposta.split("\n")

        def letras(s):
            return re.sub(r"[^a-z]", "", s.lower())

        def refaz_transliteracao(m):
            # (Vy uchish' russkiy?) -> transliteração da frase russa corrigida que vem antes do parêntese.
            # Só se o parêntese for mesmo uma transliteração: «**боиться** (ter medo)» é a tradução, e fica.
            nova_tr = morfologia.transliterar(re.sub(r"[*_`]", "", m.group(1)).strip())
            if SequenceMatcher(None, letras(m.group(3)), letras(nova_tr)).ratio() < 0.5:
                return m.group(0)
            return m.group(1) + m.group(2) + nova_tr + m.group(4)

        for c in correcoes:
            palavras = morfologia.PALAVRA_RU.findall(c["trecho"])
            if not palavras:
                continue
            padrao = r"([*_`]*)" + r"[*_`\s,]*".join(re.escape(p) for p in palavras) + r"([*_`]*)"
            correcao = c["correcao"].strip().rstrip(".!?")
            for n, linha in enumerate(linhas):
                # o negrito/itálico em volta do trecho fica, se estiver fechado dos dois lados (**боиться**)
                nova, trocas = re.subn(padrao, lambda m: (m.group(1) + correcao + m.group(2)
                                                         if m.group(1) == m.group(2) else correcao),
                                       linha, count=1, flags=re.IGNORECASE)
                if not trocas:
                    continue
                nova = re.sub(r"([А-Яа-яЁё][^()\nA-Za-z]*?)(\s*[*_]?\()([^)]*[A-Za-z][^)]*)(\)[*_]?)",
                              refaz_transliteracao, nova, count=1)
                linhas[n] = nova
                break
        return "\n".join(linhas)

    @staticmethod
    def _tem_traducao(resposta: str) -> bool:
        italicos = re.findall(r"(?<![*\w])[*_]([^*_\n]+)[*_]", resposta)
        if any(len(re.findall(r"[A-Za-zÀ-ÿ]{2,}", m)) >= 2 for m in italicos):
            return True
        return any(not morfologia.tem_cirilico(linha) and len(re.findall(r"[A-Za-zÀ-ÿ]{2,}", linha)) >= 3
                   for linha in resposta.splitlines())

    def garantir_traducao(self, mensagem: str, resposta: str, modo: str) -> str:
        """Na conversa em russo a fala da professora vem com tradução. Se o modelo esquecer, completa."""
        if modo != "conversa" or re.search(r"[A-Za-zÀ-ÿ]{3,}", mensagem) or not morfologia.tem_cirilico(resposta) \
                or self._tem_traducao(resposta):
            return resposta
        traducao = llm.responder([
            {"role": "system", "content": "Traduza o texto russo para o português do Brasil, de forma natural. "
                                          "Responda só com a tradução, numa linha, sem comentários."},
            {"role": "user", "content": resposta}], temperatura=0.0)
        traducao = " ".join(traducao.split()).strip("*_ ")
        return f"{resposta.rstrip()}\n\n*{traducao}*" if traducao else resposta

    @staticmethod
    def _tem_pergunta_em_russo(resposta: str) -> bool:
        frases = re.split(r"(?<=[.!?…])\s+|\n", re.sub(r"[*_`]", "", resposta))
        return any(f.strip().endswith("?") and morfologia.tem_cirilico(f)
                   and not re.search(r"[A-Za-zÀ-ÿ]{3,}", _sem_glosa(f)) for f in frases)

    def sem_pergunta_repetida(self, mensagem: str, resposta: str, modo: str) -> str:
        """Num diálogo longo o Qwen às vezes repete uma pergunta que já fez, mesmo avisado («Ты из Бразилии?» no 1º
        e no 3º turno). A pergunta repetida sai, com a tradução dela; garantir_pergunta põe uma nova no lugar."""
        feitas = {_so_russo(f) for f in self._feitas.get(mensagem, [])}
        if modo != "conversa" or not feitas or eh_despedida(mensagem):
            return resposta
        linhas = resposta.split("\n")
        fora: dict[int, int] = {}  # linha em russo -> quantas perguntas saíram dela
        for i, linha in enumerate(linhas):
            pedacos = _FIM_DE_FRASE.split(linha.strip())
            limpos = [re.sub(r"[*_`]", "", p).strip() for p in pedacos]
            sai = set()
            for j, f in enumerate(limpos):
                if f.endswith("?") and morfologia.tem_cirilico(f) and _so_russo(_sem_glosa(f)) in feitas:
                    sai.add(j)
                    # a tradução logo depois, na mesma linha: «Ты из Бразилии? *Você é do Brasil?*»
                    if j + 1 < len(limpos) and limpos[j + 1].endswith("?") and not morfologia.tem_cirilico(limpos[j + 1]):
                        sai.add(j + 1)
            if sai:
                fora[i] = len(sai)
                resto = " ".join(p for j, p in enumerate(pedacos) if j not in sai)
                linhas[i] = resto if re.search(r"\w", resto) else None
        if not fora:
            return resposta
        for i, quantas in fora.items():
            j = i + 1
            while j < len(linhas) and linhas[j] is not None and not linhas[j].strip():
                j += 1
            if j >= len(linhas) or linhas[j] is None or morfologia.tem_cirilico(linhas[j]):
                continue
            italico = re.fullmatch(r"\s*([*_])(?![*_])(.+?)\1\s*", linhas[j])
            if not italico:
                continue
            if linhas[i] is None:  # a linha inteira saiu: a tradução dela também
                linhas[j] = None
                continue
            frases = [f for f in re.split(r"(?<=[.!?…])\s+", italico.group(2).strip()) if f]
            while quantas and frases and frases[-1].endswith("?"):
                frases.pop()
                quantas -= 1
            linhas[j] = f"{italico.group(1)}{' '.join(frases)}{italico.group(1)}" if frases else None
        texto = "\n".join(x for x in linhas if x is not None)
        return re.sub(r"\n{3,}", "\n\n", texto).strip()

    def garantir_pergunta(self, mensagem: str, resposta: str, modo: str, evitar: list[str] | None = None) -> str:
        """Na conversa em russo a fala termina com uma pergunta para ele, senão a conversa morre. Se o modelo
        esquecer (ou perguntar só em português), acrescenta uma pergunta curta, conferida pelo verificador e
        diferente das que estão em `evitar` (as que ela já fez). Numa despedida, não."""
        if modo != "conversa" or not morfologia.tem_cirilico(mensagem) or _eh_citacao(mensagem) \
                or eh_despedida(mensagem) or not morfologia.tem_cirilico(resposta) \
                or self._tem_pergunta_em_russo(resposta):
            return resposta
        # uma pergunta solta só em português no fim («Você já foi ao Brasil?») sai: a nova a substitui
        linhas_r = resposta.rstrip().split("\n")
        ultima = linhas_r[-1].strip()
        pt_solta = ultima.endswith("?") and not morfologia.tem_cirilico(ultima) and not re.match(r"[*_]", ultima)
        base = "\n".join(linhas_r[:-1]).rstrip() if pt_solta else resposta.rstrip()
        evitar = list(evitar or [])
        nao_repita = (" Não repita nenhuma destas perguntas, que você já fez nesta conversa: "
                      + ", ".join(f"«{f}»" for f in evitar[-6:]) + ".") if evitar else ""
        texto = llm.responder([
            {"role": "system", "content": f"Você é a {NOME}, professora de russo, conversando em russo simples (A1) com "
                                          "um aluno brasileiro. A sua última fala ficou sem pergunta. Escreva UMA "
                                          "pergunta curta para ele, em russo, que continue o assunto da mensagem "
                                          "dele, tratando-o por ты. " + _regra_genero() + nao_repita + " Responda só com a "
                                          "pergunta em russo numa linha e, na linha de baixo, a tradução em "
                                          f"português em itálico.\n\nExemplos:\nAluno: Ты любишь зиму?\n{NOME}: Да, "
                                          "очень люблю! Зимой красиво.\nА ты любишь зиму?\n*E você, gosta do "
                                          f"inverno?*\n\nAluno: Я живу в большом городе.\n{NOME}: Как интересно!\n"
                                          "Тебе нравится твой город?\n*Você gosta da sua cidade?*"},
            {"role": "user", "content": f"Aluno: {mensagem}\n{NOME}: {base}"}], temperatura=0.3, limite=80)
        linhas = [x.strip() for x in texto.strip().splitlines() if x.strip()]
        if len(linhas) < 2:
            return resposta
        pergunta, traducao = linhas[0].strip("*_ "), linhas[1].strip("*_ ")
        if _normalizar(pergunta) in {_normalizar(f) for f in re.split(r"(?<=[.!?…])\s+", mensagem)}:
            # a mesma pergunta dele, devolvida: em russo, com «А» (Как тебя зовут? → А как тебя зовут?)
            pergunta = "А " + pergunta[:1].lower() + pergunta[1:]
            traducao = "E " + traducao[:1].lower() + traducao[1:]
        if not pergunta.endswith("?") or not morfologia.tem_cirilico(pergunta) \
                or re.search(r"[A-Za-zÀ-ÿ]{3,}", pergunta) or morfologia.tem_cirilico(traducao) \
                or morfologia.suspeitas(pergunta) or morfologia.sugestoes_grafia(pergunta) \
                or _so_russo(pergunta) in {_so_russo(f) for f in evitar}:
            return resposta
        return f"{base}\n\n{pergunta}\n*{traducao}*"

    @staticmethod
    def sem_elogio_falso(resposta: str, com_erro: bool = False) -> str:
        """Na aula: se algum exercício foi marcado como errado (na própria resposta, ou pelo revisor com com_erro), a
        resposta não pode dizer 'acertou tudo'."""
        if not com_erro and not _ITEM_ERRADO.search(resposta):
            return resposta
        aviso = "Revise os itens que você errou e tente de novo. 💪"
        return _ELOGIO_TOTAL.sub(lambda m: (" " if m.group(0)[:1].isspace() else "") + aviso, resposta)

    def sem_escrita_estranha(self, resposta: str) -> str:
        """Uma palavra em chinês (ou japonês, coreano) no meio da resposta: a linha é reescrita com a palavra certa
        e conferida pelo verificador. Se não der, a linha sai, com a tradução em itálico logo abaixo dela."""
        if not _ESCRITA_ESTRANHA.search(resposta):
            return resposta
        linhas = resposta.split("\n")
        fora = set()
        for i, linha in enumerate(linhas):
            if not _ESCRITA_ESTRANHA.search(linha):
                continue
            russo = morfologia.tem_cirilico(linha)
            nova = llm.responder([
                {"role": "system", "content": "A linha abaixo tem caracteres chineses no lugar de uma palavra. "
                                              "Reescreva a linha inteira trocando-os pela palavra certa, na mesma "
                                              "língua do resto da linha"
                                              + (" (russo), e tire as explicações em português entre parênteses"
                                                 if russo else "")
                                              + ". Não mude mais nada. Responda só com a linha reescrita."},
                {"role": "user", "content": linha}], temperatura=0.0, limite=120).strip()
            boa = nova and "\n" not in nova and not _ESCRITA_ESTRANHA.search(nova) and (
                not russo or (morfologia.tem_cirilico(nova) and not morfologia.suspeitas(nova)
                              and not morfologia.sugestoes_grafia(nova)))
            if boa:
                linhas[i] = nova
                continue
            fora.add(i)
            j = i + 1
            while j < len(linhas) and not linhas[j].strip():
                j += 1
            if russo and j < len(linhas) and re.match(r"\s*[*_](?![*_])", linhas[j]) \
                    and not morfologia.tem_cirilico(linhas[j]):
                fora.add(j)  # a tradução da linha que saiu
        texto = "\n".join(x for k, x in enumerate(linhas) if k not in fora)
        return re.sub(r"\n{3,}", "\n\n", texto).strip()

    def finalizar(self, mensagem: str, resposta: str, modo: str) -> tuple[str, list[dict]]:
        """Depois de a resposta ser gerada: autocorreção do russo, transliterações conferidas, na aula a guarda
        contra elogio falso e, na conversa, a tradução garantida."""
        resposta = _consertar_alfabeto(self.sem_escrita_estranha(resposta))
        correcoes = self.autocorrecao(resposta)
        if correcoes:
            resposta = self.aplicar_autocorrecao(resposta, correcoes)
        resposta = _corrigir_transliteracoes(resposta)
        if modo == "conversa" and morfologia.tem_cirilico(mensagem) and not _eh_citacao(mensagem):
            # a frase dele e a versão corrigida: nenhuma das duas é fala da professora
            resposta = _sem_eco(mensagem + "\n" + self._corrigidas.get(mensagem, ""), resposta)
            resposta = _consertar_italico(resposta)
        if modo == "aula":
            resposta = self.sem_elogio_falso(resposta, com_erro=self._com_erro.get(mensagem, False))
        resposta = self.garantir_traducao(mensagem, resposta, modo)
        sem_repetida = self.sem_pergunta_repetida(mensagem, resposta, modo)
        final = self.garantir_pergunta(mensagem, sem_repetida, modo, evitar=self._feitas.get(mensagem))
        if sem_repetida != resposta and not self._tem_pergunta_em_russo(final):
            final = resposta  # sem uma pergunta nova que preste, melhor a repetida do que a conversa sem pergunta
        return final, correcoes

    @staticmethod
    def nota_autocorrecao(correcoes: list[dict]) -> str:
        return "✏️ Revisei o meu russo: " + "; ".join(
            f"~~{c['trecho']}~~ → **{c['correcao']}** ({c['explicacao']})" for c in correcoes)

    @staticmethod
    def correcoes_markdown(analise: dict) -> str:
        if not analise.get("erros"):
            return ""
        linhas = ["**✏️ Correções**"]
        for e in analise["erros"]:
            certo = f"**{e['correcao']}**" if e["correcao"].strip() else "*(tirar)*"
            linhas.append(f"- ~~{e['trecho']}~~ → {certo} — {e['explicacao']}")
        if analise.get("frase_corrigida"):
            linhas.append(f"\nFrase corrigida: **{analise['frase_corrigida']}**")
        return "\n".join(linhas)

    # ------------------------------------------------------------ montagem do prompt
    def preparar(self, mensagem: str, historico: list[dict], modo: str = "conversa",
                 topico_aula: str | None = None, analise: dict | None = None,
                 buscar: bool = True, contexto_extra: str = "") -> tuple[list[dict], list[str]]:
        partes, usados = [], []
        referencia = None  # tradução de referência de um pedido "Como digo...?", já conferida pelo dicionário
        if modo == "aula" and topico_aula:
            partes.append(self.material_topico(topico_aula))
            usados.append(topico_aula)
        em_portugues = bool(re.search(r"[A-Za-zÀ-ÿ]{3,}", mensagem))
        if buscar and not em_portugues:
            # Mensagem só em russo (conversa ou respostas de exercício): o tema relevante é o dos erros
            # que o revisor achou (no grafo, Erro-[:SOBRE]->Topico), não a semelhança de texto.
            for e in (analise or {}).get("erros", []):
                if e.get("topico") in self.topicos and e["topico"] not in usados:
                    partes.append(self.material_topico(e["topico"]))
                    usados.append(e["topico"])
                    break
        elif buscar:
            # Pergunta em português: até 2 tópicos na conversa, 1 extra na aula. Num pedido de tradução,
            # primeiro os tópicos que a própria tradução usa; a busca completa as vagas.
            vagas = MAX_TOPICOS_BUSCA if modo == "conversa" else 1
            candidatos = [{"id": t} for t in self.topicos_da_traducao(mensagem)]
            rascunho = self.rascunho_da_traducao(mensagem)
            pistas_rascunho = (morfologia.suspeitas(rascunho) + morfologia.sugestoes_grafia(rascunho)
                               if rascunho and morfologia.tem_cirilico(rascunho) else [])
            if pistas_rascunho:
                # rascunho com erro que o dicionário sabe consertar (Я боюсь собаку -> собаки): vale o consertado;
                # se não fechar, fica sem referência
                rascunho = _corrigir_pelo_dicionario(rascunho, pistas_rascunho)
            if modo == "conversa" and rascunho and morfologia.tem_cirilico(rascunho):
                # âncora para a resposta dar a frase inteira e conjugada (eu me visto -> Я одеваюсь),
                # não só o infinitivo; o dicionário não achou nada errado nela
                referencia = rascunho
                partes.append("### Tradução de referência (rascunho conferido pelo dicionário; dê a frase "
                              f"completa assim ou melhor)\n{rascunho}")
            if len(candidatos) < vagas:
                candidatos += self.buscar(mensagem, k=vagas + 1)
            for achado in candidatos:
                if vagas <= 0:
                    break
                if achado["id"] in usados:
                    continue
                partes.append(self.material_topico(achado["id"]))
                usados.append(achado["id"])
                vagas -= 1
        vocab = self.material_palavras(mensagem)
        if vocab:
            partes.append("### Vocabulário citado (do grafo)\n" + vocab)
        pergunta_sobre_palavra = morfologia.tem_cirilico(mensagem) and re.search(r"[A-Za-zÀ-ÿ]", mensagem)
        if pergunta_sobre_palavra:
            # Pergunta que cita russo ("por que два книги está errado?"): o diagnóstico do dicionário
            # entra como material verificado, para a explicação dar o motivo certo.
            pistas = morfologia.suspeitas(mensagem) + morfologia.sugestoes_grafia(mensagem)
            if pistas:
                partes.append("### Verificador de regras sobre o russo citado na pergunta (do dicionário)\n"
                              + "\n".join(f"- {p}" for p in pistas))
        if pergunta_sobre_palavra or (modo == "aula" and morfologia.tem_cirilico(mensagem)):
            tabelas = morfologia.tabelas_para_prompt(mensagem, maximo=3 if modo == "aula" else 2)
            if tabelas:
                partes.append("### Tabelas verificadas (pymorphy3)\n" + tabelas)

        modo_txt = (MODO_AULA.format(titulo=self.topicos.get(topico_aula, ""))
                    if modo == "aula" else MODO_CONVERSA + "\n" + _hoje())
        if modo == "aula" and topico_aula:
            antigos = self.g.erros_recentes(self.aluno, topico_aula, 3)
            if antigos:
                modo_txt += "\n- Erros que o aluno já cometeu neste tópico (aproveite para reforçar): " + "; ".join(
                    f"{e['trecho']} → {e['correcao']}" for e in antigos)
        sistema = "\n\n".join([
            PERSONA.format(nome=config.PROFESSORA_NOME, genero=_regra_genero()),
            modo_txt,
            "=== MATERIAL VERIFICADO ===\n" + ("\n\n".join(partes) if partes else "(nenhum material específico)")
            + "\n=== FIM DO MATERIAL ===",
        ])

        conteudo = mensagem
        # A pergunta que o aluno fez à Анна, citada na nota: só "se ele fez uma pergunta, responda-a" o modelo às
        # vezes ignorava (Ты любишь футбол? → devolvia outra pergunta sem dizer se gosta).
        perguntas = [f.strip() for f in re.split(r"(?<=[.!?…])\s+", mensagem)
                     if f.strip().endswith("?") and morfologia.tem_cirilico(f)]
        # A pergunta de volta: em russo (às vezes vinha só em português) e nova (não a dele repetida inteira).
        # Numa despedida (До завтра!), nada de pergunta nem assunto novo: ela se despede também.
        if modo == "conversa" and eh_despedida(mensagem):
            responder = ("ele está se despedindo: despeça-se também, com carinho, em russo (por exemplo Пока! До "
                         "завтра!), em uma ou duas frases curtas com a tradução em itálico embaixo; não faça "
                         "pergunta nem comece assunto novo")
        elif perguntas:
            # «Где живёт мой брат?»: мой é do aluno. Com "responda em primeira pessoa" o modelo falava do próprio
            # irmão (У меня есть брат, он живёт в Казани); a pergunta sobre ele pede a memória da conversa.
            pergunta = " ".join(perguntas)
            meus = list(dict.fromkeys(w.lower() for w in morfologia.PALAVRA_RU.findall(pergunta)
                                      if w.lower() in _DO_ALUNO))
            if meus:
                trocas = ", ".join(f"«{w}» → «{_DO_ALUNO[w]}»" for w in meus)
                quem = (f"responda em primeira pessoa, como a {NOME}" if _PARA_ANNA.search(pergunta) else
                        "a pergunta é sobre ELE: responda sobre ele com o que ele contou antes nesta conversa "
                        "(se ele não contou, diga que não sabe e pergunte)")
                responder = (f"ele perguntou «{pergunta}»: {', '.join(f'«{w}»' for w in meus)} aí se refere a ELE, "
                             f"o aluno, e não a você (na sua resposta: {trocas}); {quem}, com uma resposta concreta, "
                             "e só depois faça a ele UMA pergunta em russo, nova e sobre o mesmo assunto (não repita "
                             "a pergunta dele inteira), com a tradução em itálico embaixo")
            else:
                responder = (f"ele perguntou «{pergunta}»: comece respondendo isso em primeira pessoa, como "
                             f"a {NOME}, com uma resposta concreta (se for de sim ou não: sim ou não e um detalhe), e só "
                             "depois faça a ele UMA pergunta em russo, nova e sobre o mesmo assunto (não repita a "
                             "pergunta dele inteira), com a tradução em itálico embaixo")
        else:
            # (só a pergunta de volta, sem reagir, soava fria: «Сегодня у меня день рождения!» → «Сколько тебе лет?»)
            responder = ("se ele fez uma pergunta, responda-a primeiro, em primeira pessoa; se ele contou algo, "
                         "comece reagindo a isso numa frase curta, como uma pessoa de verdade (parabéns por uma data "
                         "especial, pena por uma notícia ruim, interesse por uma novidade); termine com UMA pergunta "
                         "em russo, com a tradução em itálico embaixo")
        # Num diálogo longo ela repetia uma pergunta já feita («Ты любишь зиму?» no 1º e no 3º turno).
        feitas = _perguntas_feitas(historico[-MAX_HISTORICO:]) if modo == "conversa" else []
        if len(self._feitas) > 50:
            self._feitas.clear()
        # (para conferir a fala pronta, em finalizar, valem também as curtas: «А ты?» duas vezes soa robótico)
        self._feitas[mensagem] = _perguntas_feitas(historico[-MAX_HISTORICO:], minimo=1) if modo == "conversa" else []
        if feitas and not eh_despedida(mensagem):
            responder += ("; a pergunta do fim tem de ser diferente das que você já fez nesta conversa ("
                          + ", ".join(f"«{f}»" for f in feitas[-4:]) + ")")
        # Exercício de escolha (читал / прочитал) na fala anterior: o modelo tendia a achar um motivo para a opção
        # que o aluno escolheu. Decidir antes qual opção a frase pede evita isso.
        anterior = historico[-1]["content"] if historico and historico[-1]["role"] == "assistant" else ""
        escolha = (" Nos exercícios de escolha (X / Y), decida primeiro, pela regra do tópico, qual opção a frase "
                   "pede, e só depois compare com a resposta do aluno: se ele escolheu a outra, está errado."
                   if re.search(r"[А-Яа-яЁё]+\s*/\s*[А-Яа-яЁё]+", anterior) else "")
        if analise and analise.get("erros"):
            lista = "; ".join(f"{e['trecho']} → {e['correcao']} ({e['explicacao']})" for e in analise["erros"])
            if modo == "aula":
                # (com «новые друга → новых друга» na nota, ela chegou a corrigir para «двое новых друзей»)
                conteudo += (f"\n\n[Nota do revisor automático, use para corrigir: {lista}. Há erros nas respostas: "
                             "então NÃO diga que ele acertou tudo. Em cada erro, a resposta certa é a do revisor "
                             "(depois de →), conferida pelo dicionário: mostre exatamente essa forma, sem trocá-la "
                             f"por outra construção.{escolha}]")
            else:
                corrigida = analise.get("frase_corrigida") or ""
                conteudo += (f"\n\n[Nota do sistema, o aluno não vê: estes erros JÁ foram mostrados a ele: {lista}. "
                             "Não repita a lista"
                             + (f" e não comece com «{corrigida}» (isso é a frase DELE, não sua)" if corrigida else "")
                             + f". Responda ao que ele quis dizer, em russo; {responder}.]")
        elif modo == "conversa" and analise and analise.get("escreveu_em_russo"):
            conteudo += ("\n\n[Nota do sistema, o aluno não vê: o russo desta mensagem está correto. Responda ao que "
                         f"ele disse, sem repetir a frase dele; {responder}.]")
        elif modo == "aula" and morfologia.tem_cirilico(mensagem):
            conteudo += ("\n\n[Nota do sistema: confira cada resposta com cuidado usando as tabelas verificadas; "
                         f"o revisor automático pode deixar passar erros.{escolha}]")
        elif modo == "conversa" and morfologia.tem_cirilico(mensagem) and _eh_citacao(mensagem):
            conteudo += ("\n\n[Nota do sistema, o aluno não vê: ele escreveu em português e só cita o russo. "
                         "Responda em português, como professora; o russo vai só nos exemplos.]")
        elif modo == "conversa" and referencia:
            conteudo += (f"\n\n[Nota do sistema, o aluno não vê: é um pedido de tradução. Comece pela frase inteira, "
                         f"do jeito que ele a diria, já conjugada (referência conferida: «{referencia}»), com a "
                         "tradução; não comece pelo infinitivo nem por uma palavra solta. Depois explique a regra. Ele "
                         "ainda não tentou traduzir: não diga que ele acertou.]")
        if contexto_extra:
            # (na Babuxca: a página do caderno que ele está lendo; fica fora da revisão, que só vê a mensagem)
            conteudo += f"\n\n[Nota do sistema, o aluno não vê: {contexto_extra}]"

        mensagens = [{"role": "system", "content": sistema}]
        mensagens += [{"role": m["role"], "content": m["content"]} for m in historico[-MAX_HISTORICO:]]
        mensagens.append({"role": "user", "content": conteudo})
        return mensagens, usados

    # ------------------------------------------------------------ pontos de entrada
    def processar(self, mensagem: str, historico: list[dict], modo: str = "conversa",
                  topico_aula: str | None = None, contexto_extra: str = "") -> tuple[dict, list[str], Iterator[str]]:
        contexto = historico[-1]["content"] if historico and historico[-1]["role"] == "assistant" else ""
        analise = self.analisar(mensagem, contexto)
        if modo == "aula" and contexto and morfologia.tem_cirilico(mensagem):
            escolhas = self.conferir_escolhas(mensagem, contexto, topico_aula, analise["erros"])
            if escolhas:
                analise = {**analise, "erros": analise["erros"] + escolhas, "escreveu_em_russo": True}
        if len(self._com_erro) > 50:
            self._com_erro.clear()
        self._com_erro[mensagem] = modo == "aula" and bool(analise["erros"])
        if len(self._corrigidas) > 50:
            self._corrigidas.clear()
        self._corrigidas[mensagem] = analise.get("frase_corrigida") or ""
        if self.registrar:
            for erro in analise["erros"]:
                self.g.registrar_erro(self.aluno, erro, mensagem)
            self.g.registrar_palavras_usadas(self.aluno, morfologia.lemas(mensagem))
        mensagens, usados = self.preparar(mensagem, historico, modo, topico_aula, analise,
                                          contexto_extra=contexto_extra)
        return analise, usados, llm.responder_stream(mensagens)

    def revisar_texto(self, texto: str) -> tuple[str, list[dict]]:
        """Confere o russo de um texto que ela escreveu fora da conversa (uma anotação do caderno da Babuxca):
        a mesma autocorreção da resposta, sem as regras de formato da conversa."""
        texto = _consertar_alfabeto(self.sem_escrita_estranha(texto))
        correcoes = self.autocorrecao(texto)
        if correcoes:
            texto = self.aplicar_autocorrecao(texto, correcoes)
        return _corrigir_transliteracoes(texto), correcoes

    def iniciar_aula(self, topico_id: str, historico: list[dict] | None = None) -> tuple[str, Iterator[str]]:
        if self.registrar:
            self.g.registrar_estudo(self.aluno, topico_id)
        pedido = f"Vamos começar a aula sobre: {self.topicos[topico_id]}."
        mensagens, _ = self.preparar(pedido, historico or [], modo="aula", topico_aula=topico_id, buscar=False)
        return pedido, llm.responder_stream(mensagens)
