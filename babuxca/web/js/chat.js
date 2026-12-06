// O painel de conversa com a Babuxca (a parte mais importante do app).
import { api, fluxo } from "./api.js";
import { htmlMarkdown, escapar, textoSimples } from "./markdown.js";
import { el, icone, menu, aviso, confirmar, dataRelativa, flutuante, fecharFlutuante } from "./ui.js";

const TECLADO = [
  ["й", "ц", "у", "к", "е", "н", "г", "ш", "щ", "з", "х", "ъ"],
  ["ф", "ы", "в", "а", "п", "р", "о", "л", "д", "ж", "э"],
  ["я", "ч", "с", "м", "и", "т", "ь", "б", "ю", "ё"],
];

function hojePorExtenso() {
  return new Date().toLocaleDateString("pt-BR", { day: "numeric", month: "long", year: "numeric" });
}

export class Chat {
  constructor(raiz, app) {
    this.raiz = raiz;
    this.app = app;
    this.conversa = null;
    this.mensagens = [];
    this.ocupado = false;
    this.converter = localStorage.getItem("babuxca.converter") === "1";
    this.lerPagina = false;
    this.maiusculas = false;
    this.montar();
  }

  // ------------------------------------------------------------ estrutura
  montar() {
    this.$sub = el("span", { class: "chat-sub" }, "Conversa");
    this.$historico = el("button", { class: "icone-botao", title: "Conversas anteriores", "data-abre-flutuante": true,
      html: icone("historico"), onclick: (e) => this.mostrarHistorico(e.currentTarget) });
    const topo = el("header", { class: "chat-topo" },
      el("div", { class: "chat-quem" }, el("div", { class: "avatar" }, "Б"),
        el("div", { class: "chat-nome" }, el("b", {}, "Babuxca"), this.$sub)),
      el("div", { class: "chat-acoes" }, this.$historico,
        el("button", { class: "icone-botao", title: "Nova conversa", html: icone("nova"),
          onclick: () => this.nova("conversa") }),
        el("button", { class: "icone-botao", title: "Mais opções", "data-abre-flutuante": true, html: icone("pontos"),
          onclick: (e) => this.menuMais(e.currentTarget) })));
    this.$modos = el("div", { class: "chat-modos" },
      el("button", { class: "modo", "data-modo": "conversa", onclick: () => this.escolherModo("conversa") }, "💬 Conversa"),
      el("button", { class: "modo", "data-modo": "aula", onclick: () => this.escolherModo("aula") }, "📘 Aula"));
    this.$topico = el("select", { class: "seletor-topico", title: "Tópico da aula" });
    this.$barraAula = el("div", { class: "chat-aula", hidden: true }, this.$topico,
      el("button", { class: "botao primario", onclick: () => this.comecarAula(this.$topico.value) }, "Começar aula"));
    this.$aviso = el("div", { class: "chat-desligada", hidden: true });
    this.$mensagens = el("div", { class: "chat-mensagens" });

    this.$entrada = el("textarea", { class: "entrada", rows: 1, spellcheck: "false" });
    this.$entrada.addEventListener("input", () => { this.ajustarEntrada(); this.previa(); });
    this.$entrada.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
        e.preventDefault();
        this.enviar(this.$entrada.value);
      }
    });
    this.$enviar = el("button", { class: "enviar", title: "Enviar (Enter)", html: icone("enviar", 18),
      onclick: () => this.enviar(this.$entrada.value) });
    this.$latino = el("button", { class: "ferramenta texto" + (this.converter ? " ligada" : ""),
      title: "Digitar russo com letras latinas (ya chitayu → я читаю)", onclick: () => this.alternarLatino() }, "abc→абв");
    this.$anexo = el("button", { class: "ferramenta", title: "A Babuxca lê a página aberta junto com a sua mensagem",
      html: icone("pagina"), onclick: () => this.alternarLeitura() });
    this.$chipAnexo = el("div", { class: "chip-anexo", hidden: true });
    this.$previa = el("div", { class: "previa", hidden: true });
    this.$teclado = this.montarTeclado();
    const caixa = el("div", { class: "compositor-caixa" }, this.$entrada,
      el("div", { class: "compositor-ferramentas" },
        el("button", { class: "ferramenta", title: "Teclado russo na tela", html: icone("teclado"),
          onclick: () => { this.$teclado.hidden = !this.$teclado.hidden; this.$entrada.focus(); } }),
        this.$latino, this.$anexo, el("span", { class: "espaco" }), this.$enviar));
    const compositor = el("footer", { class: "chat-compositor" }, this.$chipAnexo, this.$previa, caixa, this.$teclado,
      el("div", { class: "compositor-dica" }, "Enter envia · Shift + Enter quebra a linha · selecione uma palavra russa para consultar"));
    this.raiz.replaceChildren(topo, this.$modos, this.$barraAula, this.$aviso, this.$mensagens, compositor);
    this.atualizarModo();
  }

  montarTeclado() {
    const t = el("div", { class: "teclado-ru", hidden: true });
    const desenhar = () => {
      t.replaceChildren(...TECLADO.map((linha) => el("div", { class: "teclado-linha" }, linha.map((l) =>
        el("button", { class: "tecla", onmousedown: (e) => e.preventDefault(),
          onclick: () => this.inserir(this.maiusculas ? l.toUpperCase() : l) }, this.maiusculas ? l.toUpperCase() : l)))),
      el("div", { class: "teclado-linha" },
        el("button", { class: "tecla larga" + (this.maiusculas ? " ligada" : ""), onmousedown: (e) => e.preventDefault(),
          onclick: () => { this.maiusculas = !this.maiusculas; desenhar(); } }, "⇧"),
        el("button", { class: "tecla espaco", onmousedown: (e) => e.preventDefault(), onclick: () => this.inserir(" ") }, "espaço"),
        el("button", { class: "tecla larga", onmousedown: (e) => e.preventDefault(), onclick: () => this.apagarLetra() }, "⌫")));
    };
    desenhar();
    return t;
  }

  inserir(texto) {
    const ta = this.$entrada;
    const ini = ta.selectionStart;
    ta.setRangeText(texto, ini, ta.selectionEnd, "end");
    ta.focus();
    if (this.maiusculas && texto !== " ") { this.maiusculas = false; this.$teclado.replaceWith(this.$teclado = this.montarTeclado()); this.$teclado.hidden = false; }
    this.ajustarEntrada();
  }

  apagarLetra() {
    const ta = this.$entrada;
    const ini = ta.selectionStart;
    if (ini === ta.selectionEnd && ini > 0) ta.setRangeText("", ini - 1, ini, "end");
    else ta.setRangeText("", ini, ta.selectionEnd, "end");
    ta.focus();
    this.ajustarEntrada();
  }

  ajustarEntrada() {
    const ta = this.$entrada;
    ta.style.height = "auto";
    ta.style.height = Math.min(ta.scrollHeight, 220) + "px";
    this.$enviar.classList.toggle("pronto", !!ta.value.trim() && !this.ocupado);
  }

  previa() {
    clearTimeout(this.tPrevia);
    const texto = this.$entrada.value.trim();
    if (!this.converter || !texto || !/[a-z]/i.test(texto)) { this.$previa.hidden = true; return; }
    this.tPrevia = setTimeout(async () => {
      try {
        const r = await api("GET", "/api/converter?q=" + encodeURIComponent(texto));
        this.$previa.hidden = false;
        this.$previa.textContent = "Vai como: " + r.texto;
      } catch { this.$previa.hidden = true; }
    }, 250);
  }

  alternarLatino() {
    this.converter = !this.converter;
    localStorage.setItem("babuxca.converter", this.converter ? "1" : "0");
    this.$latino.classList.toggle("ligada", this.converter);
    aviso(this.converter ? "Agora o que você digitar com letras latinas vira cirílico (desligue para escrever em português)."
      : "Conversão desligada: o texto vai como você escreveu.", "info");
    this.previa();
  }

  alternarLeitura() {
    const pagina = this.app.paginaAberta();
    if (!pagina) { aviso("Abra uma página do caderno para a Babuxca ler junto com a sua pergunta."); return; }
    this.lerPagina = !this.lerPagina;
    this.atualizarAnexo();
  }

  atualizarAnexo() {
    const pagina = this.app.paginaAberta();
    if (!pagina) this.lerPagina = false;
    this.$anexo.classList.toggle("ligada", this.lerPagina);
    this.$chipAnexo.hidden = !this.lerPagina;
    if (this.lerPagina) {
      this.$chipAnexo.replaceChildren(el("span", {}, `${pagina.icone} A Babuxca vai ler «${pagina.titulo || "Sem título"}»`),
        el("button", { class: "chip-fechar", title: "Não ler a página", html: icone("fechar", 14),
          onclick: () => { this.lerPagina = false; this.atualizarAnexo(); } }));
    }
  }

  estadoConexao(conectado, erro) {
    this.conectado = conectado;
    this.$aviso.hidden = conectado;
    if (!conectado) {
      this.$aviso.replaceChildren(
        el("div", {}, el("b", {}, "A Babuxca está desligada."),
          " O caderno funciona, mas a conversa precisa do Neo4j e do Ollama. Abra o app pelo Babuxca.bat."),
        erro ? el("div", { class: "detalhe" }, erro) : "",
        el("button", { class: "botao pequeno", onclick: () => this.app.recarregarEstado(true) }, "Tentar de novo"));
    }
  }

  // ------------------------------------------------------------ modos e tópicos
  preencherTopicos(topicos, proximo) {
    this.$topico.replaceChildren(...topicos.map((t) => el("option", { value: t.id }, t.titulo)));
    if (proximo) this.$topico.value = proximo.id;
    this.proximo = proximo;
    if (!this.mensagens.length) this.renderMensagens();
  }

  escolherModo(modo) {
    if (modo === "conversa") {
      this.$barraAula.hidden = true;
      if (this.conversa && this.conversa.modo === "aula") this.nova("conversa");
      this.modoVisual = "conversa";
    } else {
      this.$barraAula.hidden = false;
      this.modoVisual = "aula";
    }
    this.atualizarModo();
  }

  atualizarModo() {
    const modo = this.modoVisual || (this.conversa?.modo ?? "conversa");
    this.$modos.querySelectorAll(".modo").forEach((b) => b.classList.toggle("ativo", b.dataset.modo === modo));
    const aula = this.conversa?.modo === "aula";
    this.$sub.textContent = aula ? (this.conversa.titulo || "Aula") : (this.conversa?.titulo && this.conversa.titulo !== "Nova conversa"
      ? this.conversa.titulo : "Conversa");
    this.$entrada.placeholder = aula ? "Responda os exercícios aqui (ex.: 1. … 2. …) ou pergunte algo"
      : "Escreva em russo (ou pergunte em português)…";
  }

  // ------------------------------------------------------------ conversas
  nova(modo = "conversa") {
    if (this.ocupado) return;
    this.conversa = null;
    this.mensagens = [];
    this.modoVisual = modo;
    this.$barraAula.hidden = modo !== "aula";
    localStorage.removeItem("babuxca.conversa");
    this.atualizarModo();
    this.renderMensagens();
    this.$entrada.focus();
  }

  async carregarConversa(id) {
    try {
      const c = await api("GET", `/api/conversas/${id}`);
      this.conversa = c;
      this.mensagens = c.mensagens;
      this.modoVisual = c.modo;
      this.$barraAula.hidden = true;
      localStorage.setItem("babuxca.conversa", id);
      this.atualizarModo();
      this.renderMensagens();
      this.rolarParaFim(true);
    } catch {
      localStorage.removeItem("babuxca.conversa");
      this.nova();
    }
  }

  async mostrarHistorico(ancora) {
    let conversas = [];
    try { conversas = await api("GET", "/api/conversas"); } catch { /* fica vazio */ }
    const lista = el("div", { class: "menu historico" }, el("div", { class: "menu-titulo" }, "Conversas"),
      conversas.length ? conversas.map((c) => el("div", { class: "historico-item" + (c.id === this.conversa?.id ? " ativo" : "") },
        el("button", { class: "historico-abrir", onclick: () => { fecharFlutuante(); this.carregarConversa(c.id); } },
          el("span", { class: "historico-icone" }, c.modo === "aula" ? "📘" : "💬"),
          el("span", { class: "historico-texto" }, el("span", { class: "historico-titulo" }, c.titulo),
            el("span", { class: "historico-data" }, `${dataRelativa(c.atualizada)} · ${c.n} mensagens`))),
        el("button", { class: "icone-botao pequeno", title: "Apagar a conversa", html: icone("lixo", 15),
          onclick: async () => {
            fecharFlutuante();
            if (await confirmar("Apagar a conversa?", `«${c.titulo}» vai ser apagada. As anotações que ela gerou no caderno continuam lá.`)) {
              await api("DELETE", `/api/conversas/${c.id}`);
              if (c.id === this.conversa?.id) this.nova();
              aviso("Conversa apagada.");
            }
          } })))
        : el("div", { class: "menu-vazio" }, "Nenhuma conversa ainda."));
    flutuante(lista, ancora, { largura: 330 });
  }

  menuMais(ancora) {
    const itens = [
      { emoji: "📝", rotulo: "Resumir esta conversa no caderno", acao: () => {
        if (!this.conversa) { aviso("Converse um pouco antes de pedir o resumo."); return; }
        this.enviar("Faz um resumo desta conversa para eu estudar depois.", { acao: "anotar" });
      } },
      { emoji: this.app.chatCheio ? "↙" : "⤢", rotulo: this.app.chatCheio ? "Voltar ao caderno" : "Conversa em tela cheia",
        acao: () => this.app.alternarChatCheio() },
    ];
    if (this.conversa) {
      itens.push("-", { emoji: "🗑", rotulo: "Apagar esta conversa", perigo: true, acao: async () => {
        if (await confirmar("Apagar a conversa?", "As anotações que ela gerou no caderno continuam lá.")) {
          await api("DELETE", `/api/conversas/${this.conversa.id}`);
          this.nova();
        }
      } });
    }
    menu(itens, ancora);
  }

  // ------------------------------------------------------------ mensagens na tela
  renderMensagens() {
    this.$mensagens.replaceChildren();
    if (!this.mensagens.length) {
      this.$mensagens.append(this.elVazio());
      return;
    }
    for (const m of this.mensagens) this.$mensagens.append(this.elMensagem(m));
  }

  elVazio() {
    const sugestoes = ["Привет! Как дела?", "Qual a diferença entre ты e вы?", "Como digo \"eu gosto de café\"?",
      "Меня зовут… Я из Бразилии."];
    const botoes = sugestoes.map((s) => el("button", { class: "sugestao", onclick: () => {
      if (s.endsWith("…") || s.includes("…")) { this.$entrada.value = "Меня зовут "; this.$entrada.focus(); this.ajustarEntrada(); }
      else this.enviar(s);
    } }, s));
    if (this.proximo) {
      botoes.push(el("button", { class: "sugestao aula", onclick: () => this.comecarAula(this.proximo.id) },
        `📘 Começar a próxima aula: ${this.proximo.titulo}`));
    }
    return el("div", { class: "chat-vazio" },
      el("div", { class: "avatar grande" }, "Б"),
      el("h3", {}, "Привет! Я Бабушка."),
      el("p", {}, "Escreva em russo que eu corrijo, ou pergunte em português. O que a gente estudar vai para o seu caderno."),
      el("div", { class: "sugestoes" }, botoes));
  }

  elMensagem(m) {
    return m.papel === "user" ? this.elAluno(m) : this.elBabuxca(m);
  }

  elAluno(m) {
    const ex = m.extras || {};
    const caixa = el("div", { class: "msg msg-aluno" }, el("div", { class: "balao" }, m.conteudo));
    if (ex.convertido_de) caixa.append(el("div", { class: "msg-info" }, `Converti para cirílico (você escreveu: ${ex.convertido_de})`));
    if (m.status) caixa.append(el("div", { class: "msg-status" }, el("span", { class: "girando" }), m.status));
    if (ex.erros && ex.erros.length) {
      const c = el("div", { class: "correcoes" }, el("div", { class: "correcoes-titulo" }, "✏️ Correções"));
      for (const e of ex.erros) {
        c.append(el("div", { class: "correcao" },
          el("div", { class: "correcao-troca" }, el("del", {}, e.trecho), el("span", { class: "seta" }, "→"),
            e.correcao && e.correcao.trim() ? el("ins", {}, e.correcao) : el("i", {}, "(tirar)")),
          el("div", { class: "correcao-explicacao" }, e.explicacao)));
      }
      if (ex.frase_corrigida) c.append(el("div", { class: "frase-corrigida" }, "Frase corrigida: ", el("b", {}, ex.frase_corrigida)));
      caixa.append(c);
    } else if (ex.erros && !m.status && /[А-Яа-яЁё]/.test(m.conteudo) && this.conversa?.modo !== "aula") {
      caixa.append(el("div", { class: "msg-ok" }, "✓ Sem erros"));
    }
    return caixa;
  }

  elBabuxca(m) {
    const ex = m.extras || {};
    const texto = el("div", { class: "msg-texto markdown", html: htmlMarkdown(m.conteudo) });
    if (m.gerando && !m.conteudo) texto.replaceChildren(el("div", { class: "digitando" }, el("span"), el("span"), el("span")));
    const corpo = el("div", { class: "msg-corpo" }, texto);
    if (m.status) corpo.append(el("div", { class: "msg-status" }, el("span", { class: "girando" }), m.status));
    if (ex.nota) corpo.append(el("div", { class: "msg-nota", html: htmlMarkdown(ex.nota) }));
    if (!m.gerando) {
      const chips = el("div", { class: "chips" });
      for (const t of ex.material || []) {
        if (typeof t !== "object") continue;
        chips.append(el("button", { class: "chip", title: "Abrir a ficha do tópico",
          onclick: () => t.pagina && this.app.abrirPagina(t.pagina) }, "📚 " + t.titulo));
      }
      for (const a of ex.anotacoes || []) {
        chips.append(el("button", { class: "chip anotado", title: "A Babuxca escreveu nesta página",
          onclick: () => this.app.abrirPagina(a.id) }, `${a.icone} ${a.titulo}${a.detalhe ? " · " + a.detalhe : ""}`));
      }
      const acoes = el("div", { class: "msg-acoes" },
        el("button", { class: "acao", title: "Guardar esta resposta numa página do caderno", "data-abre-flutuante": true,
          onclick: (e) => this.guardar(m, e.currentTarget) }, el("span", { html: icone("alfinete", 15) }), "Guardar"),
        el("button", { class: "acao", title: "Copiar o texto", onclick: () => {
          navigator.clipboard.writeText(textoSimples(m.conteudo));
          aviso("Copiado.");
        } }, el("span", { html: icone("copiar", 15) }), "Copiar"));
      corpo.append(el("div", { class: "msg-rodape" }, chips, acoes));
    }
    return el("div", { class: "msg msg-babuxca" + (m.erro ? " msg-erro" : "") }, el("div", { class: "avatar pequeno" }, "Б"), corpo);
  }

  substituir(m, antigo) {
    const novo = this.elMensagem(m);
    antigo.replaceWith(novo);
    return novo;
  }

  pertoDoFim() {
    const r = this.$mensagens;
    return r.scrollHeight - r.scrollTop - r.clientHeight < 120;
  }

  rolarParaFim(forcar = false) {
    if (forcar || this.colado) this.$mensagens.scrollTop = this.$mensagens.scrollHeight;
  }

  // ------------------------------------------------------------ enviar e receber
  ocupar(sim) {
    this.ocupado = sim;
    this.raiz.classList.toggle("ocupado", sim);
    this.ajustarEntrada();
  }

  async enviar(texto, { acao } = {}) {
    texto = (texto || "").trim();
    if (!texto || this.ocupado) return;
    if (this.conectado === false) { aviso("A Babuxca está desligada. Abra o app pelo Babuxca.bat.", "erro"); return; }
    this.$entrada.value = "";
    this.$previa.hidden = true;
    this.ajustarEntrada();
    if (!this.mensagens.length) this.$mensagens.replaceChildren();
    const aluno = { papel: "user", conteudo: texto, extras: {}, status: "Enviando…" };
    const babuxca = { papel: "assistant", conteudo: "", extras: {}, gerando: true };
    this.mensagens.push(aluno);
    let $aluno = this.elMensagem(aluno);
    this.$mensagens.append($aluno);
    let $babuxca = null;
    this.colado = true;
    this.rolarParaFim(true);
    const pagina = this.app.paginaAberta();
    this.ocupar(true);
    let quadro = null;
    const mostrarTexto = () => {
      quadro = null;
      if (!$babuxca) return;
      const alvo = $babuxca.querySelector(".msg-texto");
      alvo.innerHTML = htmlMarkdown(babuxca.conteudo);
      this.rolarParaFim();
    };
    const garantirBabuxca = () => {
      if (!$babuxca) {
        this.mensagens.push(babuxca);
        $babuxca = this.elMensagem(babuxca);
        this.$mensagens.append($babuxca);
      }
    };
    this.$mensagens.onscroll = () => { this.colado = this.pertoDoFim(); };
    try {
      await fluxo("/api/chat", {
        conversa: this.conversa?.id, texto, converter: this.converter, acao,
        pagina: pagina?.id, ler_pagina: this.lerPagina,
      }, (ev) => {
        switch (ev.tipo) {
          case "conversa":
            this.conversa = ev.conversa;
            localStorage.setItem("babuxca.conversa", ev.conversa.id);
            this.atualizarModo();
            this.app.recarregarConversas();
            break;
          case "aluno":
            aluno.conteudo = ev.texto;
            aluno.extras.convertido_de = ev.convertido_de;
            $aluno = this.substituir(aluno, $aluno);
            break;
          case "status":
            if ($babuxca && babuxca.conteudo) { babuxca.status = ev.texto; $babuxca = this.substituir(babuxca, $babuxca); }
            else { aluno.status = ev.texto; $aluno = this.substituir(aluno, $aluno); }
            break;
          case "analise":
            aluno.status = null;
            aluno.extras.erros = ev.erros;
            aluno.extras.frase_corrigida = ev.frase_corrigida;
            $aluno = this.substituir(aluno, $aluno);
            garantirBabuxca();
            break;
          case "token":
            if (aluno.status) { aluno.status = null; $aluno = this.substituir(aluno, $aluno); }
            garantirBabuxca();
            babuxca.conteudo += ev.texto;
            if (!quadro) quadro = requestAnimationFrame(mostrarTexto);
            break;
          case "fim":
            garantirBabuxca();
            aluno.status = null;
            if (!aluno.extras.erros) aluno.extras.erros = [];
            aluno.id = ev.ids?.[0];
            $aluno = this.substituir(aluno, $aluno);
            Object.assign(babuxca, { conteudo: ev.resposta, gerando: false, status: null, id: ev.ids?.[1],
              extras: { material: ev.material, nota: ev.nota, anotacoes: ev.anotacoes } });
            $babuxca = this.substituir(babuxca, $babuxca);
            if (ev.conversa) { this.conversa = ev.conversa; this.atualizarModo(); }
            this.app.aoAnotar(ev.anotacoes || [], ev.abrir);
            break;
          case "erro":
            garantirBabuxca();
            aluno.status = null;
            $aluno = this.substituir(aluno, $aluno);
            Object.assign(babuxca, { conteudo: "😕 " + ev.texto, gerando: false, status: null, erro: true });
            $babuxca = this.substituir(babuxca, $babuxca);
            break;
        }
        this.rolarParaFim();
      });
    } catch (e) {
      garantirBabuxca();
      aluno.status = null;
      $aluno = this.substituir(aluno, $aluno);
      Object.assign(babuxca, { conteudo: "😕 Não consegui falar com o servidor: " + e.message, gerando: false, erro: true });
      $babuxca = this.substituir(babuxca, $babuxca);
    } finally {
      if (babuxca.gerando) { babuxca.gerando = false; babuxca.status = null; if ($babuxca) $babuxca = this.substituir(babuxca, $babuxca); }
      this.ocupar(false);
      this.rolarParaFim();
    }
  }

  async comecarAula(topico) {
    if (this.ocupado || !topico) return;
    if (this.conectado === false) { aviso("A Babuxca está desligada. Abra o app pelo Babuxca.bat.", "erro"); return; }
    this.conversa = null;
    this.mensagens = [];
    this.modoVisual = "aula";
    this.$barraAula.hidden = true;
    this.$mensagens.replaceChildren();
    const aluno = { papel: "user", conteudo: "Vamos começar a aula.", extras: {} };
    const babuxca = { papel: "assistant", conteudo: "", extras: {}, gerando: true, status: "Preparando a aula…" };
    this.mensagens.push(aluno, babuxca);
    let $aluno = this.elMensagem(aluno);
    let $babuxca = this.elMensagem(babuxca);
    this.$mensagens.append($aluno, $babuxca);
    this.colado = true;
    this.ocupar(true);
    let quadro = null;
    const mostrar = () => {
      quadro = null;
      $babuxca.querySelector(".msg-texto").innerHTML = htmlMarkdown(babuxca.conteudo);
      this.rolarParaFim();
    };
    try {
      await fluxo("/api/aula", { topico }, (ev) => {
        if (ev.tipo === "conversa") {
          this.conversa = ev.conversa;
          localStorage.setItem("babuxca.conversa", ev.conversa.id);
          this.atualizarModo();
          this.app.recarregarConversas();
          if (ev.pagina) this.app.aoAnotar([ev.pagina], ev.pagina.id, { silencioso: true });
        } else if (ev.tipo === "aluno") {
          aluno.conteudo = ev.texto;
          $aluno = this.substituir(aluno, $aluno);
        } else if (ev.tipo === "token") {
          if (babuxca.status) { babuxca.status = null; $babuxca = this.substituir(babuxca, $babuxca); }
          babuxca.conteudo += ev.texto;
          if (!quadro) quadro = requestAnimationFrame(mostrar);
        } else if (ev.tipo === "status") {
          babuxca.status = ev.texto;
          $babuxca = this.substituir(babuxca, $babuxca);
        } else if (ev.tipo === "fim") {
          Object.assign(babuxca, { conteudo: ev.resposta, gerando: false, status: null, id: ev.ids?.[1],
            extras: { material: ev.material, nota: ev.nota, anotacoes: ev.anotacoes } });
          $babuxca = this.substituir(babuxca, $babuxca);
          if (ev.conversa) { this.conversa = ev.conversa; this.atualizarModo(); }
          this.app.aoAnotar(ev.anotacoes || [], ev.abrir);
        } else if (ev.tipo === "erro") {
          Object.assign(babuxca, { conteudo: "😕 " + ev.texto, gerando: false, status: null, erro: true });
          $babuxca = this.substituir(babuxca, $babuxca);
        }
        this.rolarParaFim();
      });
    } catch (e) {
      Object.assign(babuxca, { conteudo: "😕 Não consegui falar com o servidor: " + e.message, gerando: false, status: null, erro: true });
      $babuxca = this.substituir(babuxca, $babuxca);
    } finally {
      if (babuxca.gerando) { babuxca.gerando = false; babuxca.status = null; $babuxca = this.substituir(babuxca, $babuxca); }
      this.ocupar(false);
      this.$entrada.focus();
    }
  }

  // ------------------------------------------------------------ 📌 guardar no caderno
  guardar(m, ancora) {
    const paginas = this.app.listaDePaginas();
    const busca = el("input", { class: "menu-busca", placeholder: "Guardar em qual página?" });
    const lista = el("div", { class: "menu-lista" });
    const desenhar = () => {
      const q = busca.value.trim().toLowerCase();
      const itens = paginas.filter((p) => !q || (p.titulo || "").toLowerCase().includes(q)).slice(0, 12);
      lista.replaceChildren(
        el("button", { class: "menu-item", onclick: () => this.guardarEmNova(m) }, el("span", { class: "menu-emoji" }, "✨"),
          "Nova página em Anotações"),
        ...itens.map((p) => el("button", { class: "menu-item", onclick: () => this.guardarEm(p, m) },
          el("span", { class: "menu-emoji" }, p.icone || "📄"), p.titulo || "Sem título")));
    };
    busca.addEventListener("input", desenhar);
    desenhar();
    flutuante(el("div", { class: "menu" }, busca, lista), ancora, { largura: 300, lado: "cima" });
    busca.focus();
  }

  async guardarEm(p, m) {
    fecharFlutuante();
    try {
      await api("POST", `/api/paginas/${p.id}/acrescentar`, { conteudo: m.conteudo });
      aviso(`Guardado em ${p.icone} ${p.titulo}.`);
      this.app.aoAnotar([{ id: p.id }], null, { silencioso: true });
    } catch (e) { aviso("Não consegui guardar: " + e.message, "erro"); }
  }

  async guardarEmNova(m) {
    fecharFlutuante();
    const primeira = textoSimples(m.conteudo).split("\n").map((l) => l.replace(/^[#>*\-\s]+/, "").trim()).find((l) => l) || "Da conversa";
    const titulo = primeira.length > 60 ? primeira.slice(0, 57) + "…" : primeira;
    try {
      const pasta = this.app.paginaPorTitulo("Anotações", "pasta");
      const p = await api("POST", "/api/paginas", {
        titulo, icone: "📌", pai: pasta?.id,
        conteudo: `> 💬 Da conversa com a Babuxca, ${hojePorExtenso()}\n\n${m.conteudo}`,
      });
      aviso("Página criada em Anotações.");
      await this.app.recarregarPaginas();
      this.app.abrirPagina(p.id);
    } catch (e) { aviso("Não consegui criar a página: " + e.message, "erro"); }
  }

  focar(texto) {
    if (texto !== undefined) { this.$entrada.value = texto; this.ajustarEntrada(); }
    this.$entrada.focus();
    this.$entrada.setSelectionRange(this.$entrada.value.length, this.$entrada.value.length);
  }
}

export { escapar };
