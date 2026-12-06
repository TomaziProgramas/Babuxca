"""Professora de russo: interface de chat (Streamlit).

Para abrir, use o "Iniciar Professora.bat" (ele liga o Neo4j e o Ollama antes).
"""
import streamlit as st

from professora import morfologia
from professora.tutor import Professora

st.set_page_config(page_title="Professora de Russo", page_icon="🪆", layout="wide")


@st.cache_resource
def carregar_professora() -> Professora:
    return Professora()


try:
    prof = carregar_professora()
except Exception as erro:  # Neo4j ou Ollama desligados
    st.error("Não consegui conectar ao Neo4j ou ao Ollama. Feche esta aba e abra pelo "
             f"**Iniciar Professora.bat**.\n\nDetalhe técnico: `{erro}`")
    st.stop()

ss = st.session_state
ss.setdefault("mensagens", [])      # [{"role", "content", "correcoes"?, "material"?}]
ss.setdefault("topico_aula", None)
AVATAR = {"user": "🧑‍🎓", "assistant": "👩‍🏫"}


def historico_llm() -> list[dict]:
    return [{"role": m["role"], "content": m["content"]} for m in ss.mensagens]


def mostrar_resposta(stream, mensagem: str, modo: str) -> tuple[str, str]:
    """Mostra a resposta enquanto é gerada; depois a professora confere o próprio russo (e, na conversa,
    garante a tradução). Se algo mudou, o texto na tela é trocado pela versão final."""
    caixa = st.empty()
    gerada = caixa.write_stream(stream)
    with st.spinner("Conferindo o meu russo…"):
        resposta, correcoes = prof.finalizar(mensagem, gerada, modo)
    if resposta != gerada:
        caixa.markdown(resposta)
    nota = prof.nota_autocorrecao(correcoes) if correcoes else ""
    if nota:
        st.caption(nota)
    return resposta, nota


# ------------------------------------------------------------------ barra lateral
with st.sidebar:
    st.title("🪆 Professora de Russo")
    modo = st.radio("Modo", ["Conversa", "Aula"], horizontal=True)
    if modo == "Aula":
        proximo = prof.g.proximo_topico(prof.aluno)
        ids = list(prof.topicos)
        escolhido = st.selectbox("Tópico", ids, index=ids.index(proximo["id"]) if proximo else 0,
                                 format_func=lambda i: prof.topicos[i])
        if proximo:
            st.caption(f"Próximo da trilha: **{proximo['titulo']}**")
        if st.button("📘 Começar aula", use_container_width=True, type="primary"):
            ss.mensagens = []
            ss.topico_aula = escolhido
            ss.iniciar_aula = True
    converter = st.toggle("Digitar russo com letras latinas",
                          help="Converte, por exemplo, 'ya chitayu knigu' em 'я читаю книгу'. "
                               "Desligue para escrever em português.")
    if st.button("🧹 Nova conversa", use_container_width=True):
        ss.mensagens = []
        ss.topico_aula = None
        st.rerun()

    st.divider()
    caixa_progresso = st.container()  # preenchida no fim, para já incluir a última mensagem
    st.divider()
    st.subheader("🔎 Consultar palavra")
    palavra = st.text_input("Declinação ou conjugação verificada", placeholder="ex.: книга, делать, novyy")
    if palavra:
        st.markdown(morfologia.tabela(palavra))

# ------------------------------------------------------------------ área principal
em_aula = modo == "Aula" and ss.topico_aula
st.header(f"📘 {prof.topicos[ss.topico_aula]}" if em_aula else "💬 Conversa")
if not ss.mensagens and not ss.get("iniciar_aula"):
    if modo == "Aula":
        st.info("Escolha um tópico na barra lateral e clique em **Começar aula**.")
    else:
        st.info("Escreva em russo para conversar (eu corrijo os erros), ou pergunte qualquer coisa em "
                "português. Exemplo: **Привет! Как дела?** ou *qual a diferença entre ты e вы?*")

for m in ss.mensagens:
    with st.chat_message(m["role"], avatar=AVATAR[m["role"]]):
        st.markdown(m["content"])
        if m.get("correcoes"):
            st.info(m["correcoes"])
        if m.get("nota"):
            st.caption(m["nota"])
        if m.get("material"):
            st.caption("📚 Material do grafo: " + ", ".join(prof.topicos.get(t, t) for t in m["material"]))

if ss.pop("iniciar_aula", False) and ss.topico_aula:
    pedido, stream = prof.iniciar_aula(ss.topico_aula)
    with st.chat_message("user", avatar=AVATAR["user"]):
        st.markdown(pedido)
    with st.chat_message("assistant", avatar=AVATAR["assistant"]):
        resposta, nota = mostrar_resposta(stream, pedido, "aula")
    ss.mensagens += [{"role": "user", "content": pedido},
                     {"role": "assistant", "content": resposta, "material": [ss.topico_aula], "nota": nota}]

entrada = st.chat_input("Escreva em russo (ou pergunte em português)…")
if entrada:
    # Russo digitado com letras latinas ('ya lyublyu kofe') vira cirílico mesmo com a opção desligada.
    automatico = None if converter else morfologia.russo_em_letras_latinas(entrada)
    texto = morfologia.latino_para_cirilico(entrada) if converter else (automatico or entrada)
    modo_atual = "aula" if em_aula else "conversa"
    with st.chat_message("user", avatar=AVATAR["user"]):
        st.markdown(texto)
        if automatico:
            st.caption(f"Converti para cirílico (você escreveu: *{entrada}*).")
        with st.spinner("Revisando o seu russo…" if morfologia.tem_cirilico(texto) else "Procurando o material…"):
            analise, usados, stream = prof.processar(texto, historico_llm(), modo_atual,
                                                     ss.topico_aula if em_aula else None)
        correcoes = prof.correcoes_markdown(analise) if modo_atual == "conversa" else ""
        if correcoes:
            st.info(correcoes)
    with st.chat_message("assistant", avatar=AVATAR["assistant"]):
        resposta, nota = mostrar_resposta(stream, texto, modo_atual)
        if usados:
            st.caption("📚 Material do grafo: " + ", ".join(prof.topicos.get(t, t) for t in usados))
    ss.mensagens += [{"role": "user", "content": texto, "correcoes": correcoes},
                     {"role": "assistant", "content": resposta, "material": usados, "nota": nota}]

# ------------------------------------------------------------------ progresso (barra lateral)
with caixa_progresso:
    st.subheader("📈 Seu progresso")
    prog = prof.g.progresso(prof.aluno)
    total = len(prog["topicos"]) or 1
    st.progress(prog["estudados"] / total, text=f"{prog['estudados']} de {total} tópicos estudados")
    st.caption(f"Palavras do vocabulário que você já usou: {prog['palavras_usadas']} de "
               f"{prog['palavras_total']} · erros registrados: {prog['erros']}")
    revisar = prof.g.topicos_para_revisar(prof.aluno)
    if revisar:
        st.markdown("**Para revisar:** " + ", ".join(f"{r['titulo']} ({r['erros']})" for r in revisar))
