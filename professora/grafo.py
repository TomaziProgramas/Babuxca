"""Acesso ao Neo4j: currículo, vocabulário e progresso do aluno.

Modelo do grafo:
  (:Topico)-[:REQUER]->(:Topico)              trilha de pré-requisitos
  (:Exemplo)-[:ILUSTRA]->(:Topico)            frases verificadas
  (:Exemplo)-[:USA]->(:Palavra)               palavras de cada frase
  (:Palavra)-[:PAR_ASPECTUAL]->(:Palavra)     imperfectivo -> perfectivo
  (:Palavra)-[:PAR_MOVIMENTO]->(:Palavra)     идти -> ходить
  (:Aluno)-[:ESTUDOU]->(:Topico)              aulas feitas
  (:Aluno)-[:COMETEU]->(:Erro)-[:SOBRE]->(:Topico)
  (:Aluno)-[:USOU]->(:Palavra)                palavras que o aluno já usou
"""
from neo4j import GraphDatabase

from . import config

CAMPOS_TOPICO = "t {.id, .titulo, .nivel, .ordem, .resumo, .explicacao, .pontos_chave, .erros_comuns}"


class Grafo:
    def __init__(self):
        self.driver = GraphDatabase.driver(config.NEO4J_URI, auth=(config.NEO4J_USER, config.NEO4J_PASSWORD),
                                           notifications_min_severity="OFF")

    def fechar(self):
        self.driver.close()

    def q(self, cypher: str, **params) -> list[dict]:
        registros, _, _ = self.driver.execute_query(cypher, params, database_="neo4j")
        return [r.data() for r in registros]

    # ------------------------------------------------------------ esquema
    def criar_esquema(self, dimensoes: int = 1024):
        for cypher in (
            "CREATE CONSTRAINT topico_id IF NOT EXISTS FOR (t:Topico) REQUIRE t.id IS UNIQUE",
            "CREATE CONSTRAINT palavra_lema IF NOT EXISTS FOR (p:Palavra) REQUIRE p.lema IS UNIQUE",
            "CREATE CONSTRAINT aluno_nome IF NOT EXISTS FOR (a:Aluno) REQUIRE a.nome IS UNIQUE",
            "CREATE CONSTRAINT exemplo_ru IF NOT EXISTS FOR (e:Exemplo) REQUIRE e.ru IS UNIQUE",
            "CREATE VECTOR INDEX topico_embedding IF NOT EXISTS FOR (t:Topico) ON t.embedding "
            f"OPTIONS {{indexConfig: {{`vector.dimensions`: {dimensoes}, `vector.similarity_function`: 'cosine'}}}}",
        ):
            self.q(cypher)

    # ------------------------------------------------------------ currículo
    def topicos(self) -> list[dict]:
        return self.q("MATCH (t:Topico) RETURN t.id AS id, t.titulo AS titulo, t.ordem AS ordem ORDER BY t.ordem")

    def topico(self, topico_id: str) -> dict | None:
        r = self.q(
            f"MATCH (t:Topico {{id: $id}}) "
            "OPTIONAL MATCH (t)-[:REQUER]->(pre:Topico) "
            "OPTIONAL MATCH (ex:Exemplo)-[:ILUSTRA]->(t) "
            f"RETURN {CAMPOS_TOPICO} AS topico, collect(DISTINCT pre.titulo) AS requer, "
            "collect(DISTINCT ex {.ru, .pt}) AS exemplos",
            id=topico_id,
        )
        if not r:
            return None
        t = r[0]["topico"]
        t["requer"] = r[0]["requer"]
        t["exemplos"] = r[0]["exemplos"]
        return t

    def buscar_topicos(self, vetor: list[float], k: int = 3) -> list[dict]:
        return self.q(
            "CALL db.index.vector.queryNodes('topico_embedding', $k, $vetor) YIELD node, score "
            "RETURN node.id AS id, node.titulo AS titulo, score ORDER BY score DESC",
            k=k, vetor=vetor,
        )

    def gatilhos(self) -> dict[str, list[str]]:
        return {r["id"]: r["gatilhos"] for r in
                self.q("MATCH (t:Topico) RETURN t.id AS id, coalesce(t.gatilhos, []) AS gatilhos")}

    def relacoes_verbais(self, lemas: list[str]) -> dict:
        """Quantos verbos citados pertencem a pares de aspecto / de movimento (pistas para a busca)."""
        vazio = {"pares_aspecto": 0, "perfectivos": 0, "movimento": 0}
        if not lemas:
            return vazio
        r = self.q(
            "UNWIND $lemas AS l MATCH (p:Palavra {lema: l}) "
            "WITH p, EXISTS { (p)-[:PAR_ASPECTUAL]-() } AS asp, EXISTS { (p)-[:PAR_MOVIMENTO]-() } AS mov "
            "RETURN sum(CASE WHEN asp THEN 1 ELSE 0 END) AS pares_aspecto, "
            "       sum(CASE WHEN asp AND p.aspecto = 'perf' THEN 1 ELSE 0 END) AS perfectivos, "
            "       sum(CASE WHEN mov THEN 1 ELSE 0 END) AS movimento",
            lemas=lemas,
        )
        return r[0] if r else vazio

    def palavras(self, lemas: list[str]) -> list[dict]:
        if not lemas:
            return []
        return self.q(
            "UNWIND $lemas AS l MATCH (p:Palavra {lema: l}) "
            "OPTIONAL MATCH (p)-[:PAR_ASPECTUAL]-(par:Palavra) "
            "OPTIONAL MATCH (p)-[:PAR_MOVIMENTO]-(mov:Palavra) "
            "RETURN p.texto AS texto, p.pt AS pt, p.classe AS classe, p.genero AS genero, "
            "p.aspecto AS aspecto, par.texto AS par, par.aspecto AS par_aspecto, mov.texto AS movimento",
            lemas=lemas,
        )

    # ------------------------------------------------------------ aluno
    def garantir_aluno(self, aluno: str):
        self.q("MERGE (a:Aluno {nome: $aluno}) ON CREATE SET a.criado_em = datetime()", aluno=aluno)

    def registrar_estudo(self, aluno: str, topico_id: str):
        self.q(
            "MATCH (a:Aluno {nome: $aluno}), (t:Topico {id: $topico}) "
            "MERGE (a)-[r:ESTUDOU]->(t) "
            "ON CREATE SET r.vezes = 1, r.primeira_vez = datetime(), r.ultima_vez = datetime() "
            "ON MATCH SET r.vezes = r.vezes + 1, r.ultima_vez = datetime()",
            aluno=aluno, topico=topico_id,
        )

    def registrar_erro(self, aluno: str, erro: dict, frase: str):
        self.q(
            "MATCH (a:Aluno {nome: $aluno}) "
            "OPTIONAL MATCH (t:Topico {id: $topico}) "
            "CREATE (e:Erro {trecho: $trecho, correcao: $correcao, explicacao: $explicacao, "
            "               frase: $frase, data: datetime()}) "
            "CREATE (a)-[:COMETEU]->(e) "
            "FOREACH (_ IN CASE WHEN t IS NULL THEN [] ELSE [1] END | CREATE (e)-[:SOBRE]->(t))",
            aluno=aluno, topico=erro.get("topico", "outro"), trecho=erro["trecho"],
            correcao=erro["correcao"], explicacao=erro["explicacao"], frase=frase,
        )

    def registrar_palavras_usadas(self, aluno: str, lemas: list[str]):
        if lemas:
            self.q(
                "MATCH (a:Aluno {nome: $aluno}) UNWIND $lemas AS l MATCH (p:Palavra {lema: l}) "
                "MERGE (a)-[r:USOU]->(p) "
                "ON CREATE SET r.vezes = 1, r.ultima_vez = datetime() "
                "ON MATCH SET r.vezes = r.vezes + 1, r.ultima_vez = datetime()",
                aluno=aluno, lemas=lemas,
            )

    def proximo_topico(self, aluno: str) -> dict | None:
        r = self.q(
            "MATCH (t:Topico) "
            "WHERE NOT EXISTS { MATCH (:Aluno {nome: $aluno})-[:ESTUDOU]->(t) } "
            "  AND ALL(pre IN [(t)-[:REQUER]->(p:Topico) | p] "
            "          WHERE EXISTS { MATCH (:Aluno {nome: $aluno})-[:ESTUDOU]->(pre) }) "
            "RETURN t.id AS id, t.titulo AS titulo ORDER BY t.ordem LIMIT 1",
            aluno=aluno,
        )
        return r[0] if r else None

    def erros_recentes(self, aluno: str, topico_id: str | None = None, limite: int = 5) -> list[dict]:
        filtro = "-[:SOBRE]->(:Topico {id: $topico})" if topico_id else ""
        return self.q(
            f"MATCH (:Aluno {{nome: $aluno}})-[:COMETEU]->(e:Erro){filtro} "
            "RETURN e.trecho AS trecho, e.correcao AS correcao, e.explicacao AS explicacao "
            "ORDER BY e.data DESC LIMIT $limite",
            aluno=aluno, topico=topico_id, limite=limite,
        )

    def topicos_para_revisar(self, aluno: str, limite: int = 3) -> list[dict]:
        return self.q(
            "MATCH (:Aluno {nome: $aluno})-[:COMETEU]->(e:Erro)-[:SOBRE]->(t:Topico) "
            "WHERE e.data > datetime() - duration('P30D') "
            "RETURN t.id AS id, t.titulo AS titulo, count(e) AS erros, max(e.data) AS ultimo "
            "ORDER BY erros DESC, ultimo DESC LIMIT $limite",
            aluno=aluno, limite=limite,
        )

    def progresso(self, aluno: str) -> dict:
        topicos = self.q(
            "MATCH (t:Topico) "
            "OPTIONAL MATCH (:Aluno {nome: $aluno})-[r:ESTUDOU]->(t) "
            "RETURN t.id AS id, t.titulo AS titulo, t.ordem AS ordem, coalesce(r.vezes, 0) AS vezes "
            "ORDER BY t.ordem",
            aluno=aluno,
        )
        palavras = self.q("MATCH (:Aluno {nome: $aluno})-[:USOU]->(p:Palavra) RETURN count(p) AS n", aluno=aluno)
        total_palavras = self.q("MATCH (p:Palavra) RETURN count(p) AS n")
        erros = self.q("MATCH (:Aluno {nome: $aluno})-[:COMETEU]->(e:Erro) RETURN count(e) AS n", aluno=aluno)
        return {
            "topicos": topicos,
            "estudados": sum(1 for t in topicos if t["vezes"] > 0),
            "palavras_usadas": palavras[0]["n"],
            "palavras_total": total_palavras[0]["n"],
            "erros": erros[0]["n"],
        }
