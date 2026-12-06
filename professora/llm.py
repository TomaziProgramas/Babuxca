"""Chamadas ao Ollama: conversa (Qwen) e embeddings (bge-m3)."""
import json
from collections.abc import Iterator

import ollama

from . import config

_cliente = ollama.Client(host=config.OLLAMA_HOST)


def _opcoes(temperatura: float, limite: int | None = None) -> dict:
    opcoes = {"temperature": temperatura, "num_ctx": config.NUM_CTX}
    if limite:
        opcoes["num_predict"] = limite  # máximo de tokens na resposta
    return opcoes


def responder_stream(mensagens: list[dict], temperatura: float = 0.6, limite: int | None = None) -> Iterator[str]:
    """Gera a resposta aos pedaços (para aparecer na tela enquanto é escrita)."""
    for parte in _cliente.chat(model=config.OLLAMA_MODEL, messages=mensagens, stream=True, think=False,
                               options=_opcoes(temperatura, limite), keep_alive="15m"):
        texto = parte.message.content
        if texto:
            yield texto


def responder(mensagens: list[dict], temperatura: float = 0.6, limite: int | None = None) -> str:
    return "".join(responder_stream(mensagens, temperatura, limite))


def analisar_json(mensagens: list[dict], esquema: dict, pensar: bool = False) -> dict:
    """Resposta estruturada: o Ollama obriga o modelo a seguir o esquema JSON."""
    r = _cliente.chat(model=config.OLLAMA_MODEL, messages=mensagens, stream=False, think=pensar,
                      format=esquema, options=_opcoes(0.0), keep_alive="15m")
    return json.loads(r.message.content)


def embeddings(textos: list[str]) -> list[list[float]]:
    """Vetores do bge-m3, calculados na CPU para deixar a GPU inteira para o Qwen."""
    r = _cliente.embed(model=config.EMBED_MODEL, input=textos, options={"num_gpu": 0}, keep_alive="30m")
    return [list(v) for v in r.embeddings]
