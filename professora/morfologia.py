"""Gramática russa verificada com pymorphy3 (dicionário OpenCorpora).

O LLM às vezes inventa formas de palavras. Este módulo é a "fonte da verdade"
para declinações, conjugações e análise das palavras que o aluno escreve.
"""
import re
from functools import lru_cache

import pymorphy3

_morph = pymorphy3.MorphAnalyzer()

PALAVRA_RU = re.compile(r"[А-Яа-яЁё]+(?:-[А-Яа-яЁё]+)?")

CLASSES = {
    "NOUN": "substantivo", "ADJF": "adjetivo", "ADJS": "adjetivo (forma curta)",
    "COMP": "comparativo", "VERB": "verbo", "INFN": "verbo (infinitivo)",
    "PRTF": "particípio", "PRTS": "particípio (curto)", "GRND": "gerúndio",
    "NUMR": "numeral", "ADVB": "advérbio", "NPRO": "pronome", "PRED": "predicativo",
    "PREP": "preposição", "CONJ": "conjunção", "PRCL": "partícula", "INTJ": "interjeição",
}
CASOS = {
    "nomn": "nominativo", "gent": "genitivo", "datv": "dativo", "accs": "acusativo",
    "ablt": "instrumental", "loct": "preposicional", "voct": "vocativo",
    "gen2": "genitivo partitivo", "acc2": "acusativo", "loc2": "preposicional (locativo)",
}
GENEROS = {"masc": "masculino", "femn": "feminino", "neut": "neutro", "ms-f": "masc./fem."}
ASPECTOS = {"perf": "perfectivo", "impf": "imperfectivo"}
TEMPOS = {"pres": "presente", "past": "passado", "futr": "futuro"}
PESSOAS = {"1per": "1ª pessoa", "2per": "2ª pessoa", "3per": "3ª pessoa"}
NUMEROS = {"sing": "singular", "plur": "plural"}

ORDEM_CASOS = ["nomn", "gent", "datv", "accs", "ablt", "loct"]

# ---------------------------------------------------------------- transliteração
_RU_LAT = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo", "ж": "zh",
    "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o",
    "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "kh", "ц": "ts",
    "ч": "ch", "ш": "sh", "щ": "shch", "ъ": "", "ы": "y", "ь": "'", "э": "e", "ю": "yu",
    "я": "ya",
}
_VOGAIS_RU = set("аеёиоуыэюяьъ")


def transliterar(texto: str) -> str:
    """Cirílico -> latino (sistema simples, sem marcar o acento tônico)."""
    saida = []
    anterior = ""
    for ch in texto:
        baixo = ch.lower()
        if baixo in _RU_LAT:
            lat = _RU_LAT[baixo]
            if baixo == "е" and (not anterior or anterior in _VOGAIS_RU or not anterior.isalpha()):
                lat = "ye"
            if ch.isupper() and lat:
                lat = lat[0].upper() + lat[1:]
            saida.append(lat)
        else:
            saida.append(ch)
        anterior = baixo
    return "".join(saida)


_LAT_RU = [
    ("shch", "щ"), ("sch", "щ"), ("tsya", "тся"), ("zh", "ж"), ("kh", "х"), ("ts", "ц"), ("ch", "ч"),
    ("sh", "ш"), ("yo", "ё"), ("yu", "ю"), ("ya", "я"), ("ye", "е"), ("''", "ъ"),
    ("a", "а"), ("b", "б"), ("v", "в"), ("w", "в"), ("g", "г"), ("d", "д"), ("e", "е"),
    ("z", "з"), ("i", "и"), ("j", "й"), ("k", "к"), ("l", "л"), ("m", "м"), ("n", "н"),
    ("o", "о"), ("p", "п"), ("r", "р"), ("s", "с"), ("t", "т"), ("u", "у"), ("f", "ф"),
    ("h", "х"), ("x", "х"), ("c", "ц"), ("'", "ь"),
]
_VOGAIS_LAT = set("aeiouy")


def latino_para_cirilico(texto: str) -> str:
    """Converte russo digitado em letras latinas para cirílico (aproximado).

    Exemplos: "ya chitayu knigu" -> "я читаю книгу"; "eto moy dom" -> "это мой дом".
    """
    resultado = []
    for token in re.split(r"(\W+)", texto):
        if not token or not re.match(r"[A-Za-z']", token):
            resultado.append(token)
            continue
        i, palavra = 0, []
        baixo = token.lower()
        while i < len(baixo):
            if baixo[i] == "y" and not baixo.startswith(("yo", "yu", "ya", "ye"), i):
                # y depois de vogal = й (moy -> мой); depois de consoante = ы (ty -> ты)
                anterior = baixo[i - 1] if i > 0 else ""
                palavra.append("й" if (not anterior or anterior in _VOGAIS_LAT) else "ы")
                i += 1
                continue
            if baixo[i] == "e" and i == 0:
                palavra.append("э")  # eto -> это (no começo da palavra)
                i += 1
                continue
            for lat, cyr in _LAT_RU:
                if baixo.startswith(lat, i):
                    palavra.append(cyr)
                    i += len(lat)
                    break
            else:
                palavra.append(baixo[i])
                i += 1
        convertido = "".join(palavra)
        if token[0].isupper():
            convertido = convertido[:1].upper() + convertido[1:]
        resultado.append(convertido)
    return "".join(resultado)


def tem_cirilico(texto: str) -> bool:
    return bool(PALAVRA_RU.search(texto))


def russo_em_letras_latinas(texto: str) -> str | None:
    """Se o texto for russo digitado com letras latinas ('ya lyublyu kofe'), devolve-o em cirílico.

    Critério: depois de convertidas, quase todas as palavras existem no dicionário russo.
    Frases em português quase nunca passam (acentos, ç e palavras como 'como', 'você' não viram russo).
    """
    if tem_cirilico(texto) or not re.search(r"[A-Za-z]", texto):
        return None
    convertido = latino_para_cirilico(texto)
    if re.search(r"[A-Za-zÀ-ÿ]", convertido):
        return None  # sobrou letra sem correspondente (q, w, x, acentos...): não é russo transliterado

    def corrigir(m):  # quem digita 'delayesh' costuma esquecer o sinal brando: делаеш -> делаешь
        w = m.group(0)
        return w + "ь" if not _morph.word_is_known(w.lower()) and _morph.word_is_known(w.lower() + "ь") else w
    convertido = PALAVRA_RU.sub(corrigir, convertido)
    # 'u menya yest' = у меня есть (e não ест, 'come')
    convertido = re.sub(r"(?i)(у\s+(?:меня|тебя|него|неё|нее|нас|вас|них))\s+ест(?!\w)", r"\1 есть", convertido)
    palavras = [w.lower() for w in PALAVRA_RU.findall(convertido) if len(w) >= 2]
    conhecida = {w: _morph.word_is_known(w) for w in palavras}
    longas = [w for w in palavras if len(w) >= 4]
    # Exige ao menos uma palavra longa reconhecida e nenhuma palavra longa desconhecida:
    # assim 'tá bom' ou 'da para explicar' (português) não viram cirílico.
    if not longas or not all(conhecida[w] for w in longas):
        return None
    return convertido if sum(conhecida.values()) / len(palavras) >= 0.8 else None


# ---------------------------------------------------------------- análise
def _descrever_tag(tag) -> str:
    partes = [CLASSES.get(tag.POS, tag.POS or "?")]
    for valor, nomes in ((tag.gender, GENEROS), (tag.aspect, ASPECTOS), (tag.tense, TEMPOS),
                         (tag.person, PESSOAS), (tag.case, CASOS), (tag.number, NUMEROS)):
        if valor:
            partes.append(nomes.get(valor, valor))
    if tag.mood == "impr":
        partes.append("imperativo")
    return ", ".join(partes)


def analisar_texto(texto: str, limite: int = 25) -> list[dict]:
    """Analisa cada palavra russa do texto: lema, classe e forma gramatical."""
    resultado = []
    for palavra in PALAVRA_RU.findall(texto)[:limite]:
        parses = _morph.parse(palavra)
        p = parses[0]
        alternativas = []
        for outra in parses[1:4]:
            desc = f"{outra.normal_form}: {_descrever_tag(outra.tag)}"
            if outra.score >= 0.1 and desc not in alternativas:
                alternativas.append(desc)
        resultado.append({
            "palavra": palavra,
            "lema": p.normal_form,
            "classe": p.tag.POS,
            "descricao": _descrever_tag(p.tag),
            "conhecida": _morph.word_is_known(palavra),
            "alternativas": alternativas,
        })
    return resultado


def analise_para_prompt(texto: str) -> str:
    linhas = []
    for a in analisar_texto(texto):
        linha = f"- {a['palavra']} → {a['lema']} ({a['descricao']})"
        if not a["conhecida"]:
            linha += " [palavra NÃO encontrada no dicionário: pode estar escrita errado]"
        elif a["alternativas"]:
            linha += " [outras leituras possíveis: " + "; ".join(a["alternativas"]) + "]"
        linhas.append(linha)
    return "\n".join(linhas)


def lemas(texto: str) -> list[str]:
    vistos = []
    for a in analisar_texto(texto, limite=60):
        if a["lema"] not in vistos:
            vistos.append(a["lema"])
    return vistos


# ---------------------------------------------------------------- tabelas
def _forma(parse, grammemes) -> str:
    f = parse.inflect(set(grammemes))
    return f.word if f else "—"


def _parse_preferido(palavra: str, classes: tuple[str, ...]):
    for p in _morph.parse(palavra.lower()):
        if p.tag.POS in classes:
            return p
    return None


# Substantivos que só existem no plural (o dicionário às vezes os lê como plural de outra palavra).
SO_PLURAL = {"деньги", "часы", "брюки", "очки", "ножницы", "сутки", "каникулы", "ворота", "духи",
             "щи", "дрова", "обои", "джинсы", "шахматы", "выборы", "переговоры", "сливки", "весы"}


@lru_cache(maxsize=512)
def declinar_substantivo(palavra: str) -> str | None:
    p = _parse_preferido(palavra, ("NOUN",))
    if not p:
        return None
    if palavra in SO_PLURAL:
        plural = next((x for x in _morph.parse(palavra) if x.tag.POS == "NOUN" and x.tag.number == "plur"), p)
        linhas = [f"**{palavra}** ({transliterar(palavra)}) — substantivo usado só no plural", "",
                  "| Caso | Plural |", "|---|---|"]
        for c in ORDEM_CASOS:
            forma = _forma(plural, {c, "plur"})
            linhas.append(f"| {CASOS[c]} | {'(о) ' + forma if c == 'loct' and forma != '—' else forma} |")
        return "\n".join(linhas)
    base = _morph.parse(p.normal_form)
    base = next((b for b in base if b.tag.POS == "NOUN"), p)
    genero = GENEROS.get(base.tag.gender, "?")
    animado = "animado" if base.tag.animacy == "anim" else "inanimado"
    linhas = [f"**{base.normal_form}** ({transliterar(base.normal_form)}) — substantivo {genero}, {animado}",
              "", "| Caso | Singular | Plural |", "|---|---|---|"]
    for c in ORDEM_CASOS:
        sing = _forma(base, {c, "sing"})
        plur = _forma(base, {c, "plur"})
        prefixo = "(о) " if c == "loct" else ""
        linhas.append(f"| {CASOS[c]} | {prefixo + sing if sing != '—' else sing} | "
                      f"{prefixo + plur if plur != '—' else plur} |")
    return "\n".join(linhas)


@lru_cache(maxsize=512)
def declinar_adjetivo(palavra: str) -> str | None:
    p = _parse_preferido(palavra, ("ADJF",))
    if not p:
        return None
    base = next((b for b in _morph.parse(p.normal_form) if b.tag.POS == "ADJF"), p)
    linhas = [f"**{base.normal_form}** ({transliterar(base.normal_form)}) — adjetivo", "",
              "| Caso | Masculino | Feminino | Neutro | Plural |", "|---|---|---|---|---|"]
    for c in ORDEM_CASOS:
        cel = []
        for g in ("masc", "femn", "neut", "plur"):
            gram = {c, g} if g != "plur" else {c, "plur"}
            if g != "plur":
                gram.add("sing")
            if c == "accs" and g in ("masc", "plur"):
                inan, anim = _forma(base, gram | {"inan"}), _forma(base, gram | {"anim"})
                cel.append(inan if inan == anim else f"{inan} / {anim} (animado)")
            else:
                cel.append(_forma(base, gram))
        linhas.append(f"| {CASOS[c]} | " + " | ".join(cel) + " |")
    return "\n".join(linhas)


@lru_cache(maxsize=512)
def conjugar_verbo(palavra: str) -> str | None:
    p = _parse_preferido(palavra, ("INFN", "VERB"))
    if not p:
        return None
    inf = next((b for b in _morph.parse(p.normal_form) if b.tag.POS == "INFN"), None)
    if not inf:
        return None
    aspecto = inf.tag.aspect
    tempo = "pres" if aspecto == "impf" else "futr"
    titulo_tempo = ("Presente" if aspecto == "impf"
                    else "Futuro simples (perfectivo NÃO tem presente)")
    pronomes = [("я", "1per", "sing"), ("ты", "2per", "sing"), ("он/она", "3per", "sing"),
                ("мы", "1per", "plur"), ("вы", "2per", "plur"), ("они", "3per", "plur")]
    linhas = [f"**{inf.word}** ({transliterar(inf.word)}) — verbo {ASPECTOS.get(aspecto, '?')}", "",
              f"| Pessoa | {titulo_tempo} |", "|---|---|"]
    for pron, pes, num in pronomes:
        linhas.append(f"| {pron} | {_forma(inf, {'VERB', tempo, pes, num, 'indc'})} |")
    passado = [_forma(inf, {"VERB", "past", g, "sing"}) for g in ("masc", "femn", "neut")]
    passado.append(_forma(inf, {"VERB", "past", "plur"}))
    linhas += ["", "| Passado | masc. | fem. | neutro | plural |", "|---|---|---|---|---|",
               "| | " + " | ".join(passado) + " |"]
    imp_sg = _forma(inf, {"VERB", "impr", "excl", "sing"})
    imp_pl = _forma(inf, {"VERB", "impr", "excl", "plur"})
    linhas += ["", f"Imperativo: **{imp_sg}** (ты) / **{imp_pl}** (вы)"]
    if aspecto == "impf":
        linhas.append(f"Futuro: **буду {inf.word}**, будешь {inf.word}... (буду + infinitivo)")
    return "\n".join(linhas)


def tabela(palavra: str) -> str:
    """Tabela verificada para qualquer palavra (substantivo, adjetivo ou verbo)."""
    palavra = palavra.strip().lower()
    if not palavra:
        return ""
    if not tem_cirilico(palavra):
        palavra = latino_para_cirilico(palavra)
    if not _morph.word_is_known(palavra) and _morph.word_is_known(palavra + "ь"):
        palavra += "ь"  # 'khotet' -> хотет -> хотеть (o sinal brando costuma ficar de fora)
    if not _morph.word_is_known(palavra):
        perto = sugestoes_grafia(palavra)
        dica = f" {perto[0].split(';', 1)[1].strip().capitalize()}." if perto and ";" in perto[0] else ""
        return f"Não encontrei **{palavra}** no dicionário. Confira a grafia.{dica}"
    p = _morph.parse(palavra)[0]
    ordem = {"NOUN": declinar_substantivo, "ADJF": declinar_adjetivo, "ADJS": declinar_adjetivo,
             "INFN": conjugar_verbo, "VERB": conjugar_verbo}
    funcoes = [ordem[p.tag.POS]] if p.tag.POS in ordem else []
    funcoes += [f for f in (declinar_substantivo, conjugar_verbo, declinar_adjetivo) if f not in funcoes]
    for f in funcoes:
        t = f(palavra)
        if t:
            return t
    return f"**{palavra}** → {p.normal_form} ({_descrever_tag(p.tag)}). Essa palavra não declina."


def tabelas_para_prompt(texto: str, maximo: int = 3) -> str:
    """Tabelas verificadas das principais palavras russas de um texto."""
    tabelas, vistos = [], set()
    for a in analisar_texto(texto):
        if a["classe"] not in ("NOUN", "ADJF", "INFN", "VERB") or not a["conhecida"]:
            continue
        if a["lema"] in vistos:
            continue
        vistos.add(a["lema"])
        palavra = a["palavra"].lower()
        t = tabela(palavra if palavra in SO_PLURAL else a["lema"])
        if t:
            tabelas.append(t)
        if len(tabelas) >= maximo:
            break
    return "\n\n".join(tabelas)


# ---------------------------------------------------------------- verificador por regras
_PRONOMES = {"я", "ты", "он", "она", "оно", "мы", "вы", "они"}
_PRONOME_SUJEITO = {
    "я": ("1per", "sing", None), "ты": ("2per", "sing", None), "он": ("3per", "sing", "masc"),
    "она": ("3per", "sing", "femn"), "оно": ("3per", "sing", "neut"), "мы": ("1per", "plur", None),
    "вы": ("2per", "plur", None), "они": ("3per", "plur", None),
}
_DATIVO_PRONOME = {"я": "мне", "ты": "тебе", "он": "ему", "она": "ей", "оно": "ему", "мы": "нам", "вы": "вам", "они": "им"}
_DATIVOS_PRONOME = set(_DATIVO_PRONOME.values())
_UM = {"один", "одна", "одно"}
_ACUSATIVO_PRONOME = {"я": "меня", "ты": "тебя", "он": "его", "она": "её", "оно": "его", "мы": "нас", "вы": "вас", "они": "их"}
_DOIS_A_QUATRO = {"два", "две", "три", "четыре", "оба", "обе"}
_CINCO_EM_DIANTE = {"пять", "шесть", "семь", "восемь", "девять", "десять", "одиннадцать", "двенадцать",
                    "тринадцать", "четырнадцать", "пятнадцать", "шестнадцать", "семнадцать", "восемнадцать",
                    "девятнадцать", "двадцать", "тридцать", "сорок", "пятьдесят", "шестьдесят", "семьдесят",
                    "восемьдесят", "девяносто", "сто", "много", "мало", "сколько", "несколько"}
_QUANTIDADE = {"много", "мало", "сколько"}  # aceitam genitivo singular com incontáveis: много воды
# casos que cada preposição aceita (o primeiro é o mais comum)
_CASOS_PREPOSICAO = {
    "в": ("loct", "accs"), "во": ("loct", "accs"), "на": ("loct", "accs"),
    "о": ("loct",), "об": ("loct",), "обо": ("loct",),
    "с": ("ablt", "gent"), "со": ("ablt", "gent"),
    "у": ("gent",), "из": ("gent",), "без": ("gent",), "для": ("gent",), "от": ("gent",), "до": ("gent",),
    "после": ("gent",), "около": ("gent",), "к": ("datv",), "ко": ("datv",), "по": ("datv", "loct", "accs"),
    "над": ("ablt",), "под": ("ablt", "accs"), "перед": ("ablt",), "за": ("ablt", "accs"), "между": ("ablt",),
    "про": ("accs",), "через": ("accs",),
}
_VARIANTES_CASO = {"loct": {"loct", "loc2"}, "gent": {"gent", "gen2"}, "accs": {"accs", "acc2"}}
_VERBOS_SEM_OBJETO = {"звать", "называться", "быть", "стать", "являться"}
# verbos que também aceitam o objeto no genitivo: ждать автобуса, хочу воды, желаю удачи, прошу помощи
_OBJETO_GENITIVO = {"ждать", "подождать", "ожидать", "желать", "пожелать", "требовать", "потребовать",
                    "просить", "попросить", "хотеть", "захотеть"}
# verbos em que a PESSOA vai para o dativo (a quem?): писать маме, давать брату
_DATIVO_PARA_PESSOA = {"писать", "написать", "давать", "дать", "говорить", "сказать", "отвечать", "ответить",
                       "покупать", "купить", "показывать", "показать", "дарить", "подарить", "отправлять",
                       "отправить", "читать", "прочитать", "звонить", "позвонить", "помогать", "помочь",
                       "объяснять", "объяснить", "рассказывать", "рассказать", "обещать", "пообещать"}
_PEDE_INSTRUMENTAL = {"работать", "стать", "становиться", "заниматься", "интересоваться", "являться"}


_POR_PRONOME_ERRADO = {"меня": "мне", "тебя": "тебе", "него": "нему", "нее": "ней", "неё": "ней", "них": "ним"}
_PESSOA_DO_PRONOME = {"я": ("1per", "sing", None), "ты": ("2per", "sing", None), "он": ("3per", "sing", "masc"),
                      "она": ("3per", "sing", "femn"), "оно": ("3per", "sing", "neut"), "мы": ("1per", "plur", None),
                      "вы": ("2per", "plur", None), "они": ("3per", "plur", None)}


def _concorda_com_pronome(verbo, pronome: str) -> bool:
    """O verbo conjugado concorda com o pronome sujeito? (ешь × ты: sim; нравится × я: não)."""
    pessoa, numero, genero = _PESSOA_DO_PRONOME.get(pronome, (None, None, None))
    if pessoa is None:
        return False
    if verbo.tag.person:
        return (str(verbo.tag.person), str(verbo.tag.number)) == (pessoa, numero)
    if str(verbo.tag.tense) == "past":  # passado: número e gênero (я/ты: masc ou fem)
        if str(verbo.tag.number) != numero:
            return False
        if numero == "plur":
            return True
        g = str(verbo.tag.gender)
        return g == genero if genero else g in ("masc", "femn")
    return False


def _leituras(palavra: str) -> list:
    """Leituras plausíveis: sem as muito raras e sem sobrenomes (машина ≠ 'Машин').

    Num empate (парке: парк ou парка, 'jaqueta'?), vem primeiro a palavra que o curso usa."""
    todas = _morph.parse(palavra.lower())
    boas = [p for p in todas if p.score >= 0.02 and "Surn" not in p.tag and "Patr" not in p.tag] or todas[:1]
    topo = boas[0]
    curso = _lemas_do_curso()

    def empate_do_curso(p):
        return p.tag.POS == topo.tag.POS and p.score >= topo.score * 0.5 and p.normal_form in curso
    if topo.normal_form not in curso and any(empate_do_curso(p) for p in boas):
        boas = sorted(boas, key=lambda p: not empate_do_curso(p))  # estável: o resto mantém a ordem
    return boas


@lru_cache(maxsize=1)
def _lemas_do_curso() -> frozenset:
    """Lemas das palavras do vocabulário e do material dos tópicos."""
    import json
    from pathlib import Path
    pasta = Path(__file__).resolve().parent.parent / "dados"
    lemas = {w["ru"].lower() for w in json.loads((pasta / "vocabulario.json").read_text(encoding="utf-8"))["palavras"]}
    texto = (pasta / "topicos.json").read_text(encoding="utf-8")
    lemas |= {_morph.parse(w.lower())[0].normal_form for w in PALAVRA_RU.findall(texto)}
    return frozenset(lemas)


def _concordam(adj, nome) -> bool:
    """Adjetivo e substantivo no mesmo caso, número e gênero (в прошлом году: loc2 conta como loct)."""
    if _caso_base(adj) != _caso_base(nome) or str(adj.tag.number) != str(nome.tag.number):
        return False
    return str(nome.tag.number) == "plur" or nome.tag.gender is None or "Ms-f" in nome.tag \
        or str(adj.tag.gender) == str(nome.tag.gender)


def _no_caso_da_preposicao(prep: str, adjs_todas: list, nomes: list, adjetivos: list) -> tuple[str, str] | None:
    """Depois de uma preposição: o caso que ela pede (o do primeiro adjetivo, se ele já estiver num dos casos dela) e
    o sintagma inteiro nesse caso. о + нашем новый учитель -> ('loct', 'нашем новом учителе'); на + прошлой неделю ->
    ('loct', 'прошлой неделе')."""
    governo = _CASOS_PREPOSICAO.get(prep)
    if not governo or not nomes:
        return None
    caso = next((c for c in governo if _tem_caso(adjs_todas, (c,))), governo[0])
    nome = nomes[0].inflect({caso, str(nomes[0].tag.number or "sing")})
    if not nome:
        return None
    forma = _locativo(nomes) if caso == "loct" and prep in ("в", "во", "на") else _forma_caso(nomes, caso)
    return caso, " ".join([_adjetivo_concordando(a, nome) for a in adjetivos] + [forma])


def _adjetivo_concordando(adj, nome) -> str:
    """A forma do adjetivo que concorda com o substantivo (caso, número, gênero; animado no acusativo)."""
    gram = {_caso_base(nome), str(nome.tag.number or "sing")}
    if str(nome.tag.number) != "plur" and nome.tag.gender and str(nome.tag.gender) != "GNdr":
        gram.add(str(nome.tag.gender))
    if _caso_base(nome) == "accs" and (str(nome.tag.gender) == "masc" or str(nome.tag.number) == "plur"):
        gram.add("anim" if str(nome.tag.animacy) == "anim" else "inan")
    return _forma(adj, gram)


def _depois_de_dois_a_quatro(texto: str, ini: int, anterior: str) -> bool:
    """A palavra que começa em `ini` vem logo depois de 2, 3 ou 4 (два, три, четыре, оба, 22, 34...)?"""
    if anterior in _DOIS_A_QUATRO:
        return True
    m = re.search(r"(\d+)\s*$", texto[:ini])
    return bool(m) and int(m.group(1)) % 10 in (2, 3, 4) and int(m.group(1)) % 100 not in (12, 13, 14)


def _eh_numeral(palavra: str) -> bool:
    """Numeral cardinal ou ordinal (девятьсот, девяностом, первый)."""
    return any(p.tag.POS == "NUMR" or "Anum" in p.tag for p in _leituras(palavra.lower())[:2])


def _caso_base(parse) -> str:
    """loc2/gen2/acc2 (в лесу, чашка чаю) contam como loct/gent/accs."""
    caso = str(parse.tag.case)
    return next((base for base, variantes in _VARIANTES_CASO.items() if caso in variantes), caso)


def _tem_caso(leituras: list, casos) -> bool:
    aceitos = set()
    for c in casos:
        aceitos |= _VARIANTES_CASO.get(c, {c})
    return any(str(p.tag.case) in aceitos for p in leituras if p.tag.case)


def _sujeito_depois_do_verbo(texto: str, tokens: list, i: int, verbo, anterior: str | None) -> bool:
    """O nominativo logo depois do verbo (tokens[i]) pode ser o sujeito: Где работает брат?, В больнице работает
    врач, Когда будет работать магазин? Isso só vale com o verbo na 3ª pessoa e sem sujeito antes dele na oração
    (em Он работает учитель e Я работаю врач, o nominativo depois do verbo está errado)."""
    pessoa = verbo
    if verbo.tag.POS == "INFN":  # o infinitivo segue a pessoa do verbo antes dele: хочу работать / будет работать
        pessoa = next((p for p in _leituras(anterior) if p.tag.POS == "VERB"), None) if anterior else None
        if pessoa is None:
            return False
    if str(pessoa.tag.person) in ("1per", "2per"):
        return False
    x = i - 1
    while x >= 0 and not texto[tokens[x][2]:tokens[x + 1][1]].strip():
        bx = tokens[x][0].lower()
        ls = _leituras(bx)
        if bx in _PRONOMES or bx == "кто" or (
                any(p.tag.POS == "NOUN" and str(p.tag.case) == "nomn" for p in ls)
                and not any(p.tag.POS in ("ADVB", "PREP", "CONJ") for p in ls)
                and not (x > 0 and tokens[x - 1][0].lower() in _CASOS_PREPOSICAO)):
            return False
        x -= 1
    return True


def _forma_caso(leituras: list, caso: str, numero: str | None = None) -> str:
    base = leituras[0]
    forma = _forma(base, {caso, numero or str(base.tag.number or "sing")})
    if base.word[:1] != base.word[:1].lower() or "Geox" in base.tag or "Name" in base.tag:
        forma = forma[:1].upper() + forma[1:]
    return forma


@lru_cache(maxsize=1)
def _formas_do_vocabulario() -> frozenset:
    """Todas as formas (declinadas/conjugadas) das palavras do vocabulário do curso."""
    import json
    from pathlib import Path
    arq = Path(__file__).resolve().parent.parent / "dados" / "vocabulario.json"
    formas = set()
    for w in json.loads(arq.read_text(encoding="utf-8"))["palavras"]:
        for p in _morph.parse(w["ru"].lower())[:2]:
            formas.update(f.word for f in p.lexeme)
    return frozenset(formas)


def _distancia(a: str, b: str) -> int:
    anterior = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        atual = [i]
        for j, cb in enumerate(b, 1):
            atual.append(min(anterior[j] + 1, atual[j - 1] + 1, anterior[j - 1] + (ca != cb)))
        anterior = atual
    return anterior[-1]


distancia = _distancia  # distância de edição (quantas letras trocar/pôr/tirar)


_ALFABETO_RU = "абвгдежзийклмнопрстуфхцчшщъыьэюя"


def _vizinhas_no_dicionario(palavra: str) -> set[str]:
    """Palavras do dicionário a uma letra de distância (uma trocada, faltando, sobrando ou duas invertidas)."""
    cortes = [(palavra[:i], palavra[i:]) for i in range(len(palavra) + 1)]
    edicoes = {a + b[1:] for a, b in cortes if b}
    edicoes |= {a + b[1] + b[0] + b[2:] for a, b in cortes if len(b) > 1}
    edicoes |= {a + c + b[1:] for a, b in cortes if b for c in _ALFABETO_RU}
    edicoes |= {a + c + b for a, b in cortes for c in _ALFABETO_RU}
    return {e for e in edicoes if e != palavra and len(e) > 2 and _morph.word_is_known(e)}


_VOGAIS_TROCAVEIS = set("аоеияёэыую")


def _custo_vizinha(a: str, b: str) -> float:
    """Custo de uma edição só. Os erros de grafia mais comuns custam meio ponto: uma vogal no lugar de outra
    (боиться -> бояться, превет -> привет) e ь / ъ sobrando ou faltando (карандашь -> карандаш)."""
    if len(a) == len(b):
        dif = [(x, y) for x, y in zip(a, b) if x != y]
        return 0.5 if len(dif) == 1 and dif[0][0] in _VOGAIS_TROCAVEIS and dif[0][1] in _VOGAIS_TROCAVEIS else 1.0
    curta, longa = (a, b) if len(a) < len(b) else (b, a)
    return 0.5 if any(longa[:i] + longa[i + 1:] == curta and ch in "ьъ" for i, ch in enumerate(longa)) else 1.0


def sugestoes_grafia(texto: str) -> list[str]:
    """Para palavras que não existem no dicionário, as formas conhecidas mais parecidas."""
    dicas = []
    for m in PALAVRA_RU.finditer(texto):
        palavra = m.group(0)
        baixo = palavra.lower()
        if _morph.word_is_known(baixo) or len(baixo) < 3 or baixo.replace("ё", "е") in _FORMAS_ERRADAS:
            continue
        candidatas = sorted((_distancia(baixo, f), f) for f in _formas_do_vocabulario()
                            if abs(len(f) - len(baixo)) <= 2)
        antes = texto[:m.start()].rstrip(" \t\"'«*(")
        if palavra[:1].isupper() and antes and antes[-1] not in ".!?…\n:" \
                and not (candidatas and candidatas[0][0] <= 1):
            continue  # maiúscula no meio da frase e longe de tudo: nome próprio (Её зовут Мурка); Россие ainda passa
        # além do vocabulário do curso, as palavras do dicionário a uma letra (боиться -> боится, бояться);
        # num empate de custo, o vocabulário do curso vem antes
        def custo(f, d):
            return _custo_vizinha(baixo, f) if d == 1 else float(d)
        todas = {(custo(f, d), 0, f) for d, f in candidatas if d <= 2}
        todas |= {(custo(f, _distancia(baixo, f)), 1, f) for f in _vizinhas_no_dicionario(baixo)}
        perto = list(dict.fromkeys(f for c, _, f in sorted(todas) if c <= 2))[:3]
        if perto:
            dicas.append(f"'{palavra}' não existe no dicionário; formas parecidas: {', '.join(perto)}")
        else:
            dicas.append(f"'{palavra}' não existe no dicionário (provável erro de grafia)")
    return dicas


def suspeitas(texto: str) -> list[str]:
    """Padrões que quase sempre são erro de iniciante, checados com o dicionário.

    São pistas para o revisor (o LLM), não um veredito final.
    """
    tokens = [(m.group(0), m.start(), m.end()) for m in PALAVRA_RU.finditer(texto)]
    dicas = []
    for i in range(len(tokens) - 1):
        w1, ini1, fim1 = tokens[i]
        w2, ini2, _ = tokens[i + 1]
        if texto[fim1:ini2].strip():
            continue  # pontuação entre as duas palavras
        anterior = ""
        if i > 0 and not texto[tokens[i - 1][2]:ini1].strip():
            anterior = tokens[i - 1][0].lower()
        a, b = w1.lower(), w2.lower()
        l1, l2 = _leituras(a), _leituras(b)
        conhecida2 = _morph.word_is_known(b)
        subst2 = [p for p in l2 if p.tag.POS == "NOUN"]
        nomes2 = [p for p in l2 if p.tag.POS in ("NOUN", "NPRO")]
        # Para perguntar "esta palavra PODE estar no caso X?", vale qualquer leitura, até as raras
        # (с ним: o instrumental de он tem pontuação baixíssima no dicionário, mas existe).
        todas2 = [p for p in _morph.parse(b) if "Surn" not in p.tag and "Patr" not in p.tag]
        subst2_todas = [p for p in todas2 if p.tag.POS == "NOUN"]
        nomes2_todas = [p for p in todas2 if p.tag.POS in ("NOUN", "NPRO")]

        # по + pronome: sempre dativo (по тебе, по мне). Fora нас/вас (по вас também se diz) e os possessivos
        # его/её/их (по его словам)
        if a == "по" and b in _POR_PRONOME_ERRADO:
            dicas.append(f"'{w1} {w2}': depois de по o pronome vai para o dativo → {w1} {_POR_PRONOME_ERRADO[b]}")

        # нет: negação errada ou genitivo de ausência
        if a == "нет" and anterior in _PRONOMES:
            dicas.append(f"'{anterior} {w1}': para negar usa-se не (ex.: Я не студент); нет é 'não há' ou a resposta 'não'")
        elif a == "нет" and subst2 and conhecida2 and not _tem_caso(subst2_todas, ("gent",)):
            dicas.append(f"'{w1} {w2}': depois de нет o substantivo vai para o genitivo → {_forma_caso(subst2, 'gent')}")

        # substantivos coordenados: o 2º fica no mesmo caso do 1º (нет сестры и брата, с мамой и папой)
        governo = ("gent",) if a == "нет" else _CASOS_PREPOSICAO.get(a)
        if governo and nomes2 and not (a == "нет" and anterior in _PRONOMES) and (a, b) not in _EXPRESSOES_FIXAS:
            # o caso do 1º substantivo, se ele não for ambíguo (в Москве и Петербург -> Петербурге;
            # mas в кино и театр pode ser direção)
            casos_1 = [c for c in governo if _tem_caso(nomes2_todas, (c,))]
            caso = casos_1[0] if casos_1 else governo[0]
            exigido = (caso,) if len(casos_1) == 1 else governo
            j = i + 2
            while j + 1 < len(tokens) and tokens[j][0].lower() in ("и", "или") \
                    and not texto[tokens[j - 1][2]:tokens[j][1]].strip() and not texto[tokens[j][2]:tokens[j + 1][1]].strip():
                wj = tokens[j + 1][0]
                nomes_j = [p for p in _leituras(wj.lower()) if p.tag.POS in ("NOUN", "NPRO")]
                todas_j = [p for p in _morph.parse(wj.lower()) if p.tag.POS in ("NOUN", "NPRO") and "Surn" not in p.tag]
                # "нет машины и брат не работает": aí брат é sujeito de outra oração
                verbo_depois = j + 2 < len(tokens) and (tokens[j + 2][0].lower() == "не" or any(
                    p.tag.POS == "VERB" for p in _leituras(tokens[j + 2][0].lower())[:1]))
                if nomes_j and _morph.word_is_known(wj.lower()) and not verbo_depois and not _tem_caso(todas_j, exigido):
                    certo = _locativo(nomes_j) if caso == "loct" and a in ("в", "во", "на") else _forma_caso(nomes_j, caso)
                    dicas.append(f"'{texto[ini1:tokens[j + 1][2]]}': {wj} também depende de {w1}, então vai para o "
                                 f"{CASOS[caso]} → {certo}")
                j += 2

        # есть usado como verbo 'ser'
        # (também antes de adjetivo/possessivo e depois de это: Он есть мой брат, Это есть мой дом)
        if a == "есть" and (anterior in _PRONOMES or anterior == "это") and (
                (subst2 and all(str(p.tag.case) == "nomn" for p in subst2))
                or (l2[0].tag.POS == "ADJF" and str(l2[0].tag.case) == "nomn")):
            dicas.append(f"'{anterior} {w1} {w2}': no presente o russo não usa verbo 'ser' → {anterior.capitalize()} {w2}")

        # números
        # 2, 3, 4 + adjetivo + substantivo (четыре маленьких окна): o adjetivo é conferido na regra da concordância;
        # aqui só o substantivo, que vem depois dele
        w3 = tokens[i + 2][0] if i + 2 < len(tokens) and not texto[tokens[i + 1][2]:tokens[i + 2][1]].strip() else ""
        nomes3 = [p for p in _leituras(w3.lower()) if p.tag.POS == "NOUN"] if w3 else []
        adj_no_meio = bool(nomes3) and any(p.tag.POS == "ADJF" for p in l2)
        if a in _DOIS_A_QUATRO and adj_no_meio and _morph.word_is_known(w3.lower()):
            todas3 = [p for p in _morph.parse(w3.lower()) if p.tag.POS == "NOUN" and "Surn" not in p.tag]
            if not any(str(p.tag.case) == "gent" and str(p.tag.number) == "sing" for p in todas3):
                dicas.append(f"'{w1} {w2} {w3}': depois de 2, 3 e 4 o substantivo vai para o genitivo singular → "
                             f"{_forma_caso(nomes3, 'gent', 'sing')}")
        if a in _DOIS_A_QUATRO and subst2 and not adj_no_meio:
            if not any(str(p.tag.case) == "gent" and str(p.tag.number) == "sing" for p in subst2_todas):
                dicas.append(f"'{w1} {w2}': depois de 2, 3 e 4 vem o genitivo singular → {_forma_caso(subst2, 'gent', 'sing')}")
            if a == "два" and str(subst2[0].tag.gender) == "femn":
                dicas.append(f"'{w1} {w2}': com substantivo feminino usa-se две, não два")
            if a == "две" and str(subst2[0].tag.gender) in ("masc", "neut"):
                dicas.append(f"'{w1} {w2}': com substantivo masculino ou neutro usa-se два, não две")
        hora_do_dia = {p.normal_form for p in subst2} & {"утро", "вечер", "ночь"} and _tem_caso(subst2, ("gent",))
        if a in _CINCO_EM_DIANTE and subst2 and not any(p.tag.POS == "NUMR" for p in l2) and not hora_do_dia:
            # (в восемь утра, в семь вечера: "da manhã", não se conta manhãs)
            if a in _QUANTIDADE:  # много воды (incontável, singular) e много книг (contável, plural)
                if not _tem_caso(subst2_todas, ("gent",)):
                    dicas.append(f"'{w1} {w2}': depois de {a} vem o genitivo → {_forma_caso(subst2, 'gent', 'plur')} "
                                 f"(coisas contáveis) ou {_forma_caso(subst2, 'gent', 'sing')} (incontáveis)")
            elif not any(str(p.tag.case) == "gent" and str(p.tag.number) == "plur" for p in subst2_todas):
                certo = "лет" if subst2[0].normal_form == "год" else _forma_caso(subst2, "gent", "plur")
                dicas.append(f"'{w1} {w2}': depois de 5 ou mais vem o genitivo plural → {certo}")
        # один/одна/одно (1, 21, 31...): o substantivo fica no singular, no mesmo caso (двадцать один год)
        # (лет também é lido como лёт, 'voo', no singular: aqui é sempre o plural de год)
        um_fora_do_caso = a in _UM and subst2 and conhecida2 and (b == "лет" or not any(
            str(p.tag.case) in ("nomn", "accs") and str(p.tag.number) == "sing" for p in subst2_todas))
        if um_fora_do_caso:
            dicas.append(f"'{w1} {w2}': depois de {a} (1, 21, 31...) o substantivo fica no singular, sem mudar de "
                         f"caso → {w1} {_forma(subst2[0], {'nomn', 'sing'})}")
        # (Я двадцать лет -> Мне двадцать лет: ver _suspeitas_de_decalque, que olha a frase toda)

        # нравиться: я нравится музыка -> мне нравится. Mas я нравлюсь (тебе) = 'eu agrado' está certo:
        # só é erro se o verbo não concordar com o pronome ou se vier depois a coisa que agrada (я нравлюсь музыка)
        v_gostar = next((p for p in l2 if p.normal_form == "нравиться"), None)
        if a in _PRONOMES and v_gostar:
            seguinte = ""
            if i + 2 < len(tokens) and not texto[tokens[i + 1][2]:tokens[i + 2][1]].strip():
                seguinte = tokens[i + 2][0].lower()
            l3 = _leituras(seguinte) if seguinte else []
            coisa = bool(l3) and (l3[0].tag.POS == "INFN" or (l3[0].tag.POS == "NOUN" and _tem_caso(l3, ("nomn",))
                                                              and not _tem_caso(l3, ("datv",))))
            if not _concorda_com_pronome(v_gostar, a) or coisa:
                dicas.append(f"'{w1} {w2}': com нравиться quem gosta fica no dativo → {_DATIVO_PRONOME[a]} нравится")
        if a in ("нравится", "нравятся"):
            # o que agrada pode vir depois de um adjetivo/demonstrativo: нравятся эта песня
            alvo, trecho, fim = subst2, f"{w1} {w2}", i + 1
            if not subst2 and l2[0].tag.POS == "ADJF" and i + 2 < len(tokens) \
                    and not texto[tokens[i + 1][2]:tokens[i + 2][1]].strip():
                alvo = [p for p in _leituras(tokens[i + 2][0].lower()) if p.tag.POS == "NOUN"]
                trecho, fim = f"{w1} {w2} {tokens[i + 2][0]}", i + 2
            # Мне нравится дома: aqui дома é 'em casa', não 'casas'
            if any(p.tag.POS == "ADVB" for p in _leituras(tokens[fim][0].lower())):
                alvo = []
            # Мне нравятся эта книга и этот фильм: duas coisas, o plural está certo
            varias = fim + 1 < len(tokens) and not texto[tokens[fim][2]:tokens[fim + 1][1]].strip() \
                and tokens[fim + 1][0].lower() in ("и", "или")
            singular = any(str(p.tag.case) == "nomn" and str(p.tag.number) == "sing" for p in alvo)
            plural = any(str(p.tag.case) == "nomn" and str(p.tag.number) == "plur" for p in alvo)
            if a == "нравится" and plural and not singular:
                dicas.append(f"'{trecho}': o que agrada está no plural, então o verbo também → нравятся")
            if a == "нравятся" and singular and not plural and not varias:
                dicas.append(f"'{trecho}': o que agrada está no singular, então o verbo também → нравится")

        # preposição + caso
        if a == "с" and b == "мной":
            dicas.append("'с мной': antes de мной a preposição vira со → со мной")
        elif a in _CASOS_PREPOSICAO and nomes2 and conhecida2 and not _tem_caso(nomes2_todas, _CASOS_PREPOSICAO[a]) \
                and (a, b) not in _EXPRESSOES_FIXAS \
                and not _tem_caso([p for p in todas2 if p.tag.POS == "ADJF"], _CASOS_PREPOSICAO[a]) \
                and not (b.replace("ё", "е") in ("его", "ее", "их") and i + 2 < len(tokens)
                         and not texto[tokens[i + 1][2]:tokens[i + 2][1]].strip()
                         and any(p.tag.POS in ("NOUN", "ADJF") for p in _leituras(tokens[i + 2][0].lower()))) \
                and not (a == "за" and anterior == "что") \
                and not (b == "тысяча" and i + 2 < len(tokens) and _eh_numeral(tokens[i + 2][0])):
            # (в тысяча девятьсот девяностом году: no ano por extenso, só o último número declina;
            # что за книга? 'que livro é esse?': что за + nominativo é uma expressão fixa)
            caso = _CASOS_PREPOSICAO[a][0]
            lugar = a in ("в", "во", "на")
            extra = f" (onde?) ou {w1} {_forma_caso(nomes2, 'accs')} (para onde?)" if lugar else ""
            forma = _locativo(nomes2) if lugar and caso == "loct" else _forma_caso(nomes2, caso)
            dicas.append(f"'{w1} {w2}': depois de {w1} vem o {CASOS[caso]} → {w1} {forma}{extra}")
        elif a in ("в", "во") and nomes2 and conhecida2 and {p.normal_form for p in nomes2} & _MESES \
                and not _tem_caso(nomes2_todas, ("loct",)):
            # 'em maio' é в мае; в май (acusativo) não serve para dizer quando
            dicas.append(f"'{w1} {w2}': 'em (mês)' é в + preposicional → {w1} {_locativo(nomes2)}")

        # verbo + complemento
        v1 = l1[0]
        eh_verbo = v1.tag.POS in ("VERB", "INFN") and str(v1.tag.mood) != "impr"
        # быть só no infinitivo (хочу быть врачом); будет/был + nominativo pode ser o sujeito (будет дождь)
        pede_instrumental = v1.normal_form in _PEDE_INSTRUMENTAL or (
            v1.tag.POS == "INFN" and v1.normal_form == "быть" and anterior not in ("может", "должно", "могло"))
        if eh_verbo and pede_instrumental and subst2 and conhecida2 \
                and l2[0].tag.POS == "NOUN" \
                and not _tem_caso(subst2, ("ablt",)) \
                and not any(p.tag.POS == "ADVB" for p in todas2) \
                and not {p.normal_form for p in subst2} & _SUBSTANTIVOS_DE_TEMPO \
                and not _sujeito_depois_do_verbo(texto, tokens, i, v1, anterior):  # работаю дома / неделю
            dicas.append(f"'{w1} {w2}': depois de {v1.normal_form} (profissão, atividade) vem o instrumental → "
                         f"{_forma_caso(subst2, 'ablt')}")
        elif eh_verbo and "tran" in v1.tag and v1.normal_form not in _VERBOS_SEM_OBJETO and a != "есть" and conhecida2:
            sujeito_explicito = (v1.tag.POS == "INFN" or str(v1.tag.person) in ("1per", "2per")
                                 or anterior in _PRONOMES)
            # Что ешь ты? — sem outro sujeito antes e concordando com o verbo, o pronome é o sujeito invertido
            sujeito_invertido = anterior not in _PRONOMES and v1.tag.POS == "VERB" and _concorda_com_pronome(v1, b)
            if b in _PRONOMES and not sujeito_invertido:
                dicas.append(f"'{w1} {w2}': pronome como objeto direto vai para o acusativo → {_ACUSATIVO_PRONOME[b]}")
            elif sujeito_explicito and subst2 and not _tem_caso(subst2_todas, ("accs",)) \
                    and not _tem_caso(subst2_todas, ("ablt",)) \
                    and not ((v1.normal_form in _OBJETO_GENITIVO or anterior == "не")
                             and _tem_caso(subst2_todas, ("gent",))):
                # (пишу ручкой: instrumento, não objeto; ждём автобуса: ждать aceita o genitivo; не люблю мяса:
                # depois de не o objeto pode ir para o genitivo)
                if v1.normal_form in _DATIVO_PARA_PESSOA and _tem_caso(subst2_todas, ("datv",)):
                    pass  # já está no dativo: Я пишу маме
                elif v1.normal_form in _DATIVO_PARA_PESSOA and str(subst2[0].tag.animacy) == "anim":
                    dicas.append(f"'{w1} {w2}': com {v1.normal_form}, a pessoa (a quem?) vai para o dativo → "
                                 f"{_forma_caso(subst2, 'datv')}")
                else:
                    dicas.append(f"'{w1} {w2}': objeto direto de {v1.normal_form} vai para o acusativo → "
                                 f"{_forma_caso(subst2, 'accs')}")
            elif sujeito_explicito and b in _DATIVOS_PRONOME and i + 2 < len(tokens) \
                    and not texto[tokens[i + 1][2]:tokens[i + 2][1]].strip():
                # verbo + a quem (pronome no dativo) + objeto: дам тебе книга -> книгу
                w3 = tokens[i + 2][0]
                c = w3.lower()
                subst3 = [p for p in _leituras(c) if p.tag.POS == "NOUN"]
                todas3 = [p for p in _morph.parse(c) if p.tag.POS == "NOUN" and "Surn" not in p.tag]
                if subst3 and _morph.word_is_known(c) and not _tem_caso(todas3, ("accs", "ablt", "gent")):
                    dicas.append(f"'{w1} {w2} {w3}': objeto direto de {v1.normal_form} vai para o acusativo → "
                                 f"{_forma_caso(subst3, 'accs')}")
            elif sujeito_explicito and not nomes2 and l2[0].tag.POS == "ADJF" and i + 2 < len(tokens) \
                    and not texto[tokens[i + 1][2]:tokens[i + 2][1]].strip():
                # verbo + adjetivo/determinante + substantivo: прочитаю этот книга -> эту книгу
                # (dois adjetivos seguidos, вижу твоего старого друга: o substantivo vem depois; aqui não se mexe)
                w3 = tokens[i + 2][0]
                c = w3.lower()
                subst3 = [] if any(p.tag.POS == "ADJF" for p in _leituras(c)) else \
                    [p for p in _leituras(c) if p.tag.POS == "NOUN"]
                todas3 = [p for p in _morph.parse(c) if p.tag.POS == "NOUN" and "Surn" not in p.tag]
                pessoa_dativo = v1.normal_form in _DATIVO_PARA_PESSOA and _tem_caso(todas3, ("datv",))
                genitivo_ok = (v1.normal_form in _OBJETO_GENITIVO or anterior == "не") \
                    and _tem_caso(todas3, ("gent",))  # ждём следующего автобуса; не читал этой книги
                if subst3 and _morph.word_is_known(c) and not _tem_caso(todas3, ("accs",)) and not pessoa_dativo \
                        and not genitivo_ok and not _tem_caso(todas3, ("ablt",)):  # пишу красной ручкой
                    n = subst3[0]
                    gram = {"accs", str(n.tag.number or "sing")}
                    if str(n.tag.number) != "plur" and n.tag.gender:
                        gram.add(str(n.tag.gender))
                    if str(n.tag.gender) == "masc" or str(n.tag.number) == "plur":
                        gram.add("anim" if str(n.tag.animacy) == "anim" else "inan")
                    adj = next(p for p in l2 if p.tag.POS == "ADJF")
                    dicas.append(f"'{w1} {w2} {w3}': objeto direto de {v1.normal_form} vai para o acusativo "
                                 f"(o adjetivo também) → {_forma(adj, gram)} {_forma_caso(subst3, 'accs')}")

        # adjetivo/possessivo + substantivo: concordância (один года já foi tratado acima)
        data = {p.normal_form for p in subst2} & _MESES and _tem_caso(subst2, ("gent",))  # первое января
        if l1[0].tag.POS == "ADJF" and subst2 and _morph.word_is_known(a) and conhecida2 and not um_fora_do_caso \
                and not data:
            adjs = [p for p in l1 if p.tag.POS == "ADJF"]
            adjs_todas = [p for p in _morph.parse(a) if p.tag.POS == "ADJF"]
            gen_sing = [y for y in subst2_todas if _caso_base(y) == "gent" and str(y.tag.number) == "sing"]
            if _depois_de_dois_a_quatro(texto, ini1, anterior):
                # два новых стола: depois de 2, 3 e 4 o adjetivo vai para o genitivo plural (com feminino, também
                # o nominativo plural: две новые книги). Substantivo fora do genitivo: a regra dos números já apontou.
                feminino = any(str(y.tag.gender) == "femn" for y in gen_sing)
                casos_ok = ("gent", "nomn") if feminino else ("gent",)
                if gen_sing and not any(str(x.tag.number) == "plur" and _caso_base(x) in casos_ok for x in adjs_todas):
                    extra = " (com feminino também vale o nominativo plural)" if feminino else ""
                    dicas.append(f"'{w1} {w2}': depois de 2, 3 e 4 o adjetivo vai para o genitivo plural → "
                                 f"{_forma(adjs[0], {'gent', 'plur'})} {w2}{extra}")
            # todas as leituras do substantivo: первый раз (раз: genitivo plural é a leitura mais provável)
            elif not any(_concordam(x, y) for x in adjs for y in subst2_todas):
                pelo_nome = f"{_adjetivo_concordando(adjs[0], subst2[0])} {w2}"
                pela_prep = _no_caso_da_preposicao(anterior, adjs_todas, subst2, [adjs[0]])
                if pela_prep and not _tem_caso(subst2_todas, _CASOS_PREPOSICAO[anterior]):
                    # о нашем учитель: o substantivo é que ficou fora do caso que о pede
                    caso, sintagma = pela_prep
                    dicas.append(f"'{anterior} {w1} {w2}': depois de {anterior} vem o {CASOS[caso]} (o substantivo "
                                 f"também) → {anterior} {sintagma}")
                elif pela_prep and pela_prep[1] != pelo_nome:
                    # на прошлой неделю: as duas formas cabem depois de на (на прошлой неделе = quando; на прошлую
                    # неделю = para quando); quem decide é o sentido
                    dicas.append(f"'{w1} {w2}': o adjetivo/possessivo concorda com o substantivo → {pela_prep[1]} ou "
                                 f"{pelo_nome}")
                else:
                    dicas.append(f"'{w1} {w2}': o adjetivo/possessivo concorda com {w2} → {pelo_nome}")
        # adjetivo/possessivo + adjetivo + substantivo: моё первый день -> мой первый день
        elif l1[0].tag.POS == "ADJF" and l2[0].tag.POS == "ADJF" and not subst2 and i + 2 < len(tokens) \
                and not texto[tokens[i + 1][2]:tokens[i + 2][1]].strip() and _morph.word_is_known(a) and conhecida2:
            w3 = tokens[i + 2][0]
            subst3 = [p for p in _leituras(w3.lower()) if p.tag.POS == "NOUN"]
            todas3 = [p for p in _morph.parse(w3.lower()) if p.tag.POS == "NOUN" and "Surn" not in p.tag]
            adjs = [p for p in l1 if p.tag.POS == "ADJF"]
            meio = [p for p in l2 if p.tag.POS == "ADJF"]
            if subst3 and _morph.word_is_known(w3.lower()) and not {p.normal_form for p in subst3} & _MESES \
                    and any(_concordam(y, n) for y in meio for n in todas3) \
                    and not any(_concordam(x, n) for x in adjs for n in todas3):
                n = next(n for n in todas3 if any(_concordam(y, n) for y in meio))
                adjs_todas = [p for p in _morph.parse(a) if p.tag.POS == "ADJF"]
                pela_prep = _no_caso_da_preposicao(anterior, adjs_todas, subst3, [adjs[0], meio[0]])
                if pela_prep and _tem_caso(adjs_todas, _CASOS_PREPOSICAO[anterior]) \
                        and not _tem_caso(todas3, _CASOS_PREPOSICAO[anterior]):
                    # о нашем новый учитель: o possessivo já está no caso que о pede; o resto é que ficou fora
                    caso, sintagma = pela_prep
                    dicas.append(f"'{anterior} {w1} {w2} {w3}': depois de {anterior} vem o {CASOS[caso]} (o adjetivo e "
                                 f"o substantivo também) → {anterior} {sintagma}")
                else:
                    dicas.append(f"'{w1} {w2} {w3}': o adjetivo/possessivo concorda com {w3} → "
                                 f"{_adjetivo_concordando(adjs[0], n)} {w2} {w3}")

        # frase sem verbo, sujeito singular + substantivo que só pode ser plural: Я учителя -> Я учитель
        sem_verbo = not any(p.tag.POS in ("VERB", "INFN", "PRED", "ADJS", "PRTS")
                            for w, _, _ in tokens for p in _leituras(w.lower())[:1])
        # (Ты права: права também é a forma curta de правый, 'você tem razão')
        if a in ("я", "ты", "он", "она") and subst2 and conhecida2 and sem_verbo \
                and not any(p.tag.POS in ("ADVB", "PRCL", "PREP", "CONJ", "PRED", "ADJF", "ADJS", "PRTS", "NUMR")
                            for p in todas2):
            nominativos = [p for p in subst2_todas if str(p.tag.case) == "nomn"]
            if nominativos and all(str(p.tag.number) == "plur" for p in nominativos):
                dicas.append(f"'{w1} {w2}': {w1} é singular, então o substantivo também → {w1} "
                             f"{_forma(subst2[0], {'nomn', 'sing'})}")

        # pronome sujeito + verbo: concordância
        # (qualquer leitura de verbo: depois do pronome, еду é ехать, não еда)
        if a in _PRONOME_SUJEITO and conhecida2 and b != "есть" and any(p.tag.POS == "VERB" for p in l2):
            verbos2 = [p for p in l2 if p.tag.POS == "VERB" and str(p.tag.mood) != "impr"]
            if verbos2 and b == "зовут" and a != "они" and a in _ACUSATIVO_PRONOME:  # Я зовут -> Меня зовут
                dicas.append(f"'{w1} {w2}': para dizer o nome, a pessoa vai para o acusativo "
                             f"(literalmente 'me chamam') → {_ACUSATIVO_PRONOME[a]} {w2}")
            elif verbos2 and verbos2[0].normal_form != "нравиться":
                pessoa, numero, genero = _PRONOME_SUJEITO[a]
                v = verbos2[0]
                if str(v.tag.tense) == "past":
                    ok = any(str(p.tag.tense) == "past" and str(p.tag.number) == numero
                             and (genero is None or numero == "plur" or str(p.tag.gender) == genero) for p in verbos2)
                    if not ok:
                        gram = {"VERB", "past", numero} | ({genero or "masc"} if numero == "sing" else set())
                        dicas.append(f"'{w1} {w2}': o passado concorda com {w1} → {_forma(v, gram)}")
                elif str(v.tag.tense) in ("pres", "futr"):
                    ok = any(str(p.tag.person) == pessoa and str(p.tag.number) == numero for p in verbos2)
                    if not ok:
                        dicas.append(f"'{w1} {w2}': o verbo deve concordar com {w1} → "
                                     f"{_forma(v, {'VERB', str(v.tag.tense), pessoa, numero, 'indc'})}")

        # substantivo sujeito + passado: gênero (Мама сказал -> сказала; Мой брат была -> был).
        # Só substantivos que não podem ser objeto (nominativo ≠ acusativo) e, no masculino, só homens
        # (врач/директор com verbo feminino pode ser uma mulher).
        if l1 and _morph.word_is_known(a) and conhecida2 \
                and all(p.tag.POS == "NOUN" and str(p.tag.case) == "nomn" and str(p.tag.number) == "sing" for p in l1):
            n = l1[0]
            genero_n = str(n.tag.gender)
            homem = n.normal_form in _MASCULINOS_PESSOA or ("Name" in n.tag and genero_n == "masc")
            passados = [p for p in l2 if p.tag.POS == "VERB" and str(p.tag.tense) == "past"]
            if passados and len(passados) == len(l2) and "Ms-f" not in n.tag and "GNdr" not in n.tag \
                    and (genero_n == "femn" or (genero_n == "masc" and homem)) \
                    and not any(str(p.tag.number) == "plur" or str(p.tag.gender) == genero_n for p in passados):
                dicas.append(f"'{w1} {w2}': o passado concorda com {w1} ({GENEROS[genero_n]}) → "
                             f"{_forma(passados[0], {'past', 'sing', genero_n})}")

        # pronome no nominativo + predicativo: Я нужно работать / Я холодно -> Мне нужно / Мне холодно
        if a in _DATIVO_PRONOME and a != "оно":  # оно нужно / оно интересно (forma curta) estão certos
            seguinte = None
            if i + 2 < len(tokens) and not texto[tokens[i + 1][2]:tokens[i + 2][1]].strip():
                seguinte = tokens[i + 2][0].lower()
            estado = b in _ESTADOS_DATIVO and (seguinte is None or _leituras(seguinte)[0].tag.POS == "INFN")
            if b in _PREDICATIVOS_DATIVO or estado:  # "Я хорошо говорю": advérbio, fica de fora
                dativo = _DATIVO_PRONOME[a]
                dicas.append(f"'{w1} {w2}': com {b} quem sente/precisa fica no dativo → "
                             f"{dativo.capitalize() if w1[:1].isupper() else dativo} {b}")

        # буду + infinitivo perfectivo
        if a in _BUDU and l2[0].tag.POS == "INFN" and str(l2[0].tag.aspect) == "perf":
            pessoa, numero = _BUDU[a]
            conj = _forma(l2[0], {"VERB", "futr", pessoa, numero, "indc"})
            dicas.append(f"'{w1} {w2}': буду só combina com imperfectivo; com o perfectivo o futuro é a forma "
                         f"conjugada → {conj} (ou буду + o imperfectivo do par)")

        # começar/terminar/continuar/parar + infinitivo: sempre imperfectivo (начал прочитать -> читать)
        fase = next((p for p in l1 if p.tag.POS in ("VERB", "INFN") and p.normal_form in _VERBOS_DE_FASE), None)
        infinitivos = [p for p in _leituras(b) if p.tag.POS == "INFN"]
        if fase and infinitivos and conhecida2 and all(str(p.tag.aspect) == "perf" for p in infinitivos):
            imp = _pares_aspecto().get(infinitivos[0].normal_form)
            dicas.append(f"'{w1} {w2}': depois de {fase.normal_form} (verbos como começar, terminar, parar, "
                         f"acostumar-se, cansar-se) o infinitivo é imperfectivo → {w1} "
                         f"{imp or 'o imperfectivo do par de ' + w2}")
    # as regras de sentido olham a frase toda (сейчас, каждый день, лежать...): uma frase por vez, senão o
    # "каждый день" da 2ª frase vira pista contra o verbo da 3ª
    sentido = [d for frase in _FIM_DE_FRASE.split(texto) if frase.strip() for d in _suspeitas_de_sentido(frase)]
    return list(dict.fromkeys(dicas + sentido + _suspeitas_de_decalque(texto) + _suspeitas_de_algarismos(texto)
                              + _suspeitas_de_reflexivo(texto) + _suspeitas_de_negacao(texto)
                              + _suspeitas_de_regencia(texto) + _suspeitas_de_tempo(texto)))


_FUTURO_DE_BYT = {"я": "буду", "ты": "будешь", "он": "будет", "она": "будет", "оно": "будет", "мы": "будем",
                  "вы": "будете", "они": "будут"}
# verbos de plano e de fala aceitam завтра no passado: Я обещал прийти завтра, Мы договорились на завтра
_PLANOS = {"сказать", "говорить", "обещать", "пообещать", "договориться", "договариваться", "решить", "хотеть",
           "захотеть", "собираться", "собраться", "планировать", "думать", "подумать", "знать", "узнать", "писать",
           "написать", "звонить", "позвонить", "спрашивать", "спросить", "просить", "попросить", "назначить",
           "перенести", "отложить", "мочь", "смочь", "забыть", "забывать", "помнить", "предложить", "предлагать"}


def _suspeitas_de_tempo(texto: str) -> list[str]:
    """Tempo do verbo contra вчера / завтра na mesma oração: Вчера я буду дома → был; Завтра мы были в кино →
    будем. Fica de fora a oração com бы, com 'que' (Вчера он сказал что придёт) e com dever (должен был)."""
    dicas = []
    for oracao in _ORACAO.split(texto):
        palavras = PALAVRA_RU.findall(oracao)
        baixos = [w.lower().replace("ё", "е") for w in palavras]
        # a parte do dia depois de вчера / сегодня / завтра (ou de в субботу) diz quando: vai no instrumental
        # (вчера вечером). Só com outro sujeito na oração: em «Сегодня вечер тёплый», вечер é o sujeito.
        outro_sujeito = bool(set(baixos) & _PRONOMES) or any(
            p.tag.POS == "VERB" and str(p.tag.person) in ("1per", "2per") for w in baixos for p in _leituras(w)[:1])
        for k in range(1, len(baixos)):
            if outro_sujeito and baixos[k] in _PARTE_DO_DIA and (
                    baixos[k - 1] in _DIA_RELATIVO
                    or (baixos[k - 1] in _DIA_DA_SEMANA_ACUSATIVO and k > 1 and baixos[k - 2] in ("в", "во"))):
                dicas.append(f"'{palavras[k - 1]} {palavras[k]}': a parte do dia (quando?) vai no instrumental → "
                             f"{palavras[k - 1]} {_PARTE_DO_DIA[baixos[k]]}")
        if set(baixos) & {"бы", "что", "чтобы", "если", "должен", "должна", "должно", "должны", "когда"}:
            continue
        for marca, quer in (("вчера", "past"), ("позавчера", "past"), ("завтра", "futr"), ("послезавтра", "futr")):
            if marca not in baixos:
                continue
            i = baixos.index(marca)
            if i > 0 and baixos[i - 1] in ("до", "с", "со", "на", "к", "ко", "от"):  # до завтра, на завтра
                continue
            pronome = next((w for w in baixos if w in _PRONOMES), None)
            infinitivo = any(p.tag.POS == "INFN" for w in baixos for p in _leituras(w)[:1])
            for k, w in enumerate(baixos):
                v = next((p for p in _leituras(w) if p.tag.POS == "VERB" and str(p.tag.mood) != "impr"), None)
                if not v or w == "есть" or any(p.tag.POS in ("NOUN", "ADJF", "ADVB", "PRED") for p in _leituras(w)):
                    continue
                certo = None
                if quer == "past" and str(v.tag.tense) == "futr":
                    seguinte = _leituras(baixos[k + 1])[0] if k + 1 < len(baixos) else None
                    base = seguinte if w in _BUDU and seguinte is not None and seguinte.tag.POS == "INFN" else v
                    if w in _BUDU and base is v:  # буду дома -> был дома
                        base = next((p for p in _leituras("быть") if p.tag.POS == "INFN"), v)
                    numero = str(v.tag.number)
                    if numero == "plur":
                        f = base.inflect({"past", "plur"})
                        certo = f.word if f else None
                    else:
                        generos = ["femn"] if pronome == "она" else ["masc"] if pronome == "он" else ["masc", "femn"]
                        formas = [f.word for g in generos if (f := base.inflect({"past", "sing", g}))]
                        certo = " ou ".join(formas) if formas else None
                elif quer == "futr" and str(v.tag.tense) == "past" and v.normal_form not in _PLANOS and not infinitivo:
                    sujeito = pronome or ("они" if str(v.tag.number) == "plur" else "он")
                    if v.normal_form == "быть":
                        certo = _FUTURO_DE_BYT[sujeito]
                    elif str(v.tag.aspect) == "perf":
                        pessoa = {"я": "1per", "мы": "1per", "ты": "2per", "вы": "2per"}.get(sujeito, "3per")
                        numero = "plur" if sujeito in ("мы", "вы", "они") else "sing"
                        f = v.inflect({"futr", pessoa, numero, "indc"})
                        certo = f.word if f else None
                    else:
                        certo = f"{_FUTURO_DE_BYT[sujeito]} {v.normal_form}"
                if certo:
                    quando = "ontem" if quer == "past" else "amanhã"
                    tempo = "passado" if quer == "past" else "futuro"
                    dicas.append(f"'{palavras[i]} ... {palavras[k]}': {marca} ({quando}) pede o verbo no {tempo} → "
                                 f"{certo}")

        # ontem sem verbo nenhum: Вчера я дома -> Вчера я был дома (no presente o быть some; no passado, não)
        if {"вчера", "позавчера"} & set(baixos) and not {"это", "не", "нет"} & set(baixos) \
                and not any(_leituras(w)[0].tag.POS in ("VERB", "INFN", "GRND", "PRED") for w in baixos):
            i = next((i for i, w in enumerate(baixos) if w in _PRONOMES), None)
            j = next((j for j in range(i + 1, len(baixos)) if baixos[j] not in _ENTRE_SUJEITO_E_LUGAR), None) \
                if i is not None else None
            if j is not None and (baixos[j] in ("дома", "здесь", "там", "тут", "в", "во", "на", "у")
                                  or _leituras(baixos[j])[0].tag.POS in ("ADJS", "PRTS", "ADJF")):
                byt = {"я": "был/была", "ты": "был/была", "он": "был", "она": "была", "оно": "было"}.get(baixos[i], "были")
                fim = j + 1 if baixos[j] in ("в", "во", "на", "у") and j + 1 < len(baixos) else j
                dicas.append(f"'{' '.join(palavras[i:fim + 1])}': no passado o russo usa o verbo быть (no presente "
                             f"ele some) → {' '.join(palavras[i:j] + [byt] + palavras[j:fim + 1])}")
    return dicas


_PARTE_DO_DIA = {"утро": "утром", "день": "днём", "вечер": "вечером", "ночь": "ночью"}
_DIA_RELATIVO = {"вчера", "позавчера", "сегодня", "завтра", "послезавтра"}
_DIA_DA_SEMANA_ACUSATIVO = {"понедельник", "вторник", "среду", "четверг", "пятницу", "субботу", "воскресенье"}

# palavras que podem ficar entre o sujeito e o lugar: Я вчера весь день дома
_ENTRE_SUJEITO_E_LUGAR = {"вчера", "позавчера", "весь", "целый", "день", "вечер", "утро", "утром", "вечером", "днем",
                          "ночью", "тоже", "уже", "еще", "опять", "снова", "всю", "ночь", "неделю", "только"}


_FIM_DE_FRASE = re.compile(r"(?<=[.!?;…])\s+|\n+|\s+(?=\d+[.)]\s)")


# ---------------------------------------------------------------- números escritos em algarismos
_MESES = {"январь", "февраль", "март", "апрель", "май", "июнь", "июль", "август", "сентябрь", "октябрь", "ноябрь",
          "декабрь"}
# depois do número, mas sem contar nada: 5 мая (data), в 7 вечера (hora), 5 класс (ordinal)
_NAO_CONTADOS = _MESES | {"утро", "вечер", "ночь", "класс", "этаж", "курс", "век", "номер", "глава", "урок",
                          "маршрут", "квартира", "вагон", "кабинет"}
_FORMAS_DE_CONTAGEM = {("nomn", "sing"), ("accs", "sing"), ("gent", "sing"), ("gent", "plur"), ("nomn", "plur"),
                       ("accs", "plur")}
# a forma de год depois de cada preposição, quando é um ano (с 2020 года, в 2020 году, к 2025 году);
# за/на/по 2020 год (acusativo) estão certos e ficam de fora
_CASO_DO_ANO = {"с": "года", "со": "года", "до": "года", "после": "года", "от": "года", "около": "года",
                "из": "года", "для": "года", "без": "года", "кроме": "года", "в": "году", "во": "году",
                "к": "году", "ко": "году"}


def _suspeitas_de_algarismos(texto: str) -> list[str]:
    """Número em algarismos + substantivo: 5 рубль -> 5 рублей, Мне 25 год -> 25 лет, Ему 21 лет -> 21 год.
    Só no caso 'normal' (sem preposição, ou com в/на/за/через, que não mudam a regra)."""
    dicas = []
    for m in re.finditer(r"(?<![\d.,:/+\-])(\d+)\s+(" + PALAVRA_RU.pattern + ")", texto):
        anterior = re.search(r"([А-Яа-яЁё]+)\s*$", texto[:m.start()])
        # ano (ordinal) depois de preposição: с 2020 год -> с 2020 года, в 1990 год -> в 1990 году
        prep = anterior.group(1).lower() if anterior else ""
        ano = m.group(2).lower()
        if int(m.group(1)) >= 1000 and ano in ("год", "года", "году", "годом") and prep in _CASO_DO_ANO \
                and ano != _CASO_DO_ANO[prep]:
            dicas.append(f"'{anterior.group(1)} {m.group(0)}': o ano é um ordinal e muda com a preposição "
                         f"(с/до/после + genitivo, в + preposicional) → {anterior.group(1)} {m.group(1)} "
                         f"{_CASO_DO_ANO[prep]}")
            continue
        if anterior and anterior.group(1).lower() not in ("в", "во", "на", "за", "через") \
                and _leituras(anterior.group(1).lower())[0].tag.POS == "PREP":
            continue  # до 21 года, с 5 друзьями: o número está declinado
        n, w = int(m.group(1)), m.group(2)
        c = w.lower()
        topo = _leituras(c)[0]
        if topo.tag.POS != "NOUN" or (str(topo.tag.case), str(topo.tag.number)) not in _FORMAS_DE_CONTAGEM:
            continue
        # leituras da mesma palavra (лет = год; não o raro лёт)
        todas = [p for p in _morph.parse(c) if p.tag.POS == "NOUN" and p.normal_form == topo.normal_form
                 and "Fixd" not in p.tag and "Abbr" not in p.tag]
        lemas = {p.normal_form for p in todas}
        if not todas or not _morph.word_is_known(c) or lemas & _NAO_CONTADOS or (n >= 1000 and "год" in lemas):
            continue  # кг, 5 мая, 2020 год (ano: ordinal)
        if 11 <= n % 100 <= 14 or n % 10 in (0, 5, 6, 7, 8, 9):
            exigidas, alvo = {("gent", "plur")}, ("gent", "plur")
            regra = "depois de 5 a 20 e dos números terminados em 0, 5 a 9 vem o genitivo plural"
        elif n % 10 == 1:
            exigidas, alvo = {("nomn", "sing"), ("accs", "sing")}, ("nomn", "sing")
            regra = "depois de 1, 21, 31... o substantivo fica no singular"
        else:
            exigidas, alvo = {("gent", "sing")}, ("gent", "sing")
            regra = "depois de 2, 3, 4 (e 22, 33, 54...) vem o genitivo singular"
        if {(str(p.tag.case), str(p.tag.number)) for p in todas} & exigidas:
            continue
        certo = "лет" if alvo == ("gent", "plur") and "год" in lemas else _forma(todas[0], set(alvo))
        dicas.append(f"'{m.group(0)}': {regra} → {n} {certo}")
    return dicas


# ---------------------------------------------------------------- decalques do português
_IDIOMAS = {"русский", "английский", "португальский", "испанский", "французский", "немецкий", "итальянский",
            "китайский", "японский", "арабский", "корейский", "польский", "украинский"}
_JOGOS = {"футбол", "баскетбол", "волейбол", "теннис", "хоккей", "шахматы", "карта", "карты", "гольф", "бадминтон",
          "бильярд", "игра", "прятки", "регби", "бейсбол", "пинг-понг"}
_INSTRUMENTOS = {"гитара", "пианино", "скрипка", "барабан", "флейта", "балалайка", "фортепиано", "саксофон",
                 "труба", "виолончель", "аккордеон", "синтезатор", "укулеле", "арфа", "баян"}
# verbos em que a pessoa só pode ir para o dativo (помогать тебе, nunca тебя)
_SO_DATIVO = {"звонить", "позвонить", "помогать", "помочь", "мешать", "помешать", "верить", "поверить",
              "доверять", "завидовать", "улыбаться", "улыбнуться"}
# verbos em que a pessoa é objeto direto (люблю тебя, nunca тебе); fora найти/искать/звать
# (нашёл тебе работу, позову тебе врача: aí тебе é "para você")
_PESSOA_ACUSATIVO = {"любить", "видеть", "увидеть", "знать", "ждать", "подождать", "понимать", "понять", "слышать",
                     "услышать", "спрашивать", "спросить", "просить", "попросить", "благодарить", "поблагодарить",
                     "встречать", "встретить", "приглашать", "пригласить", "целовать", "поцеловать", "обнимать",
                     "обнять", "ненавидеть", "помнить", "забывать", "забыть"}
_ABSTRATOS_IMET = {"право", "возможность", "значение", "дело", "отношение", "смысл", "честь", "успех", "вид",
                    "представление", "опыт", "понятие", "влияние", "шанс", "цель"}
_SOBRE_PRONOME = {"я": "обо мне", "меня": "обо мне", "мне": "обо мне", "ты": "о тебе", "тебя": "о тебе",
                  "тебе": "о тебе", "он": "о нём", "его": "о нём", "него": "о нём", "нем": "о нём", "она": "о ней",
                  "ее": "о ней", "нее": "о ней", "ней": "о ней", "мы": "о нас", "нас": "о нас", "вы": "о вас",
                  "вас": "о вас", "они": "о них", "их": "о них", "них": "о них"}
_DATIVO_DE_ACUSATIVO = {"меня": "мне", "тебя": "тебе", "нас": "нам", "вас": "вам"}
_ACUSATIVO_DE_DATIVO = {v: k for k, v in _DATIVO_DE_ACUSATIVO.items()}
_DATIVO_DE_GENITIVO = {"меня": "мне", "тебя": "тебе", "него": "ему", "нее": "ей", "нас": "нам", "вас": "вам",
                       "них": "им"}
_GENITIVO_PRONOME = {"я": "меня", "ты": "тебя", "он": "него", "она": "неё", "мы": "нас", "вы": "вас", "они": "них"}
_PESSOA_VERBO = {("1per", "sing"): "я", ("2per", "sing"): "ты", ("1per", "plur"): "мы", ("2per", "plur"): "вы",
                 ("3per", "plur"): "они"}


# Comparativos irregulares (o dicionário não dá высокий → выше, e dá старее em vez de старше)
_COMPARATIVOS = {"высокий": "выше", "низкий": "ниже", "старый": "старше", "молодой": "моложе", "большой": "больше",
                 "маленький": "меньше", "хороший": "лучше", "плохой": "хуже", "дорогой": "дороже", "дешевый": "дешевле",
                 "далекий": "дальше", "близкий": "ближе", "короткий": "короче", "широкий": "шире", "узкий": "уже",
                 "тихий": "тише", "громкий": "громче", "легкий": "легче", "жаркий": "жарче", "богатый": "богаче",
                 "долгий": "дольше", "простой": "проще", "сладкий": "слаще", "мягкий": "мягче", "глубокий": "глубже",
                 "тонкий": "тоньше", "толстый": "толще", "чистый": "чище", "крепкий": "крепче", "яркий": "ярче",
                 "частый": "чаще", "редкий": "реже", "поздний": "позже", "ранний": "раньше", "строгий": "строже",
                 "твердый": "твёрже", "жесткий": "жёстче", "дальний": "дальше", "гладкий": "глаже"}
# antes do adjetivo, estas palavras já fazem a comparação certa: более высокий, чем...
_ANTES_DO_POSITIVO = {"более", "менее", "такой", "такая", "такое", "такие", "так", "самый", "самая", "самое", "самые"}
# advérbios que podem ser o termo comparado: холоднее, чем вчера
_TERMOS_DE_COMPARACAO = {"вчера", "сегодня", "раньше", "обычно", "всегда", "здесь", "там", "тут", "дома", "летом",
                         "зимой", "весной", "осенью", "утром", "вечером", "сейчас", "тогда", "прежде"}
# adjetivo de sensação -> advérbio com dativo: Мне холодный -> Мне холодно
_ESTADOS_DE_ADJETIVO = {"холодный": "холодно", "жаркий": "жарко", "теплый": "тепло", "скучный": "скучно",
                        "грустный": "грустно", "веселый": "весело", "интересный": "интересно", "трудный": "трудно",
                        "легкий": "легко", "страшный": "страшно", "стыдный": "стыдно", "приятный": "приятно",
                        "обидный": "обидно", "одинокий": "одиноко", "тяжелый": "тяжело", "сложный": "сложно",
                        "плохой": "плохо", "хороший": "хорошо", "больной": "больно"}
_ACUSATIVO_DE_LOCATIVO = {"тебе": "тебя", "мне": "меня", "нем": "него", "ней": "неё"}
# verbos de 'fazer junto' com -ся: a outra pessoa vem com с + instrumental (встретился с другом)
_COM_ALGUEM = {"встретиться", "встречаться", "познакомиться", "знакомиться", "поздороваться", "здороваться",
               "попрощаться", "прощаться", "подружиться", "поссориться", "ссориться", "помириться", "мириться",
               "посоветоваться", "советоваться", "переписываться", "созвониться", "созваниваться"}
_COM_INSTRUMENTAL_DE_ACUSATIVO = {"меня": "со мной", "тебя": "с тобой", "его": "с ним", "ее": "с ней",
                                  "нас": "с нами", "вас": "с вами", "их": "с ними"}
_PROFISSOES = {"учитель", "учительница", "врач", "инженер", "программист", "официант", "официантка", "водитель",
               "менеджер", "юрист", "адвокат", "медсестра", "повар", "продавец", "продавщица", "журналист",
               "журналистка", "переводчик", "переводчица", "бухгалтер", "архитектор", "дизайнер", "строитель",
               "полицейский", "преподаватель", "преподавательница", "музыкант", "художник", "художница", "актёр",
               "актер", "актриса", "певец", "певица", "фотограф", "секретарь", "экономист", "психолог",
               "стоматолог", "ветеринар", "фермер", "пилот", "стюардесса", "парикмахер", "курьер", "кассир",
               "администратор", "директор", "консультант", "няня", "охранник", "механик", "электрик", "медбрат",
               "библиотекарь", "почтальон", "тренер", "гид", "аналитик", "разработчик", "тестировщик", "волонтёр",
               "волонтер", "стажёр", "стажер", "доктор", "профессор", "учёный", "ученый", "медик", "таксист"}


def _suspeitas_de_decalque(texto: str) -> list[str]:
    """Construções copiadas do português: Я имею брата, У меня двадцать лет, Я говорю русский, Я играю футбол,
    Я думаю в тебе, Я помогаю тебя, Я люблю тебе."""
    tokens = [(m.group(0), m.start(), m.end()) for m in re.finditer(r"\d+|" + PALAVRA_RU.pattern, texto)]
    baixos = [t[0].lower().replace("ё", "е") for t in tokens]
    n = len(tokens)
    dicas = []

    def colado(i, j):  # tokens i..j sem pontuação no meio
        return 0 <= i and j < n and all(not texto[tokens[k][2]:tokens[k + 1][1]].strip() for k in range(i, j))

    def leitura(i, classes):
        return next((p for p in _leituras(baixos[i]) if p.tag.POS in classes), None)

    def trecho(i, j):
        return texto[tokens[i][1]:tokens[j][2]]

    def numeral(i):
        return baixos[i].isdigit() or leitura(i, ("NUMR",)) or any("Anum" in p.tag for p in _leituras(baixos[i])[:1])

    def sobre(p):  # о маме, об Анне
        forma = _forma_caso([p], "loct")
        return ("об " if forma[:1].lower() in "аоуэи" else "о ") + forma

    for k, w in enumerate(baixos):
        verbo = leitura(k, ("VERB", "INFN"))
        lema = verbo.normal_form if verbo else ""
        prox = baixos[k + 1] if colado(k, k + 1) else None

        # idade: у меня двадцать лет / мне есть двадцать лет / я имею двадцать лет / я двадцать лет -> мне двадцать лет
        if w in ("год", "года", "лет") and (k + 1 == n or not colado(k, k + 1) or baixos[k + 1] in ("и", "а", "но")):
            j = k
            while j > 0 and colado(j - 1, j) and numeral(j - 1):
                j -= 1
            if 0 < j < k:
                idade = trecho(j, k)
                dat = ini = None
                if baixos[j - 1] == "есть" and colado(j - 2, j - 1) and baixos[j - 2] in _DATIVOS_PRONOME:
                    dat, ini = baixos[j - 2], j - 2
                elif baixos[j - 1] == "есть" and colado(j - 3, j - 1) and baixos[j - 3] == "у" \
                        and baixos[j - 2] in _DATIVO_DE_GENITIVO:
                    dat, ini = _DATIVO_DE_GENITIVO[baixos[j - 2]], j - 3
                elif colado(j - 2, j - 1) and baixos[j - 2] == "у" and baixos[j - 1] in _DATIVO_DE_GENITIVO:
                    dat, ini = _DATIVO_DE_GENITIVO[baixos[j - 1]], j - 2
                elif baixos[j - 1] in _DATIVO_PRONOME and baixos[j - 1] != "оно":
                    dat, ini = _DATIVO_PRONOME[baixos[j - 1]], j - 1
                elif (v := leitura(j - 1, ("VERB",))) and v.normal_form == "иметь":
                    ini = j - 2 if colado(j - 2, j - 1) and baixos[j - 2] in _DATIVO_PRONOME else j - 1
                    sujeito = baixos[ini] if ini == j - 2 else _PESSOA_VERBO.get((str(v.tag.person), str(v.tag.number)))
                    dat = _DATIVO_PRONOME.get(sujeito, "мне")
                if dat:
                    dicas.append(f"'{trecho(ini, k)}': a idade usa a pessoa no dativo, sem verbo 'ter' → "
                                 f"{dat.capitalize()} {idade}")

        # иметь + coisa (posse): я имею брата -> у меня есть брат (иметь soa formal; o normal é у меня есть)
        # (só com pessoa: я имею / имеешь...; "буквы не имеют звука" é descrição formal e está certa)
        com_pessoa = (colado(k - 1, k) and baixos[k - 1] in _GENITIVO_PRONOME) or str(verbo.tag.person if verbo else "") \
            in ("1per", "2per")
        if verbo and lema == "иметь" and str(verbo.tag.tense) == "pres" and prox and prox not in ("в", "во") \
                and not numeral(k + 1) and com_pessoa and not (k > 0 and baixos[k - 1] == "не"):
            nome = leitura(k + 1, ("NOUN",))
            # (я имею страх: 'ter medo' tem regra própria; у меня есть страх também seria decalque)
            if nome and nome.normal_form not in _ABSTRATOS_IMET and nome.normal_form not in _SENSACOES \
                    and _morph.word_is_known(prox):
                sujeito = baixos[k - 1] if colado(k - 1, k) and baixos[k - 1] in _GENITIVO_PRONOME \
                    else _PESSOA_VERBO.get((str(verbo.tag.person), str(verbo.tag.number)), "я")
                coisa = _forma(nome, {"nomn", str(nome.tag.number or "sing")})
                # (o pronome entra no trecho: a sugestão у меня есть... troca o я também)
                ini = k - 1 if colado(k - 1, k) and baixos[k - 1] in _GENITIVO_PRONOME else k
                dicas.append(f"'{trecho(ini, k + 1)}': para 'ter' o russo usa у меня есть + nominativo (иметь soa "
                             f"formal) → у {_GENITIVO_PRONOME[sujeito]} есть {coisa}")

        # não ter: я не имею машины -> у меня нет машины (не имею понятия / права são expressões e ficam de fora)
        if verbo and lema == "иметь" and str(verbo.tag.tense) == "pres" and prox and colado(k - 1, k) \
                and baixos[k - 1] == "не" and not numeral(k + 1):
            pronome = baixos[k - 2] if colado(k - 2, k - 1) and baixos[k - 2] in _GENITIVO_PRONOME else None
            nome = leitura(k + 1, ("NOUN",))
            if (pronome or str(verbo.tag.person) in ("1per", "2per")) and nome \
                    and nome.normal_form not in _ABSTRATOS_IMET and nome.normal_form not in _SENSACOES \
                    and _morph.word_is_known(prox):
                sujeito = pronome or _PESSOA_VERBO.get((str(verbo.tag.person), str(verbo.tag.number)), "я")
                coisa = _forma(nome, {"gent", str(nome.tag.number or "sing")})
                dicas.append(f"'{trecho(k - 2 if pronome else k - 1, k + 1)}': para 'não ter' o russo usa у меня нет + "
                             f"genitivo (иметь soa formal) → у {_GENITIVO_PRONOME[sujeito]} нет {coisa}")

        # говорить на + língua: o 'em que língua' vai para o preposicional → говорю на русском (языке)
        if verbo and lema in ("говорить", "разговаривать", "поговорить") and prox == "на" and colado(k, k + 2):
            lingua = leitura(k + 2, ("ADJF",))
            if lingua and lingua.normal_form in _IDIOMAS and str(lingua.tag.case) in ("nomn", "accs") \
                    and str(lingua.tag.number) == "sing" and str(lingua.tag.gender) == "masc":
                lingua_ok = _forma(lingua, {"loct", "sing", "masc"})
                com_lingua = colado(k + 2, k + 3) and baixos[k + 3] in ("язык", "языке")
                dicas.append(f"'{trecho(k, k + 3 if com_lingua else k + 2)}': com говорить, 'em (língua)' é на + "
                             f"preposicional → на {lingua_ok}{' языке' if com_lingua else ''} (ou "
                             f"по-{lingua.normal_form[:-2]}и)")

        # говорить + língua: говорю русский -> говорю по-русски
        if verbo and lema in ("говорить", "разговаривать") and prox:
            lingua = leitura(k + 1, ("ADJF",))
            if lingua and lingua.normal_form in _IDIOMAS and str(lingua.tag.case) in ("nomn", "accs") \
                    and str(lingua.tag.number) == "sing" and str(lingua.tag.gender) == "masc":
                fim = k + 2 if colado(k + 1, k + 2) and baixos[k + 2] == "язык" else k + 1
                if fim == k + 1 and colado(k + 1, k + 2) and leitura(k + 2, ("NOUN",)):
                    pass  # говорю русские слова: aí é adjetivo de outro substantivo
                else:
                    raiz = lingua.normal_form[:-2]
                    dicas.append(f"'{trecho(k, fim)}': com говорить a língua vem como advérbio → {tokens[k][0]} "
                                 f"по-{raiz}и (ou на {raiz}ом языке)")

        # играть + jogo (в + acusativo) / instrumento (на + preposicional)
        if verbo and lema in ("играть", "сыграть") and prox:
            j = k + 1
            prep = baixos[j] if baixos[j] in ("в", "во", "на") else None
            if prep:
                j += 1
            if colado(k, j) and j < n and leitura(j, ("ADJF",)) and colado(j, j + 1):
                j += 1  # компьютерные игры
            nomes = [p for p in _leituras(baixos[j]) if p.tag.POS == "NOUN"] if colado(k, j) else []
            lemas = {p.normal_form for p in nomes}
            indeclinavel = any("Fixd" in p.tag for p in nomes)  # пианино, регби
            if lemas & _JOGOS and not (prep in ("в", "во") and (_tem_caso(nomes, ("accs",)) or indeclinavel)):
                dicas.append(f"'{trecho(k, j)}': jogo ou esporte vai com в + acusativo → {tokens[k][0]} в "
                             f"{_forma_caso(nomes, 'accs')}")
            elif lemas & _INSTRUMENTOS and not (prep == "на" and (_tem_caso(nomes, ("loct",)) or indeclinavel)):
                dicas.append(f"'{trecho(k, j)}': instrumento vai com на + preposicional → {tokens[k][0]} на "
                             f"{_forma_caso(nomes, 'loct')}")

        # думать в + X ('pensar em') -> думать о + preposicional
        if verbo and lema in ("думать", "подумать") and prox in ("в", "во") and colado(k, k + 2):
            x = baixos[k + 2]
            nomes = [p for p in _leituras(x) if p.tag.POS == "NOUN"]
            if x in _SOBRE_PRONOME:
                dicas.append(f"'{trecho(k, k + 2)}': 'pensar em' é думать о + preposicional → {tokens[k][0]} "
                             f"{_SOBRE_PRONOME[x]}")
            elif nomes and str(nomes[0].tag.animacy) == "anim" and _morph.word_is_known(x):  # pessoas
                dicas.append(f"'{trecho(k, k + 2)}': 'pensar em' é думать о + preposicional → {tokens[k][0]} "
                             f"{sobre(nomes[0])}")

        # pessoa no caso errado: помогаю тебя -> тебе; люблю тебе -> тебя
        if verbo and lema in _SO_DATIVO and prox:
            if prox in _DATIVO_DE_ACUSATIVO:
                dicas.append(f"'{trecho(k, k + 1)}': com {lema} a pessoa (a quem?) vai para o dativo → "
                             f"{tokens[k][0]} {_DATIVO_DE_ACUSATIVO[prox]}")
            else:
                nomes = [p for p in _leituras(prox) if p.tag.POS == "NOUN"]
                if nomes and str(nomes[0].tag.animacy) == "anim" and _tem_caso(nomes, ("accs",)) \
                        and not _tem_caso(nomes, ("datv",)) and _morph.word_is_known(prox):
                    dicas.append(f"'{trecho(k, k + 1)}': com {lema} a pessoa (a quem?) vai para o dativo → "
                                 f"{tokens[k][0]} {_forma_caso(nomes, 'datv')}")
        if verbo and lema in _PESSOA_ACUSATIVO and prox in _ACUSATIVO_DE_DATIVO:
            dicas.append(f"'{trecho(k, k + 1)}': com {lema} a pessoa é objeto direto, no acusativo → "
                         f"{tokens[k][0]} {_ACUSATIVO_DE_DATIVO[prox]}")

        # 'sentir falta de': скучаю тебя / скучаю мою маму -> скучаю по тебе / по моей маме
        if verbo and lema in ("скучать", "соскучиться") and prox and prox not in _CASOS_PREPOSICAO:
            if prox in _POR_PRONOME and not (colado(k + 1, k + 2) and leitura(k + 2, ("NOUN",))):
                dicas.append(f"'{trecho(k, k + 1)}': 'sentir falta de' é скучать по + dativo → {tokens[k][0]} "
                             f"{_POR_PRONOME[prox]}")
            else:
                adj = leitura(k + 1, ("ADJF",)) if not leitura(k + 1, ("NOUN", "NPRO")) else None
                j = k + 2 if adj and colado(k + 1, k + 2) else k + 1
                nomes = [p for p in _leituras(baixos[j]) if p.tag.POS == "NOUN"] if colado(k, j) else []
                if nomes and _morph.word_is_known(baixos[j]) and nomes[0].normal_form not in _SUBSTANTIVOS_DE_TEMPO \
                        and _tem_caso(nomes, ("accs",)) and not _tem_caso(nomes, ("datv", "loct")) \
                        and (str(nomes[0].tag.animacy) == "anim" or not _tem_caso(nomes, ("nomn", "gent"))):
                    nome_d = nomes[0].inflect({"datv"})
                    alvo = _forma_caso(nomes, "datv")
                    if j == k + 2 and nome_d:
                        alvo = _adjetivo_concordando(adj, nome_d) + " " + alvo
                    dicas.append(f"'{trecho(k, j)}': 'sentir falta de' é скучать по + dativo → {tokens[k][0]} "
                                 f"по {alvo}")

        # modal + verbo conjugado: могу говорю -> могу говорить (o 2º verbo fica no infinitivo)
        if verbo and verbo.tag.POS == "VERB" and lema in _PEDEM_INFINITIVO and prox \
                and not any(p.tag.POS == "INFN" for p in _leituras(prox)) and _morph.word_is_known(prox):
            seg = _leituras(prox)[0]
            mesma_pessoa = (str(seg.tag.person), str(seg.tag.number)) == (str(verbo.tag.person), str(verbo.tag.number)) \
                if verbo.tag.person and seg.tag.person else (
                    str(seg.tag.tense) == str(verbo.tag.tense) == "past" and str(seg.tag.number) == str(verbo.tag.number))
            if seg.tag.POS == "VERB" and str(seg.tag.mood) == "indc" and mesma_pessoa:
                dicas.append(f"'{trecho(k, k + 1)}': depois de {lema} o segundo verbo fica no infinitivo → "
                             f"{tokens[k][0]} {seg.normal_form}")

        # 'saber + infinitivo' (sei nadar) é уметь: знаю плавать -> умею плавать (знаю, как... está certo)
        if verbo and verbo.tag.POS == "VERB" and lema == "знать" and prox and _leituras(prox)[0].tag.POS == "INFN":
            dicas.append(f"'{trecho(k, k + 1)}': 'saber fazer algo' é уметь + infinitivo (знать é saber uma "
                         f"informação) → {_mesma_forma(verbo, 'уметь')} {tokens[k + 1][0]}")

        # comparação: Он высокий, чем я -> выше, чем я (com чем o adjetivo vai para o comparativo)
        # (Он богатый, чем очень гордится: aí чем é 'do que ele se orgulha'; o que vem depois de чем tem de ser o
        # termo comparado: чем я, чем Рио, чем у нас, чем вчера)
        adj = leitura(k, ("ADJF", "ADJS"))
        apos = _leituras(baixos[k + 2]) if k + 2 < n else []
        comparado = bool(apos) and (
            any(p.tag.POS in ("NPRO", "NOUN", "ADJF", "NUMR") and str(p.tag.case) in ("nomn", "None") for p in apos)
            or apos[0].tag.POS == "PREP" or baixos[k + 2] in _TERMOS_DE_COMPARACAO
            or (apos[0].tag.POS is None and tokens[k + 2][0][:1].isupper()))
        if adj and comparado and baixos[k + 1] == "чем" and colado(k + 1, k + 2) \
                and texto[tokens[k][2]:tokens[k + 1][1]].strip() in ("", ",") \
                and not (k > 0 and colado(k - 1, k) and baixos[k - 1] in _ANTES_DO_POSITIVO):
            comp = None
            for a in (p for p in _leituras(baixos[k]) if p.tag.POS in ("ADJF", "ADJS")):  # большая: больший, большой
                comp = _COMPARATIVOS.get(a.normal_form.replace("ё", "е"))
                if not comp and (c := a.inflect({"COMP"})) and "Infr" not in c.tag:
                    comp = c.word
                if comp:
                    break
            if comp and comp != baixos[k]:
                dicas.append(f"'{trecho(k, k + 1)}': com чем (do que) o adjetivo vai para o comparativo → "
                             f"{comp}, чем")

        # sensação com a pessoa no dativo: Мне холодный -> Мне холодно (o adjetivo vira advérbio)
        if w in _DATIVOS_PRONOME and prox and prox not in _ESTADOS_DE_ADJETIVO.values():
            sens = next((p for p in _leituras(prox) if p.tag.POS in ("ADJF", "ADJS")
                         and p.normal_form.replace("ё", "е") in _ESTADOS_DE_ADJETIVO), None)
            depois = _leituras(baixos[k + 2])[0] if colado(k + 1, k + 2) else None
            if sens and not (depois and depois.tag.POS in ("NOUN", "VERB", "ADJF", "NPRO")):
                dicas.append(f"'{trecho(k, k + 1)}': para dizer o que a pessoa sente (frio, tédio...) o russo usa o "
                             f"dativo + advérbio → {tokens[k][0]} "
                             f"{_ESTADOS_DE_ADJETIVO[sens.normal_form.replace('ё', 'е')]}")

        # ir ao médico: иду в врача -> иду к врачу (para a casa ou o consultório de alguém é к + dativo)
        if verbo and lema in _MOVIMENTO and prox in ("в", "во") and colado(k + 1, k + 2):
            j = k + 3 if leitura(k + 2, ("ADJF",)) and not leitura(k + 2, ("NOUN",)) and colado(k + 2, k + 3) \
                else k + 2
            nomes = [p for p in _leituras(baixos[j]) if p.tag.POS == "NOUN" and "anim" in p.tag]
            if nomes and _tem_caso(nomes, ("accs",)) and not {p.normal_form for p in nomes} & {"гость", "человек",
                                                                                              "люди"} \
                    and _morph.word_is_known(baixos[j]):
                nome_d = nomes[0].inflect({"datv"})
                alvo = _forma_caso(nomes, "datv")
                if j == k + 3 and nome_d:
                    alvo = _adjetivo_concordando(leitura(k + 2, ("ADJF",)), nome_d) + " " + alvo
                dicas.append(f"'{trecho(k + 1, j)}': para ir até uma pessoa (ao médico, à casa da avó) usa-se к + "
                             f"dativo → {'ко' if alvo[:2].lower() in ('мн', 'вс') else 'к'} {alvo}")

        # acreditar em: верю в тебе -> верю в тебя (верить в pede o acusativo)
        if verbo and lema in ("верить", "поверить") and prox in ("в", "во") and colado(k + 1, k + 2):
            nomes = [p for p in _leituras(baixos[k + 2]) if p.tag.POS in ("NOUN", "NPRO")]
            if nomes and _tem_caso(nomes, ("loct",)) and not _tem_caso(nomes, ("accs",)) \
                    and _morph.word_is_known(baixos[k + 2]):
                alvo = _ACUSATIVO_DE_LOCATIVO.get(baixos[k + 2]) or _forma_caso(nomes, "accs")
                dicas.append(f"'{trecho(k + 1, k + 2)}': 'acreditar em' é верить в + acusativo → {prox} {alvo}")

        # encontrar-se com: я встретился друга -> встретился с другом (o verbo com -ся pede с + instrumental)
        # (Познакомься меня зовут..., sem vírgula: o меня é de зовут)
        if verbo and lema in _COM_ALGUEM and prox and colado(k, k + 1) and str(verbo.tag.mood) != "impr" \
                and not (colado(k + 1, k + 2) and baixos[k + 2] in ("зовут", "звали")):
            if prox in _COM_INSTRUMENTAL_DE_ACUSATIVO and not (colado(k + 1, k + 2) and leitura(k + 2, ("NOUN",))):
                dicas.append(f"'{trecho(k, k + 1)}': com {lema} a outra pessoa vem com с + instrumental → "
                             f"{tokens[k][0]} {_COM_INSTRUMENTAL_DE_ACUSATIVO[prox]}")
            else:
                nomes = [p for p in _leituras(prox) if p.tag.POS == "NOUN" and "anim" in p.tag]
                if nomes and _tem_caso(nomes, ("accs",)) and not _tem_caso(nomes, ("nomn", "ablt")) \
                        and _morph.word_is_known(prox):
                    alvo = _forma_caso(nomes, "ablt")
                    dicas.append(f"'{trecho(k, k + 1)}': com {lema} a outra pessoa vem com с + instrumental → "
                                 f"{tokens[k][0]} {'со' if alvo[:2].lower() in ('мн', 'вс') else 'с'} {alvo}")

        # trabalhar como: работаю как учитель -> работаю учителем (profissão no instrumental, sem как)
        if verbo and lema == "работать" and prox == "как" and colado(k + 1, k + 2):
            nomes = [p for p in _leituras(baixos[k + 2]) if p.tag.POS == "NOUN" and p.normal_form in _PROFISSOES]
            if nomes and _tem_caso(nomes, ("nomn",)):
                dicas.append(f"'{trecho(k, k + 2)}': a profissão vai para o instrumental, sem как → {tokens[k][0]} "
                             f"{_forma_caso(nomes, 'ablt')}")

        # 'durante': в течение два года -> в течение двух лет (в течение pede o genitivo)
        if w == "течение" and k > 0 and baixos[k - 1] == "в" and colado(k - 1, k) and prox:
            if numeral(k + 1) and not baixos[k + 1].isdigit() and colado(k + 1, k + 2):
                num = leitura(k + 1, ("NUMR",))
                nomes = [p for p in _leituras(baixos[k + 2]) if p.tag.POS == "NOUN"]
                if num and nomes and not _tem_caso([num], ("gent",)):
                    nome_g = "лет" if nomes[0].normal_form == "год" else _forma(nomes[0], {"gent", "plur"})
                    dicas.append(f"'{trecho(k - 1, k + 2)}': depois de в течение vem o genitivo → в течение "
                                 f"{_forma(num, {'gent'})} {nome_g}")
            else:
                nomes = [p for p in _leituras(prox) if p.tag.POS == "NOUN"]
                if nomes and not _tem_caso(nomes, ("gent",)) and _morph.word_is_known(prox):
                    dicas.append(f"'{trecho(k - 1, k + 1)}': depois de в течение vem o genitivo → в течение "
                                 f"{_forma_caso(nomes, 'gent')}")

    # idade como pergunta: Сколько лет у тебя? -> Сколько тебе лет? (a pessoa vai para o dativo, sem у)
    # (a ordem У тебя сколько лет? já tem regra própria, a da idade)
    for m in re.finditer(r"(?<![А-Яа-яЁё])(сколько\s+лет\s+у\s+(меня|тебя|него|нее|неё|нас|вас|них)(?:\s+есть)?)"
                         r"(?=\s*[?.!]|\s*$)", texto, re.I):
        pessoa = m.group(2).lower().replace("ё", "е")
        dicas.append(f"'{m.group(1)}': a idade se diz com a pessoa no dativo, sem у → Сколько "
                     f"{_DATIVO_DE_GENITIVO[pessoa]} лет?")
    return dicas


_POR_PRONOME = {"меня": "по мне", "тебя": "по тебе", "его": "по нему", "ее": "по ней", "нас": "по нам",
                "вас": "по вам", "их": "по ним"}
# verbos que pedem o 2º verbo no infinitivo (могу говорить, люблю читать, хочу пойти)
_PEDEM_INFINITIVO = {"мочь", "смочь", "хотеть", "захотеть", "уметь", "любить", "нравиться", "понравиться",
                     "начать", "начинать", "стать", "продолжать", "перестать", "пытаться", "попытаться",
                     "стараться", "постараться", "собираться", "решить", "забыть", "бросить", "закончить"}


# ---------------------------------------------------------------- negação
# palavras com ни- (nunca, ninguém, nada...): o verbo também leva не (dupla negação)
_NI_PALAVRAS = {"никогда", "никто", "никого", "никому", "никем", "ничего", "ничто", "ничему", "ничем", "нигде",
                "никуда", "ниоткуда", "никак", "никакой", "никакая", "никакое", "никакие", "никакого", "никакую",
                "никаких", "никаким", "никакими", "никакому"}


def _suspeitas_de_negacao(texto: str) -> list[str]:
    """Dupla negação do russo: Я никогда был → никогда не был; Никто знает → Никто не знает.
    E никто/ничто como objeto: Я не знаю никто → никого."""
    dicas = []
    for oracao in _ORACAO.split(texto):
        toks = [(m.group(0), m.start(), m.end()) for m in PALAVRA_RU.finditer(oracao)]
        baixos = [t[0].lower().replace("ё", "е") for t in toks]
        nis = [j for j, w in enumerate(baixos) if w in _NI_PALAVRAS
               and not (j > 0 and baixos[j - 1] in ("как", "чем"))]  # как никогда, лучше поздно, чем никогда
        if not nis:
            continue
        topos = [_leituras(w)[0] for w in baixos]
        verbos = [j for j, p in enumerate(topos) if j not in nis and p.tag.POS in ("VERB", "ADJS", "PRED")
                  and baixos[j] not in ("не", "нет", "нельзя")]

        def trecho(a, b):
            a, b = min(a, b), max(a, b)
            return oracao[toks[a][1]:toks[b][2]]

        # никто/ничто depois do verbo, com outro sujeito: é objeto → никого / ничего
        for j in nis:
            v = next((x for x in reversed(verbos) if x < j and topos[x].tag.POS == "VERB"), None)
            if baixos[j] not in ("никто", "ничто") or v is None:
                continue
            if any(x in _PRONOMES for x in baixos[:v]) or str(topos[v].tag.person) in ("1per", "2per"):
                certo = "никому" if topos[v].normal_form in _SO_DATIVO else (
                    "никого" if baixos[j] == "никто" else "ничего")
                dicas.append(f"'{trecho(v, j)}': {baixos[j]} é sujeito ('ninguém/nada faz'); como objeto use "
                             f"{certo} → {oracao[toks[v][1]:toks[j][1]]}{certo}")
        # palavra com ни- e verbo sem не na mesma oração
        if verbos and not any(w in ("не", "нет", "нельзя") for w in baixos):
            j, v = nis[0], verbos[0]
            if j < v:
                certo = oracao[toks[j][1]:toks[v][1]] + "не " + toks[v][0]
            else:
                certo = "не " + trecho(v, j)
            dicas.append(f"'{trecho(j, v)}': com {baixos[j]} (palavras com ни-) o verbo também leva не, a dupla "
                         f"negação do russo → {certo}")
    return dicas


# ---------------------------------------------------------------- regência copiada do português
# parentes e pessoas próximas: o nome deles se pergunta com зовут (Как зовут твою сестру?), não com называться
_PESSOAS = {"сестра", "брат", "мама", "папа", "мать", "отец", "сын", "дочь", "дочка", "муж", "жена", "друг",
            "подруга", "бабушка", "дедушка", "дед", "тётя", "тетя", "дядя", "ребёнок", "ребенок", "девушка",
            "парень", "мальчик", "девочка", "учитель", "учительница", "преподаватель", "сосед", "соседка",
            "коллега", "начальник", "начальница", "директор", "внук", "внучка", "племянник", "племянница",
            "жених", "невеста", "студент", "студентка"}
_ACUSATIVO_DE_PESSOA = {"я": "меня", "ты": "тебя", "мы": "нас", "вы": "вас"}  # меня зовут
_POSSESSIVOS_FIXOS = {"его", "ее", "их"}  # possessivos que não mudam: его сестра, её брат
# verbos em que a pessoa vai direto para o dativo, sem preposição: звоню маме (não "звоню для мамы", 'ligo para')
_DATIVO_SEM_DLYA = {"звонить", "позвонить", "отвечать", "ответить", "помогать", "помочь", "объяснять",
                    "объяснить", "показывать", "показать"}
_SEM_N = {"него": "его", "нее": "её", "них": "их"}  # sem preposição o pronome perde o н-: жду его
# adjetivos que, como predicado ('estar ocupado agora'), vão na forma curta: Он занят, Я готов
_ADJ_PREDICATIVOS = {"занятый", "готовый", "согласный", "должный"}
# palavras depois das quais vem o infinitivo (Приятно познакомиться, Мне надо учиться)
_PREDICATIVOS_INFINITIVO = {"приятно", "надо", "нужно", "можно", "нельзя", "пора", "невозможно", "необходимо"}
_MATERIAS = {"язык", "математика", "физика", "химия", "история", "биология", "география", "музыка", "литература",
             "грамматика", "информатика", "экономика", "философия", "медицина", "программирование", "рисование",
             "пение", "вождение", "дизайн", "архитектура", "психология"}
_INSTRUMENTAL_PREPOSICIONAL = {"мной": "мне", "тобой": "тебе", "ним": "нём", "ней": "ней", "нами": "нас",
                               "вами": "вас", "ними": "них"}  # женат с ней -> женат на ней
_INSTRUMENTAL_ACUSATIVO = {"мной": "меня", "тобой": "тебя", "ним": "него", "ней": "неё", "нами": "нас",
                           "вами": "вас", "ними": "них"}  # вышла замуж с ним -> за него
# нужен / нужна / нужно / нужны concordam com o que se precisa: мне нужна книга, мне нужен телефон
_NUZHNO = {"нужен", "нужна", "нужно", "нужны"}
_GENERO_PT = {"masc": "masculino", "femn": "feminino", "neut": "neutro", "plur": "plural"}
# verbos de medo e vergonha pedem o genitivo: боюсь собак (não собаку), стесняюсь людей
_PEDEM_GENITIVO = {"бояться", "побояться", "испугаться", "пугаться", "опасаться", "стесняться", "постесняться"}
_COM_INSTRUMENTAL_DE_DATIVO = {"мне": "со мной", "тебе": "с тобой", "ему": "с ним", "ей": "с ней", "нам": "с нами",
                               "вам": "с вами", "им": "с ними"}  # согласен тебе -> согласен с тобой
# 'interessar-se por', 'gostar muito de': + instrumental, sem preposição (интересуюсь музыкой)
_INTERESSE = {"интересоваться", "заинтересоваться", "увлекаться", "увлечься"}
_PASSADO_BYT = {"masc": "был", "femn": "была", "neut": "было", "plur": "были"}
# 'ter medo / fome / sede / frio / calor' ao pé da letra (у меня есть страх, я имею голод): o russo usa um verbo
# ou o dativo. Os textos usam {verbo} (бояться / хотеть na pessoa certa) e {dat} (мне, тебе...).
_SENSACOES = {"страх": ("medo", "бояться + genitivo: {boyat} (de quê? чего?)"),
              "голод": ("fome", "хотеть есть: {hotet} есть (ou голоден / голодна)"),
              "жажда": ("sede", "хотеть пить: {hotet} пить"),
              "холод": ("frio", "o dativo: {dat} холодно"),
              "жара": ("calor", "o dativo: {dat} жарко")}
_NOMINATIVO_DE_GENITIVO = {"меня": "я", "тебя": "ты", "него": "он", "нее": "она", "нас": "мы", "вас": "вы", "них": "они"}
# forma curta concordando com o sujeito (она должна, мы рады, вы правы): (número, gênero) aceitos por pronome
_CURTA_DO_PRONOME = {"я": {("sing", "masc"), ("sing", "femn")}, "ты": {("sing", "masc"), ("sing", "femn")},
                     "он": {("sing", "masc")}, "она": {("sing", "femn")}, "оно": {("sing", "neut")},
                     "мы": {("plur", None)}, "вы": {("plur", None)}, "они": {("plur", None)}}
_NAO_CURTA = {"ADVB", "PRED", "NUMR", "CONJ", "PRCL", "VERB", "INFN", "PREP", "INTJ", "COMP"}  # мало, нужно...
# verbos em que o sujeito costuma vir depois (Сколько стоят эти яблоки?, Где лежат мои ключи?, У меня болят ноги,
# Мне понравились эти фильмы). нравится/нравятся têm regra própria.
_SUJEITO_DEPOIS = {"стоить", "стоять", "лежать", "висеть", "сидеть", "жить", "находиться", "работать", "учиться",
                   "болеть", "понравиться"}
_BOLIT = {"болит": "болят", "болят": "болит"}
_NRAVITSYA = {"я": "нравлюсь", "ты": "нравишься", "он": "нравится", "она": "нравится", "мы": "нравимся",
              "вы": "нравитесь", "они": "нравятся"}
_LINGUA_ADVERBIO = {"по-" + lingua[:-2] + "и" for lingua in _IDIOMAS}  # по-русски, по-английски...
_TRANSPORTES = {"машина", "автобус", "поезд", "самолёт", "самолет", "велосипед", "трамвай", "троллейбус",
                "электричка", "мотоцикл", "корабль"}
_IR_DE_TRANSPORTE = {"ехать", "ездить", "поехать", "приехать", "уехать", "доехать", "съездить", "заехать",
                     "переехать", "проехать", "выехать", "въехать", "уезжать", "приезжать"}
# pronome da 3ª pessoa sem н- → (lemas possíveis, casos dessa forma); depois de preposição ele ganha н-
_SEM_N = {"его": (("он",), ("gent", "accs")), "ее": (("она",), ("gent", "accs")), "их": (("они",), ("gent", "accs")),
          "ему": (("он",), ("datv",)), "ей": (("она",), ("datv", "ablt")), "им": (("он", "они"), ("ablt", "datv")),
          "ими": (("они",), ("ablt",))}
_COM_N = {("он", "gent"): "него", ("он", "accs"): "него", ("он", "datv"): "нему", ("он", "ablt"): "ним",
          ("он", "loct"): "нём", ("она", "gent"): "неё", ("она", "accs"): "неё", ("она", "datv"): "ней",
          ("она", "ablt"): "ней", ("она", "loct"): "ней", ("они", "gent"): "них", ("они", "accs"): "них",
          ("они", "datv"): "ним", ("они", "ablt"): "ними", ("они", "loct"): "них"}
# palavras que abrem uma oração e podem vir logo antes do sujeito (Я знаю, что дети играют)
_ABRE_ORACAO = {"что", "когда", "если", "потому", "чтобы", "где", "куда", "откуда", "как", "а", "но", "вот", "ведь",
                "хотя", "пока", "потом", "теперь", "сейчас", "тогда", "почему", "зачем"}
_BOYATSYA = {"я": "я боюсь", "ты": "ты боишься", "он": "он боится", "она": "она боится", "мы": "мы боимся",
             "вы": "вы боитесь", "они": "они боятся"}
_HOTET = {"я": "я хочу", "ты": "ты хочешь", "он": "он хочет", "она": "она хочет", "мы": "мы хотим",
          "вы": "вы хотите", "они": "они хотят"}


def _genero_numero(nome) -> str:
    """masc / femn / neut / plur de um substantivo (comum de dois, como коллега, conta como masc)."""
    if str(nome.tag.number) == "plur" or "Pltm" in nome.tag:
        return "plur"
    return str(nome.tag.gender) if str(nome.tag.gender) in ("masc", "femn", "neut") else "masc"


def _nuzhen_para(nome) -> set:
    """As formas de нужный que concordam com o substantivo: книга -> {нужна}; коллега -> {нужен, нужна}."""
    if "Ms-f" in nome.tag:
        return {"нужен", "нужна"}
    return {{"masc": "нужен", "femn": "нужна", "neut": "нужно", "plur": "нужны"}[_genero_numero(nome)]}


def _relativo(caso: str, nome) -> str | None:
    """который no caso pedido, concordando com o substantivo: (accs, книга) -> которую; (accs, друг) -> которого."""
    base = next((p for p in _morph.parse("который") if p.tag.POS == "ADJF"), None)
    gn = _genero_numero(nome)
    gram = {caso, "plur"} if gn == "plur" else {caso, "sing", gn}
    if caso == "accs" and gn in ("masc", "plur"):
        gram.add("anim" if str(nome.tag.animacy) == "anim" else "inan")
    forma = base.inflect(gram) if base else None
    return forma.word if forma else None


def _mesma_forma(p, lema: str) -> str:
    """O verbo `lema` na mesma forma (tempo, pessoa, número, gênero) do verbo lido em `p`: сделаю -> задам."""
    alvo = next((q for q in _morph.parse(lema) if q.tag.POS == "INFN" and q.normal_form == lema), None)
    if alvo is None or p.tag.POS == "INFN":
        return lema
    gram = {str(g) for g in (p.tag.tense, p.tag.person, p.tag.number, p.tag.gender, p.tag.mood) if g}
    forma = alvo.inflect(gram)
    return forma.word if forma else lema


def _suspeitas_de_regencia(texto: str) -> list[str]:
    """Regência copiada do português: сделать вопрос, Как называется твоя сестра?, звоню для мамы, жду для тебя,
    беру душ, женат с Анной, учусь русский язык, Он занятый сейчас, в следующая неделя."""
    tokens = [(m.group(0), m.start(), m.end()) for m in PALAVRA_RU.finditer(texto)]
    baixos = [t[0].lower().replace("ё", "е") for t in tokens]
    n = len(tokens)
    dicas = []

    def colado(i, j):  # tokens i..j sem pontuação no meio
        return 0 <= i and j < n and all(not texto[tokens[k][2]:tokens[k + 1][1]].strip() for k in range(i, j))

    def leitura(i, classes):
        return next((p for p in _leituras(baixos[i]) if p.tag.POS in classes), None) if 0 <= i < n else None

    def trecho(i, j):
        return texto[tokens[i][1]:tokens[j][2]]

    def _sujeito_substantivo(k):
        """Sintagma no nominativo que termina logo antes de k (no meio, até dois advérbios/partículas: не, тоже,
        очень) e que pode ser o sujeito → (início, índice do substantivo, {(número, gênero)}) ou None.
        Fica de fora o que pode ser outra coisa: depois de preposição (у моей сестры), de numeral (три книги),
        de и (мама и папа) ou de outro substantivo (книга сестры: сестры é o genitivo)."""
        s = k - 1
        for _ in range(2):
            if s > 0 and colado(s, k) and baixos[s] not in _PRONOMES and leitura(s, ("ADVB", "PRCL")) \
                    and not leitura(s, ("NOUN",)):
                s -= 1
        if s < 0 or not colado(s, k) or not _morph.word_is_known(baixos[s]):
            return None
        ls = _leituras(baixos[s])
        if any(p.tag.POS in ("ADVB", "PREP", "CONJ", "PRCL", "NPRO", "VERB", "INFN", "NUMR", "ADJS", "PRED")
               for p in ls):
            return None
        nomes = [p for p in ls if p.tag.POS == "NOUN" and _caso_base(p) == "nomn"]
        if not nomes or any(p.normal_form in _SUBSTANTIVOS_DE_TEMPO for p in nomes):
            return None
        aceitos = {("plur", None) if _genero_numero(p) == "plur" else ("sing", _genero_numero(p)) for p in nomes}
        if any("Ms-f" in p.tag for p in nomes):
            aceitos |= {("sing", "masc"), ("sing", "femn")}
        ini = s
        while ini > 0 and ini > s - 2 and colado(ini - 1, s):
            adjs = [p for p in _leituras(baixos[ini - 1]) if p.tag.POS == "ADJF" and _caso_base(p) == "nomn"]
            if not adjs or leitura(ini - 1, ("NOUN", "NPRO")):
                break
            if any(p.normal_form in ("каждый", "весь", "целый") for p in adjs):
                return None
            # o adjetivo restringe: Моя сестра é só singular feminino
            aceitos = {(n_, g) for n_, g in aceitos if any(
                str(p.tag.number) == n_ and (n_ == "plur" or g is None or str(p.tag.gender) == g) for p in adjs)}
            if not aceitos:
                return None
            ini -= 1
        if ini > 0 and colado(ini - 1, ini) and baixos[ini - 1] not in _ABRE_ORACAO:
            antes = baixos[ini - 1]
            la = _leituras(antes)
            genitivo_possivel = any(p.tag.POS == "NOUN" and str(p.tag.case) == "gent" for p in _leituras(baixos[s]))
            if antes in ("и", "или", "да", "либо", "с", "со", "много", "мало", "несколько", "сколько", "столько") \
                    or antes in _CASOS_PREPOSICAO or antes.isdigit() \
                    or any(p.tag.POS in ("PREP", "NUMR", "NPRO", "ADJF", "ADJS", "VERB", "INFN", "PRTF", "PRTS",
                                         "GRND") for p in la) \
                    or (genitivo_possivel and any(p.tag.POS == "NOUN" for p in la)):
                return None
        return ini, s, aceitos

    def sintagma(i):
        """Até 2 adjetivos/possessivos + substantivo a partir de i → (índice do substantivo, adjetivos, leituras).
        Os possessivos que não mudam (его, её, их) entram como None."""
        adjs, j = [], i
        while j < n and colado(i, j) and len(adjs) < 2:
            if baixos[j] in _POSSESSIVOS_FIXOS:
                adjs.append(None)
            elif not leitura(j, ("NOUN", "NPRO")) and leitura(j, ("ADJF",)):
                # большая: больший ou большой? o comum é большой
                adjs.append(next((p for p in _leituras(baixos[j]) if p.tag.POS == "ADJF" and p.normal_form != "больший"),
                                 leitura(j, ("ADJF",))))
            else:
                break
            j += 1
        if j < n and colado(i, j) and _morph.word_is_known(baixos[j]) \
                and _leituras(baixos[j])[0].tag.POS not in ("CONJ", "PRCL", "PREP", "INTJ"):  # Нужно ли тебе это?
            nomes = [p for p in _leituras(baixos[j]) if p.tag.POS == "NOUN"]
            if nomes:
                return j, adjs, nomes
        return None, adjs, []

    def no_caso(i, adjs, nomes, caso, lugar=False, numero=None):
        """O sintagma que começa em i (adjetivos + substantivo) no caso pedido: моя сестра -> мою сестру."""
        nome = nomes[0].inflect({caso, numero or str(nomes[0].tag.number or "sing")})
        forma = _locativo(nomes) if lugar and caso == "loct" else _forma_caso(nomes, caso, numero)
        partes = [tokens[i + x][0] if a is None or nome is None else _adjetivo_concordando(a, nome)
                  for x, a in enumerate(adjs)]
        return " ".join(partes + [forma])

    def com_determinante(adjs):  # твоя сестра, эта девушка, его брат
        return any(a is None or "Apro" in a.tag for a in adjs)

    for k, w in enumerate(baixos):
        verbo = leitura(k, ("VERB", "INFN"))
        lema = verbo.normal_form if verbo else ""
        prox = baixos[k + 1] if colado(k, k + 1) else None

        # 'fazer uma pergunta': сделать вопрос -> задать вопрос
        if verbo and lema in ("делать", "сделать") and prox:
            j, _, nomes = sintagma(k + 1)
            if j is not None and nomes[0].normal_form == "вопрос":
                certo = _mesma_forma(verbo, "задать" if lema == "сделать" else "задавать")
                dicas.append(f"'{trecho(k, j)}': 'fazer uma pergunta' é задать вопрос (делать não combina com "
                             f"вопрос) → {certo} {trecho(k + 1, j)}")

        # -тся × -ться: Приятно познакомится, Мне надо учится, Я хочу учится -> познакомиться, учиться
        # (любит учится, com a mesma pessoa, já é pego pela regra do verbo + infinitivo)
        if w.endswith("тся") and colado(k - 1, k) and any(p.tag.POS == "INFN" for p in _morph.parse(w[:-3] + "ться")):
            ant, v_ant = baixos[k - 1], leitura(k - 1, ("VERB",))
            mesma_pessoa = v_ant is not None and str(v_ant.tag.person) == "3per"
            futuro = v_ant is not None and v_ant.normal_form == "быть" and str(v_ant.tag.tense) == "futr"  # буду учиться
            pede = ant in _PREDICATIVOS_INFINITIVO or futuro or (
                v_ant is not None and not mesma_pessoa and v_ant.normal_form in _PEDEM_INFINITIVO)
            # Она приятно улыбается: com sujeito antes, приятно é advérbio do verbo
            sujeito_antes = ant == "приятно" and colado(k - 2, k - 1) and (
                baixos[k - 2] in _PRONOMES or _tem_caso([p for p in _leituras(baixos[k - 2]) if p.tag.POS == "NOUN"],
                                                        ("nomn",)))
            if pede and not sujeito_antes:
                dicas.append(f"'{trecho(k - 1, k)}': depois de {ant} vem o infinitivo, que se escreve com -ться (com ь) "
                             f"→ {tokens[k - 1][0]} {tokens[k][0][:-3]}ться")

        # nome de pessoa: Я называюсь Анна / Как называется твоя сестра? -> Меня зовут Анна / Как зовут твою сестру?
        if verbo and lema == "называться":
            pron = _PESSOA_VERBO.get((str(verbo.tag.person), str(verbo.tag.number)))
            if pron in _ACUSATIVO_DE_PESSOA:
                dicas.append(f"'{tokens[k][0]}': para o nome de uma pessoa usa-se зовут, com a pessoa no acusativo "
                             f"(называться é para coisas e lugares) → {_ACUSATIVO_DE_PESSOA[pron]} зовут")
            else:
                ini, (j, adjs, nomes) = k + 1, sintagma(k + 1) if prox else (None, [], [])
                if j is None or nomes[0].normal_form not in _PESSOAS:  # sujeito antes: Моя сестра называется Анна
                    ini = k - 1
                    while ini > 0 and colado(ini - 1, k) and (baixos[ini - 1] in _POSSESSIVOS_FIXOS
                                                             or leitura(ini - 1, ("ADJF",))) and ini > k - 3:
                        ini -= 1
                    j, adjs, nomes = sintagma(ini) if ini >= 0 and colado(ini, k) else (None, [], [])
                    if j != k - 1:
                        j = None
                if j is not None and nomes[0].normal_form in _PESSOAS and _tem_caso(nomes, ("nomn",)) \
                        and com_determinante(adjs):
                    pessoa = no_caso(ini, adjs, nomes, "accs")
                    dicas.append(f"'{trecho(min(ini, k), max(j, k))}': para o nome de uma pessoa usa-se зовут, "
                                 f"com a pessoa no acusativo (называться é para coisas e lugares) → зовут {pessoa}")

        # verbo + для + pessoa ('ligo para a mãe'): звоню для мамы -> звоню маме
        if verbo and lema in _DATIVO_SEM_DLYA and prox == "для" and colado(k, k + 2):
            x = baixos[k + 2]
            j, adjs, nomes = (k + 2, [], []) if x in _DATIVO_DE_GENITIVO else sintagma(k + 2)
            destino = j is not None and colado(j, j + 1) and baixos[j + 1] in ("в", "во", "на")  # позвони для меня в банк
            if j is not None and not destino and (x in _DATIVO_DE_GENITIVO or str(nomes[0].tag.animacy) == "anim"):
                certo = _DATIVO_DE_GENITIVO[x] if x in _DATIVO_DE_GENITIVO else no_caso(k + 2, adjs, nomes, "datv")
                dicas.append(f"'{trecho(k, j)}': com {lema} a pessoa (a quem?) vai direto para o dativo, sem для → "
                             f"{tokens[k][0]} {certo}")

        # ждать + для ('esperar por'): жду для тебя -> жду тебя
        if verbo and lema in ("ждать", "подождать") and prox == "для" and colado(k, k + 2):
            x = baixos[k + 2]
            if x in _DATIVO_DE_GENITIVO:
                dicas.append(f"'{trecho(k, k + 2)}': ждать não leva для; quem se espera vem direto, no acusativo → "
                             f"{tokens[k][0]} {_SEM_N.get(x, tokens[k + 2][0])}")
            else:
                j, adjs, nomes = sintagma(k + 2)
                if j is not None:
                    dicas.append(f"'{trecho(k, j)}': ждать não leva для; o que se espera vem direto, no acusativo → "
                                 f"{tokens[k][0]} {no_caso(k + 2, adjs, nomes, 'accs')}")

        # 'tomar banho': беру душ -> принимаю душ
        if verbo and lema in ("брать", "взять") and prox:  # (душ também é o genitivo plural de душа)
            if any(p.tag.POS == "NOUN" and p.normal_form in ("душ", "ванна") for p in _leituras(prox)):
                certo = _mesma_forma(verbo, "принимать" if lema == "брать" else "принять")
                dicas.append(f"'{trecho(k, k + 1)}': 'tomar banho' é принимать душ / ванну (ou мыться), não брать → "
                             f"{certo} {tokens[k + 1][0]}")

        # 'casado com': женат с Анной -> женат на Анне; замужем с -> за; вышла замуж с Иваном -> за Ивана
        if (w in ("женат", "женаты", "замужем", "замуж") or lema == "жениться") and prox in ("с", "со") \
                and colado(k, k + 2):
            x = baixos[k + 2]
            j, adjs, nomes = (k + 2, [], []) if x in _INSTRUMENTAL_PREPOSICIONAL else sintagma(k + 2)
            if j is not None and (x in _INSTRUMENTAL_PREPOSICIONAL or (
                    _tem_caso(nomes, ("ablt",)) and not _tem_caso(nomes, ("gent",)))):  # женаты с 2010 года
                if w == "замужем":
                    certo = "за " + trecho(k + 2, j)
                elif w == "замуж":
                    certo = "за " + _INSTRUMENTAL_ACUSATIVO.get(x, no_caso(k + 2, adjs, nomes, "accs") if nomes else x)
                else:
                    certo = "на " + _INSTRUMENTAL_PREPOSICIONAL.get(
                        x, no_caso(k + 2, adjs, nomes, "loct") if nomes else x)
                dicas.append(f"'{trecho(k, j)}': 'casado com' é женат на + preposicional (o homem) e замужем за + "
                             f"instrumental (a mulher); casar-se: жениться на / выйти замуж за + acusativo → "
                             f"{tokens[k][0]} {certo}")

        # учиться + objeto direto: учусь русский язык -> учу / изучаю русский язык (ou учусь русскому языку)
        if verbo and lema == "учиться" and prox:
            lingua = leitura(k + 1, ("ADJF",))
            j, adjs, nomes = sintagma(k + 1)
            nomes = [p for p in nomes if p.normal_form in _MATERIAS]  # математика (e não математик)
            materia = j is not None and bool(nomes) and _tem_caso(nomes, ("nomn", "accs")) \
                and not _tem_caso(nomes, ("datv",))
            so_lingua = j is None and lingua and lingua.normal_form in _IDIOMAS \
                and str(lingua.tag.case) in ("nomn", "accs") and str(lingua.tag.gender) == "masc"
            if materia or so_lingua:
                fim = j if materia else k + 1
                dativo = no_caso(k + 1, adjs, nomes, "datv") if materia else _forma(lingua, {"datv", "sing", "masc"})
                dicas.append(f"'{trecho(k, fim)}': учиться não leva objeto direto → {_mesma_forma(verbo, 'учить')} / "
                             f"{_mesma_forma(verbo, 'изучать')} {trecho(k + 1, fim)} (ou {tokens[k][0]} + dativo: "
                             f"{tokens[k][0]} {dativo})")

        # forma longa como predicado: Он занятый сейчас -> Он занят; Я готовый -> Я готов
        adj_pred = next((p for p in _leituras(w) if p.tag.POS == "ADJF" and p.normal_form in _ADJ_PREDICATIVOS
                         and str(p.tag.case) == "nomn"), None)
        if adj_pred and not (colado(k, k + 1) and leitura(k + 1, ("NOUN",))):
            s = k - 1  # sujeito logo antes; no meio, no máximo um advérbio/partícula e o verbo быть
            for _ in range(2):
                if s > 0 and colado(s, k) and baixos[s] not in _PRONOMES and (
                        leitura(s, ("ADVB", "PRCL")) or (leitura(s, ("VERB",)) and leitura(s, ("VERB",)).normal_form == "быть")):
                    s -= 1
            nomes_s = [p for p in _leituras(baixos[s]) if p.tag.POS == "NOUN"] if s >= 0 else []
            if s >= 0 and colado(s, k) and (baixos[s] in _PRONOMES or _tem_caso(nomes_s, ("nomn",))):
                gram = {"ADJS", "plur"} if str(adj_pred.tag.number) == "plur" else {"ADJS", str(adj_pred.tag.gender)}
                curto = adj_pred.inflect(gram)
                if curto:
                    dicas.append(f"'{trecho(s, k)}': como predicado ('estar ocupado/pronto' agora) usa-se a forma "
                                 f"curta do adjetivo → {curto.word}")

        # нужен / нужна / нужно / нужны concordam com o que se precisa: мне нужен книга -> мне нужна книга
        # (нужно + infinitivo, + genitivo partitivo ou + numeral não entra: о sintagma não fecha no nominativo)
        if w in _NUZHNO and prox:
            j, adjs, nomes = sintagma(k + 1)
            nominativos = [p for p in nomes if _caso_base(p) == "nomn"]
            todas = [p for p in _morph.parse(baixos[j]) if p.tag.POS == "NOUN" and _caso_base(p) == "nomn"] \
                if j is not None else []
            if nominativos and not any(w in _nuzhen_para(p) for p in todas):
                nome = nominativos[0]
                dicas.append(f"'{trecho(k, j)}': нужен / нужна / нужно / нужны concorda em gênero e número com o que se "
                             f"precisa ({nome.normal_form} é {_GENERO_PT[_genero_numero(nome)]}) → "
                             f"{sorted(_nuzhen_para(nome))[0]} {trecho(k + 1, j)}")

        # который concorda em gênero e número com o substantivo a que se refere; o caso vem da função dele na
        # oração: Это книга, который я читаю -> которую (é o objeto de читаю). Который час? fica de fora.
        rel = [p for p in _morph.parse(w) if p.tag.POS == "ADJF" and p.normal_form == "который"]
        prep_rel = k > 0 and colado(k - 1, k) and baixos[k - 1] in _CASOS_PREPOSICAO
        ant = k - 2 if prep_rel else k - 1
        if rel and ant >= 0 and "," in texto[tokens[ant][2]:tokens[ant + 1][1]] and _morph.word_is_known(baixos[ant]) \
                and not any(baixos[x] == "час" for x in range(k + 1, min(n, k + 3)) if colado(k, x)):
            nomes_ant = [p for p in _leituras(baixos[ant]) if p.tag.POS == "NOUN"]
            ini = ant
            while ini > 0 and colado(ini - 1, ant):
                ini -= 1
            nomes_oracao = [p for x in range(ini, ant + 1) for p in _morph.parse(baixos[x]) if p.tag.POS == "NOUN"]
            varios = sum(1 for x in range(ini, ant + 1) if leitura(x, ("NOUN",))) >= 2  # мама и папа, которые

            def concorda(r, nm):
                gn = _genero_numero(nm)
                if str(r.tag.number) == "plur":
                    return gn == "plur"
                return gn != "plur" and (str(r.tag.gender) == gn or ("Ms-f" in nm.tag and str(r.tag.gender) in ("masc", "femn")))
            if nomes_ant and not (varios and str(rel[0].tag.number) == "plur") \
                    and not any(concorda(r, nm) for r in rel for nm in nomes_oracao):
                casos = {_caso_base(r) for r in rel}
                if prep_rel:
                    casos = (casos & set(_CASOS_PREPOSICAO[baixos[k - 1]])) or casos
                else:
                    casos.discard("loct")
                if {"nomn", "accs"} <= casos:  # tem sujeito próprio (я читаю) -> é objeto, acusativo
                    x, sujeito = k + 1, False
                    while x < n and colado(k, x):
                        nm_x = [p for p in _leituras(baixos[x]) if p.tag.POS == "NOUN"]
                        sujeito |= baixos[x] in _PRONOMES or (_tem_caso(nm_x, ("nomn",)) and not _tem_caso(nm_x, ("accs",)))
                        x += 1
                    casos = {"accs"} if sujeito else {"nomn"}
                formas = []
                for c in ("nomn", "accs", "gent", "datv", "ablt", "loct"):
                    f = _relativo(c, nomes_ant[0]) if c in casos else None
                    if f and f not in formas:
                        formas.append(f)
                if formas:
                    prep_txt = tokens[k - 1][0] + " " if prep_rel else ""
                    dicas.append(f"'{trecho(ant, k)}': который concorda em gênero e número com a palavra a que se refere "
                                 f"({nomes_ant[0].normal_form}, {_GENERO_PT[_genero_numero(nomes_ant[0])]}); o caso vem "
                                 f"da função dele na oração → {' / '.join(prep_txt + f for f in formas)}")

        # 'concordar com alguém': согласен тебе -> согласен с тобой (согласно закону, 'segundo a lei', fica de fora)
        if (w in ("согласен", "согласна", "согласны") or lema in ("соглашаться", "согласиться")) and prox:
            j, certo = k + 1, None
            if prox in _COM_INSTRUMENTAL_DE_DATIVO:
                certo = _COM_INSTRUMENTAL_DE_DATIVO[prox]
            else:
                j, adjs, nomes = sintagma(k + 1)
                if j is not None and str(nomes[0].tag.animacy) == "anim" and _tem_caso(nomes, ("datv",)) \
                        and not _tem_caso(nomes, ("nomn", "accs", "gent", "ablt")):
                    certo = "с " + no_caso(k + 1, adjs, nomes, "ablt")
            # согласился мне помочь: aí o dativo é do infinitivo
            if certo and not (colado(j, j + 1) and leitura(j + 1, ("INFN",))):
                dicas.append(f"'{trecho(k, j)}': 'concordar com alguém' é согласен / соглашаться с + instrumental → "
                             f"{tokens[k][0]} {certo}")

        # verbos de medo pedem o genitivo: боюсь собаку -> боюсь собак / собаки (боюсь опоздать: infinitivo, ok)
        if verbo and lema in _PEDEM_GENITIVO and prox and not leitura(k + 1, ("INFN",)):
            j, adjs, nomes = sintagma(k + 1)
            todas = [p for p in _morph.parse(baixos[j]) if p.tag.POS == "NOUN"] if j is not None else []
            tempo = j is not None and (nomes[0].normal_form in _SUBSTANTIVOS_DE_TEMPO or any(
                a is not None and a.normal_form in ("каждый", "весь", "целый") for a in adjs))  # боюсь всю ночь
            if todas and not tempo and _tem_caso(todas, ("accs",)) and not _tem_caso(todas, ("gent",)):
                gen = no_caso(k + 1, adjs, nomes, "gent")
                plural = no_caso(k + 1, adjs, nomes, "gent", numero="plur") \
                    if str(nomes[0].tag.number) == "sing" and "Sgtm" not in nomes[0].tag else gen
                dicas.append(f"'{trecho(k, j)}': {lema} pede o genitivo (ter medo de quê? чего? кого?) → "
                             f"{tokens[k][0]} {gen}" + (f" (falando em geral, no plural: {tokens[k][0]} {plural})"
                                                        if plural != gen else ""))

        # 'ter' no futuro e no passado: я буду иметь время -> у меня будет время; я имел собаку -> у меня была собака
        # (o presente, я имею брата, já é visto nos decalques; иметь в виду e иметь право ficam de fora)
        if verbo and lema == "иметь" and prox and prox not in ("в", "во") and not _eh_numeral(prox):
            futuro = verbo.tag.POS == "INFN" and colado(k - 1, k) and baixos[k - 1] in _BUDU
            passado = verbo.tag.POS == "VERB" and str(verbo.tag.tense) == "past"
            j, adjs, nomes = sintagma(k + 1)
            if (futuro or passado) and j is not None and nomes[0].normal_form not in _ABSTRATOS_IMET \
                    and nomes[0].normal_form not in _SENSACOES:  # буду иметь страх: veja a regra de 'ter medo'
                v0 = k - 1 if futuro else k
                neg = colado(v0 - 1, v0) and baixos[v0 - 1] == "не"
                s = v0 - 2 if neg else v0 - 1
                if s >= 0 and colado(s, v0) and baixos[s] in _GENITIVO_PRONOME:
                    coisa = no_caso(k + 1, adjs, nomes, "gent" if neg else "nomn")
                    gn = _genero_numero(nomes[0])
                    if futuro:
                        byt = "не будет" if neg else ("будут" if gn == "plur" else "будет")
                    else:
                        byt = "не было" if neg else _PASSADO_BYT[gn]
                    dicas.append(f"'{trecho(s, j)}': para 'ter' o russo usa у меня есть + nominativo (no futuro у меня "
                                 f"будет, no passado у меня был/была/были); иметь soa formal → у "
                                 f"{_GENITIVO_PRONOME[baixos[s]]} {byt} {coisa}")

        # нравится + pronome no acusativo: Ему нравится её -> Она ему нравится (quem agrada é o sujeito).
        # (Мне нравится её голос: aí её é possessivo; Мне нравится тебя видеть: objeto do infinitivo)
        if w in ("нравится", "нравятся") and prox in _NOMINATIVO_PRONOME \
                and not (colado(k + 1, k + 2) and leitura(k + 2, ("NOUN", "ADJF", "NUMR", "INFN"))):
            nom = _NOMINATIVO_PRONOME[prox]
            dicas.append(f"'{trecho(k, k + 1)}': com нравиться, quem agrada é o sujeito e fica no nominativo → "
                         f"{nom} {_NRAVITSYA[nom]} (ex.: Она ему нравится)")

        # Это вкусно суп -> Это вкусный суп: antes de um substantivo vai o adjetivo, e não o advérbio
        if w == "это" and prox:
            j = k + 2 if prox in ("очень", "так", "совсем", "довольно") else k + 1
            if j + 1 < n and colado(k, j + 1):
                curta = next((p for p in _leituras(baixos[j]) if p.tag.POS == "ADJS" and str(p.tag.gender) == "neut"),
                             None)
                nomes_j = [p for p in _leituras(baixos[j + 1]) if p.tag.POS == "NOUN" and str(p.tag.case) == "nomn"]
                sujeito_de_verbo = colado(j + 1, j + 2) and leitura(j + 2, ("VERB",))  # Это хорошо Анна сказала
                if curta and leitura(j, ("ADVB",)) and nomes_j and not sujeito_de_verbo \
                        and not leitura(j + 1, ("ADJF", "VERB", "ADVB", "PREP", "CONJ")) \
                        and not any("Name" in p.tag for p in nomes_j):
                    n0 = nomes_j[0]
                    gram = {"nomn", "plur"} if str(n0.tag.number) == "plur" else {"nomn", "sing", str(n0.tag.gender)}
                    adj = next((p for p in _morph.parse(curta.normal_form) if p.tag.POS == "ADJF"), None)
                    f = adj.inflect(gram) if adj else None
                    if f:
                        dicas.append(f"'{trecho(j, j + 1)}': antes de um substantivo vai o adjetivo, que concorda com "
                                     f"ele ({baixos[j]} é advérbio) → {f.word} {tokens[j + 1][0]}")

        # говорит хороший по-русски -> хорошо: com по-русски vai o advérbio
        if prox in _LINGUA_ADVERBIO and not leitura(k, ("NOUN", "VERB", "ADVB")):
            adj = leitura(k, ("ADJF",))
            f = adj.inflect({"ADJS", "neut", "sing"}) if adj else None  # хороший -> хорошо
            if f and any(p.tag.POS == "ADVB" for p in _leituras(f.word)):
                dicas.append(f"'{trecho(k, k + 1)}': para dizer como alguém fala, vai o advérbio, e não o adjetivo → "
                             f"{f.word} {tokens[k + 1][0]}")

        # ir de transporte: поедем на машину -> на машине (на + preposicional; сесть на автобус está certo)
        if w == "на" and prox and k > 0:
            j = k + 2 if leitura(k + 1, ("ADJF",)) and not leitura(k + 1, ("NOUN",)) else k + 1
            nomes_t = [p for p in _leituras(baixos[j]) if p.tag.POS == "NOUN" and p.normal_form in _TRANSPORTES] \
                if j < n and colado(k, j) else []
            if nomes_t and _tem_caso(nomes_t, ("accs",)) and not _tem_caso(nomes_t, ("loct",)):
                x = k - 1
                while x >= 0 and colado(x, k) and not ((v := leitura(x, ("VERB", "INFN"))) is not None
                                                       and v.normal_form in _IR_DE_TRANSPORTE):
                    x -= 1
                if x >= 0 and colado(x, k):
                    n0 = nomes_t[0]
                    forma = _forma_caso(nomes_t, "loct")
                    if j == k + 2:
                        adj = leitura(k + 1, ("ADJF",))
                        f = adj.inflect({"loct", "sing", str(n0.tag.gender)}) if adj else None
                        forma = f"{f.word} {forma}" if f else forma
                    dicas.append(f"'{trecho(k, j)}': para dizer de que transporte, usa-se на + preposicional → на {forma}")

        # preposição + его/её/их como pronome: у его -> у него, к ему -> к нему, о ней... (с его братом: possessivo)
        if w in _CASOS_PREPOSICAO and prox in _SEM_N \
                and not (colado(k + 1, k + 2) and leitura(k + 2, ("NOUN", "ADJF", "NUMR", "PRTF"))):
            lemas, casos_forma = _SEM_N[prox]
            casos = [c for c in _CASOS_PREPOSICAO[w] if c in casos_forma] or [_CASOS_PREPOSICAO[w][0]]
            certo = _COM_N.get((lemas[0], casos[0]))
            if certo:
                dicas.append(f"'{trecho(k, k + 1)}': depois de preposição, o pronome da 3ª pessoa ganha н- → "
                             f"{tokens[k][0]} {certo}")

        # давай + infinitivo perfectivo: Давай пойти в кино -> Давай пойдём (com imperfectivo o infinitivo está
        # certo: Давай играть в шахматы)
        if w in ("давай", "давайте") and prox:
            infinitivos = [p for p in _leituras(prox) if p.tag.POS == "INFN"]
            if infinitivos and all("perf" in p.tag for p in infinitivos):
                f = infinitivos[0].inflect({"1per", "plur", "indc"})
                if f:
                    dicas.append(f"'{trecho(k, k + 1)}': para 'vamos (fazer)!' com verbo perfectivo, давай pede a forma "
                                 f"de мы, e não o infinitivo → {tokens[k][0]} {f.word}")

        # forma curta concordando com o sujeito: Она должен -> должна, Мы рад -> рады, Дверь закрыт -> закрыта
        # (palavras que também são advérbio ou predicativo, como мало e нужно, ficam de fora)
        # (o particípio vem primeiro: Она уверена 'tem certeza', e não уверенна 'confiante')
        curtas = sorted((p for p in _leituras(w) if p.tag.POS in ("ADJS", "PRTS")), key=lambda p: p.tag.POS != "PRTS")
        if curtas and not any(p.tag.POS in _NAO_CURTA for p in _leituras(w)):
            s = k - 1  # o sujeito logo antes; no meio, no máximo dois advérbios/partículas (не, тоже, очень)
            for _ in range(2):
                if s > 0 and colado(s, k) and baixos[s] not in _PRONOMES and leitura(s, ("ADVB", "PRCL")):
                    s -= 1
            aceitos = None
            if s >= 0 and colado(s, k) and baixos[s] in _CURTA_DO_PRONOME:
                aceitos = _CURTA_DO_PRONOME[baixos[s]]
            elif s >= 0 and colado(s, k) and _morph.word_is_known(baixos[s]):
                nominativos = [p for p in _leituras(baixos[s]) if p.tag.POS == "NOUN" and _caso_base(p) == "nomn"]
                if nominativos and not leitura(s, ("ADJF", "VERB", "INFN", "ADVB", "PREP", "CONJ", "NPRO")):
                    aceitos = {("plur", None) if _genero_numero(p) == "plur" else ("sing", _genero_numero(p))
                               for p in nominativos}
                    if any("Ms-f" in p.tag for p in nominativos):
                        aceitos |= {("sing", "masc"), ("sing", "femn")}

            def bate(p):
                num = str(p.tag.number)
                return any(num == n and (g is None or str(p.tag.gender) == g) for n, g in aceitos)
            if aceitos and not any(bate(p) for p in curtas):
                formas = []
                for n_, g in sorted(aceitos, key=lambda x: (x[0], x[1] or "")):
                    f = curtas[0].inflect({n_} | ({g} if g else set()))
                    if f and f.word not in formas:
                        formas.append(f.word)
                if formas:
                    dicas.append(f"'{trecho(s, k)}': a forma curta (должен, рад, готов, прав...) concorda com o "
                                 f"sujeito em gênero e número → {' / '.join(formas)}")

        # substantivo sujeito + verbo ou adjetivo predicativo: concordância em número (e gênero, no adjetivo)
        # Мои друзья живёт -> живут; Моя сестра читают -> читает; Наши соседи очень шумный -> шумные.
        # (O pronome sujeito e o gênero do passado têm regras próprias.)
        if _morph.word_is_known(w) and w != "есть" \
                and not any(p.tag.POS in ("NOUN", "NPRO", "PREP", "CONJ", "PRCL", "ADVB") for p in _leituras(w)):
            verbos_k = [p for p in _leituras(w) if p.tag.POS == "VERB" and str(p.tag.mood) != "impr"
                        and (str(p.tag.person) == "3per" or str(p.tag.tense) == "past")]
            # (Москва большой, чем Рио: o problema ali é o comparativo, больше, e não a concordância)
            adjs_k = [] if verbos_k or (prox and (leitura(k + 1, ("NOUN",)) or prox == "чем")) \
                or (k + 1 < n and baixos[k + 1] == "чем") else \
                [p for p in _leituras(w) if p.tag.POS == "ADJF" and str(p.tag.case) == "nomn"]
            suj = _sujeito_substantivo(k) if verbos_k or adjs_k else None
            if suj:
                ini, s, aceitos = suj
                # o sintagma pode ser o objeto de um verbo transitivo: Этот дом построили в прошлом веке ('construíram
                # esta casa', sem sujeito), Эти книги читает каждый студент
                objeto = any("tran" in p.tag for p in verbos_k) and all(
                    any(p.tag.POS in ("NOUN", "ADJF") and _caso_base(p) == "accs" for p in _leituras(baixos[x]))
                    for x in range(ini, s + 1))
                if verbos_k and not objeto:
                    if not any(str(p.tag.number) in {n_ for n_, _ in aceitos} for p in verbos_k):
                        n_, g = sorted(aceitos, key=lambda x: (x[0], x[1] or ""))[0]
                        v = verbos_k[0]
                        gram = {n_} | ({g} if g and n_ == "sing" and str(v.tag.tense) == "past" else set())
                        f = v.inflect(gram)
                        if f:
                            dicas.append(f"'{trecho(ini, k)}': o verbo concorda com o sujeito ({trecho(ini, s)}) em "
                                         f"número → {f.word}")
                elif adjs_k and not any(any(str(p.tag.number) == n_ and (n_ == "plur" or g is None
                                                                          or str(p.tag.gender) == g)
                                            for n_, g in aceitos) for p in adjs_k):
                    formas = []
                    for n_, g in sorted(aceitos, key=lambda x: (x[0], x[1] or "")):
                        f = adjs_k[0].inflect({"nomn", n_} | ({g} if g and n_ == "sing" else set()))
                        if f and f.word not in formas:
                            formas.append(f.word)
                    if formas:
                        dicas.append(f"'{trecho(ini, k)}': o adjetivo concorda com o sujeito ({trecho(ini, s)}) em "
                                     f"gênero e número → {' / '.join(formas)}")

        # sujeito depois do verbo: Сколько стоит эти яблоки? -> стоят; Где лежит мои ключи? -> лежат
        # (só sem sujeito antes do verbo na oração; каждый день e parecidos são tempo, não sujeito)
        if verbo and verbo.tag.POS == "VERB" and lema in _SUJEITO_DEPOIS and str(verbo.tag.person) in ("3per", "None") \
                and prox:
            j, adjs, nomes = sintagma(k + 1)
            antes = range(k - 1, -1, -1)
            sujeito_antes = any(colado(x, k) and (baixos[x] in _PRONOMES or baixos[x] in ("это", "кто", "все") or _tem_caso(
                [p for p in _leituras(baixos[x]) if p.tag.POS == "NOUN"], ("nomn",))) for x in antes)
            if j is not None and not sujeito_antes and not (colado(j, j + 1) and baixos[j + 1] in ("и", "или")) \
                    and nomes[0].normal_form not in _SUBSTANTIVOS_DE_TEMPO \
                    and not (j == k + 1 and leitura(j, ("ADVB",))) \
                    and not any(a is not None and a.normal_form in ("каждый", "весь", "целый") for a in adjs):
                # (Работает дома: дома aqui é 'em casa', não 'casas')
                nominativos = [p for p in _morph.parse(baixos[j]) if p.tag.POS == "NOUN" and _caso_base(p) == "nomn"]
                numeros = {_genero_numero(p) == "plur" for p in nominativos}
                v_plural = str(verbo.tag.number) == "plur"
                if nominativos and numeros == {not v_plural}:
                    gn = _genero_numero(nominativos[0])
                    gram = {"plur"} if gn == "plur" else ({"sing", gn} if str(verbo.tag.tense) == "past" else {"sing"})
                    # (стоит também é o impessoal 'vale a pena', que não tem plural: tenta todas as leituras;
                    # болит/болят 'doer' e болеет/болеют 'estar doente' são dois verbos que o dicionário junta)
                    certo = _BOLIT.get(w) or next((f.word for p in _leituras(w) if p.tag.POS == "VERB"
                                                   and p.normal_form in _SUJEITO_DEPOIS and (f := p.inflect(gram))), None)
                    if certo:
                        dicas.append(f"'{trecho(k, j)}': o sujeito ({trecho(k + 1, j)}) vem depois do verbo, mas o verbo "
                                     f"concorda com ele → {certo} {trecho(k + 1, j)}")

        # 'ter medo / fome / sede' ao pé da letra: у меня есть страх перед собакой, я имею голод -> я боюсь собак,
        # я хочу есть. (Есть страх, что... sem 'у alguém' antes pode estar certo: fica de fora.)
        sens = next((p.normal_form for p in _leituras(w) if p.tag.POS == "NOUN" and p.normal_form in _SENSACOES), None)
        if sens and colado(k - 1, k):
            v_ant = leitura(k - 1, ("VERB", "INFN"))
            ini = pron = None
            if baixos[k - 1] == "есть" and colado(k - 3, k - 1) and baixos[k - 3] == "у":
                ini, pron = k - 3, _NOMINATIVO_DE_GENITIVO.get(baixos[k - 2])
            elif v_ant is not None and v_ant.normal_form == "иметь":
                ini = k - 1
                if colado(k - 2, k - 1) and baixos[k - 2] in _PRONOMES:
                    ini, pron = k - 2, baixos[k - 2]
                elif v_ant.tag.person:
                    pron = _PESSOA_VERBO.get((str(v_ant.tag.person), str(v_ant.tag.number)))
            if ini is not None:
                pt, certo = _SENSACOES[sens]
                certo = certo.format(boyat=_BOYATSYA.get(pron, "бояться"), hotet=_HOTET.get(pron, "хотеть"),
                                     dat=_DATIVO_PRONOME.get(pron, "мне").capitalize())
                # (o 'use' antes do russo evita que a correção automática copie isso como se fosse a frase)
                dicas.append(f"'{trecho(ini, k)}': 'ter {pt}' não se diz com 'ter' (у меня есть / иметь), que soa "
                             f"como tradução palavra por palavra → use {certo}")

        # 'interessar-se por': интересуюсь в музыке / о музыке -> интересуюсь музыкой
        if verbo and lema in _INTERESSE and prox in ("в", "во", "на", "о", "об", "обо", "про", "по") and colado(k, k + 2):
            j, adjs, nomes = sintagma(k + 2)
            # интересуется в основном спортом: o objeto (no instrumental) vem depois da locução
            objeto_depois = j is not None and any(
                _tem_caso([p for p in _leituras(baixos[x]) if p.tag.POS == "NOUN"], ("ablt",))
                for x in range(j + 1, n) if colado(k, x))
            if j is not None and not objeto_depois and not _tem_caso(nomes, ("ablt",)) \
                    and baixos[j] not in ("основном", "общем", "целом", "частности", "принципе"):
                dicas.append(f"'{trecho(k, j)}': {lema} pede o instrumental, sem preposição (interessar-se por quê? "
                             f"чем?) → {tokens[k][0]} {no_caso(k + 2, adjs, nomes, 'ablt')}")

        # preposição + adjetivo + substantivo, os dois no nominativo: в следующая неделя, с моя сестра
        governo = _CASOS_PREPOSICAO.get(w)
        if governo and colado(k, k + 2) and leitura(k + 1, ("ADJF",)) and not leitura(k + 1, ("NOUN", "NPRO")):
            j, adjs, nomes = sintagma(k + 1)
            if j is not None and adjs[0] is not None and (w, baixos[j]) not in _EXPRESSOES_FIXAS:
                todas = [p for p in _morph.parse(baixos[j]) if p.tag.POS == "NOUN" and "Surn" not in p.tag]
                adj_todas = [p for p in _morph.parse(baixos[k + 1]) if p.tag.POS == "ADJF"]
                fora = any(_concordam(a, nm) and _caso_base(nm) not in governo for a in adj_todas for nm in todas)
                if fora and not _tem_caso(todas, governo):
                    if nomes[0].normal_form == "неделя" and w in ("в", "во"):
                        dicas.append(f"'{trecho(k, j)}': com неделя usa-se на + preposicional → на "
                                     f"{no_caso(k + 1, adjs, nomes, 'loct')}")
                    elif w in ("в", "во", "на"):
                        dicas.append(f"'{trecho(k, j)}': depois de {tokens[k][0]} vem o preposicional → {tokens[k][0]} "
                                     f"{no_caso(k + 1, adjs, nomes, 'loct', lugar=True)} (onde?) ou {tokens[k][0]} "
                                     f"{no_caso(k + 1, adjs, nomes, 'accs')} (para onde?)")
                    else:
                        dicas.append(f"'{trecho(k, j)}': depois de {tokens[k][0]} vem o {CASOS[governo[0]]} → "
                                     f"{tokens[k][0]} {no_caso(k + 1, adjs, nomes, governo[0])}")
    return dicas


# Verbos que, sem objeto direto, viram o par com -ся (o português não marca isso): мы встречаем в кафе -> встречаемся
_RECIPROCOS = {"встречать": "встречаться", "встретить": "встретиться", "знакомить": "знакомиться",
               "познакомить": "познакомиться"}  # com sujeito no plural ou com с + alguém
_VOLTAR = {"возвращать": "возвращаться", "вернуть": "вернуться"}  # com para onde / de onde
_CUIDADOS = {"одевать": "одеваться", "одеть": "одеться", "умывать": "умываться", "умыть": "умыться"}  # eu/você
_COM_INSTRUMENTAL = {"занимать": "заниматься", "интересовать": "интересоваться"}  # + instrumental
_COISA_SOZINHA = {"начинать": "начинаться", "начать": "начаться", "заканчивать": "заканчиваться",
                  "закончить": "закончиться", "кончать": "кончаться", "кончить": "кончиться",
                  "открывать": "открываться", "открыть": "открыться", "закрывать": "закрываться",
                  "закрыть": "закрыться", "продолжать": "продолжаться", "продолжить": "продолжиться"}
_SEM_SE = _RECIPROCOS | _VOLTAR | _CUIDADOS | _COM_INSTRUMENTAL | _COISA_SOZINHA
_PERGUNTA_DE_TEMPO = {"когда", "во", "в", "сколько", "котором", "часу", "почему", "а", "и", "завтра", "сегодня",
                      "обычно", "уже"}  # o que pode vir antes do verbo em Когда (завтра) начинается урок?
_AGENTES = {"компания", "фирма", "команда", "группа", "правительство", "банк", "завод", "театр", "школа"}
_OBJETO_PRONOME = {"меня", "тебя", "его", "ее", "нас", "вас", "их", "себя", "кого", "друг"}
_OBJETO_DEPOIS = {"что", "это", "все", "то", "этого", "ничего", "что-то", "что-нибудь"}
_ADVERBIOS_DE_ESTADO = {"хорошо", "плохо", "лучше", "хуже", "отлично", "нормально", "ужасно", "прекрасно", "странно"}
_PARA_ONDE = {"домой", "сюда", "туда", "назад", "обратно", "оттуда", "отсюда"}
_ORACAO = re.compile(r"[,;:—–.!?…()\n]+|\s(?:и|а|но|или)\s", re.I)


def _com_se(forma: str) -> str:
    return forma + ("сь" if forma[-1:].lower() in "аеёиоуыэюя" else "ся")


def _suspeitas_de_reflexivo(texto: str) -> list[str]:
    """Verbo sem -ся onde o russo pede -ся (ou себя): Мы встречаем в кафе → встречаемся; Урок начинает в 9 →
    начинается; Мы занимаем спортом → занимаемся; Как ты чувствуешь? → чувствуешь себя. E o 'querer que' do
    português: Я хочу, что ты пришёл → хочу, чтобы."""
    dicas = []
    for m in re.finditer(r"(?<![\w-])(хоч\w*|хот\w+)\s*,?\s+что\s+([А-Яа-яЁё]+)", texto, re.I):
        verbo = next((p for p in _leituras(m.group(1).lower()) if p.tag.POS == "VERB"), None)
        if verbo and verbo.normal_form == "хотеть":
            resto = "" if m.group(2).lower() == "бы" else " " + m.group(2)  # "что бы" separado também é erro
            dicas.append(f"'{m.group(0)}': 'querer que' (outra pessoa faz a ação) é хотеть, чтобы + passado → "
                         f"{m.group(1)}, чтобы{resto}")
    # pergunta com a coisa depois do verbo: Когда начинает урок? → начинается. Sem ninguém antes do verbo, урок
    # é o sujeito, e não o objeto. (Só em pergunta: numa afirmação o sujeito pode ter ficado na frase anterior.)
    for m in re.finditer(r"[^.!?…\n]*\?", texto):
        palavras = PALAVRA_RU.findall(m.group(0))
        baixos = [w.lower().replace("ё", "е") for w in palavras]
        for k, w in enumerate(baixos):
            verbo = next((p for p in _leituras(w) if p.tag.POS == "VERB" and p.normal_form in _COISA_SOZINHA), None)
            antes = set(baixos[:k])
            if not verbo or str(verbo.tag.person) not in ("3per", "None") or not antes <= _PERGUNTA_DE_TEMPO \
                    or not antes & {"когда", "сколько", "котором", "почему"}:
                continue
            j = k + 1
            while j < len(baixos) - 1 and _leituras(baixos[j])[0].tag.POS == "ADJF":
                j += 1
            coisa = j < len(baixos) and baixos[j] not in _AGENTES and any(
                p.tag.POS == "NOUN" and str(p.tag.case) == "nomn" and str(p.tag.animacy) == "inan"
                for p in _leituras(baixos[j]))
            if coisa and all(any(p.tag.POS == "ADVB" for p in _leituras(x)) for x in baixos[j + 1:]):
                dicas.append(f"'{palavras[k]} {palavras[j]}': aqui {palavras[j]} é o sujeito (a coisa começa, termina "
                             f"ou abre sozinha), então o verbo vai com -ся ({_COISA_SOZINHA[verbo.normal_form]}) → "
                             f"{_com_se(palavras[k])} {palavras[j]}")
    for oracao in _ORACAO.split(texto):
        palavras = PALAVRA_RU.findall(oracao)
        baixos = [w.lower().replace("ё", "е") for w in palavras]
        if len(baixos) < 2:
            continue
        leituras = [_leituras(w) for w in baixos]

        def depois_de_prep(j):  # с мамой, в большом городе: não é objeto direto
            return (j > 0 and baixos[j - 1] in _CASOS_PREPOSICAO) or (
                j > 1 and baixos[j - 2] in _CASOS_PREPOSICAO and any(p.tag.POS == "ADJF" for p in leituras[j - 1]))

        def eh_objeto(j, k):
            x, ls = baixos[j], leituras[j]
            if j == k or depois_de_prep(j):
                return False
            if x in _OBJETO_PRONOME:
                return True
            return j > k and (x in _OBJETO_DEPOIS or x in _CINCO_EM_DIANTE or x.isdigit()
                              or any(p.tag.POS in ("INFN", "NUMR") for p in ls[:1])
                              or any(p.tag.POS in ("NOUN", "NPRO") and _caso_base(p) == "accs" for p in ls))

        for k, w in enumerate(baixos):
            verbo = next((p for p in leituras[k] if p.tag.POS == "VERB"), None)
            if not verbo or w.endswith(("ся", "сь")) or any(eh_objeto(j, k) for j in range(len(baixos))):
                continue
            lema, forma = verbo.normal_form, _com_se(palavras[k])
            numero, pessoa = str(verbo.tag.number or ""), str(verbo.tag.person or "")
            depois = range(k + 1, len(baixos))
            if lema in ("чувствовать", "почувствовать"):
                if "как" in baixos[:k] or any(x in _ADVERBIOS_DE_ESTADO for x in baixos):
                    dicas.append(f"'{palavras[k]}': para dizer como alguém se sente, use чувствовать себя → "
                                 f"{palavras[k]} себя")
                continue
            if lema not in _SEM_SE:
                continue
            certo = _SEM_SE[lema]
            if lema in _RECIPROCOS:
                ok = numero == "plur" or any(baixos[j] in ("с", "со") for j in depois)
            elif lema in _VOLTAR:
                ok = any(baixos[j] in _PARA_ONDE for j in depois) or any(
                    baixos[j] in ("в", "во", "на", "из", "к", "ко", "от") and j + 1 < len(baixos)
                    and baixos[j + 1] not in _SUBSTANTIVOS_DE_TEMPO and not _eh_numeral(baixos[j + 1])
                    and not baixos[j + 1].isdigit() for j in depois)
            elif lema in _CUIDADOS:
                ok = pessoa in ("1per", "2per") or any(x in ("я", "ты", "мы", "вы") for x in baixos[:k])
            elif lema in _COM_INSTRUMENTAL:
                ok = any(not depois_de_prep(j) and any(p.tag.POS == "NOUN" and str(p.tag.case) == "ablt"
                                                       for p in leituras[j]) for j in depois)
            else:  # _COISA_SOZINHA: a coisa começa/termina/abre sozinha (урок начинается), sem agente
                # (Магазин закрыли: verbo no plural e a coisa no singular = 'fecharam a loja', está certo)
                ok = pessoa in ("3per", "") and any(
                    not depois_de_prep(j) and baixos[j] not in _AGENTES and leituras[j]
                    and leituras[j][0].tag.POS == "NOUN" and any(  # урок: 1ª leitura acusativo, igual ao nominativo
                        p.tag.POS == "NOUN" and str(p.tag.case) == "nomn" and str(p.tag.animacy) == "inan"
                        and str(p.tag.number) == numero for p in leituras[j]) for j in range(k))
            if ok:
                dicas.append(f"'{palavras[k]}': sem objeto direto (quem? o quê?), o verbo certo aqui é o com -ся "
                             f"({certo}) → {forma}")
    return dicas


_VERBOS_DE_FASE = {"начать", "начинать", "стать", "закончить", "заканчивать", "кончить", "кончать", "продолжать",
                   "продолжить", "перестать", "переставать", "бросить", "бросать", "устать", "уставать",
                   "привыкнуть", "привыкать", "отвыкнуть", "надоесть", "надоедать"}
_BUDU = {"буду": ("1per", "sing"), "будешь": ("2per", "sing"), "будет": ("3per", "sing"),
         "будем": ("1per", "plur"), "будете": ("2per", "plur"), "будут": ("3per", "plur")}
_MARCAS_HABITO = ("каждый день", "каждое утро", "каждый вечер", "каждую неделю", "каждый год", "всегда",
                  "часто", "обычно", "иногда", "никогда", "по утрам", "по вечерам", "редко")
_NA_FIXO = {"работа", "улица", "почта", "вокзал", "концерт", "урок", "завод", "рынок", "станция", "остановка",
            "площадь", "стадион", "экзамен", "лекция", "юг", "север", "восток", "запад", "этаж", "пляж",
            "стул", "диван", "скамейка", "табуретка", "лавка", "балкон"}  # сидеть на стуле / на диване
_MOVIMENTO = {"идти", "ходить", "ехать", "ездить", "пойти", "поехать", "бежать", "лететь", "летать",
              "приходить", "прийти", "уходить", "уйти", "приезжать", "приехать", "войти", "входить", "зайти",
              "заходить", "въехать", "въезжать", "заехать", "заезжать", "уехать", "уезжать", "прилететь",
              "прилетать", "улететь", "улетать", "побежать", "полететь"}
# outros verbos de movimento com prefixo: aceitam direção, mas в/на + preposicional também pode estar certo
# (вышел на станции = desceu na estação, прошли в парке 5 км): só servem para calar a regra de "onde? parado"
_MOVIMENTO_PREFIXADOS = {"выйти", "выходить", "пройти", "проходить", "перейти", "переходить", "подойти",
                         "подходить", "отойти", "отходить", "выехать", "выезжать", "переехать", "переезжать",
                         "подъехать", "подъезжать", "доехать", "доезжать", "дойти", "доходить", "вылететь",
                         "вылетать", "привезти", "привозить", "отвезти", "отвозить", "отнести", "относить",
                         "отвести", "отводить", "привести", "приводить", "вернуться", "возвращаться", "вбежать",
                         "убежать", "прибежать"}
_LUGARES_DE_MOVIMENTO = {"небо", "воздух", "космос"}  # птицы летают в небе: onde o movimento acontece
_DIRECIONAIS = {"идти", "ехать", "пойти", "поехать", "бежать", "лететь", "прийти", "приехать", "уйти", "уехать"}
_EXPRESSOES_FIXAS = {("в", "гости"), ("в", "люди")}  # идти в гости: acusativo antigo, igual ao nominativo
# preposições compostas (в течение = durante): o substantivo delas não é lugar
_PREPOSICOES_COMPOSTAS = {("в", "течение"), ("в", "продолжение"), ("в", "честь"), ("в", "адрес"), ("в", "пользу"),
                          ("в", "ответ"), ("в", "обмен"), ("в", "знак"), ("в", "память"), ("на", "случай")}
# lugares que pedem в (e não на): Я иду на магазин -> в магазин
_EM_FIXO = {"магазин", "школа", "университет", "банк", "ресторан", "кафе", "театр", "кинотеатр", "музей",
            "библиотека", "больница", "офис", "бассейн", "аптека", "поликлиника", "институт", "церковь", "супермаркет",
            "кино", "колледж", "гостиница", "отель", "зоопарк", "цирк", "спортзал"}
_SUJEITOS_SEM_MOVIMENTO = {"снег", "дождь", "град", "фильм", "урок", "спектакль", "концерт", "лекция", "время",
                           "разговор", "речь", "игра", "матч", "война", "передача", "программа", "сериал", "занятие"}
_TRANSPORTE = {"поезд", "автобус", "машина", "метро", "такси", "самолёт", "самолет", "велосипед", "трамвай",
               "троллейбус", "электричка", "корабль", "мотоцикл", "лодка", "лифт", "теплоход", "маршрутка",
               "самокат", "лошадь", "катер"}
# Formas que iniciantes inventam e que o dicionário lê de outro jeito (пию = dativo do nome Пий) ou não conhece.
_FORMAS_ERRADAS = {"хотю": "хочу", "хочем": "хотим", "хочете": "хотите", "хочут": "хотят", "можу": "могу",
                   "можим": "можем", "можите": "можете", "могет": "может", "пию": "пью", "пиешь": "пьёшь",
                   "пиет": "пьёт", "пием": "пьём", "пиете": "пьёте", "пиют": "пьют", "ложить": "класть",
                   "ложу": "кладу", "ихний": "их", "ихние": "их", "ехай": "поезжай"}
_NOMINATIVO_PRONOME = {"меня": "я", "тебя": "ты", "его": "он", "ее": "она", "нас": "мы", "вас": "вы", "их": "они"}
# Predicativos com a pessoa no dativo: мне нужно, тебе холодно
_PREDICATIVOS_DATIVO = {"нужно", "надо", "можно", "нельзя", "пора", "жаль", "лень"}
_ESTADOS_DATIVO = {"холодно", "жарко", "тепло", "скучно", "грустно", "весело", "интересно", "трудно", "легко",
                   "страшно", "стыдно", "больно", "приятно", "жалко", "обидно", "одиноко", "тяжело", "сложно"}
# Substantivos de tempo: работаю неделю, в субботу (acusativo de tempo, não é erro)
_SUBSTANTIVOS_DE_TEMPO = {"понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье",
                          "выходные", "день", "ночь", "неделя", "год", "месяц", "час", "минута", "секунда",
                          "время", "утро", "вечер", "раз", "момент"}
# Verbos de posição (onde? parado): лежит на столе, живу в Москве
_ESTATICOS = {"лежать", "стоять", "сидеть", "висеть", "жить", "находиться", "спать"}
# Verbos com direção (para onde?): se aparecem na frase, в/на + acusativo pode estar certo
_COM_DIRECAO = _MOVIMENTO | _MOVIMENTO_PREFIXADOS | {"класть", "положить", "ставить", "поставить", "вешать", "повесить", "сесть",
                             "садиться", "лечь", "ложиться", "встать", "вставать", "смотреть", "посмотреть",
                             "надеяться", "отвечать", "ответить", "опаздывать", "опоздать", "поступать",
                             "поступить", "попасть", "приносить", "принести", "отправить", "отправлять"}
_MASCULINOS_PESSOA = {"брат", "папа", "отец", "сын", "дедушка", "дед", "дядя", "муж", "мальчик", "мужчина",
                      "парень", "юноша"}
# Masculinos com o "segundo locativo" em -у depois de в/на: в лесу, на полу, в шкафу
_LOCATIVO_U = {"лес", "сад", "шкаф", "пол", "аэропорт", "угол", "мост", "берег", "снег", "порт", "крым", "бок",
               "нос", "рот", "дым", "ряд", "край", "глаз"}
_MARCAS_DURACAO = ("весь день", "весь вечер", "всю ночь", "все утро", "целый день", "целый вечер", "целую ночь",
                   "весь год", "всю неделю", "целый час", "долго")


def _locativo(leituras: list) -> str:
    """Forma de 'onde?' depois de в/на: в лесу, на полу (2º locativo) ou o preposicional comum (на столе)."""
    base = leituras[0]
    if base.normal_form in _LOCATIVO_U:
        forma = next((f.word for f in base.lexeme if "loc2" in f.tag and str(f.tag.number) == "sing"), None)
        if forma:
            return forma.capitalize() if "Geox" in base.tag else forma
    return _forma_caso(leituras, "loct")


@lru_cache(maxsize=1)
def _pares_aspecto() -> dict:
    """perfectivo -> imperfectivo: os pares do vocabulário do curso e outros comuns no A1-A2."""
    import json
    from pathlib import Path
    arq = Path(__file__).resolve().parent.parent / "dados" / "vocabulario.json"
    pares = dict(_PARES_ASPECTO_COMUNS)
    pares.update({perf: imp for imp, perf in json.loads(arq.read_text(encoding="utf-8"))["pares_aspectuais"]})
    return pares


_PARES_ASPECTO_COMUNS = {  # perfectivo -> imperfectivo
    "прийти": "приходить", "уйти": "уходить", "приехать": "приезжать", "уехать": "уезжать", "войти": "входить",
    "выйти": "выходить", "встать": "вставать", "подождать": "ждать", "купить": "покупать", "дать": "давать",
    "взять": "брать", "открыть": "открывать", "закрыть": "закрывать", "начать": "начинать",
    "закончить": "заканчивать", "понять": "понимать", "забыть": "забывать", "вспомнить": "вспоминать",
    "помочь": "помогать", "позвонить": "звонить", "спросить": "спрашивать", "ответить": "отвечать",
    "решить": "решать", "выучить": "учить", "сесть": "садиться", "лечь": "ложиться", "одеться": "одеваться",
    "проснуться": "просыпаться", "вернуться": "возвращаться", "показать": "показывать",
    "рассказать": "рассказывать", "объяснить": "объяснять", "получить": "получать", "отправить": "отправлять",
    "найти": "находить", "потерять": "терять", "приготовить": "готовить", "съесть": "есть", "поесть": "есть",
    "выпить": "пить", "посмотреть": "смотреть", "услышать": "слышать", "опоздать": "опаздывать",
    "встретить": "встречать", "познакомиться": "знакомиться", "поговорить": "говорить", "подумать": "думать",
    "погулять": "гулять", "поиграть": "играть", "научиться": "учиться", "перевести": "переводить",
    "принести": "приносить", "привезти": "привозить", "построить": "строить", "заплатить": "платить",
    "отдохнуть": "отдыхать", "устать": "уставать", "стать": "становиться", "перестать": "переставать",
    "остаться": "оставаться", "нарисовать": "рисовать", "спеть": "петь", "выбрать": "выбирать",
    "продать": "продавать", "надеть": "надевать", "снять": "снимать", "положить": "класть",
    "поставить": "ставить", "повесить": "вешать", "увидеть": "видеть", "сказать": "говорить",
    "сделать": "делать", "прочитать": "читать", "написать": "писать", "убрать": "убирать",
    "помыть": "мыть", "вымыть": "мыть", "позавтракать": "завтракать", "пообедать": "обедать",
    "поужинать": "ужинать", "умыться": "умываться", "сдать": "сдавать", "изучить": "изучать"}


def _imperfectivo(p, presente: bool = False) -> str | None:
    """A forma imperfectiva equivalente a um verbo perfectivo conjugado: прочитал -> читал, сделаю -> делаю
    (presente=True) ou буду делать (futuro)."""
    imp = _pares_aspecto().get(p.normal_form)
    base = next((x for x in _morph.parse(imp) if x.tag.POS == "INFN"), None) if imp else None
    if not base:
        return None
    if str(p.tag.tense) == "past":
        gram = {"VERB", "past", str(p.tag.number)} | ({str(p.tag.gender)} if str(p.tag.number) == "sing" else set())
        return _forma(base, gram)
    pessoa, numero = str(p.tag.person), str(p.tag.number)
    if presente:
        return _forma(base, {"VERB", "pres", pessoa, numero, "indc"})
    budu = next((b for b, pn in _BUDU.items() if pn == (pessoa, numero)), None)
    return f"{budu} {imp}" if budu else None


def _forma_padrao(parse) -> str | None:
    """Para uma forma marcada como não padrão no dicionário (хочем), a forma correta do mesmo lexema."""
    alvo = set(parse.tag.grammemes) - {"Erro", "Dist", "Infr"}
    for f in parse.lexeme:
        g = set(f.tag.grammemes)
        if not g & {"Erro", "Dist"} and alvo <= g:
            return f.word
    return None


def _suspeitas_de_sentido(texto: str) -> list[str]:
    """Erros que dependem da frase toda: в/на fixos, direção, hábito × agora, formas não padrão..."""
    baixo = texto.lower().replace("ё", "е")
    dicas = []
    palavras = PALAVRA_RU.findall(texto)
    leituras = {w.lower(): _leituras(w) for w in palavras}
    # leitura principal de cada palavra; logo depois do pronome sujeito vale a de verbo (não imperativo:
    # я весь вечер ≠ весить): Я еду = ехать (não еда, "comida")
    principal = {w: ls[0] for w, ls in leituras.items()}
    for anterior, w in zip(palavras, palavras[1:]):
        if anterior.lower() in _PRONOME_SUJEITO:
            verbo = next((p for p in leituras[w.lower()] if p.tag.POS == "VERB" and str(p.tag.mood) != "impr"), None)
            if verbo:
                principal[w.lower()] = verbo
    lemas_verbo = {p.normal_form: w for w, p in principal.items() if p.tag.POS in ("VERB", "INFN")}
    # идёт снег, фильм идёт, идёт новый фильм: aí идти não é movimento de ninguém (chove, o filme está passando).
    # Só sai da lista se TODAS as formas de идти da frase forem assim (Снег идёт, а я иду в школу).
    sem_movimento = set()
    for k, w in enumerate(palavras):
        vizinhos = palavras[max(0, k - 1):k] + palavras[k + 1:k + 2]
        if k + 2 < len(palavras) and leituras[palavras[k + 1].lower()][0].tag.POS == "ADJF":
            vizinhos.append(palavras[k + 2])
        if any(leituras[v.lower()][0].normal_form in _SUJEITOS_SEM_MOVIMENTO for v in vizinhos):
            sem_movimento.add(w.lower())
    for lema in ("идти", "пойти"):
        formas = {w for w, p in principal.items() if p.normal_form == lema and p.tag.POS == "VERB"}
        if formas and formas <= sem_movimento:
            lemas_verbo.pop(lema, None)

    for w in palavras:
        certo = _FORMAS_ERRADAS.get(w.lower().replace("ё", "е"))
        if not certo:
            topo = _morph.parse(w.lower())[0]
            if {"Erro", "Dist"} & set(topo.tag.grammemes):
                certo = _forma_padrao(topo)
        if certo:
            dicas.append(f"'{w}' não é a forma padrão do russo → {certo}")

    if re.search(r"(?<!\w)где(?!\w)", baixo) and set(lemas_verbo) & _DIRECIONAIS:
        dicas.append("'где': com verbo de movimento a pergunta é para onde → куда (где = onde, parado)")

    for m in re.finditer(r"(?<!\w)(более|менее)\s+([а-яе]+)", baixo):
        if _leituras(m.group(2))[0].tag.POS == "COMP":
            dicas.append(f"'{m.group(0)}': {m.group(2)} já é comparativo, não se usa {m.group(1)} junto → só {m.group(2)}")

    if not lemas_verbo:  # comparação sem verbo: Он старше, чем я
        for m in re.finditer(r"([а-яе]+),?\s+чем\s+(меня|тебя|его|ее|нас|вас|их)(?!\w)(?:\s+([а-яе]+))?", baixo):
            # (красивее, чем её сестра: aí её é possessivo, 'a irmã dela')
            if m.group(3) and m.group(2) in ("его", "ее", "их") \
                    and any(p.tag.POS in ("NOUN", "ADJF") for p in _leituras(m.group(3))):
                continue
            if any(p.tag.POS == "COMP" for p in _leituras(m.group(1))):
                nom = _NOMINATIVO_PRONOME[m.group(2)]
                dicas.append(f"'чем {m.group(2)}': depois de чем vem o nominativo → чем {nom} "
                             f"(ou, sem чем, o genitivo: {m.group(1)} {m.group(2)})")

    for m in re.finditer(r"(?<!\w)(во|в)\s+([а-яе]+)", baixo):
        nomes = [p for p in _leituras(m.group(2)) if p.tag.POS == "NOUN"]
        fixos = {p.normal_form for p in nomes} & _NA_FIXO
        if fixos:
            dicas.append(f"'{m.group(0)}': com {fixos.pop()} usa-se на, não в → на {m.group(2)}")

    # o contrário: на + lugar que pede в, com verbo de movimento ou de posição (Я иду на магазин -> в магазин).
    # Com работать, на + acusativo é 'para quem' (работает на банк = trabalha para o banco): aí só o preposicional.
    movimento = set(lemas_verbo) & _MOVIMENTO
    posicao = set(lemas_verbo) & (_ESTATICOS | {"быть", "работать", "учиться"})
    if movimento or posicao:
        for m in re.finditer(r"(?<!\w)на\s+([а-яе]+)", baixo):
            nomes = [p for p in _leituras(m.group(1)) if p.tag.POS == "NOUN"]
            fixos = {p.normal_form for p in nomes} & _EM_FIXO
            if fixos and (movimento or _tem_caso(nomes, ("loct",))):
                dicas.append(f"'{m.group(0)}': com {fixos.pop()} usa-se в, não на → в {m.group(1)}")

    if set(lemas_verbo) & _MOVIMENTO:
        for m in re.finditer(r"(?<!\w)(во|в|на)\s+([а-яе]+)(?:\s+([а-яе]+))?", baixo):
            adj, alvo = None, m.group(2)
            if m.group(3) and _leituras(m.group(2))[0].tag.POS == "ADJF":  # в большом городе
                adj, alvo = _leituras(m.group(2))[0], m.group(3)
            nomes = [p for p in _leituras(alvo) if p.tag.POS == "NOUN"]
            lemas_n = {p.normal_form for p in nomes}
            if lemas_n & (_TRANSPORTE | _SUBSTANTIVOS_DE_TEMPO | _LUGARES_DE_MOVIMENTO) or any("Fixd" in p.tag for p in nomes):
                continue  # на поезде (meio de transporte), в прошлом году (tempo), метро (não declina)
            if nomes and _tem_caso(nomes, ("loct",)) and not _tem_caso(nomes, ("accs",)):
                prep = "на" if lemas_n & _NA_FIXO else m.group(1)
                certo = _forma_caso(nomes, "accs")
                if adj:
                    n = nomes[0]
                    gram = {"accs", str(n.tag.number or "sing")}
                    if str(n.tag.number) != "plur" and n.tag.gender:
                        gram.add(str(n.tag.gender))
                    if str(n.tag.gender) == "masc" or str(n.tag.number) == "plur":
                        gram.add("anim" if str(n.tag.animacy) == "anim" else "inan")
                    certo = f"{_forma(adj, gram)} {certo}"
                trecho = m.group(0) if adj else f"{m.group(1)} {m.group(2)}"
                dicas.append(f"'{trecho}': com verbo de movimento a direção (para onde?) vai para o acusativo → "
                             f"{prep} {certo}")

    # verbo de posição + в/на + acusativo: Книга лежит на стол -> на столе
    # (todas as leituras: стоит é стоить ou стоять)
    estaticos = {p.normal_form for ls in leituras.values() for p in ls if p.tag.POS in ("VERB", "INFN")} & _ESTATICOS
    # быть também é "onde?" quando é o único verbo da frase (Вчера я была в парк); com outro verbo, não
    # (буду играть в футбол, был влюблён в неё)
    verbais = [ls[0] for ls in leituras.values() if ls[0].tag.POS in ("VERB", "INFN", "PRTF", "PRTS", "ADJS", "GRND")]
    if verbais and all(p.normal_form == "быть" for p in verbais):
        estaticos.add("быть")
    if estaticos and not set(lemas_verbo) & _COM_DIRECAO:
        for k, prep in enumerate(palavras[:-1]):
            if prep.lower() not in ("в", "во", "на"):
                continue
            j, adj = k + 1, None
            if _leituras(palavras[j].lower())[0].tag.POS == "ADJF" and j + 1 < len(palavras):
                adj, j = _leituras(palavras[j].lower())[0], j + 1  # в большой город
            nome = palavras[j].lower()
            nomes = [p for p in _leituras(nome) if p.tag.POS == "NOUN"]
            if nomes and _morph.word_is_known(nome) and _tem_caso(nomes, ("accs",)) \
                    and not _tem_caso(nomes, ("loct",)) and not {p.normal_form for p in nomes} & _SUBSTANTIVOS_DE_TEMPO \
                    and (prep.lower(), nome.replace("ё", "е")) not in _PREPOSICOES_COMPOSTAS:
                n = nomes[0]
                forma_adj = ""
                if adj:
                    gram = {"loct", str(n.tag.number)} | ({str(n.tag.gender)} if str(n.tag.number) == "sing" else set())
                    forma_adj = _forma(adj, gram) + " "
                trecho = " ".join(palavras[k:j + 1])
                dicas.append(f"'{trecho}': com {sorted(estaticos)[0]} (onde? parado) o lugar vai para o "
                             f"preposicional → {prep} {forma_adj}{_locativo(nomes)}")

    # sujeito pronome e nenhum verbo, mas uma palavra a uma letra de um verbo que concorda com ele:
    # Я хорошо говору по-русски (говору existe: dativo de говор, 'sotaque') -> говорю
    sujeitos = [w.lower() for w in palavras if w.lower() in _PRONOME_SUJEITO]
    if sujeitos and not any(p.tag.POS in ("VERB", "INFN", "PRED", "ADJS", "PRTS")
                            for ls in leituras.values() for p in ls[:1]):
        pessoa, numero, _ = _PRONOME_SUJEITO[sujeitos[0]]
        # só perto do pronome, na mesma oração (em «Я весь день дома, сегодня день отдыха», отдыха é 'de descanso')
        perto = set()
        for oracao in _ORACAO.split(texto):
            ws = [w.lower() for w in PALAVRA_RU.findall(oracao)]
            for k, w in enumerate(ws):
                if w == sujeitos[0]:
                    perto.update(ws[k + 1:k + 4])
        for w in leituras:
            if len(w) < 4 or w in _PRONOMES or w not in perto:
                continue
            vizinhos = sorted(f for f in _formas_do_vocabulario()
                              if abs(len(f) - len(w)) <= 1 and _distancia(w, f) == 1
                              and any(p.tag.POS == "VERB" and str(p.tag.person) == pessoa
                                      and str(p.tag.number) == numero for p in _morph.parse(f)))
            if vizinhos:
                dicas.append(f"'{w}': a frase não tem verbo; você quis dizer {' ou '.join(vizinhos[:2])}? → {vizinhos[0]}")

    def negado(w):  # никогда не забуду: com negação o perfectivo é normal
        return re.search(rf"(?<!\w)не\s+{re.escape(w.replace('ё', 'е'))}(?!\w)", baixo) is not None

    def com_marca(w, marcas):
        """'Сейчас я хожу' em vez de só 'хожу': a mesma palavra pode aparecer em outra frase."""
        mv = re.search(rf"(?<!\w){re.escape(w)}(?!\w)", texto, re.IGNORECASE)
        mm = next((x for marca in marcas
                   if (x := re.search(rf"(?<!\w){marca.replace('е', '[её]')}(?!\w)", texto, re.IGNORECASE))), None)
        if not mv or not mm:
            return w
        trecho = texto[min(mv.start(), mm.start()):max(mv.end(), mm.end())]
        return trecho if len(PALAVRA_RU.findall(trecho)) <= 6 else w

    def mesma_oracao(w, marcas):
        """A marca (всегда...) e o verbo estão na mesma oração: sem vírgula, а ou но entre eles."""
        mv = re.search(rf"(?<!\w){re.escape(w)}(?!\w)", texto, re.IGNORECASE)
        for marca in marcas:
            mm = re.search(rf"(?<!\w){marca.replace('е', '[её]')}(?!\w)", texto, re.IGNORECASE)
            if mv and mm:
                meio = texto[min(mv.end(), mm.end()):max(mv.start(), mm.start())]
                if not re.search(r"[,;:—–]|(?<!\w)(а|но)(?!\w)", meio):
                    return True
        return False

    if any(re.search(rf"(?<!\w){marca}(?!\w)", baixo) for marca in _MARCAS_HABITO):
        for w, p in principal.items():
            if p.tag.POS == "VERB" and str(p.tag.aspect) == "perf" and str(p.tag.tense) == "futr" and not negado(w):
                imp = _imperfectivo(p, presente=True)
                dicas.append(f"'{com_marca(w, _MARCAS_HABITO)}': hábito/repetição (каждый день, часто...) pede verbo "
                             f"imperfectivo; {w} é perfectivo (e significa futuro)" + (f" → {imp}" if imp else ""))
            # no passado também: Он всегда опоздал -> опаздывал. Só na mesma oração da marca e sem бы
            # (Как всегда, он опоздал = uma vez só, "como sempre")
            elif p.tag.POS == "VERB" and str(p.tag.aspect) == "perf" and str(p.tag.tense) == "past" \
                    and not negado(w) and mesma_oracao(w, _MARCAS_HABITO) \
                    and not re.search(r"(?<!\w)бы(?!\w)|(?<!\w)как\s+всегда(?!\w)", baixo):
                imp = _imperfectivo(p)
                dicas.append(f"'{com_marca(w, _MARCAS_HABITO)}': hábito/repetição (всегда, часто, каждый день...) pede "
                             f"verbo imperfectivo; {w} é perfectivo (uma vez só)" + (f" → {imp}" if imp else ""))
            # (Как ты обычно одеваешься, когда идёт снег: идёт снег não é movimento, e está em outra oração)
            if p.tag.POS == "VERB" and p.normal_form in ("идти", "ехать") and str(p.tag.tense) == "pres" \
                    and w not in sem_movimento and mesma_oracao(w, _MARCAS_HABITO):
                certo = "хожу/ходишь..." if p.normal_form == "идти" else "езжу/ездишь..."
                dicas.append(f"'{com_marca(w, _MARCAS_HABITO)}': para hábito usa-se "
                             f"{'ходить' if p.normal_form == 'идти' else 'ездить'} ({certo}), não {p.normal_form}")

    # duração + perfectivo: Я весь вечер прочитал книгу -> читал. Só com sujeito pronome e um verbo só
    # (Весь день прошёл быстро: aí весь день é o sujeito).
    finitos = [(w, p) for w, p in principal.items() if p.tag.POS == "VERB"]
    if len(finitos) == 1 and any(w.lower() in _PRONOMES for w in palavras) \
            and any(re.search(rf"(?<!\w){marca}(?!\w)", baixo) for marca in _MARCAS_DURACAO):
        w, p = finitos[0]
        if str(p.tag.aspect) == "perf" and str(p.tag.tense) in ("past", "futr") and not negado(w):
            imp = _imperfectivo(p)
            dicas.append(f"'{com_marca(w, _MARCAS_DURACAO)}': duração (весь вечер, долго...) pede verbo imperfectivo; "
                         f"{w} é perfectivo (ação concluída)" + (f" → {imp}" if imp else ""))

    if re.search(r"(?<!\w)(сейчас|прямо сейчас)(?!\w)", baixo):
        for w, p in principal.items():
            if p.tag.POS == "VERB" and p.normal_form in ("ходить", "ездить") and str(p.tag.tense) == "pres":
                dicas.append(f"'{com_marca(w, ('прямо сейчас', 'сейчас'))}': agora, a caminho, usa-se "
                             f"{'идти (иду...)' if p.normal_form == 'ходить' else 'ехать (еду...)'}, não {p.normal_form}")
    return dicas


_DIAS = {"понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье"}
_PREP_GENITIVO = {"у", "из", "без", "для", "от", "до", "после", "около", "возле", "из-за"}
_PREP_INSTRUMENTAL = {"с", "со", "над", "под", "перед", "между", "за"}
_PALAVRAS_INTERROGATIVAS = {"кто", "что", "где", "куда", "откуда", "когда", "почему", "зачем", "как", "какой",
                            "какая", "какое", "какие", "сколько", "чей", "чья", "чьё", "чьи"}


def topicos_da_frase(texto: str) -> list[str]:
    """Os tópicos de gramática que uma frase russa usa, pela análise do dicionário, na ordem em que aparecem.

    Serve para achar o material certo num pedido de tradução: 'o livro está na mesa' → Книга лежит на
    столе → preposicional (o texto em português sozinho não diz isso).
    """
    tokens = [w.lower() for w in PALAVRA_RU.findall(texto)]
    leituras = [_leituras(w) for w in tokens]
    achados: list[str] = []

    def add(*ids):
        for t in ids:
            if t not in achados:
                achados.append(t)

    # todas as leituras: еду é 'comida' (еда) ou 'vou' (ехать)
    def eh_movimento(ls):
        return any(x.normal_form in _MOVIMENTO and x.tag.POS in ("VERB", "INFN") for x in ls)

    movimento = any(eh_movimento(ls) for ls in leituras)
    depois_de_preposicao = set()
    for i, (w, ls) in enumerate(zip(tokens, leituras)):
        p = ls[0]
        if w in _NI_PALAVRAS:  # никогда не, никто не: dupla negação
            add("negacao")
        if p.tag.POS == "PREP" and i + 1 < len(tokens):
            j = i + 1  # pula um adjetivo/possessivo: в моём доме
            if leituras[j][0].tag.POS == "ADJF" and j + 1 < len(tokens):
                j += 1
            depois_de_preposicao.add(j)
            nomes = [x for x in leituras[j] if x.tag.POS in ("NOUN", "NPRO")]
            casos = {str(x.tag.case) for x in nomes}
            if w in ("в", "во", "на") and nomes:
                if nomes[0].normal_form in _DIAS:
                    add("tempo")
                elif movimento and "accs" in casos:
                    add("movimento", "acusativo")
                elif casos & {"loct", "loc2"}:
                    add("preposicional")
                elif "accs" in casos:
                    add("acusativo")
            elif w in ("о", "об", "обо"):
                add("preposicional")
            elif w in _PREP_GENITIVO:
                add("genitivo")
            elif w in _PREP_INSTRUMENTAL and "ablt" in casos:
                add("instrumental")
            elif w in ("к", "ко") or (w == "по" and "datv" in casos):
                add("dativo")
            continue
        if w == "нет" and i + 1 < len(tokens):
            add("genitivo")
        elif w in ("мне", "тебе", "ему", "ей", "нам", "вам", "им") and i not in depois_de_preposicao:
            add("dativo")
        elif w == "зовут":
            add("cumprimentos")
        elif w in _BUDU:
            add("futuro")
        if any(x.normal_form == "который" for x in ls):
            add("pronomes")  # Это книга, которую я читаю
        if w in _NUZHNO:
            add("dativo")  # (мне) нужна книга
        if any(x.normal_form in _PEDEM_GENITIVO and x.tag.POS in ("VERB", "INFN") for x in ls):
            add("genitivo")  # боюсь собак
        if w in ("согласен", "согласна", "согласны") or any(x.normal_form in _INTERESSE for x in ls):
            add("instrumental")  # согласен с тобой, интересуюсь музыкой
        if p.tag.POS == "NOUN" and i not in depois_de_preposicao:
            if p.normal_form in _DIAS:
                add("tempo")
            elif all(str(x.tag.case) == "ablt" for x in ls if x.tag.POS == "NOUN"):
                add("instrumental")  # работаю врачом, пишу ручкой
        if p.tag.POS == "NUMR":
            add("numerais")
        if p.normal_form == "час":
            add("tempo")
        if eh_movimento(ls):
            add("movimento")
        if any(x.tag.POS == "COMP" for x in ls):  # выше também é 'acima'
            add("comparativo")
        if w in _PALAVRAS_INTERROGATIVAS:
            add("perguntas")
        if p.tag.POS == "NOUN" and i not in depois_de_preposicao and i > 0 \
                and any(x.tag.POS == "NOUN" and str(x.tag.case) == "accs" for x in ls) \
                and any(x.tag.POS == "VERB" and "tran" in x.tag for x in leituras[i - 1]):
            add("acusativo")  # читаю книгу, люблю чай
        if w in _ACUSATIVO_PRONOME.values() and i not in depois_de_preposicao and i > 0 \
                and any(x.tag.POS in ("VERB", "INFN") and "tran" in x.tag for x in leituras[i - 1]):
            add("acusativo")  # люблю тебя, спросить тебя
        if p.tag.POS in ("VERB", "INFN"):
            if p.normal_form == "нравиться":
                add("dativo")
            elif p.normal_form.endswith(("ся", "сь")):
                add("reflexivos")
        if p.tag.POS == "VERB":
            if str(p.tag.mood) == "impr":
                add("imperativo")
            elif str(p.tag.tense) == "past":
                add("passado", *(["aspecto"] if str(p.tag.aspect) == "perf" else []))
            elif str(p.tag.tense) == "futr":
                add("futuro", "aspecto")
    if re.search(r"\d", texto):
        add("numerais")  # Мне 30 лет: o número em algarismos não é uma palavra
    if len(achados) < 2 and any(ls[0].tag.POS == "VERB" and str(ls[0].tag.tense) == "pres" for ls in leituras):
        add("presente")
    return achados


def info_vocabulario(texto: str, classe: str | None = None) -> dict:
    """Lema, classe, gênero e aspecto de uma palavra do vocabulário (escolhe a leitura certa)."""
    baixo = texto.lower()
    parses = _morph.parse(baixo)
    p = None
    if classe:
        p = next((x for x in parses if x.tag.POS == classe), None)
    if not p:
        p = next((x for x in parses if x.normal_form == baixo), None)
    if not p:
        p = parses[0]
    # gênero só faz sentido para substantivos (adjetivos concordam com o substantivo)
    return {"lema": p.normal_form, "classe": p.tag.POS, "genero": p.tag.gender if p.tag.POS == "NOUN" else None,
            "aspecto": p.tag.aspect}
