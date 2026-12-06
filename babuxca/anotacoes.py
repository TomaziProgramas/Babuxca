"""O que a Babuxca escreve sozinha no caderno: os erros corrigidos, as palavras novas, as aulas, as fichas dos
tópicos e as anotações que o aluno pede ("anota isso", "faz um resumo da conversa")."""
import re
from collections.abc import Iterator
from datetime import datetime

from professora import llm, morfologia
from professora.tutor import NOME, Professora

from .caderno import Caderno

APELIDO = "Babuxca"
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
         "novembro", "dezembro"]


def hoje_por_extenso() -> str:
    d = datetime.now()
    return f"{d.day} de {MESES[d.month - 1]} de {d.year}"


def hoje_curto() -> str:
    d = datetime.now()
    return f"{d.day:02d}/{d.month:02d}"


BOAS_VINDAS = f"""> 👋 Привет! Eu sou a {APELIDO}, a sua professora de russo. Este é o seu caderno: o que a gente estudar fica anotado aqui, para você reler quando quiser.

## Como funciona

- **Converse comigo** no painel da direita. Escreva em russo (eu corrijo os erros) ou pergunte em português.
- **Aulas:** no painel, clique em 📘 Aula, escolha o tópico e comece. Cada aula vira uma página em **Aulas**, com a explicação, os exercícios e as suas respostas.
- **Os seus erros** vão sozinhos para **Meus erros**, com a forma certa. Marque ☑ quando já tiver revisado.
- **As palavras novas** das nossas conversas vão para **Vocabulário**, com a tradução.
- **Peça anotações:** escreva "anota isso" ou "faz um resumo da conversa" e eu crio uma página em **Anotações**.
- **Escreva as suas páginas:** digite / numa página para pôr títulos, listas, tabelas… ou escolha ✨ {APELIDO} escreve para eu escrever ali.
- **Selecione uma palavra russa** em qualquer lugar para ver a declinação ou a conjugação.

## Atalhos

| Atalho | O que faz |
|---|---|
| Ctrl + K | Buscar nas páginas |
| Ctrl + J | Ir para a conversa |
| / | Menu de blocos (numa página) |
| Enter | Enviar a mensagem (Shift + Enter quebra a linha) |"""

# chave, título, ícone, tipo, conteúdo inicial
ESTRUTURA = [
    ("inicio", "Comece aqui", "👋", "nota", BOAS_VINDAS),
    ("erros", "Meus erros", "✏️", "erros",
     f"> ✏️ A {APELIDO} anota aqui cada erro que ela corrige nas conversas e nas aulas, com a forma certa. "
     "Marque ☑ quando já tiver revisado."),
    ("vocabulario", "Vocabulário", "📖", "vocabulario",
     "> 📖 As palavras novas que aparecem nas nossas conversas, com a tradução. Selecione uma palavra russa em "
     "qualquer página para ver a declinação ou a conjugação."),
    ("aulas", "Aulas", "📘", "pasta",
     f"> 📘 Cada aula com a {APELIDO} vira uma página aqui: a explicação, os exercícios, as suas respostas e as "
     "correções."),
    ("gramatica", "Gramática", "📚", "pasta",
     f"> 📚 Uma ficha para cada tópico do curso, feita com o material verificado que a {APELIDO} usa para ensinar. "
     "Escreva as suas notas nelas à vontade."),
    ("anotacoes", "Anotações", "📝", "pasta",
     f"> 📝 As anotações que a {APELIDO} cria quando você pede (\"anota isso\", \"faz um resumo da conversa\"). "
     "Crie as suas também, com o + ao lado de Caderno."),
]


def pagina_automatica(caderno: Caderno, chave: str) -> dict | None:
    """A página fixa (Meus erros, Vocabulário...). Se estiver na lixeira, ela volta quando há algo novo."""
    p = caderno.pagina_por_chave(chave)
    if p and p["apagada"]:
        p = caderno.restaurar_pagina(p["id"])
    return p


def garantir_estrutura(caderno: Caderno, prof: Professora | None):
    """Cria as páginas fixas que faltam e, com o grafo ligado, uma ficha para cada tópico do curso."""
    for ordem, (chave, titulo, icone, tipo, conteudo) in enumerate(ESTRUTURA):
        if not caderno.pagina_por_chave(chave):
            caderno.criar_pagina(titulo, icone, conteudo, tipo, chave=chave, ordem=ordem)
    if prof is None:
        return
    pasta = caderno.pagina_por_chave("gramatica")
    for i, t in enumerate(prof.g.topicos()):
        chave = f"topico:{t['id']}"
        if not caderno.pagina_por_chave(chave):
            caderno.criar_pagina(t["titulo"], "📗", ficha_do_topico(prof, t["id"]), "topico", pai=pasta["id"],
                                 chave=chave, ordem=float(t.get("ordem") or i))


def _celula(texto: str) -> str:
    return str(texto).replace("|", "/").replace("\n", " ")


def ficha_do_topico(prof: Professora, topico_id: str) -> str:
    t = prof.g.topico(topico_id)
    if not t:
        return ""
    linhas = [f"> 💡 {t['resumo']}", "", t["explicacao"]]
    if t.get("pontos_chave"):
        linhas += ["", "## Pontos-chave", ""] + [f"- {p}" for p in t["pontos_chave"]]
    if t.get("exemplos"):
        linhas += ["", "## Exemplos", "", "| Russo | Pronúncia | Português |", "|---|---|---|"]
        linhas += [f"| {_celula(e['ru'])} | {_celula(morfologia.transliterar(e['ru']))} | {_celula(e['pt'])} |"
                   for e in t["exemplos"]]
    if t.get("erros_comuns"):
        linhas += ["", "## Erros comuns de brasileiros", ""] + [f"- {e}" for e in t["erros_comuns"]]
    if t.get("requer"):
        linhas += ["", f"*Antes deste tópico: {', '.join(t['requer'])}.*"]
    linhas += ["", "## Minhas notas"]
    return "\n".join(linhas)


def link_da_ficha(caderno: Caderno, prof: Professora | None, topico_id: str | None) -> str:
    if not prof or not topico_id or topico_id not in prof.topicos:
        return ""
    ficha = caderno.pagina_por_chave(f"topico:{topico_id}")
    titulo = prof.topicos[topico_id]
    return f"[{titulo}](#p/{ficha['id']})" if ficha and not ficha["apagada"] else titulo


def _com_data(conteudo: str, linhas: list[str]) -> list[str]:
    """As anotações automáticas ficam agrupadas por dia: o título do dia entra uma vez só."""
    titulo = f"## {hoje_por_extenso()}"
    return linhas if titulo in conteudo else [titulo, ""] + linhas


# ------------------------------------------------------------ erros
def anotar_erros(caderno: Caderno, prof: Professora | None, erros: list[dict], frase: str) -> dict | None:
    if not erros:
        return None
    p = pagina_automatica(caderno, "erros")
    if not p:
        return None
    linhas = []
    for e in erros:
        certo = f"**{e['correcao']}**" if e["correcao"].strip() else "*(tirar)*"
        detalhe = f"«{frase.strip()}»"
        ficha = link_da_ficha(caderno, prof, e.get("topico"))
        if ficha:
            detalhe += f" · {ficha}"
        linhas.append(f"- [ ] ~~{e['trecho']}~~ → {certo} — {e['explicacao']}\n  *{detalhe}*")
    return caderno.acrescentar(p["id"], "\n".join(_com_data(p["conteudo"], linhas)))


# ------------------------------------------------------------ vocabulário
_CLASSES_FORA = {"NPRO", "PREP", "CONJ", "PRCL", "INTJ"}


def _detalhes_da_palavra(w: dict) -> str:
    detalhes = [morfologia.CLASSES.get(w.get("classe") or "", "")]
    if w.get("genero"):
        detalhes.append(morfologia.GENEROS.get(w["genero"], w["genero"]))
    if w.get("aspecto"):
        detalhes.append(morfologia.ASPECTOS.get(w["aspecto"], w["aspecto"]))
    return " ".join(d for d in detalhes if d)


def _linha_de_vocabulario(texto: str, traducao: str, detalhes: str = "", obs: str = "") -> str:
    linha = f"- **{texto}** ({morfologia.transliterar(texto)}) — {traducao}"
    if detalhes:
        linha += f" · *{detalhes}*"
    if obs:
        linha += f" {obs}"
    return linha


def anotar_vocabulario(caderno: Caderno, prof: Professora, *textos: str, maximo: int = 6) -> list[dict]:
    """As palavras do vocabulário do curso que apareceram na conversa e ainda não estão na página."""
    p = pagina_automatica(caderno, "vocabulario")
    if not p:
        return []
    lemas = []
    for t in textos:
        if t and morfologia.tem_cirilico(t):
            lemas += [l for l in morfologia.lemas(t) if l not in lemas]
    novas, vistos = [], set()
    for w in prof.g.palavras(lemas):
        if (w.get("classe") in _CLASSES_FORA or not w.get("pt") or w["texto"] in vistos
                or f"**{w['texto']}**" in p["conteudo"]):
            continue
        vistos.add(w["texto"])
        novas.append(w)
        if len(novas) >= maximo:
            break
    if novas:
        linhas = [_linha_de_vocabulario(w["texto"], w["pt"], _detalhes_da_palavra(w)) for w in novas]
        caderno.acrescentar(p["id"], "\n".join(_com_data(p["conteudo"], linhas)))
    return novas


def adicionar_palavra(caderno: Caderno, prof: Professora, palavra: str) -> dict:
    """O aluno pediu para guardar uma palavra (selecionou e clicou em + Vocabulário)."""
    palavra = palavra.strip().strip(".,!?;:«»\"'()")
    lemas = morfologia.lemas(palavra) or [palavra.lower()]
    lema = lemas[0]
    p = pagina_automatica(caderno, "vocabulario")
    if f"**{lema}**" in p["conteudo"]:
        return {"pagina": p, "palavra": lema, "nova": False}
    achadas = prof.g.palavras([lema])
    if achadas and achadas[0].get("pt"):
        w = achadas[0]
        linha = _linha_de_vocabulario(w["texto"], w["pt"], _detalhes_da_palavra(w))
    else:
        # fora do vocabulário do curso: a tradução vem do Qwen, e a página avisa que não foi conferida
        r = llm.analisar_json([{"role": "user", "content":
                                f"Traduza a palavra russa «{lema}» para o português, com uma palavra ou expressão "
                                "curta (a tradução mais comum)."}],
                              {"type": "object", "properties": {"traducao": {"type": "string"}},
                               "required": ["traducao"]})
        linha = _linha_de_vocabulario(lema, r.get("traducao", "?").strip(), obs="*(tradução não conferida)*")
    p = caderno.acrescentar(p["id"], "\n".join(_com_data(p["conteudo"], [linha])))
    return {"pagina": p, "palavra": lema, "nova": True}


# ------------------------------------------------------------ aulas
def criar_pagina_da_aula(caderno: Caderno, prof: Professora, topico_id: str) -> dict:
    pasta = pagina_automatica(caderno, "aulas")
    titulo = prof.topicos.get(topico_id, topico_id)
    ficha = link_da_ficha(caderno, prof, topico_id)
    cabecalho = f"> 📘 Aula com a {APELIDO} em {hoje_por_extenso()}" + (f" · ficha do tópico: {ficha}" if ficha else "")
    return caderno.criar_pagina(f"{titulo} ({hoje_curto()})", "📘", cabecalho, "aula", pai=pasta["id"] if pasta else None)


def anotar_na_aula(caderno: Caderno, pid: str, mensagem: str, erros: list[dict], resposta: str) -> dict | None:
    partes = ["---", "", "**Você:**", "", mensagem.strip()]
    if erros:
        itens = [f"~~{e['trecho']}~~ → **{e['correcao'] or '(tirar)'}** — {e['explicacao']}" for e in erros]
        partes += ["", "> ✏️ " + "\n> ".join(itens)]
    partes += ["", f"**{APELIDO}:**", "", resposta.strip()]
    return caderno.acrescentar(pid, "\n".join(partes))


# ------------------------------------------------------------ anotações pedidas pelo aluno
_PEDIDO_ANOTACAO = re.compile(
    r"\b(?:anot[ae]|anotar|anota\s+a[ií]|registr[ae]|guard[ae]|salv[ae])\b[^.?!]{0,40}"
    r"\b(?:isso|isto|essa|esse|essas|esses|tudo|aqui|caderno|p[aá]gina|pra\s+mim|para\s+mim|a\s+(?:aula|conversa|explica[çc][aã]o|regra|tabela))\b"
    r"|\b(?:cri[ae]|fa[zç]a?|mont[ae]|escrev[ae]|ger[ae]|prepar[ae])\b[^.?!]{0,30}"
    r"\b(?:p[aá]gina|anota[çc][aã]o|ficha|resumo|resuminho|tabela|cola|lista)\b"
    r"|\bresum[ae]\b[^.?!]{0,25}\b(?:isso|isto|essa|esse|a\s+conversa|a\s+aula|o\s+que|tudo)\b"
    r"|\bno\s+(?:meu\s+)?caderno\b",
    re.I)
_PEDIDO_TRADUCAO = re.compile(r"\bcomo\s+(?:(?:eu|é\s+que\s+eu|que\s+eu)\s+)?(?:digo|falo|escrevo|traduzo)\b", re.I)


def eh_pedido_de_anotacao(texto: str) -> bool:
    if not re.search(r"[A-Za-zÀ-ÿ]{3,}", texto) or _PEDIDO_TRADUCAO.search(texto):
        return False
    return bool(_PEDIDO_ANOTACAO.search(texto))


PROMPT_ANOTACAO = f"""Você é a {NOME} ({APELIDO}), professora de russo de um aluno brasileiro iniciante (nível A1). Ele pediu uma anotação para o caderno de estudos dele. Escreva a anotação em markdown, em português; os exemplos em russo vêm com a pronúncia entre parênteses e a tradução.

Assunto:
- É o que o aluno pediu. Se ele disse só "anota isso" ou "faz um resumo", o assunto é o que acabamos de estudar na CONVERSA RECENTE: a regra que apareceu, as correções e as palavras novas, explicadas para ele reler depois.
- Nunca invente erros, frases ou respostas do aluno. Só cite um erro dele se estiver nas "Correções da revisão" da conversa. Os outros exemplos são frases suas, marcadas como exemplo.
- Se vier uma página do caderno, use o conteúdo dela quando o pedido for sobre ela, mas não copie o título nem o formato dela.

Formato:
- A primeira linha é o título: "# " e um título curto sobre o assunto (no máximo 6 palavras), sem emoji.
- Depois, seções curtas com "## ", listas com "- " e, se ajudar, uma tabela em markdown (declinação, conjugação, vocabulário).
- No máximo umas 300 palavras. É uma página para reler depois: nada de cumprimentos, perguntas ou conversa.
- Use só o MATERIAL VERIFICADO e o que apareceu na conversa. Não invente regras nem formas de palavras; nas tabelas, copie as formas das TABELAS VERIFICADAS."""

_FALA_DA_PAGINA = re.compile(r"\b(?:p[aá]gina|ficha|est[ae]\s+texto|ess[ae]\s+texto|nesse\s+texto|neste\s+texto)\b", re.I)


def fala_da_pagina(pedido: str) -> bool:
    """O pedido de anotação é sobre a página aberta ("resume esta página"), e não sobre a conversa?"""
    return bool(_FALA_DA_PAGINA.search(pedido))

PROMPT_TRECHO = f"""Você é a {NOME} ({APELIDO}), professora de russo de um aluno brasileiro iniciante (nível A1). Ele está escrevendo uma página do caderno de estudos e pediu que você escreva um trecho nela. Escreva só o trecho pedido, em markdown, em português; os exemplos em russo vêm com a pronúncia entre parênteses e a tradução.

Formato:
- Sem título de primeira linha; se precisar de seções, use "## ". Listas com "- " e, se ajudar, uma tabela em markdown.
- No máximo umas 250 palavras. Não repita o que já está na página. Nada de cumprimentos nem perguntas.
- Use só o MATERIAL VERIFICADO. Não invente regras nem formas de palavras; nas tabelas, copie as formas das TABELAS VERIFICADAS."""


def _material(prof: Professora, texto_busca: str, texto_tabelas: str) -> str:
    partes, vistos = [], set()
    try:
        achados = prof.buscar(texto_busca[:1500], k=2)
    except Exception:
        achados = []
    for a in achados[:2]:
        if a["id"] not in vistos:
            vistos.add(a["id"])
            partes.append(prof.material_topico(a["id"]))
    vocab = prof.material_palavras(texto_tabelas)
    if vocab:
        partes.append("### Vocabulário citado (do grafo)\n" + vocab)
    tabelas = morfologia.tabelas_para_prompt(texto_tabelas, maximo=4) if morfologia.tem_cirilico(texto_tabelas) else ""
    if tabelas:
        partes.append("### Tabelas verificadas (pymorphy3)\n" + tabelas)
    return "\n\n".join(p for p in partes if p) or "(nenhum material específico)"


def _conversa_em_texto(historico: list[dict], limite: int = 8) -> str:
    linhas = []
    for m in historico[-limite:]:
        quem = "Aluno" if m["role"] == "user" else APELIDO
        linhas.append(f"{quem}: {m['content'][:1200]}")
    return "\n\n".join(linhas)


def escrever_anotacao(prof: Professora, pedido: str, historico: list[dict], pagina: dict | None = None,
                      trecho: bool = False) -> Iterator[str]:
    """Gera a anotação aos pedaços (o texto final ainda passa por `revisar_anotacao`)."""
    conversa = _conversa_em_texto(historico)
    base_pagina = (pagina or {}).get("conteudo", "")[:2500]
    texto_busca = pedido + "\n" + (base_pagina[:600] if trecho else conversa[-1500:])
    material = _material(prof, texto_busca, pedido + "\n" + (base_pagina if trecho else conversa))
    sistema = (PROMPT_TRECHO if trecho else PROMPT_ANOTACAO) + \
        f"\n\n=== MATERIAL VERIFICADO ===\n{material}\n=== FIM DO MATERIAL ==="
    contexto = []
    if pagina and base_pagina:
        rotulo = "o que já está escrito nela" if trecho else "a página do caderno que o aluno está lendo"
        contexto.append(f"Página «{pagina['titulo']}» ({rotulo}):\n{base_pagina}")
    if conversa and not trecho:
        contexto.append(f"Conversa recente:\n{conversa}")
    usuario = "\n\n".join(contexto + [f"Pedido do aluno: {pedido}"])
    yield from llm.responder_stream([{"role": "system", "content": sistema}, {"role": "user", "content": usuario}],
                                    temperatura=0.4, limite=1200)


# linha que mostra de propósito o russo errado ("**Erro:** Я читаю книга", "~~...~~", "em vez de ..."):
# a autocorreção não pode "consertar" o exemplo do erro
_LINHA_DE_ERRO = re.compile(r"\berros?\b|errad|incorret|~~|❌|✗|em vez de|n[aã]o se diz|n[aã]o diga", re.I)


def revisar_anotacao(prof: Professora, texto: str, erros_citados: list[str] = ()) -> tuple[str, list[dict]]:
    """O russo da anotação passa pela mesma autocorreção das respostas, menos as linhas que mostram um erro:
    as que dizem que é erro e as que citam um trecho errado do aluno (`erros_citados`)."""
    texto = re.sub(r"^\s*```(?:markdown|md)?\s*\n|\n```\s*$", "", texto.strip())
    citados = [c.casefold() for c in erros_citados if c and len(c) >= 3]
    linhas, guardadas = texto.split("\n"), {}
    for n, linha in enumerate(linhas):
        if morfologia.tem_cirilico(linha) and (_LINHA_DE_ERRO.search(linha) or
                                                any(c in linha.casefold() for c in citados)):
            guardadas[n] = linha
            linhas[n] = f"@@LINHA{n}@@"
    revisado, correcoes = prof.revisar_texto("\n".join(linhas))
    for n, linha in guardadas.items():
        revisado = revisado.replace(f"@@LINHA{n}@@", linha, 1)
    return revisado, correcoes


def separar_titulo(texto: str, padrao: str = "Anotação") -> tuple[str, str]:
    linhas = texto.strip().split("\n")
    if linhas and re.match(r"#{1,2}\s+\S", linhas[0]):
        titulo = re.sub(r"^#{1,2}\s+", "", linhas[0]).strip().strip("*_ ")
        if titulo.casefold() in {t.casefold() for _, t, *_ in ESTRUTURA}:  # não pode parecer uma página fixa
            titulo = f"{padrao} de {hoje_curto()}"
        return titulo[:80] or padrao, "\n".join(linhas[1:]).strip()
    return padrao, texto.strip()


def criar_pagina_de_anotacao(caderno: Caderno, titulo: str, conteudo: str, origem: str = "") -> dict:
    pasta = pagina_automatica(caderno, "anotacoes")
    cabecalho = f"> ✨ Escrita pela {APELIDO} em {hoje_por_extenso()}" + (f" · {origem}" if origem else "") + "."
    return caderno.criar_pagina(titulo, "📝", cabecalho + "\n\n" + conteudo, "babuxca",
                                pai=pasta["id"] if pasta else None)


def guardar_mensagem(caderno: Caderno, pid: str, conteudo: str) -> dict | None:
    """📌 Guardar: a mensagem da conversa vai para o fim de uma página."""
    return caderno.acrescentar(pid, f"> 💬 Da conversa com a {APELIDO}, {hoje_por_extenso()}\n\n{conteudo.strip()}")
