// O editor de páginas: cada bloco é mostrado pronto; ao clicar, ele vira uma caixa de texto com o markdown
// daquele bloco. Atalhos como no Notion: "# " título, "- " lista, "[] " tarefa, "/" menu de blocos.
import { parse, serializar, htmlBloco, numeracao, htmlMarkdown, textoSimples } from "./markdown.js";
import { api, fluxo } from "./api.js";
import { el, icone, menu, flutuante, fecharFlutuante, aviso, EMOJIS, dataRelativa } from "./ui.js";

const LISTAS = ["lista", "numerada", "tarefa"];
const DE_TEXTO = ["paragrafo", "h1", "h2", "h3", "lista", "numerada", "tarefa", "citacao", "destaque"];
const MULTILINHA = ["codigo", "tabela"];
const TABELA_NOVA = "| Coluna 1 | Coluna 2 |\n|---|---|\n|  |  |";

const OPCOES = [
  { tipo: "paragrafo", rotulo: "Texto", sinal: "T", busca: "texto paragrafo" },
  { tipo: "h1", rotulo: "Título 1", sinal: "H1", busca: "titulo 1 h1 grande" },
  { tipo: "h2", rotulo: "Título 2", sinal: "H2", busca: "titulo 2 h2 secao" },
  { tipo: "h3", rotulo: "Título 3", sinal: "H3", busca: "titulo 3 h3 pequeno" },
  { tipo: "lista", rotulo: "Lista", sinal: "•", busca: "lista marcadores topicos" },
  { tipo: "numerada", rotulo: "Lista numerada", sinal: "1.", busca: "lista numerada numeros" },
  { tipo: "tarefa", rotulo: "Tarefas", sinal: "☑", busca: "tarefa tarefas checklist caixa revisar" },
  { tipo: "citacao", rotulo: "Citação", sinal: "❝", busca: "citacao" },
  { tipo: "destaque", rotulo: "Destaque", sinal: "💡", busca: "destaque dica aviso nota" },
  { tipo: "tabela", rotulo: "Tabela", sinal: "▦", busca: "tabela" },
  { tipo: "codigo", rotulo: "Bloco de código", sinal: "</>", busca: "codigo" },
  { tipo: "divisor", rotulo: "Divisor", sinal: "—", busca: "divisor linha separador" },
  { tipo: "babuxca", rotulo: "Babuxca escreve…", sinal: "✨", busca: "babuxca ia escrever gerar pedir" },
];

const semAcento = (s) => s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

function autoAltura(ta) {
  ta.style.height = "auto";
  ta.style.height = ta.scrollHeight + "px";
}

export class Editor {
  constructor(raiz, { aoMudar, aoAbrirPagina, aoPerguntar, aoCriarFilha }) {
    this.raiz = raiz;
    this.aoMudar = aoMudar;
    this.aoAbrirPagina = aoAbrirPagina;
    this.aoPerguntar = aoPerguntar;
    this.aoCriarFilha = aoCriarFilha;
    this.pagina = null;
    this.blocos = [];
    this.editando = null;
    this.barra = null;
    this.sujo = false;
  }

  // ------------------------------------------------------------ abrir e mostrar
  async abrir(id) {
    const vez = this.vezAbrir = (this.vezAbrir || 0) + 1;
    await this.salvarAgora();
    const p = await api("GET", `/api/paginas/${id}`);
    if (vez !== this.vezAbrir) return null; // outra página foi pedida enquanto esta chegava
    this.carregar(p);
    return p;
  }

  focarTitulo() {
    if (!this.$titulo) return;
    this.$titulo.focus();
    const r = document.createRange();
    r.selectNodeContents(this.$titulo);
    r.collapse(false);
    getSelection().removeAllRanges();
    getSelection().addRange(r);
  }

  carregar(p, { manterRolagem = false } = {}) {
    const rolagem = this.raiz.closest(".centro-rolagem");
    const topo = rolagem ? rolagem.scrollTop : 0;
    this.pagina = p;
    this.base = p.conteudo;
    this.blocos = parse(p.conteudo);
    this.editando = null;
    this.sujo = false;
    this.montar();
    if (rolagem) rolagem.scrollTop = manterRolagem ? topo : 0;
  }

  fechar() {
    this.salvarAgora();
    this.pagina = null;
    this.raiz.replaceChildren();
  }

  montar() {
    const p = this.pagina;
    this.$icone = el("button", { class: "pagina-icone", title: "Trocar o ícone", "data-abre-flutuante": true,
      onclick: () => this.escolherIcone() }, p.icone || "📄");
    this.$titulo = el("div", { class: "pagina-titulo", contenteditable: "true", spellcheck: "false",
      "data-placeholder": "Sem título" });
    this.$titulo.textContent = p.titulo;
    this.$titulo.addEventListener("input", () => {
      this.pagina.titulo = this.$titulo.textContent.replace(/\n/g, " ");
      this.aoMudar?.(this.pagina);
      this.agendarSalvar();
    });
    this.$titulo.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        if (!this.blocos.length) this.blocos.push({ tipo: "paragrafo", texto: "" });
        this.renderBlocos();
        this.editar(0, 0);
      }
    });
    this.$titulo.addEventListener("paste", (e) => {
      e.preventDefault();
      document.execCommand("insertText", false, e.clipboardData.getData("text/plain").replace(/\s+/g, " "));
    });
    this.$estado = el("span", { class: "estado-salvo" }, "Salvo");
    const meta = el("div", { class: "pagina-meta" },
      el("span", {}, `Editada ${dataRelativa(p.atualizada)}`), " · ", this.$estado);
    this.$blocos = el("div", { class: "blocos" });
    this.$filhas = el("div", { class: "pagina-filhas" });
    const final = el("div", { class: "pagina-final", title: "Clique para escrever",
      onclick: () => this.escreverNoFim() });
    this.raiz.replaceChildren(el("div", { class: "pagina" },
      el("div", { class: "pagina-cabeca" }, this.$icone, this.$titulo, meta),
      this.$blocos, this.$filhas, final));
    this.ligarEventos();
    this.renderBlocos();
    this.renderFilhas();
  }

  renderFilhas() {
    const filhas = this.pagina.filhas || [];
    this.$filhas.replaceChildren();
    if (!filhas.length && this.pagina.tipo !== "pasta") return;
    const lista = el("div", { class: "filhas-lista" }, filhas.map((f) =>
      el("a", { class: "filha", href: `#/p/${f.id}` }, el("span", { class: "filha-icone" }, f.icone || "📄"),
        el("span", { class: "filha-titulo" }, f.titulo || "Sem título"))));
    const nova = el("button", { class: "filha nova", onclick: () => this.aoCriarFilha?.(this.pagina.id) },
      el("span", { class: "filha-icone", html: icone("mais", 16) }), el("span", { class: "filha-titulo" }, "Nova página aqui"));
    lista.append(nova);
    this.$filhas.append(el("div", { class: "filhas-titulo" }, `Páginas dentro desta (${filhas.length})`), lista);
  }

  elBloco(b, i, num) {
    const linha = el("div", { class: `bloco tipo-${b.tipo}`, "data-i": i });
    if (b.nivel) linha.style.paddingLeft = b.nivel * 26 + "px";
    const alca = el("div", { class: "alca" },
      el("button", { class: "alca-botao alca-mais", title: "Adicionar um bloco abaixo", html: icone("mais", 16),
        onclick: (e) => { e.stopPropagation(); this.adicionarDepois(i); } }),
      el("button", { class: "alca-botao alca-arrastar", title: "Arraste para mover · clique para opções",
        draggable: "true", "data-abre-flutuante": true, html: icone("arrastar", 16),
        onclick: (e) => { e.stopPropagation(); this.menuDoBloco(i, e.currentTarget); } }));
    let corpo;
    if (b.tipo === "pedido") corpo = this.elPedido(i);
    else if (b.tipo === "gerando") {
      corpo = el("div", { class: "bloco-corpo gerando" },
        el("div", { class: "gerando-rotulo" }, "✨ A Babuxca está escrevendo…"),
        el("div", { class: "gerando-texto", html: htmlMarkdown(b.texto || "") }));
    } else {
      corpo = el("div", { class: "bloco-corpo", html: htmlBloco(b, num) });
      if (b.tipo === "paragrafo" && !b.texto) corpo.classList.add("vazio");
    }
    linha.append(alca, corpo);
    return linha;
  }

  renderBlocos() {
    const nums = numeracao(this.blocos);
    this.$blocos.replaceChildren(...this.blocos.map((b, i) => this.elBloco(b, i, nums[i])));
    if (!this.blocos.length) {
      this.$blocos.append(el("div", { class: "pagina-vazia", onclick: () => this.escreverNoFim() },
        "Escreva algo, ou digite / para ver os tipos de bloco."));
    }
  }

  // ------------------------------------------------------------ eventos dos blocos
  ligarEventos() {
    this.$blocos.addEventListener("click", (e) => {
      const linha = e.target.closest(".bloco");
      if (!linha || e.target.closest(".alca") || e.target.closest(".pedido")) return;
      const i = +linha.dataset.i;
      const b = this.blocos[i];
      if (e.target.matches(".caixa-tarefa")) {
        b.marcado = e.target.checked;
        e.target.closest(".item").classList.toggle("feita", b.marcado);
        this.agendarSalvar();
        return;
      }
      const a = e.target.closest("a");
      if (a) {
        if (a.dataset.pagina) { e.preventDefault(); this.aoAbrirPagina?.(a.dataset.pagina); }
        return;
      }
      if (this.editando === i || b.tipo === "divisor" || b.tipo === "gerando") return;
      if (String(getSelection())) return; // selecionando uma palavra para consultar
      this.editar(i, "fim");
    });
    // arrastar para mover
    this.$blocos.addEventListener("dragstart", (e) => {
      const alca = e.target.closest(".alca-arrastar");
      if (!alca) return;
      const linha = alca.closest(".bloco");
      this.arrastando = +linha.dataset.i;
      e.dataTransfer.effectAllowed = "move";
      e.dataTransfer.setData("text/plain", String(this.arrastando));
      e.dataTransfer.setDragImage(linha, 20, 12);
      linha.classList.add("arrastando");
    });
    this.$blocos.addEventListener("dragover", (e) => {
      if (this.arrastando == null) return;
      const linha = e.target.closest(".bloco");
      if (!linha) return;
      e.preventDefault();
      this.$blocos.querySelectorAll(".soltar-cima, .soltar-baixo").forEach((x) => x.classList.remove("soltar-cima", "soltar-baixo"));
      const r = linha.getBoundingClientRect();
      linha.classList.add(e.clientY < r.top + r.height / 2 ? "soltar-cima" : "soltar-baixo");
    });
    this.$blocos.addEventListener("drop", (e) => {
      if (this.arrastando == null) return;
      const linha = e.target.closest(".bloco");
      if (!linha) return;
      e.preventDefault();
      const alvo = +linha.dataset.i;
      const r = linha.getBoundingClientRect();
      let destino = e.clientY < r.top + r.height / 2 ? alvo : alvo + 1;
      const [b] = this.blocos.splice(this.arrastando, 1);
      if (destino > this.arrastando) destino--;
      this.blocos.splice(destino, 0, b);
      this.arrastando = null;
      this.editando = null;
      this.renderBlocos();
      this.agendarSalvar();
    });
    this.$blocos.addEventListener("dragend", () => {
      this.arrastando = null;
      this.$blocos.querySelectorAll(".arrastando, .soltar-cima, .soltar-baixo")
        .forEach((x) => x.classList.remove("arrastando", "soltar-cima", "soltar-baixo"));
    });
  }

  // ------------------------------------------------------------ edição de um bloco
  editar(i, caret = "fim") {
    if (this.editando !== null) this.fecharEdicao();
    const b = this.blocos[i];
    if (!b || b.tipo === "divisor" || b.tipo === "pedido" || b.tipo === "gerando") return;
    const linha = this.$blocos.children[i];
    if (!linha) return;
    this.editando = i;
    linha.classList.add("editando");
    const corpo = linha.querySelector(".bloco-corpo");
    const ta = el("textarea", { class: `edicao edicao-${b.tipo}`, rows: 1, spellcheck: "false",
      placeholder: b.tipo === "paragrafo" ? "Escreva, ou digite / para ver os blocos…" : "" });
    ta.value = b.texto;
    this.valorAntes = b.texto;
    let caixa = ta;
    if (LISTAS.includes(b.tipo)) {
      const marcador = b.tipo === "tarefa"
        ? el("span", { class: "marcador" }, el("input", { type: "checkbox", class: "caixa-tarefa", checked: b.marcado || undefined, disabled: true }))
        : el("span", { class: "marcador" + (b.tipo === "numerada" ? " num" : "") },
          b.tipo === "numerada" ? (numeracao(this.blocos)[i] + ".") : "•");
      caixa = el("div", { class: "item" }, marcador, ta);
    } else if (b.tipo === "destaque") {
      caixa = el("div", { class: "destaque" }, el("button", { class: "destaque-emoji", title: "Trocar o emoji",
        "data-abre-flutuante": true, onmousedown: (e) => e.preventDefault(),
        onclick: (e) => this.escolherEmojiDoDestaque(i, e.currentTarget) }, b.emoji || "💡"), ta);
    } else if (b.tipo === "citacao") {
      caixa = el("blockquote", {}, ta);
    }
    corpo.classList.remove("vazio");
    corpo.replaceChildren(caixa);
    autoAltura(ta);
    ta.focus();
    const pos = caret === "fim" ? ta.value.length : Math.min(caret, ta.value.length);
    ta.setSelectionRange(pos, pos);
    ta.addEventListener("input", () => this.aoDigitar(ta));
    ta.addEventListener("keydown", (e) => this.aoTecla(e, ta));
    ta.addEventListener("paste", (e) => this.aoColar(e, ta));
    ta.addEventListener("blur", () => {
      setTimeout(() => {
        if (this.editando === i && document.activeElement !== ta && !this.barra) this.fecharEdicao();
      }, 150);
    });
  }

  fecharEdicao() {
    const i = this.editando;
    if (i === null) return;
    this.editando = null;
    this.fecharBarra();
    const linha = this.$blocos.children[i];
    const b = this.blocos[i];
    if (!linha || !b) return;
    linha.replaceWith(this.elBloco(b, i, numeracao(this.blocos)[i]));
  }

  reabrir(i, caret) {
    this.editando = null;
    this.fecharBarra();
    this.renderBlocos();
    this.editar(i, caret);
  }

  editarVizinho(i, passo, caret) {
    let j = i + passo;
    while (j >= 0 && j < this.blocos.length && ["divisor", "gerando", "pedido"].includes(this.blocos[j].tipo)) j += passo;
    if (j >= 0 && j < this.blocos.length) this.editar(j, caret);
  }

  aoDigitar(ta) {
    const i = this.editando;
    const b = this.blocos[i];
    if (!b) return;
    const v = ta.value;
    autoAltura(ta);
    // o bloco estava vazio e o texto chegou de uma vez (colado, ditado, autocompletar): o atalho vale também
    const deUmaVez = !this.valorAntes && v.length > 1;
    this.valorAntes = v;
    if (b.tipo === "paragrafo") {
      const c = ta.selectionStart;
      const no = (n) => c === n || deUmaVez;
      let m;
      let novo = null;
      let corte = 0;
      if ((m = v.match(/^(#{1,3}) /)) && no(m[0].length)) { novo = { tipo: "h" + m[1].length }; corte = m[0].length; }
      else if (/^[-*+] /.test(v) && no(2)) { novo = { tipo: "lista" }; corte = 2; }
      else if (/^1[.)] /.test(v) && no(3)) { novo = { tipo: "numerada", num: 1 }; corte = 3; }
      else if ((m = v.match(/^\[ ?\] /)) && no(m[0].length)) { novo = { tipo: "tarefa", marcado: false }; corte = m[0].length; }
      else if (/^> /.test(v) && no(2)) { novo = { tipo: "citacao" }; corte = 2; }
      else if (v === "```") { novo = { tipo: "codigo" }; corte = 3; }
      else if (v === "---") {
        Object.assign(b, { tipo: "divisor", texto: "" });
        this.blocos.splice(i + 1, 0, { tipo: "paragrafo", texto: "" });
        this.agendarSalvar();
        this.reabrir(i + 1, 0);
        return;
      }
      if (novo) {
        Object.assign(b, novo, { texto: v.slice(corte) });
        this.agendarSalvar();
        this.reabrir(i, Math.max(0, c - corte));
        return;
      }
    }
    b.texto = v;
    this.agendarSalvar();
    const antes = v.slice(0, ta.selectionStart);
    const barra = antes.match(/(?:^|\s)\/([\p{L}\d ]{0,24})$/u);
    if (barra && !MULTILINHA.includes(b.tipo)) this.abrirBarra(ta, barra[1]);
    else this.fecharBarra();
  }

  aoTecla(e, ta) {
    if (this.barra && this.teclaDaBarra(e)) return;
    const i = this.editando;
    const b = this.blocos[i];
    if (!b) return;
    const multilinha = MULTILINHA.includes(b.tipo);
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      if (multilinha && !e.ctrlKey) return;
      e.preventDefault();
      if (multilinha) {
        this.blocos.splice(i + 1, 0, { tipo: "paragrafo", texto: "" });
        this.agendarSalvar();
        this.reabrir(i + 1, 0);
        return;
      }
      if (LISTAS.includes(b.tipo) && !ta.value.trim()) { // Enter num item vazio: sai da lista
        if (b.nivel) b.nivel--; else b.tipo = "paragrafo";
        this.agendarSalvar();
        this.reabrir(i, 0);
        return;
      }
      const pos = ta.selectionStart;
      const antes = ta.value.slice(0, pos);
      const depois = ta.value.slice(ta.selectionEnd);
      const tipoNovo = LISTAS.includes(b.tipo) ? b.tipo : "paragrafo";
      const novo = { tipo: tipoNovo, texto: depois, nivel: LISTAS.includes(b.tipo) ? b.nivel || 0 : 0 };
      if (tipoNovo === "tarefa") novo.marcado = false;
      if (pos === 0 && depois) { // Enter no começo: abre espaço em cima
        this.blocos.splice(i, 0, { ...novo, texto: "", tipo: LISTAS.includes(b.tipo) ? b.tipo : "paragrafo" });
        this.agendarSalvar();
        this.reabrir(i + 1, 0);
        return;
      }
      b.texto = antes;
      this.blocos.splice(i + 1, 0, novo);
      this.agendarSalvar();
      this.reabrir(i + 1, 0);
      return;
    }
    if (e.key === "Backspace" && ta.selectionStart === 0 && ta.selectionEnd === 0) {
      if (b.tipo !== "paragrafo") {
        if (multilinha && ta.value) return;
        e.preventDefault();
        if (LISTAS.includes(b.tipo) && b.nivel) b.nivel--;
        else b.tipo = "paragrafo";
        this.agendarSalvar();
        this.reabrir(i, 0);
        return;
      }
      if (i === 0) return;
      const ant = this.blocos[i - 1];
      e.preventDefault();
      if (DE_TEXTO.includes(ant.tipo)) {
        const p = ant.texto.length;
        ant.texto += ta.value;
        this.blocos.splice(i, 1);
        this.agendarSalvar();
        this.reabrir(i - 1, p);
      } else if (!ta.value) {
        this.blocos.splice(i, 1);
        this.agendarSalvar();
        this.editando = null;
        this.renderBlocos();
        this.editarVizinho(i, -1, "fim");
      } else if (ant.tipo === "divisor") {
        this.blocos.splice(i - 1, 1);
        this.agendarSalvar();
        this.reabrir(i - 1, 0);
      }
      return;
    }
    if (e.key === "Tab" && LISTAS.includes(b.tipo)) {
      e.preventDefault();
      b.nivel = Math.max(0, Math.min(2, (b.nivel || 0) + (e.shiftKey ? -1 : 1)));
      this.agendarSalvar();
      this.reabrir(i, ta.selectionStart);
      return;
    }
    const semSelecao = ta.selectionStart === ta.selectionEnd;
    if (e.key === "ArrowUp" && semSelecao && !ta.value.slice(0, ta.selectionStart).includes("\n") && i > 0) {
      e.preventDefault();
      this.editarVizinho(i, -1, "fim");
      return;
    }
    if (e.key === "ArrowDown" && semSelecao && !ta.value.slice(ta.selectionEnd).includes("\n") &&
        i < this.blocos.length - 1) {
      e.preventDefault();
      this.editarVizinho(i, 1, 0);
      return;
    }
    if (e.key === "Escape") {
      e.preventDefault();
      this.fecharEdicao();
    }
  }

  aoColar(e, ta) {
    const i = this.editando;
    const b = this.blocos[i];
    const texto = e.clipboardData.getData("text/plain");
    if (!b || MULTILINHA.includes(b.tipo) || !texto.includes("\n")) return;
    const novos = parse(texto);
    if (novos.length <= 1) return;
    e.preventDefault();
    let pos = i + 1;
    if (!ta.value.trim()) { this.blocos.splice(i, 1); pos = i; }
    this.blocos.splice(pos, 0, ...novos);
    this.agendarSalvar();
    this.editando = null;
    this.renderBlocos();
    this.editar(pos + novos.length - 1, "fim");
  }

  adicionarDepois(i) {
    if (this.editando !== null) this.fecharEdicao();
    this.blocos.splice(i + 1, 0, { tipo: "paragrafo", texto: "" });
    this.renderBlocos();
    this.editar(i + 1, 0);
    const ta = this.$blocos.children[i + 1]?.querySelector("textarea");
    if (ta) { ta.value = "/"; ta.setSelectionRange(1, 1); this.aoDigitar(ta); }
  }

  escreverNoFim() {
    const ultimo = this.blocos[this.blocos.length - 1];
    if (ultimo && ultimo.tipo === "paragrafo" && !ultimo.texto) { this.editar(this.blocos.length - 1, 0); return; }
    if (this.editando !== null) this.fecharEdicao();
    this.blocos.push({ tipo: "paragrafo", texto: "" });
    this.renderBlocos();
    this.editar(this.blocos.length - 1, 0);
  }

  // ------------------------------------------------------------ menu "/"
  abrirBarra(ta, consulta) {
    const q = semAcento(consulta.trim());
    const opcoes = OPCOES.filter((o) => !q || semAcento(o.rotulo).includes(q) || o.busca.includes(q));
    if (!opcoes.length) { this.fecharBarra(); return; }
    const anterior = this.barra;
    const selecionada = anterior ? Math.min(anterior.sel, opcoes.length - 1) : 0;
    const lista = el("div", { class: "menu menu-barra" }, el("div", { class: "menu-titulo" }, "Blocos"),
      opcoes.map((o, k) => el("button", {
        class: "menu-item" + (k === selecionada ? " ativo" : ""),
        onmousedown: (e) => e.preventDefault(),
        onclick: () => this.escolherOpcao(o),
      }, el("span", { class: "menu-sinal" }, o.sinal), o.rotulo)));
    const f = flutuante(lista, ta.getBoundingClientRect(), { classe: "sem-sombra-extra" });
    this.barra = { opcoes, sel: selecionada, el: f };
  }

  fecharBarra() {
    if (this.barra) {
      this.barra.el.remove();
      this.barra = null;
    }
  }

  teclaDaBarra(e) {
    const b = this.barra;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      b.sel = (b.sel + (e.key === "ArrowDown" ? 1 : -1) + b.opcoes.length) % b.opcoes.length;
      b.el.querySelectorAll(".menu-item").forEach((x, k) => x.classList.toggle("ativo", k === b.sel));
      return true;
    }
    if (e.key === "Enter" || e.key === "Tab") {
      e.preventDefault();
      this.escolherOpcao(b.opcoes[b.sel]);
      return true;
    }
    if (e.key === "Escape") {
      e.preventDefault();
      this.fecharBarra();
      return true;
    }
    return false;
  }

  escolherOpcao(o) {
    const i = this.editando;
    const b = this.blocos[i];
    const ta = this.$blocos.children[i]?.querySelector("textarea");
    this.fecharBarra();
    if (!b || !ta) return;
    const pos = ta.selectionStart;
    const antes = ta.value.slice(0, pos).replace(/\/[\p{L}\d ]{0,24}$/u, "").replace(/\s+$/, "");
    b.texto = antes + ta.value.slice(pos);
    const vazio = !b.texto.trim();
    let alvo = i;
    if (o.tipo === "babuxca") {
      if (vazio) this.blocos.splice(i, 1, { tipo: "pedido", texto: "" });
      else { this.blocos.splice(i + 1, 0, { tipo: "pedido", texto: "" }); alvo = i + 1; }
      this.editando = null;
      this.renderBlocos();
      this.$blocos.children[alvo]?.querySelector("input")?.focus();
      this.agendarSalvar();
      return;
    }
    if (o.tipo === "divisor" || o.tipo === "tabela" || o.tipo === "codigo") {
      const novo = o.tipo === "tabela" ? { tipo: "tabela", texto: TABELA_NOVA }
        : o.tipo === "codigo" ? { tipo: "codigo", texto: "" } : { tipo: "divisor", texto: "" };
      if (vazio) this.blocos.splice(i, 1, novo); else { this.blocos.splice(i + 1, 0, novo); alvo = i + 1; }
      if (o.tipo === "divisor") {
        this.blocos.splice(alvo + 1, 0, { tipo: "paragrafo", texto: "" });
        alvo++;
      }
      this.agendarSalvar();
      this.reabrir(alvo, o.tipo === "tabela" ? 2 : 0);
      return;
    }
    b.tipo = o.tipo;
    if (o.tipo === "destaque") b.emoji = b.emoji || "💡";
    if (o.tipo === "tarefa") b.marcado = false;
    if (!LISTAS.includes(o.tipo)) b.nivel = 0;
    this.agendarSalvar();
    this.reabrir(i, antes.length);
  }

  // ------------------------------------------------------------ ✨ Babuxca escreve
  elPedido(i) {
    const entrada = el("input", { class: "pedido-entrada", type: "text",
      placeholder: "Peça à Babuxca. Ex.: uma tabela com a conjugação de идти" });
    const cancelar = () => {
      this.blocos.splice(i, 1);
      this.renderBlocos();
    };
    const enviar = () => {
      const pedido = entrada.value.trim();
      if (pedido) this.babuxcaEscreve(i, pedido);
    };
    entrada.addEventListener("keydown", (e) => {
      if (e.key === "Enter") { e.preventDefault(); enviar(); }
      if (e.key === "Escape") { e.preventDefault(); cancelar(); }
    });
    return el("div", { class: "bloco-corpo pedido" },
      el("span", { class: "pedido-brilho" }, "✨"), entrada,
      el("button", { class: "botao primario pequeno", onclick: enviar }, "Escrever"),
      el("button", { class: "botao pequeno", onclick: cancelar }, "Cancelar"));
  }

  async babuxcaEscreve(i, pedido) {
    const pagina = this.pagina;
    const bloco = { tipo: "gerando", texto: "" };
    this.blocos.splice(i, 1, bloco);
    this.renderBlocos();
    let quadro = null;
    let final = null;
    let erro = null;
    const atualizar = () => {
      quadro = null;
      const linha = this.$blocos.children[this.blocos.indexOf(bloco)];
      const alvo = linha?.querySelector(".gerando-texto");
      if (alvo) alvo.innerHTML = htmlMarkdown(bloco.texto);
    };
    try {
      await fluxo("/api/escrever", { pagina: pagina.id, pedido, conteudo: serializar(this.blocos) }, (ev) => {
        if (ev.tipo === "token") {
          bloco.texto += ev.texto;
          if (!quadro) quadro = requestAnimationFrame(atualizar);
        } else if (ev.tipo === "status") {
          const r = this.$blocos.querySelector(".gerando-rotulo");
          if (r) r.textContent = "✨ " + ev.texto;
        } else if (ev.tipo === "fim") {
          final = ev;
        } else if (ev.tipo === "erro") {
          erro = ev.texto;
        }
      });
    } catch (e) {
      erro = e.message;
    }
    if (this.pagina !== pagina) return; // a pessoa mudou de página no meio
    const k = this.blocos.indexOf(bloco);
    if (erro || !final) {
      aviso("A Babuxca não conseguiu escrever: " + (erro || "sem resposta"), "erro", 6000);
      if (k >= 0) this.blocos.splice(k, 1);
    } else {
      const novos = parse(final.markdown);
      if (k >= 0) this.blocos.splice(k, 1, ...novos);
      if (final.nota) aviso(final.nota.replace(/\*\*|~~/g, ""), "info", 6000);
    }
    this.editando = null;
    this.renderBlocos();
    this.agendarSalvar();
  }

  // ------------------------------------------------------------ menus
  menuDoBloco(i, ancora) {
    const b = this.blocos[i];
    if (!b) return;
    const transformar = (tipo) => () => {
      if (b.tipo === "tabela" || b.tipo === "codigo" || b.tipo === "divisor") return;
      b.tipo = tipo;
      if (tipo === "destaque") b.emoji = b.emoji || "💡";
      if (tipo === "tarefa") b.marcado = !!b.marcado;
      this.editando = null;
      this.renderBlocos();
      this.agendarSalvar();
    };
    const itens = [];
    if (DE_TEXTO.includes(b.tipo)) {
      itens.push({ titulo: "Transformar em" });
      for (const o of OPCOES.filter((x) => DE_TEXTO.includes(x.tipo) && x.tipo !== b.tipo)) {
        itens.push({ emoji: o.sinal, rotulo: o.rotulo, acao: transformar(o.tipo) });
      }
      itens.push("-");
    }
    if (b.texto) {
      itens.push({ emoji: "💬", rotulo: "Perguntar à Babuxca sobre isto",
        acao: () => this.aoPerguntar?.(textoSimples(b.texto)) });
    }
    itens.push({ emoji: "⧉", rotulo: "Duplicar", acao: () => {
      this.blocos.splice(i + 1, 0, structuredClone(b));
      this.editando = null;
      this.renderBlocos();
      this.agendarSalvar();
    } });
    itens.push({ emoji: "🗑", rotulo: "Apagar bloco", perigo: true, acao: () => {
      this.blocos.splice(i, 1);
      this.editando = null;
      this.renderBlocos();
      this.agendarSalvar();
    } });
    menu(itens, ancora);
  }

  escolherIcone() {
    const grade = el("div", { class: "grade-emojis" }, EMOJIS.map((e) =>
      el("button", { class: "emoji", onclick: () => {
        this.pagina.icone = e;
        this.$icone.textContent = e;
        fecharFlutuante();
        this.aoMudar?.(this.pagina);
        this.agendarSalvar();
      } }, e)));
    flutuante(grade, this.$icone, { largura: 300 });
  }

  escolherEmojiDoDestaque(i, ancora) {
    const grade = el("div", { class: "grade-emojis" }, ["💡", "📌", "⚠️", "❗", "✅", "❌", "📘", "✏️", "🧠", "🔥", "⭐", "👉"]
      .map((e) => el("button", { class: "emoji", onmousedown: (ev) => ev.preventDefault(), onclick: () => {
        this.blocos[i].emoji = e;
        ancora.textContent = e;
        fecharFlutuante();
        this.agendarSalvar();
      } }, e)));
    flutuante(grade, ancora, { largura: 220 });
  }

  // ------------------------------------------------------------ salvar
  agendarSalvar() {
    if (!this.pagina) return;
    this.sujo = true;
    if (this.$estado) this.$estado.textContent = "Editando…";
    clearTimeout(this.tSalvar);
    this.tSalvar = setTimeout(() => this.salvar(), 700);
  }

  async salvarAgora() {
    if (this.sujo) await this.salvar();
  }

  // fechando a janela: um fetch comum seria cortado no meio; com keepalive o pedido termina mesmo assim
  salvarAoSair() {
    const pagina = this.pagina;
    if (!pagina || !this.sujo) return;
    const campos = { titulo: pagina.titulo, icone: pagina.icone };
    const conteudo = serializar(this.blocos);
    if (conteudo !== this.base) { campos.conteudo = conteudo; campos.versao = pagina.versao; }
    fetch(`/api/paginas/${pagina.id}`, { method: "PATCH", keepalive: true,
      headers: { "Content-Type": "application/json" }, body: JSON.stringify(campos) }).catch(() => {});
  }

  async salvar(forcar = false) {
    const pagina = this.pagina;
    if (!pagina) return;
    clearTimeout(this.tSalvar);
    if (this.salvando) { this.deNovo = true; return; }
    const conteudo = serializar(this.blocos);
    const campos = { titulo: pagina.titulo, icone: pagina.icone };
    if (conteudo !== this.base) {
      campos.conteudo = conteudo;
      campos.versao = pagina.versao;
      if (forcar) campos.forcar = true;
    }
    this.salvando = true;
    if (this.$estado) this.$estado.textContent = "Salvando…";
    try {
      const p = await api("PATCH", `/api/paginas/${pagina.id}`, campos);
      if (this.pagina === pagina) {
        pagina.versao = p.versao;
        pagina.atualizada = p.atualizada;
        this.base = p.conteudo;
        this.sujo = serializar(this.blocos) !== p.conteudo;
        if (this.$estado) this.$estado.textContent = this.sujo ? "Editando…" : "Salvo";
      }
    } catch (err) {
      if (err.status === 409 && this.pagina === pagina) {
        this.juntar(err.dados.pagina);
      } else if (this.$estado) {
        this.$estado.textContent = "Não salvou";
        aviso("Não consegui salvar a página: " + err.message, "erro");
      }
    } finally {
      this.salvando = false;
      if (this.deNovo) { this.deNovo = false; this.salvar(); }
    }
  }

  // A Babuxca escreveu no fim desta página enquanto ela estava aberta: junta o que chegou com o que está na tela.
  juntar(srv) {
    if (srv.conteudo.startsWith(this.base)) {
      const novos = parse(srv.conteudo.slice(this.base.length));
      const inicio = this.blocos.length;
      this.blocos.push(...novos);
      this.pagina.versao = srv.versao;
      this.base = srv.conteudo;
      const nums = numeracao(this.blocos);
      this.$blocos.querySelector(".pagina-vazia")?.remove();
      for (let k = inicio; k < this.blocos.length; k++) {
        const linha = this.elBloco(this.blocos[k], k, nums[k]);
        linha.classList.add("chegou");
        this.$blocos.append(linha);
      }
      this.sujo = serializar(this.blocos) !== this.base;
      if (this.sujo) this.agendarSalvar();
      return novos.length;
    }
    // mudou de outro jeito: fica a versão que está na tela
    this.pagina.versao = srv.versao;
    this.deNovo = false;
    setTimeout(() => this.salvar(true), 0);
    return 0;
  }

  async recarregarSeMudou() {
    const pagina = this.pagina;
    if (!pagina) return;
    const srv = await api("GET", `/api/paginas/${pagina.id}`);
    if (this.pagina !== pagina || srv.versao === pagina.versao) return;
    const rolagem = this.raiz.closest(".centro-rolagem");
    const pertoDoFim = rolagem && rolagem.scrollHeight - rolagem.scrollTop - rolagem.clientHeight < 240;
    const antes = this.blocos.length;
    if (!this.sujo && this.editando === null && srv.conteudo.startsWith(this.base)) {
      this.juntar(srv);
    } else if (!this.sujo && this.editando === null) {
      srv.filhas = srv.filhas || pagina.filhas;
      this.carregar(srv, { manterRolagem: true });
      return;
    } else {
      this.juntar(srv);
    }
    const primeiro = this.$blocos.children[antes];
    if (primeiro && pertoDoFim) primeiro.scrollIntoView({ behavior: "smooth", block: "start" });
  }
}
