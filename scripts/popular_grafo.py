"""Cria ou atualiza o grafo com o currículo e o vocabulário de dados/*.json.

Pode ser rodado de novo sempre que os arquivos de dados mudarem: o conteúdo é
atualizado e o progresso do aluno (aulas, erros, palavras usadas) é mantido.

    python scripts/popular_grafo.py
"""
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.stdout.reconfigure(encoding="utf-8")

from professora import config, llm, morfologia  # noqa: E402
from professora.grafo import Grafo  # noqa: E402


def texto_para_embedding(t: dict) -> str:
    partes = [t["titulo"], t["resumo"], *t["pontos_chave"], *t["erros_comuns"], *(e["ru"] for e in t["exemplos"])]
    return "\n".join(partes)


def main():
    topicos = json.loads((RAIZ / "dados" / "topicos.json").read_text(encoding="utf-8"))
    vocab = json.loads((RAIZ / "dados" / "vocabulario.json").read_text(encoding="utf-8"))
    g = Grafo()

    print(f"Calculando embeddings de {len(topicos)} tópicos (bge-m3)...")
    vetores = llm.embeddings([texto_para_embedding(t) for t in topicos])
    g.criar_esquema(len(vetores[0]))

    ids = [t["id"] for t in topicos]
    for t, v in zip(topicos, vetores):
        g.q("MERGE (t:Topico {id: $id}) SET t.titulo = $titulo, t.nivel = $nivel, t.ordem = $ordem, "
            "t.resumo = $resumo, t.explicacao = $explicacao, t.pontos_chave = $pontos, "
            "t.erros_comuns = $erros, t.gatilhos = $gatilhos, t.embedding = $vetor",
            id=t["id"], titulo=t["titulo"], nivel=t["nivel"], ordem=t["ordem"], resumo=t["resumo"],
            explicacao=t["explicacao"], pontos=t["pontos_chave"], erros=t["erros_comuns"],
            gatilhos=t.get("gatilhos", []), vetor=v)
    g.q("MATCH (t:Topico) WHERE NOT t.id IN $ids DETACH DELETE t", ids=ids)
    g.q("MATCH (:Topico)-[r:REQUER]->(:Topico) DELETE r")
    for t in topicos:
        for pre in t["requer"]:
            g.q("MATCH (a:Topico {id: $a}), (b:Topico {id: $b}) MERGE (a)-[:REQUER]->(b)", a=t["id"], b=pre)

    print(f"Gravando {len(vocab['palavras'])} palavras...")
    lema_de = {}
    for i, w in enumerate(vocab["palavras"]):
        info = morfologia.info_vocabulario(w["ru"], w.get("classe"))
        lema_de[w["ru"]] = info["lema"]
        g.q("MERGE (p:Palavra {lema: $lema}) SET p.texto = $texto, p.pt = $pt, p.classe = $classe, "
            "p.genero = $genero, p.aspecto = $aspecto, p.ordem = $ordem",
            texto=w["ru"], pt=w["pt"], ordem=i, **info)
    g.q("MATCH (:Palavra)-[r:PAR_ASPECTUAL|PAR_MOVIMENTO]->(:Palavra) DELETE r")
    for imperf, perf in vocab["pares_aspectuais"]:
        g.q("MATCH (a:Palavra {lema: $a}), (b:Palavra {lema: $b}) MERGE (a)-[:PAR_ASPECTUAL]->(b)",
            a=lema_de[imperf], b=lema_de[perf])
    for uni, multi in vocab["pares_movimento"]:
        g.q("MATCH (a:Palavra {lema: $a}), (b:Palavra {lema: $b}) MERGE (a)-[:PAR_MOVIMENTO]->(b)",
            a=lema_de[uni], b=lema_de[multi])

    print("Gravando exemplos...")
    g.q("MATCH (e:Exemplo) DETACH DELETE e")
    for t in topicos:
        for ex in t["exemplos"]:
            g.q("MATCH (t:Topico {id: $id}) MERGE (e:Exemplo {ru: $ru}) SET e.pt = $pt, e.translit = $tr "
                "MERGE (e)-[:ILUSTRA]->(t)", id=t["id"], ru=ex["ru"], pt=ex["pt"], tr=morfologia.transliterar(ex["ru"]))
            g.q("MATCH (e:Exemplo {ru: $ru}) UNWIND $lemas AS l MATCH (p:Palavra {lema: l}) MERGE (e)-[:USA]->(p)",
                ru=ex["ru"], lemas=morfologia.lemas(ex["ru"]))

    g.garantir_aluno(config.ALUNO)
    contagem = g.q("CALL () { MATCH (t:Topico) RETURN count(t) AS topicos } "
                   "CALL () { MATCH (p:Palavra) RETURN count(p) AS palavras } "
                   "CALL () { MATCH (e:Exemplo) RETURN count(e) AS exemplos } "
                   "CALL () { MATCH ()-[r]->() RETURN count(r) AS relacoes } "
                   "RETURN topicos, palavras, exemplos, relacoes")[0]
    print("Grafo pronto:", contagem)

    sem_classe = [w["ru"] for w in vocab["palavras"]
                  if not morfologia.info_vocabulario(w["ru"], w.get("classe"))["classe"]]
    if sem_classe:
        print("Atenção, palavras sem classe no dicionário:", sem_classe)
    g.fechar()


if __name__ == "__main__":
    main()
