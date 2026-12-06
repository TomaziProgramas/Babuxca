"""Babuxca: servidor local do app (caderno de anotações + conversa com a professora de russo).

Abra pelo "Babuxca.bat", que liga o Ollama e o Neo4j antes. Para testar sozinho:
    python -m babuxca.servidor [--porta 8600] [--db arquivo.db] [--aluno nome]

As respostas longas (conversa, aula, anotações) vão para o navegador aos pedaços, como eventos
"data: {...}" (o mesmo formato do Server-Sent Events).
"""
import argparse
import json
import re
import sys
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from professora import config, morfologia
from professora.tutor import NOME, Professora

from . import anotacoes
from .anotacoes import APELIDO
from .caderno import Caderno

WEB = Path(__file__).resolve().parent / "web"
TIPOS = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".js": "text/javascript; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png",
         ".ico": "image/x-icon", ".json": "application/json; charset=utf-8", ".woff2": "font/woff2"}


class Desligada(Exception):
    """O Neo4j ou o Ollama não responderam."""


class Babuxca:
    """O estado do app: o caderno (SQLite) e a professora (Neo4j + Ollama)."""

    def __init__(self, db: str, aluno: str | None = None):
        self.caderno = Caderno(db)
        self.aluno = aluno
        self.prof: Professora | None = None
        self.erro = ""
        self._trava_conexao = threading.Lock()
        self.trava_ia = threading.Lock()  # uma tarefa do Qwen por vez: a placa de vídeo é uma só
        anotacoes.garantir_estrutura(self.caderno, None)
        self.professora(obrigatoria=False)

    def professora(self, obrigatoria: bool = True) -> Professora | None:
        with self._trava_conexao:
            if self.prof is None:
                try:
                    self.prof = Professora(aluno=self.aluno)
                    anotacoes.garantir_estrutura(self.caderno, self.prof)
                    self.erro = ""
                except Exception as e:  # Neo4j desligado, por exemplo
                    self.erro = f"{type(e).__name__}: {e}"
            if self.prof is None and obrigatoria:
                raise Desligada(self.erro)
            return self.prof

    # ------------------------------------------------------------ ajudantes
    def fichas(self, ids: list[str]) -> list[dict]:
        """Tópicos usados numa resposta, com a página da ficha (para os atalhos embaixo da mensagem)."""
        prof = self.prof
        saida = []
        for tid in ids or []:
            ficha = self.caderno.pagina_por_chave(f"topico:{tid}")
            saida.append({"id": tid, "titulo": prof.topicos.get(tid, tid) if prof else tid,
                          "pagina": ficha["id"] if ficha and not ficha["apagada"] else None})
        return saida

    @staticmethod
    def resumo_pagina(p: dict | None, detalhe: str = "") -> dict | None:
        if not p:
            return None
        return {"id": p["id"], "titulo": p["titulo"], "icone": p["icone"], "detalhe": detalhe}

    def estado(self) -> dict:
        prof = self.professora(obrigatoria=False)
        proximo = None
        topicos = []
        if prof:
            try:
                topicos = [{"id": t, "titulo": titulo} for t, titulo in prof.topicos.items()]
                proximo = prof.g.proximo_topico(prof.aluno)
            except Exception as e:
                self.erro = f"{type(e).__name__}: {e}"
        return {"nome": APELIDO, "nome_ru": NOME, "conectado": prof is not None and not self.erro, "erro": self.erro,
                "paginas": self.caderno.listar_paginas(), "conversas": self.caderno.listar_conversas(),
                "topicos": topicos, "proximo": proximo}


class Pedido(BaseHTTPRequestHandler):
    app: Babuxca  # definido em principal()
    server_version = "Babuxca/1.0"

    # ------------------------------------------------------------ infraestrutura
    def log_message(self, formato, *args):  # sem uma linha por pedido no console
        pass

    def _json(self, dados, status: int = 200):
        corpo = json.dumps(dados, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(corpo)

    def _corpo(self) -> dict:
        tamanho = int(self.headers.get("Content-Length") or 0)
        if not tamanho:
            return {}
        return json.loads(self.rfile.read(tamanho).decode("utf-8") or "{}")

    def _arquivo(self, caminho: str):
        alvo = (WEB / caminho).resolve()
        if not alvo.is_relative_to(WEB) or not alvo.is_file():
            self.send_error(404)
            return
        corpo = alvo.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", TIPOS.get(alvo.suffix, "application/octet-stream"))
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(corpo)

    def _inicio_fluxo(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self._caiu = False

    def _evento(self, dados: dict):
        """Manda um pedaço da resposta. Se o navegador fechou, o trabalho continua (e é salvo) do mesmo jeito."""
        if self._caiu:
            return
        try:
            self.wfile.write(("data: " + json.dumps(dados, ensure_ascii=False, default=str) + "\n\n").encode("utf-8"))
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            self._caiu = True

    ROTAS = [
        ("GET", r"/api/estado", "estado"),
        ("GET", r"/api/paginas", "listar_paginas"),
        ("POST", r"/api/paginas", "criar_pagina"),
        ("GET", r"/api/paginas/(\w+)", "ler_pagina"),
        ("PATCH", r"/api/paginas/(\w+)", "mudar_pagina"),
        ("DELETE", r"/api/paginas/(\w+)", "apagar_pagina"),
        ("POST", r"/api/paginas/(\w+)/acrescentar", "acrescentar"),
        ("POST", r"/api/paginas/(\w+)/restaurar", "restaurar"),
        ("GET", r"/api/lixeira", "lixeira"),
        ("DELETE", r"/api/lixeira/(\w+)", "apagar_de_vez"),
        ("GET", r"/api/buscar", "buscar"),
        ("GET", r"/api/conversas", "listar_conversas"),
        ("GET", r"/api/conversas/(\w+)", "ler_conversa"),
        ("PATCH", r"/api/conversas/(\w+)", "mudar_conversa"),
        ("DELETE", r"/api/conversas/(\w+)", "apagar_conversa"),
        ("GET", r"/api/progresso", "progresso"),
        ("GET", r"/api/palavra", "palavra"),
        ("GET", r"/api/converter", "converter"),
        ("POST", r"/api/vocabulario", "vocabulario"),
        ("POST", r"/api/chat", "chat"),
        ("POST", r"/api/aula", "aula"),
        ("POST", r"/api/escrever", "escrever"),
    ]

    def _despachar(self, metodo: str):
        url = urlparse(self.path)
        caminho = url.path
        self.consulta = {k: v[0] for k, v in parse_qs(url.query).items()}
        if metodo == "GET" and not caminho.startswith("/api/"):
            if caminho in ("/", "/index.html"):
                return self._arquivo("index.html")
            if caminho.startswith("/web/"):
                return self._arquivo(caminho[len("/web/"):])
            return self.send_error(404)
        for m, padrao, nome in self.ROTAS:
            achado = re.fullmatch(padrao, caminho)
            if m == metodo and achado:
                try:
                    return getattr(self, "r_" + nome)(*achado.groups())
                except Desligada as e:
                    return self._json({"erro": "A professora está desligada (Neo4j ou Ollama). Abra pelo "
                                               f"Babuxca.bat. Detalhe: {e}"}, 503)
                except Exception as e:
                    traceback.print_exc()
                    try:
                        return self._json({"erro": f"{type(e).__name__}: {e}"}, 500)
                    except Exception:
                        return None
        self._json({"erro": "não encontrado"}, 404)

    def do_GET(self):
        self._despachar("GET")

    def do_POST(self):
        self._despachar("POST")

    def do_PATCH(self):
        self._despachar("PATCH")

    def do_DELETE(self):
        self._despachar("DELETE")

    # ------------------------------------------------------------ estado, páginas e busca
    def r_estado(self):
        self._json(self.app.estado())

    def r_listar_paginas(self):
        self._json(self.app.caderno.listar_paginas())

    def r_criar_pagina(self):
        d = self._corpo()
        p = self.app.caderno.criar_pagina(d.get("titulo", ""), d.get("icone") or "📄", d.get("conteudo", ""),
                                          pai=d.get("pai"))
        self._json(p, 201)

    def r_ler_pagina(self, pid):
        p = self.app.caderno.pagina(pid)
        if not p:
            return self._json({"erro": "página não encontrada"}, 404)
        p["filhas"] = self.app.caderno.filhas(pid)
        self._json(p)

    def r_mudar_pagina(self, pid):
        d = self._corpo()
        cad = self.app.caderno
        p = cad.pagina(pid)
        if not p:
            return self._json({"erro": "página não encontrada"}, 404)
        # o navegador manda a versão que ele tem; se a Babuxca escreveu na página nesse meio-tempo, ele junta antes
        if "conteudo" in d and "versao" in d and d["versao"] != p["versao"] and not d.get("forcar"):
            return self._json({"erro": "conflito", "pagina": p}, 409)
        self._json(cad.atualizar_pagina(pid, **{k: v for k, v in d.items() if k not in ("versao", "forcar")}))

    def r_apagar_pagina(self, pid):
        self.app.caderno.apagar_pagina(pid)
        self._json({"ok": True})

    def r_acrescentar(self, pid):
        d = self._corpo()
        p = anotacoes.guardar_mensagem(self.app.caderno, pid, d.get("conteudo", ""))
        if not p:
            return self._json({"erro": "página não encontrada"}, 404)
        self._json(p)

    def r_restaurar(self, pid):
        self._json(self.app.caderno.restaurar_pagina(pid))

    def r_lixeira(self):
        self._json(self.app.caderno.lixeira())

    def r_apagar_de_vez(self, pid):
        self.app.caderno.apagar_de_vez(pid)
        self._json({"ok": True})

    def r_buscar(self):
        self._json(self.app.caderno.buscar(self.consulta.get("q", "")))

    # ------------------------------------------------------------ conversas
    def r_listar_conversas(self):
        self._json(self.app.caderno.listar_conversas())

    def r_ler_conversa(self, cid):
        c = self.app.caderno.conversa(cid, com_mensagens=True)
        if not c:
            return self._json({"erro": "conversa não encontrada"}, 404)
        for m in c["mensagens"]:
            if m["papel"] == "assistant" and m["extras"].get("material"):
                m["extras"]["material"] = self.app.fichas(m["extras"]["material"])
        self._json(c)

    def r_mudar_conversa(self, cid):
        self._json(self.app.caderno.atualizar_conversa(cid, **self._corpo()))

    def r_apagar_conversa(self, cid):
        self.app.caderno.apagar_conversa(cid)
        self._json({"ok": True})

    # ------------------------------------------------------------ progresso e dicionário
    def r_progresso(self):
        prof = self.app.professora()
        prog = prof.g.progresso(prof.aluno)
        estudados = {t["id"] for t in prog["topicos"] if t["vezes"]}
        for t in prog["topicos"]:
            ficha = self.app.caderno.pagina_por_chave(f"topico:{t['id']}")
            t["pagina"] = ficha["id"] if ficha and not ficha["apagada"] else None
        self._json({"progresso": prog, "revisar": prof.g.topicos_para_revisar(prof.aluno, 5),
                    "proximo": prof.g.proximo_topico(prof.aluno), "estudados": sorted(estudados)})

    def r_palavra(self):
        palavra = self.consulta.get("q", "").strip()
        if morfologia.russo_em_letras_latinas(palavra):
            palavra = morfologia.latino_para_cirilico(palavra)
        self._json({"palavra": palavra, "markdown": morfologia.tabela(palavra) if palavra else ""})

    def r_converter(self):
        self._json({"texto": morfologia.latino_para_cirilico(self.consulta.get("q", ""))})

    def r_vocabulario(self):
        prof = self.app.professora()
        with self.app.trava_ia:
            r = anotacoes.adicionar_palavra(self.app.caderno, prof, self._corpo().get("palavra", ""))
        self._json({"palavra": r["palavra"], "nova": r["nova"], "pagina": Babuxca.resumo_pagina(r["pagina"])})

    # ------------------------------------------------------------ conversa com a Babuxca (aos pedaços)
    def r_chat(self):
        d = self._corpo()
        self._inicio_fluxo()
        try:
            prof = self.app.professora()
            with self.app.trava_ia:
                self._conversar(prof, d)
        except Desligada as e:
            self._evento({"tipo": "erro", "texto": "A professora está desligada (Neo4j ou Ollama). Feche e abra "
                                                   f"pelo Babuxca.bat. Detalhe: {e}"})
        except Exception as e:
            traceback.print_exc()
            self._evento({"tipo": "erro", "texto": f"Algo deu errado: {type(e).__name__}: {e}"})

    def _conversa_da_vez(self, d: dict, titulo: str) -> dict:
        cad = self.app.caderno
        conversa = cad.conversa(d["conversa"]) if d.get("conversa") else None
        if not conversa:
            conversa = cad.criar_conversa("conversa", titulo=titulo)
            self._evento({"tipo": "conversa", "conversa": conversa})
        elif conversa["titulo"] == "Nova conversa":
            conversa = cad.atualizar_conversa(conversa["id"], titulo=titulo)
            self._evento({"tipo": "conversa", "conversa": conversa})
        return conversa

    def _conversar(self, prof: Professora, d: dict):
        cad = self.app.caderno
        entrada = (d.get("texto") or "").strip()
        if not entrada:
            return self._evento({"tipo": "erro", "texto": "Mensagem vazia."})
        # russo digitado com letras latinas ('ya lyublyu kofe') vira cirílico, como no app antigo
        if d.get("converter"):
            texto = morfologia.latino_para_cirilico(entrada)
        else:
            texto = morfologia.russo_em_letras_latinas(entrada) or entrada
        conversa = self._conversa_da_vez(d, re.sub(r"\s+", " ", texto)[:60])
        cid, modo, topico = conversa["id"], conversa["modo"], conversa["topico"]
        convertido = entrada if texto != entrada else None
        self._evento({"tipo": "aluno", "texto": texto, "convertido_de": convertido})
        historico = cad.historico(cid)
        pagina = cad.pagina(d["pagina"]) if d.get("pagina") else None

        if d.get("acao") == "anotar" or (modo == "conversa" and anotacoes.eh_pedido_de_anotacao(texto)):
            # a página aberta só entra se o aluno pediu para ler ou falou dela ("resume esta página"):
            # sem isso, a anotação é sobre a conversa (e não uma cópia da página que estava na tela)
            sobre_a_pagina = pagina if pagina and (d.get("ler_pagina") or anotacoes.fala_da_pagina(texto)) else None
            return self._anotar(prof, conversa, texto, cad.historico(cid, com_correcoes=True), sobre_a_pagina,
                                convertido)

        extra = ""
        if pagina and d.get("ler_pagina"):
            extra = (f"o aluno está com a página «{pagina['titulo']}» do caderno aberta e pediu que você a leia. "
                     f"Conteúdo da página:\n{pagina['conteudo'][:2500]}")
        self._evento({"tipo": "status", "texto": "Revisando o seu russo…" if morfologia.tem_cirilico(texto)
                      else "Procurando o material…"})
        analise, usados, stream = prof.processar(texto, historico, modo, topico, contexto_extra=extra)
        erros = analise.get("erros", [])
        corrigida = analise.get("frase_corrigida") if erros else ""
        self._evento({"tipo": "analise", "erros": erros, "frase_corrigida": corrigida})
        gerada = ""
        for parte in stream:
            gerada += parte
            self._evento({"tipo": "token", "texto": parte})
        self._evento({"tipo": "status", "texto": "Conferindo o meu russo…"})
        resposta, correcoes = prof.finalizar(texto, gerada, modo)
        nota = prof.nota_autocorrecao(correcoes) if correcoes else ""
        feitas = []  # as páginas em que ela escreveu (vão também para a mensagem, e aparecem ao reabrir a conversa)
        p = anotacoes.anotar_erros(cad, prof, erros, texto)
        if p:
            feitas.append(Babuxca.resumo_pagina(p, f"{len(erros)} {'erro' if len(erros) == 1 else 'erros'}"))
        if modo == "aula" and conversa.get("pagina"):
            p = anotacoes.anotar_na_aula(cad, conversa["pagina"], texto, erros, resposta)
            if p:
                feitas.append(Babuxca.resumo_pagina(p, "aula"))
        try:
            novas = anotacoes.anotar_vocabulario(cad, prof, texto, resposta)
        except Exception:
            traceback.print_exc()
            novas = []
        if novas:
            p = cad.pagina_por_chave("vocabulario")
            feitas.append(Babuxca.resumo_pagina(p, f"+{len(novas)} {'palavra' if len(novas) == 1 else 'palavras'}"))
        uid = cad.adicionar_mensagem(cid, "user", texto, {"erros": erros, "frase_corrigida": corrigida,
                                                          "convertido_de": convertido})
        aid = cad.adicionar_mensagem(cid, "assistant", resposta, {"material": usados, "nota": nota, "anotacoes": feitas})
        self._evento({"tipo": "fim", "resposta": resposta, "nota": nota, "material": self.app.fichas(usados),
                      "anotacoes": feitas, "ids": [uid, aid], "conversa": cad.conversa(cid)})

    def _anotar(self, prof: Professora, conversa: dict, pedido: str, historico: list[dict], pagina: dict | None,
                convertido: str | None):
        cad = self.app.caderno
        self._evento({"tipo": "status", "texto": "Escrevendo a anotação…"})
        gerada = ""
        for parte in anotacoes.escrever_anotacao(prof, pedido, historico, pagina if pagina else None):
            gerada += parte
            self._evento({"tipo": "token", "texto": parte})
        self._evento({"tipo": "status", "texto": "Conferindo o russo da anotação…"})
        citados = [e.get("trecho", "") for e in cad.erros_da_conversa(conversa["id"])]
        texto, correcoes = anotacoes.revisar_anotacao(prof, gerada, citados)
        titulo, corpo = anotacoes.separar_titulo(texto)
        nova = anotacoes.criar_pagina_de_anotacao(cad, titulo, corpo, f"a partir da conversa «{conversa['titulo']}»")
        resposta = (f"Prontinho! Anotei na página **[{nova['titulo']}](#p/{nova['id']})**, em 📝 Anotações. "
                    "Ela já está aberta para você ler. 📌")
        nota = prof.nota_autocorrecao(correcoes) if correcoes else ""
        uid = cad.adicionar_mensagem(conversa["id"], "user", pedido, {"convertido_de": convertido})
        feitas = [Babuxca.resumo_pagina(nova, "nova página")]
        aid = cad.adicionar_mensagem(conversa["id"], "assistant", resposta, {"nota": nota, "pagina_criada": nova["id"],
                                                                             "anotacoes": feitas})
        self._evento({"tipo": "fim", "resposta": resposta, "nota": nota, "material": [],
                      "anotacoes": feitas, "abrir": nova["id"],
                      "ids": [uid, aid], "conversa": cad.conversa(conversa["id"])})

    def r_aula(self):
        d = self._corpo()
        self._inicio_fluxo()
        try:
            prof = self.app.professora()
            with self.app.trava_ia:
                self._dar_aula(prof, d.get("topico"))
        except Desligada as e:
            self._evento({"tipo": "erro", "texto": f"A professora está desligada (Neo4j ou Ollama). Detalhe: {e}"})
        except Exception as e:
            traceback.print_exc()
            self._evento({"tipo": "erro", "texto": f"Algo deu errado: {type(e).__name__}: {e}"})

    def _dar_aula(self, prof: Professora, topico: str | None):
        cad = self.app.caderno
        if topico not in prof.topicos:
            return self._evento({"tipo": "erro", "texto": "Tópico desconhecido."})
        pagina = anotacoes.criar_pagina_da_aula(cad, prof, topico)
        conversa = cad.criar_conversa("aula", topico, f"Aula: {prof.topicos[topico]}", pagina["id"])
        self._evento({"tipo": "conversa", "conversa": conversa, "pagina": Babuxca.resumo_pagina(pagina)})
        pedido, stream = prof.iniciar_aula(topico)
        self._evento({"tipo": "aluno", "texto": pedido, "convertido_de": None})
        gerada = ""
        for parte in stream:
            gerada += parte
            self._evento({"tipo": "token", "texto": parte})
        self._evento({"tipo": "status", "texto": "Conferindo o meu russo…"})
        resposta, correcoes = prof.finalizar(pedido, gerada, "aula")
        nota = prof.nota_autocorrecao(correcoes) if correcoes else ""
        uid = cad.adicionar_mensagem(conversa["id"], "user", pedido, {})
        p = cad.acrescentar(pagina["id"], resposta)
        feitas = [Babuxca.resumo_pagina(p, "aula")]
        aid = cad.adicionar_mensagem(conversa["id"], "assistant", resposta, {"material": [topico], "nota": nota,
                                                                             "anotacoes": feitas})
        self._evento({"tipo": "fim", "resposta": resposta, "nota": nota, "material": self.app.fichas([topico]),
                      "anotacoes": feitas, "abrir": pagina["id"], "ids": [uid, aid],
                      "conversa": cad.conversa(conversa["id"])})

    def r_escrever(self):
        """✨ Babuxca escreve: um trecho para pôr no meio de uma página (o navegador insere e salva)."""
        d = self._corpo()
        self._inicio_fluxo()
        try:
            prof = self.app.professora()
            pagina = self.app.caderno.pagina(d.get("pagina", "")) or {"titulo": "", "conteudo": ""}
            if d.get("conteudo") is not None:
                pagina = {**pagina, "conteudo": d["conteudo"]}  # o que está na tela, mesmo se ainda não salvo
            with self.app.trava_ia:
                gerada = ""
                for parte in anotacoes.escrever_anotacao(prof, d.get("pedido", ""), [], pagina, trecho=True):
                    gerada += parte
                    self._evento({"tipo": "token", "texto": parte})
                self._evento({"tipo": "status", "texto": "Conferindo o russo…"})
                texto, correcoes = anotacoes.revisar_anotacao(prof, gerada)
            self._evento({"tipo": "fim", "markdown": texto,
                          "nota": prof.nota_autocorrecao(correcoes) if correcoes else ""})
        except Desligada as e:
            self._evento({"tipo": "erro", "texto": f"A professora está desligada (Neo4j ou Ollama). Detalhe: {e}"})
        except Exception as e:
            traceback.print_exc()
            self._evento({"tipo": "erro", "texto": f"Algo deu errado: {type(e).__name__}: {e}"})


def principal():
    args = argparse.ArgumentParser(description="Babuxca: caderno + conversa com a professora de russo")
    args.add_argument("--porta", type=int, default=config.BABUXCA_PORTA)
    args.add_argument("--db", default=config.BABUXCA_DB, help="arquivo do caderno (SQLite)")
    args.add_argument("--aluno", default=None, help="nome do aluno no grafo (para testes)")
    a = args.parse_args()
    Pedido.app = Babuxca(a.db, a.aluno)
    servidor = ThreadingHTTPServer(("127.0.0.1", a.porta), Pedido)
    servidor.daemon_threads = True
    estado = "conectada" if Pedido.app.prof else f"SEM a professora ({Pedido.app.erro})"
    print(f"{APELIDO} rodando em http://localhost:{a.porta} ({estado}). Feche esta janela para desligar.",
          flush=True)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    sys.exit(principal())
