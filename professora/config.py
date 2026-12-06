"""Configurações lidas do arquivo .env na raiz do projeto."""
import os
from pathlib import Path

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parent.parent
load_dotenv(RAIZ / ".env")

NEO4J_URI = os.getenv("NEO4J_URI", "bolt://localhost:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "")

OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen3:14b")
EMBED_MODEL = os.getenv("EMBED_MODEL", "bge-m3")
# Tamanho do contexto do modelo (tokens). 8192 cabe na RTX 3060 de 12 GB.
NUM_CTX = int(os.getenv("NUM_CTX", "8192"))
# Se "true", o Qwen "pensa" antes de analisar os erros (mais lento, às vezes mais preciso).
ANALISE_PENSAR = os.getenv("ANALISE_PENSAR", "false").lower() == "true"

ALUNO = os.getenv("ALUNO", "Eu")
# "masculino", "feminino" ou vazio. Afeta o passado em russo: я читал (masc.) / я читала (fem.).
ALUNO_GENERO = os.getenv("ALUNO_GENERO", "").strip().lower()
PROFESSORA_NOME = os.getenv("PROFESSORA_NOME", "Бабушка (Babuxca)")

# Babuxca, o app com caderno de anotações: porta local e o arquivo onde ficam as páginas e as conversas
# (fora da pasta do código, junto com o Neo4j).
BABUXCA_PORTA = int(os.getenv("BABUXCA_PORTA", "8600"))
BABUXCA_DB = os.getenv("BABUXCA_DB", str(Path.home() / ".professora-russo" / "babuxca.db"))
