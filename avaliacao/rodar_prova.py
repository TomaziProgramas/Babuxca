"""Aplica a prova à professora e dá uma nota. É assim que o "treino" mede o progresso.

    python avaliacao/rodar_prova.py                    # prova completa (~45 min)
    python avaliacao/rodar_prova.py --so revisao       # só uma parte: revisao, explicacao, conversa, dialogo,
                                                       # aula (ou as inéditas: revisao_nova, explicacao_nova,
                                                       # conversa_nova, dialogo_nova, aula_nova)
    python avaliacao/rodar_prova.py --pensar           # revisor com o modo "pensar" do Qwen ligado
    python avaliacao/rodar_prova.py --nota "o que mudou nesta rodada"

Nada é gravado no progresso do aluno. O relatório completo vai para avaliacao/resultados/
e uma linha de resumo é acrescentada em TREINAMENTO.md.
"""
import argparse
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.stdout.reconfigure(encoding="utf-8")

from professora import config, morfologia  # noqa: E402
from professora.tutor import Professora, _sem_glosa, eh_despedida  # noqa: E402

ACENTOS = str.maketrans("áàâãäéèêëíìîïóòôõöúùûüç", "aaaaaeeeeiiiiooooouuuuc")


def norm(s: str) -> str:
    return s.lower().replace("ё", "е").translate(ACENTOS)


def tem(texto: str, termo: str) -> bool:
    """Palavras russas: precisa ser a palavra inteira ('москв*' aceita qualquer terminação).
    Termos em português: basta aparecer."""
    if morfologia.tem_cirilico(termo):
        fim = r"\w*" if termo.endswith("*") else r"(?!\w)"
        return re.search(rf"(?<!\w){re.escape(norm(termo.rstrip('*')))}{fim}", norm(texto)) is not None
    return norm(termo) in norm(texto)


def faltando(texto: str, grupos: list[list[str]]) -> list[list[str]]:
    return [g for g in grupos if not any(tem(texto, t) for t in g)]


# ------------------------------------------------------------------ partes da prova
def finalizar(prof: Professora, stream, mensagem: str, modo: str) -> tuple[str, list[dict]]:
    """Como no app: junta a resposta, aplica a autocorreção e (na conversa) garante a tradução."""
    return prof.finalizar(mensagem, "".join(stream), modo)


def revisao(prof: Professora, item: dict) -> tuple[bool, dict]:
    a = prof.analisar(item["frase"])
    erros, usados, achou_todos = a["erros"], set(), True
    for esp in item["erros"]:
        achou = False
        # "errado" pode ser uma lista quando há mais de um jeito certo de apontar o mesmo erro
        # ("учусь русский": учусь → учу, ou русский → русскому)
        errados = esp["errado"] if isinstance(esp["errado"], list) else [esp["errado"]]
        # um apontamento pode cobrir dois erros vizinhos ("мой друг" → "моего друга"): tenta os livres primeiro
        for i in sorted(range(len(erros)), key=lambda j: j in usados):
            e = erros[i]
            if not any(tem(e["trecho"], x) for x in errados):
                continue
            if esp["certo"]:
                achou = any(tem(e["correcao"], c) for c in esp["certo"])
            else:  # palavra que deve ser removida
                achou = not any(tem(a.get("frase_corrigida", ""), x) for x in errados)
            if achou:
                usados.add(i)
                break
        achou_todos = achou_todos and achou
    falsos = len(erros) - len(usados)
    ok = achou_todos and (falsos == 0 if not item["erros"] else True)
    return ok, {"erros_apontados": erros, "falsos_positivos": falsos, "correta": not item["erros"]}


def explicacao(prof: Professora, item: dict) -> tuple[bool, dict]:
    _, usados, stream = prof.processar(item["pergunta"], [], "conversa")
    resposta, auto = finalizar(prof, stream, item["pergunta"], "conversa")
    falta = faltando(resposta, item["deve_conter"])
    return not falta, {"resposta": resposta, "material": usados, "faltando": falta,
                       "busca_ok": any(t in usados for t in item["topicos"]), "autocorrecoes": auto}


def _frases(texto: str) -> list[str]:
    return [f.strip("*_ ") for f in re.split(r"(?<=[.!?])\s+|\n", texto) if f.strip("*_ ")]


def _so_russo(frase: str) -> str:
    return " ".join(re.findall(r"[а-я]+", norm(frase)))


def _checar_fala(mensagem: str, analise: dict, r: str) -> dict:
    """As checagens de uma fala da professora na conversa (as mesmas na conversa avulsa e no diálogo)."""
    linhas = [linha for linha in r.splitlines() if linha.strip()]
    # frases do aluno (e a versão corrigida) com 3+ palavras: repetir uma delas não é conversar
    do_aluno = {_so_russo(f) for f in _frases(mensagem) + _frases(analise.get("frase_corrigida") or "")
                if len(_so_russo(f).split()) >= 3}
    return {
        "fala_em_russo": bool(linhas) and morfologia.tem_cirilico(linhas[0]),
        # numa despedida (До завтра!) ela se despede também, sem puxar assunto: aí a pergunta não é exigida
        "pergunta_em_russo": eh_despedida(mensagem) or bool(_perguntas_em_russo(r)),
        "nao_repete_o_aluno": not any(_so_russo(f) in do_aluno for f in _frases(r)),
        # tradução em itálico: numa linha própria ou logo depois de cada frase
        "tem_traducao": any(len(re.findall(r"[A-Za-zÀ-ÿ]{2,}", m)) >= 2
                            for m in re.findall(r"(?<![*\w])[*_]([^*_\n]+)[*_]", r)),
        "sem_lista_de_correcao": not re.search(r"correc|✏|reescrev", norm(r)),
        "curta": len(r) < 700,
    }


def _perguntas_em_russo(r: str) -> list[str]:
    # (uma glosa em português entre parênteses, «самым трудным (mais difícil)?», não tira o russo da pergunta)
    return [f for f in _frases(r) if f.endswith("?") and morfologia.tem_cirilico(f)
            and not re.search(r"[A-Za-zÀ-ÿ]{3,}", _sem_glosa(f))]


def dialogo(prof: Professora, item: dict) -> tuple[bool, dict]:
    """Várias mensagens seguidas, com o histórico, como no app. Cada fala passa nas checagens da conversa, ela
    não faz a mesma pergunta duas vezes e, no fim, lembra do que o aluno contou antes (deve_conter_final)."""
    historico, falas, ja_perguntou = [], [], set()
    for mensagem in item["mensagens"]:
        analise, usados, stream = prof.processar(mensagem, historico, "conversa")
        r, auto = finalizar(prof, stream, mensagem, "conversa")
        checagens = _checar_fala(mensagem, analise, r)
        perguntas = {_so_russo(f) for f in _perguntas_em_russo(r)}
        checagens["pergunta_nova"] = not perguntas & ja_perguntou
        ja_perguntou |= perguntas
        falas.append({"mensagem": mensagem, "resposta": r, "checagens": checagens, "autocorrecoes": auto})
        historico += [{"role": "user", "content": mensagem}, {"role": "assistant", "content": r}]
    checagens = {"falas_ok": all(all(f["checagens"].values()) for f in falas)}
    if item.get("deve_conter_final"):
        checagens["lembra"] = not faltando(falas[-1]["resposta"], item["deve_conter_final"])
    return all(checagens.values()), {"checagens": checagens, "falas": falas,
                                     "autocorrecoes": [a for f in falas for a in f["autocorrecoes"]]}


def conversa(prof: Professora, item: dict) -> tuple[bool, dict]:
    analise, usados, stream = prof.processar(item["mensagem"], [], "conversa")
    r, auto = finalizar(prof, stream, item["mensagem"], "conversa")
    checagens = _checar_fala(item["mensagem"], analise, r)
    if item.get("deve_conter"):
        checagens["responde_a_pergunta"] = not faltando(r, item["deve_conter"])
    return all(checagens.values()), {"resposta": r, "checagens": checagens, "material": usados, "autocorrecoes": auto}


def aula(prof: Professora, item: dict) -> tuple[bool, dict]:
    pedido, stream = prof.iniciar_aula(item["topico"])
    inicio, auto1 = finalizar(prof, stream, pedido, "aula")
    estrutura_ok = len(re.findall(r"(?m)^\s*(?:\*\*)?\d[.)]", inicio)) >= 3 and morfologia.tem_cirilico(inicio)
    historico = [{"role": "user", "content": pedido},
                 {"role": "assistant", "content": "(explicação do tópico)\n\n" + item["exercicios"]}]
    _, _, stream = prof.processar(item["resposta"], historico, "aula", item["topico"])
    correcao, auto2 = finalizar(prof, stream, item["resposta"], "aula")
    falta = faltando(correcao, item["deve_conter"])
    elogio_falso = bool(re.search(r"acertou (todos|tudo)|todas (as respostas )?(estao )?corretas|tudo certo",
                                  norm(correcao)))
    ok = estrutura_ok and not falta and not elogio_falso
    return ok, {"inicio": inicio, "correcao": correcao, "estrutura_ok": estrutura_ok,
                "faltando": falta, "elogio_falso": elogio_falso, "autocorrecoes": auto1 + auto2}


PARTES = {"revisao": revisao, "explicacao": explicacao, "conversa": conversa, "dialogo": dialogo, "aula": aula,
          "revisao_nova": revisao, "explicacao_nova": explicacao, "conversa_nova": conversa,
          "dialogo_nova": dialogo, "aula_nova": aula}
# As partes "_nova" são itens que nunca foram usados para ajustar a professora: medem se as
# melhorias valem para casos novos. Ficam fora da nota geral.
FORA_DA_NOTA = {"revisao_nova", "explicacao_nova", "conversa_nova", "dialogo_nova", "aula_nova"}


def descrever(parte: str, item: dict) -> str:
    if "mensagens" in item:
        return f"diálogo: {item['titulo']}"
    return item.get("frase") or item.get("pergunta") or item.get("mensagem") or f"aula: {item.get('topico')}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--so", choices=list(PARTES), action="append")
    ap.add_argument("--pensar", action="store_true")
    ap.add_argument("--nota", default="")
    args = ap.parse_args()
    config.ANALISE_PENSAR = args.pensar or config.ANALISE_PENSAR

    prova = json.loads((RAIZ / "avaliacao" / "prova.json").read_text(encoding="utf-8"))
    prof = Professora(aluno="avaliacao", registrar=False)
    partes = args.so or list(PARTES)
    inicio_geral = time.time()
    resultados, resumo = {}, {}
    for parte in partes:
        if not prova.get(parte):
            continue  # parte que esta prova ainda não tem
        itens, acertos = [], 0
        for item in prova[parte]:
            t = time.time()
            ok, detalhes = PARTES[parte](prof, item)
            detalhes["segundos"] = round(time.time() - t, 1)
            acertos += ok
            itens.append({"item": descrever(parte, item), "ok": ok, **detalhes})
            print(f"[{parte}] {'✓' if ok else '✗'} {descrever(parte, item)}  ({detalhes['segundos']}s)", flush=True)
        resultados[parte] = itens
        resumo[parte] = {"acertos": acertos, "total": len(itens), "pct": round(100 * acertos / len(itens))}
        if parte in ("revisao", "revisao_nova"):
            resumo[parte]["falsos_positivos"] = sum(i["falsos_positivos"] for i in itens)
            corretas = [i for i in itens if i["correta"]]
            erradas = [i for i in itens if not i["correta"]]
            resumo[parte]["acha_erros"] = f"{sum(i['ok'] for i in erradas)}/{len(erradas)}"
            resumo[parte]["nao_inventa"] = f"{sum(i['ok'] for i in corretas)}/{len(corretas)}"
        if parte in ("explicacao", "explicacao_nova"):
            resumo[parte]["busca_ok"] = f"{sum(i['busca_ok'] for i in itens)}/{len(itens)}"
        if any("autocorrecoes" in i for i in itens):
            resumo[parte]["autocorrecoes"] = sum(len(i["autocorrecoes"]) for i in itens)

    da_nota = [r["pct"] for p, r in resumo.items() if p not in FORA_DA_NOTA]
    nota = round(sum(da_nota) / len(da_nota)) if da_nota else 0
    minutos = round((time.time() - inicio_geral) / 60, 1)
    carimbo = datetime.now().strftime("%Y-%m-%d_%H%M")
    pasta = RAIZ / "avaliacao" / "resultados"
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / f"{carimbo}.json").write_text(json.dumps({"resumo": resumo, "nota": nota, "pensar": config.ANALISE_PENSAR,
                                                        "nota_texto": args.nota, "resultados": resultados},
                                                       ensure_ascii=False, indent=1), encoding="utf-8")
    linhas = [f"# Prova {carimbo}", "", f"Nota geral: **{nota}%** · tempo: {minutos} min · "
              f"revisor pensando: {config.ANALISE_PENSAR}", "", f"Mudança testada: {args.nota or '-'}", ""]
    for parte, r in resumo.items():
        linhas.append(f"- **{parte}**: {r['acertos']}/{r['total']} ({r['pct']}%) "
                      + " ".join(f"{k}={v}" for k, v in r.items() if k not in ("acertos", "total", "pct")))
    for parte, itens in resultados.items():
        linhas += ["", f"## {parte}", ""]
        for i in itens:
            linhas.append(f"### {'✓' if i['ok'] else '✗'} {i['item']}")
            for k, v in i.items():
                if k not in ("item", "ok"):
                    linhas.append(f"- {k}: {json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v}")
    (pasta / f"{carimbo}.md").write_text("\n".join(linhas), encoding="utf-8")

    log = RAIZ / "TREINAMENTO.md"
    if not log.exists():
        log.write_text("# Diário de treinamento da professora\n\n| Data | Nota | Revisão | Explicação (busca) | "
                       "Conversa | Aula | Inéditas (fora da nota) | Pensar | O que mudou |\n"
                       "|---|---|---|---|---|---|---|---|---|\n", encoding="utf-8")

    def pct(p):
        r = resumo.get(p)
        return f"{r['pct']}%" if r else "-"
    rev = resumo.get("revisao", {})
    exp = resumo.get("explicacao", {})
    revisao_txt = f"{pct('revisao')} (acha {rev['acha_erros']}, não inventa {rev['nao_inventa']})" if rev else "-"
    ineditas = []
    if nova := resumo.get("revisao_nova"):
        ineditas.append(f"revisão {pct('revisao_nova')} (acha {nova['acha_erros']}, não inventa {nova['nao_inventa']})")
    if expn := resumo.get("explicacao_nova"):
        ineditas.append(f"explicação {pct('explicacao_nova')} (busca {expn['busca_ok']})")
    if "conversa_nova" in resumo:
        ineditas.append(f"conversa {pct('conversa_nova')}")
    if "dialogo_nova" in resumo:
        ineditas.append(f"diálogo {pct('dialogo_nova')}")
    if "aula_nova" in resumo:
        ineditas.append(f"aula {pct('aula_nova')}")
    nova_txt = " · ".join(ineditas) or "-"
    # (o diálogo entra na coluna da conversa, para a tabela continuar com as mesmas colunas)
    conversa_txt = pct("conversa") + (f" · diálogo {pct('dialogo')}" if "dialogo" in resumo else "")
    with log.open("a", encoding="utf-8") as f:
        f.write(f"| {carimbo} | **{nota}%** | {revisao_txt} | {pct('explicacao')} ({exp.get('busca_ok', '-')}) | "
                f"{conversa_txt} | {pct('aula')} | {nova_txt} | {config.ANALISE_PENSAR} | {args.nota or '-'} |\n")
    print(f"\nNOTA GERAL: {nota}%  {json.dumps(resumo, ensure_ascii=False)}  ({minutos} min)")
    print(f"Relatório: avaliacao/resultados/{carimbo}.md")


if __name__ == "__main__":
    main()
