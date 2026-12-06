"""O caderno da Babuxca: páginas de anotações (em markdown) e conversas, guardadas num SQLite.

O arquivo fica, por padrão, em %USERPROFILE%\\.professora-russo\\babuxca.db (junto com o Neo4j), para as
anotações não dependerem da pasta do código.
"""
import json
import sqlite3
import threading
import uuid
from datetime import datetime
from pathlib import Path

ESQUEMA = """
CREATE TABLE IF NOT EXISTS paginas (
  id TEXT PRIMARY KEY,
  pai TEXT,
  titulo TEXT NOT NULL DEFAULT '',
  icone TEXT NOT NULL DEFAULT '📄',
  conteudo TEXT NOT NULL DEFAULT '',
  tipo TEXT NOT NULL DEFAULT 'nota',
  chave TEXT UNIQUE,
  ordem REAL NOT NULL DEFAULT 0,
  favorita INTEGER NOT NULL DEFAULT 0,
  criada TEXT NOT NULL,
  atualizada TEXT NOT NULL,
  apagada TEXT,
  versao INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS conversas (
  id TEXT PRIMARY KEY,
  titulo TEXT NOT NULL DEFAULT 'Nova conversa',
  modo TEXT NOT NULL DEFAULT 'conversa',
  topico TEXT,
  pagina TEXT,
  criada TEXT NOT NULL,
  atualizada TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS mensagens (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  conversa TEXT NOT NULL,
  papel TEXT NOT NULL,
  conteudo TEXT NOT NULL,
  extras TEXT NOT NULL DEFAULT '{}',
  criada TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS mensagens_por_conversa ON mensagens(conversa, id);
"""

CAMPOS_LISTA = "id, pai, titulo, icone, tipo, chave, ordem, favorita, criada, atualizada, versao"
EDITAVEIS = {"titulo", "icone", "conteudo", "pai", "ordem", "favorita"}


def agora() -> str:
    return datetime.now().isoformat(timespec="seconds")


def novo_id() -> str:
    return uuid.uuid4().hex[:12]


class Caderno:
    def __init__(self, caminho: str):
        Path(caminho).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(caminho, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._trava = threading.RLock()
        with self._trava:
            self._db.execute("PRAGMA journal_mode=WAL")
            self._db.executescript(ESQUEMA)

    def _q(self, sql: str, params=()) -> list[dict]:
        with self._trava:
            cur = self._db.execute(sql, params)
            linhas = [dict(r) for r in cur.fetchall()]
            self._db.commit()
            return linhas

    # ------------------------------------------------------------ páginas
    def listar_paginas(self) -> list[dict]:
        return self._q(f"SELECT {CAMPOS_LISTA} FROM paginas WHERE apagada IS NULL ORDER BY ordem, criada")

    def pagina(self, pid: str) -> dict | None:
        r = self._q("SELECT * FROM paginas WHERE id = ? AND apagada IS NULL", (pid,))
        return r[0] if r else None

    def pagina_por_chave(self, chave: str) -> dict | None:
        r = self._q("SELECT * FROM paginas WHERE chave = ?", (chave,))
        return r[0] if r else None

    def filhas(self, pid: str) -> list[dict]:
        return self._q(f"SELECT {CAMPOS_LISTA} FROM paginas WHERE pai = ? AND apagada IS NULL ORDER BY ordem, criada",
                       (pid,))

    def criar_pagina(self, titulo: str = "", icone: str = "📄", conteudo: str = "", tipo: str = "nota",
                     pai: str | None = None, chave: str | None = None, ordem: float | None = None) -> dict:
        with self._trava:
            if ordem is None:
                r = self._q("SELECT coalesce(max(ordem), 0) AS m FROM paginas WHERE pai IS ?", (pai,))
                ordem = r[0]["m"] + 1
            pid, quando = novo_id(), agora()
            self._q("INSERT INTO paginas (id, pai, titulo, icone, conteudo, tipo, chave, ordem, criada, atualizada) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (pid, pai, titulo, icone or "📄", conteudo, tipo, chave, ordem, quando, quando))
            return self.pagina(pid)

    def atualizar_pagina(self, pid: str, **campos) -> dict | None:
        campos = {k: v for k, v in campos.items() if k in EDITAVEIS}
        if campos:
            if "pai" in campos and campos["pai"] and self._dentro_de(campos["pai"], pid):
                campos.pop("pai")  # uma página não pode ir para dentro dela mesma
            sets = ", ".join(f"{k} = ?" for k in campos)
            self._q(f"UPDATE paginas SET {sets}, atualizada = ?, versao = versao + 1 WHERE id = ?",
                    (*campos.values(), agora(), pid))
        return self.pagina(pid)

    def _dentro_de(self, candidata: str, pid: str) -> bool:
        """candidata é pid ou fica dentro dela?"""
        vistos = set()
        while candidata and candidata not in vistos:
            if candidata == pid:
                return True
            vistos.add(candidata)
            r = self._q("SELECT pai FROM paginas WHERE id = ?", (candidata,))
            candidata = r[0]["pai"] if r else None
        return False

    def acrescentar(self, pid: str, markdown: str) -> dict | None:
        """Põe um texto no fim da página (é assim que a Babuxca escreve no caderno)."""
        with self._trava:
            p = self.pagina(pid)
            if not p:
                return None
            atual = p["conteudo"].rstrip()
            novo = (atual + "\n\n" + markdown.strip()) if atual else markdown.strip()
            return self.atualizar_pagina(pid, conteudo=novo)

    def apagar_pagina(self, pid: str):
        """Manda a página (e as que estão dentro dela) para a lixeira."""
        quando = agora()
        with self._trava:
            pendentes = [pid]
            while pendentes:
                atual = pendentes.pop()
                self._q("UPDATE paginas SET apagada = ? WHERE id = ? AND apagada IS NULL", (quando, atual))
                pendentes += [r["id"] for r in self._q("SELECT id FROM paginas WHERE pai = ? AND apagada IS NULL",
                                                       (atual,))]

    def lixeira(self) -> list[dict]:
        return self._q("SELECT id, titulo, icone, apagada FROM paginas WHERE apagada IS NOT NULL "
                       "ORDER BY apagada DESC")

    def restaurar_pagina(self, pid: str) -> dict | None:
        with self._trava:
            r = self._q("SELECT apagada, pai FROM paginas WHERE id = ?", (pid,))
            if not r or not r[0]["apagada"]:
                return self.pagina(pid)
            # volta junto com as que foram apagadas no mesmo momento; se a página-mãe continua apagada, vai para a raiz
            self._q("UPDATE paginas SET apagada = NULL WHERE apagada = ?", (r[0]["apagada"],))
            pai = r[0]["pai"]
            if pai and not self.pagina(pai):
                self._q("UPDATE paginas SET pai = NULL WHERE id = ?", (pid,))
            return self.pagina(pid)

    def apagar_de_vez(self, pid: str):
        self._q("DELETE FROM paginas WHERE id = ? AND apagada IS NOT NULL", (pid,))

    def buscar(self, texto: str, limite: int = 20) -> list[dict]:
        """Busca sem diferenciar maiúsculas (o LIKE do SQLite só faz isso com letras latinas)."""
        alvo = texto.casefold().strip()
        if not alvo:
            return []
        achados = []
        for p in self._q("SELECT id, titulo, icone, conteudo FROM paginas WHERE apagada IS NULL "
                         "ORDER BY atualizada DESC"):
            titulo, conteudo = p["titulo"].casefold(), p["conteudo"].casefold()
            if alvo in titulo or alvo in conteudo:
                i = conteudo.find(alvo)
                trecho = ""
                if i >= 0:
                    inicio = max(0, i - 40)
                    trecho = ("…" if inicio else "") + p["conteudo"][inicio:i + len(alvo) + 60].replace("\n", " ")
                achados.append({"id": p["id"], "titulo": p["titulo"], "icone": p["icone"], "trecho": trecho,
                                "no_titulo": alvo in titulo})
        achados.sort(key=lambda a: not a["no_titulo"])
        return achados[:limite]

    # ------------------------------------------------------------ conversas
    def listar_conversas(self, limite: int = 40) -> list[dict]:
        return self._q("SELECT c.*, (SELECT count(*) FROM mensagens m WHERE m.conversa = c.id) AS n "
                       "FROM conversas c ORDER BY atualizada DESC LIMIT ?", (limite,))

    def conversa(self, cid: str, com_mensagens: bool = False) -> dict | None:
        r = self._q("SELECT * FROM conversas WHERE id = ?", (cid,))
        if not r:
            return None
        c = r[0]
        if com_mensagens:
            c["mensagens"] = [{**m, "extras": json.loads(m["extras"] or "{}")} for m in
                              self._q("SELECT id, papel, conteudo, extras, criada FROM mensagens "
                                      "WHERE conversa = ? ORDER BY id", (cid,))]
        return c

    def criar_conversa(self, modo: str = "conversa", topico: str | None = None, titulo: str = "Nova conversa",
                       pagina: str | None = None) -> dict:
        cid, quando = novo_id(), agora()
        self._q("INSERT INTO conversas (id, titulo, modo, topico, pagina, criada, atualizada) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)", (cid, titulo, modo, topico, pagina, quando, quando))
        return self.conversa(cid)

    def atualizar_conversa(self, cid: str, **campos) -> dict | None:
        campos = {k: v for k, v in campos.items() if k in {"titulo", "pagina"}}
        if campos:
            sets = ", ".join(f"{k} = ?" for k in campos)
            self._q(f"UPDATE conversas SET {sets} WHERE id = ?", (*campos.values(), cid))
        return self.conversa(cid)

    def adicionar_mensagem(self, cid: str, papel: str, conteudo: str, extras: dict | None = None) -> int:
        quando = agora()
        with self._trava:
            cur = self._db.execute("INSERT INTO mensagens (conversa, papel, conteudo, extras, criada) "
                                   "VALUES (?, ?, ?, ?, ?)",
                                   (cid, papel, conteudo, json.dumps(extras or {}, ensure_ascii=False), quando))
            self._db.execute("UPDATE conversas SET atualizada = ? WHERE id = ?", (quando, cid))
            self._db.commit()
            return cur.lastrowid

    def mensagem(self, mid: int) -> dict | None:
        r = self._q("SELECT * FROM mensagens WHERE id = ?", (mid,))
        if not r:
            return None
        return {**r[0], "extras": json.loads(r[0]["extras"] or "{}")}

    def historico(self, cid: str, limite: int = 12, com_correcoes: bool = False) -> list[dict]:
        """As últimas mensagens, no formato que a professora usa ({role, content}).

        `com_correcoes`: cada mensagem do aluno leva junto as correções que a revisão fez nela (para as anotações,
        que precisam saber quais erros ele cometeu de verdade)."""
        linhas = self._q("SELECT papel, conteudo, extras FROM mensagens WHERE conversa = ? ORDER BY id DESC LIMIT ?",
                         (cid, limite))
        saida = []
        for m in reversed(linhas):
            conteudo = m["conteudo"]
            if com_correcoes and m["papel"] == "user":
                erros = json.loads(m["extras"] or "{}").get("erros") or []
                if erros:
                    itens = "; ".join(f"«{e.get('trecho', '')}» → «{e.get('correcao', '')}» ({e.get('explicacao', '')})"
                                      for e in erros)
                    conteudo += f"\n[Correções da revisão: {itens}]"
            saida.append({"role": m["papel"], "content": conteudo})
        return saida

    def erros_da_conversa(self, cid: str, limite: int = 12) -> list[dict]:
        """Os erros que a revisão achou nas últimas mensagens do aluno ({trecho, correcao, explicacao...})."""
        linhas = self._q("SELECT extras FROM mensagens WHERE conversa = ? AND papel = 'user' ORDER BY id DESC LIMIT ?",
                         (cid, limite))
        return [e for m in linhas for e in (json.loads(m["extras"] or "{}").get("erros") or [])]

    def apagar_conversa(self, cid: str):
        with self._trava:
            self._q("DELETE FROM mensagens WHERE conversa = ?", (cid,))
            self._q("DELETE FROM conversas WHERE id = ?", (cid,))
