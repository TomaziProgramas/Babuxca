// Babuxca: o app (barra lateral com o caderno, página no centro, conversa à direita).
import { api } from "./api.js";
import { Editor } from "./editor.js";
import { Chat } from "./chat.js";
import { htmlMarkdown, escapar } from "./markdown.js";
import { $, el, icone, menu, aviso, confirmar, dataRelativa, flutuante, fecharFlutuante, posicionar } from "./ui.js";

const CIRILICO = /[А-Яа-яЁё]/;

const app = {
  estado: { paginas: [], conversas: [], topicos: [], proximo: null, conectado: true },
  abertos: new Set(JSON.parse(localStorage.getItem("babuxca.abertos") || "[]")),
  chatCheio: false,

  // ------------------------------------------------------------ início
  async iniciar() {
    this.$app = $("#app");
    this.$arvore = $("#arvore");
    this.$favoritos = $("#favoritos");
    this.$conteudo = $("#centro-conteudo");
    this.$migalhas = $("#migalhas");
    this.$acoesCentro = $("#centro-acoes");
    this.aplicarTema(localStorage.getItem("babuxca.tema"));
    const largura = localStorage.getItem("babuxca.largChat");
    if (largura) this.$app.style.setProperty("--larg-chat", largura + "px");
    if (localStorage.getItem("babuxca.semLateral") === "1") this.$app.classList.add("sem-lateral");

    this.editor = new Editor(this.$conteudo, {
      aoMudar: (p) => this.aoMudarPagina(p),
      aoAbrirPagina: (id) => this.abrirPagina(id),
      aoPerguntar: (texto) => this.chat.focar(`Me explica isto: «${texto.slice(0, 300)}»`),
      aoCriarFilha: (pai) => this.novaPagina(pai),
    });
    this.chat = new Chat($("#chat"), this);
    this.ligarEventos();
    await this.recarregarEstado();
    const ultima = localStorage.getItem("babuxca.conversa");
    if (ultima) this.chat.carregarConversa(ultima);
    if (!location.hash) location.hash = "#/inicio";
    else this.rotear();
  },

  async recarregarEstado(avisar = false) {
    try {
      const e = await api("GET", "/api/estado");
      this.estado = e;
      this.chat.estadoConexao(e.conectado, e.erro);
      this.chat.preencherTopicos(e.topicos, e.proximo);
      this.renderLateral();
      if (avisar) aviso(e.conectado ? "A Babuxca está ligada. 🎉" : "Ainda desligada. Abra pelo Babuxca.bat.",
        e.conectado ? "ok" : "erro");
    } catch (err) {
      this.chat.estadoConexao(false, "O servidor da Babuxca não respondeu: " + err.message);
    }
  },

  async recarregarPaginas() {
    try {
      this.estado.paginas = await api("GET", "/api/paginas");
      this.renderLateral();
    } catch { /* tenta de novo na próxima */ }
  },

  async recarregarConversas() {
    try { this.estado.conversas = await api("GET", "/api/conversas"); } catch { /* ok */ }
    if (this.rotaAtual === "inicio") this.mostrarInicio(false);
  },

  // ------------------------------------------------------------ eventos gerais
  ligarEventos() {
    addEventListener("hashchange", () => this.rotear());
    $("#bt-buscar").addEventListener("click", () => this.buscar());
    $("#bt-nova-pagina").addEventListener("click", () => this.novaPagina(null));
    $("#bt-lixeira").addEventListener("click", () => this.mostrarLixeira());
    $("#bt-tema").addEventListener("click", () => this.aplicarTema(document.documentElement.dataset.tema === "azul" ? "preto" : "azul"));
    $("#bt-recolher").addEventListener("click", () => this.alternarLateral());
    $("#bt-mostrar-lateral").addEventListener("click", () => this.alternarLateral());
    addEventListener("keydown", (e) => {
      const ctrl = e.ctrlKey || e.metaKey;
      if (ctrl && e.key.toLowerCase() === "k") { e.preventDefault(); this.buscar(); }
      else if (ctrl && e.key.toLowerCase() === "j") { e.preventDefault(); this.chat.focar(); }
      else if (ctrl && e.key === "\\") { e.preventDefault(); this.alternarLateral(); }
      else if (ctrl && e.key.toLowerCase() === "s") { e.preventDefault(); this.editor.salvarAgora(); }
    });
    addEventListener("beforeunload", () => { this.editor.salvarAoSair(); });
    // links para páginas dentro do texto (na conversa e nas páginas)
    document.addEventListener("click", (e) => {
      const a = e.target.closest("a.link-pagina");
      if (a && !e.target.closest(".blocos")) { e.preventDefault(); this.abrirPagina(a.dataset.pagina); }
    });
    this.ligarDivisor();
    this.ligarSelecao();
  },

  aplicarTema(tema) {
    if (tema !== "azul") tema = "preto"; // os temas antigos (claro/escuro) viram o preto
    document.documentElement.dataset.tema = tema;
    localStorage.setItem("babuxca.tema", tema);
    // cor da barra da janela do aplicativo
    document.querySelector('meta[name="theme-color"]')?.setAttribute("content", tema === "azul" ? "#081127" : "#07080c");
    const bt = $("#bt-tema");
    bt.innerHTML = icone("tema") + `<span>${tema === "azul" ? "Tema preto" : "Tema azul"}</span>`;
  },

  alternarLateral() {
    const sem = this.$app.classList.toggle("sem-lateral");
    localStorage.setItem("babuxca.semLateral", sem ? "1" : "0");
  },

  alternarChatCheio() {
    this.chatCheio = this.$app.classList.toggle("chat-cheio");
  },

  ligarDivisor() {
    const divisor = $("#divisor");
    divisor.addEventListener("mousedown", (e) => {
      e.preventDefault();
      divisor.classList.add("arrastando");
      const mover = (ev) => {
        const largura = Math.max(340, Math.min(innerWidth - ev.clientX, innerWidth * 0.62));
        this.$app.style.setProperty("--larg-chat", largura + "px");
      };
      const soltar = () => {
        divisor.classList.remove("arrastando");
        removeEventListener("mousemove", mover);
        removeEventListener("mouseup", soltar);
        localStorage.setItem("babuxca.largChat", parseInt(getComputedStyle(this.$app).getPropertyValue("--larg-chat")));
      };
      addEventListener("mousemove", mover);
      addEventListener("mouseup", soltar);
    });
  },

  // ------------------------------------------------------------ consultar uma palavra selecionada
  ligarSelecao() {
    const mostrar = () => {
      const ativo = document.activeElement;
      let texto = "";
      let retangulo = null;
      if (ativo && ativo.tagName === "TEXTAREA" && ativo.selectionStart !== ativo.selectionEnd) {
        texto = ativo.value.slice(ativo.selectionStart, ativo.selectionEnd);
        retangulo = ativo.getBoundingClientRect();
      } else {
        const sel = getSelection();
        texto = String(sel);
        if (texto.trim() && sel.rangeCount) retangulo = sel.getRangeAt(0).getBoundingClientRect();
      }
      texto = texto.trim();
      $("#barra-selecao")?.remove();
      if (!texto || texto.length > 60 || !CIRILICO.test(texto) || !retangulo) return;
      const palavra = (texto.match(/[А-Яа-яЁё-]+/) || [texto])[0];
      const barra = el("div", { id: "barra-selecao", class: "barra-selecao" },
        el("button", { onmousedown: (e) => e.preventDefault(), onclick: () => this.consultar(palavra, barra, retangulo) },
          "🔎 ", palavra.length > 18 ? "Consultar" : `Consultar ${palavra}`),
        el("button", { onmousedown: (e) => e.preventDefault(), onclick: () => { barra.remove(); this.chat.focar(`O que significa «${texto}»? Como se usa?`); } }, "💬 Perguntar"),
        el("button", { onmousedown: (e) => e.preventDefault(), onclick: () => this.guardarPalavra(palavra, barra) }, "＋ Vocabulário"));
      document.body.append(barra);
      posicionar(barra, retangulo, "cima");
    };
    document.addEventListener("mouseup", (e) => {
      if (e.target.closest("#barra-selecao") || e.target.closest(".flutuante")) return;
      setTimeout(mostrar, 10);
    });
    document.addEventListener("keyup", (e) => { if (e.shiftKey) setTimeout(mostrar, 10); });
    document.addEventListener("mousedown", (e) => { if (!e.target.closest("#barra-selecao")) $("#barra-selecao")?.remove(); });
    // a barra fica presa na tela (position: fixed): some ao rolar e com Esc
    document.addEventListener("scroll", () => $("#barra-selecao")?.remove(), true);
    document.addEventListener("input", () => $("#barra-selecao")?.remove(), true);
    document.addEventListener("keydown", (e) => { if (e.key === "Escape") $("#barra-selecao")?.remove(); });
  },

  async consultar(palavra, barra, retangulo) {
    // a posição vem de quando a barra apareceu: depois do clique a seleção pode já ter sumido (e o retângulo dela é 0,0)
    const ancora = retangulo && retangulo.width ? retangulo : barra.getBoundingClientRect();
    barra.remove();
    const caixa = el("div", { class: "consulta" }, el("div", { class: "consulta-carregando" }, "Consultando o dicionário…"));
    const f = flutuante(caixa, ancora, { largura: 420, classe: "flutuante-consulta" });
    try {
      const r = await api("GET", "/api/palavra?q=" + encodeURIComponent(palavra));
      caixa.innerHTML = `<div class="markdown">${htmlMarkdown(r.markdown)}</div>`;
      caixa.append(el("div", { class: "consulta-acoes" },
        el("button", { class: "botao pequeno", onclick: () => { fecharFlutuante(); this.guardarPalavra(r.palavra); } }, "＋ Vocabulário"),
        el("button", { class: "botao pequeno", onclick: () => { fecharFlutuante(); this.chat.focar(`Como se usa «${r.palavra}»? Me dá exemplos.`); } }, "💬 Perguntar à Babuxca")));
      posicionar(f, ancora);
    } catch (e) {
      caixa.textContent = "Não consegui consultar: " + e.message;
    }
  },

  async guardarPalavra(palavra, barra) {
    barra?.remove();
    try {
      const r = await api("POST", "/api/vocabulario", { palavra });
      aviso(r.nova ? `«${r.palavra}» foi para o Vocabulário. 📖` : `«${r.palavra}» já estava no Vocabulário.`, "ok");
      this.aoAnotar([r.pagina], null, { silencioso: true });
    } catch (e) { aviso("Não consegui guardar a palavra: " + e.message, "erro"); }
  },

  // ------------------------------------------------------------ barra lateral
  renderLateral() {
    const paginas = this.estado.paginas;
    const filhos = new Map();
    for (const p of paginas) {
      const k = p.pai || "";
      if (!filhos.has(k)) filhos.set(k, []);
      filhos.get(k).push(p);
    }
    this.filhos = filhos;
    const atual = this.paginaAberta()?.id;
    // a página aberta fica visível: as que estão em cima dela abrem
    if (atual) {
      let p = paginas.find((x) => x.id === atual);
      while (p && p.pai) { this.abertos.add(p.pai); p = paginas.find((x) => x.id === p.pai); }
    }
    const no = (p, nivel) => {
      const temFilhos = filhos.has(p.id);
      const aberto = this.abertos.has(p.id);
      const linha = el("div", { class: "no-linha" + (p.id === atual ? " ativo" : ""), style: `padding-left:${8 + nivel * 14}px`,
        title: p.titulo || "Sem título", onclick: () => this.abrirPagina(p.id) },
        el("button", { class: "no-seta" + (aberto ? " aberta" : "") + (temFilhos ? "" : " invisivel"), html: icone("seta", 14),
          onclick: (e) => { e.stopPropagation(); this.alternarNo(p.id); } }),
        el("span", { class: "no-icone" }, p.icone || "📄"),
        el("span", { class: "no-titulo" }, p.titulo || "Sem título"),
        el("span", { class: "no-acoes" },
          el("button", { class: "icone-botao mini", title: "Mais", "data-abre-flutuante": true, html: icone("pontos", 15),
            onclick: (e) => { e.stopPropagation(); this.menuDaPagina(p, e.currentTarget); } }),
          el("button", { class: "icone-botao mini", title: "Nova página dentro desta", html: icone("mais", 15),
            onclick: (e) => { e.stopPropagation(); this.novaPagina(p.id); } })));
      const caixa = el("div", { class: "no" }, linha);
      if (temFilhos && aberto) caixa.append(el("div", { class: "no-filhos" }, filhos.get(p.id).map((f) => no(f, nivel + 1))));
      return caixa;
    };
    this.$arvore.replaceChildren(...(filhos.get("") || []).map((p) => no(p, 0)));
    const favoritas = paginas.filter((p) => p.favorita);
    $("#secao-favoritos").hidden = !favoritas.length;
    this.$favoritos.replaceChildren(...favoritas.map((p) => el("div", { class: "no" },
      el("div", { class: "no-linha" + (p.id === atual ? " ativo" : ""), style: "padding-left:8px", onclick: () => this.abrirPagina(p.id) },
        el("span", { class: "no-seta invisivel" }), el("span", { class: "no-icone" }, p.icone || "📄"),
        el("span", { class: "no-titulo" }, p.titulo || "Sem título")))));
    document.querySelectorAll(".lateral-item[data-rota]").forEach((a) =>
      a.classList.toggle("ativo", a.dataset.rota === this.rotaAtual));
  },

  alternarNo(id) {
    if (this.abertos.has(id)) this.abertos.delete(id); else this.abertos.add(id);
    localStorage.setItem("babuxca.abertos", JSON.stringify([...this.abertos]));
    this.renderLateral();
  },

  menuDaPagina(p, ancora) {
    menu([
      { emoji: p.favorita ? "☆" : "⭐", rotulo: p.favorita ? "Tirar dos favoritos" : "Favoritar", acao: () => this.favoritar(p) },
      { emoji: "＋", rotulo: "Nova página dentro desta", acao: () => this.novaPagina(p.id) },
      { emoji: "⬇", rotulo: "Baixar em markdown (.md)", acao: () => this.exportar(p.id) },
      "-",
      { emoji: "🗑", rotulo: "Mandar para a lixeira", perigo: true, acao: () => this.apagarPagina(p) },
    ], ancora);
  },

  async favoritar(p) {
    await api("PATCH", `/api/paginas/${p.id}`, { favorita: p.favorita ? 0 : 1 });
    await this.recarregarPaginas();
    if (this.paginaAberta()?.id === p.id) this.mostrarAcoesDaPagina();
  },

  async exportar(id) {
    const p = await api("GET", `/api/paginas/${id}`);
    const blob = new Blob([`# ${p.titulo}\n\n${p.conteudo}\n`], { type: "text/markdown" });
    const a = el("a", { href: URL.createObjectURL(blob), download: `${(p.titulo || "pagina").replace(/[\\/:*?"<>|]/g, "")}.md` });
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  },

  async apagarPagina(p) {
    const filhas = (this.filhos?.get(p.id) || []).length;
    const ok = await confirmar("Mandar para a lixeira?",
      `«${p.titulo || "Sem título"}»${filhas ? ` e as ${filhas} páginas dentro dela` : ""} vão para a lixeira. Dá para restaurar depois.`,
      "Mandar para a lixeira");
    if (!ok) return;
    await api("DELETE", `/api/paginas/${p.id}`);
    aviso("Página na lixeira.");
    await this.recarregarPaginas();
    if (this.paginaAberta()?.id === p.id) location.hash = "#/inicio";
  },

  async novaPagina(pai) {
    const p = await api("POST", "/api/paginas", { titulo: "", pai });
    if (pai) { this.abertos.add(pai); localStorage.setItem("babuxca.abertos", JSON.stringify([...this.abertos])); }
    await this.recarregarPaginas();
    document.activeElement?.blur(); // um Enter não pode criar outra página
    this.focarTitulo = p.id;
    this.abrirPagina(p.id);
  },

  // ------------------------------------------------------------ navegação
  abrirPagina(id) {
    if (!id) return;
    if (this.chatCheio) this.alternarChatCheio();
    if (location.hash === `#/p/${id}`) this.rotear();
    else location.hash = `#/p/${id}`;
  },

  paginaAberta() {
    return this.rotaAtual === "pagina" ? this.editor.pagina : null;
  },

  listaDePaginas() {
    return [...this.estado.paginas].sort((a, b) => (b.atualizada || "").localeCompare(a.atualizada || ""));
  },

  paginaPorTitulo(titulo, tipo) {
    return this.estado.paginas.find((p) => p.titulo === titulo && (!tipo || p.tipo === tipo));
  },

  async rotear() {
    const h = location.hash;
    fecharFlutuante();
    let m;
    if ((m = h.match(/^#\/p\/(\w+)/))) {
      this.rotaAtual = "pagina";
      try {
        const p = await this.editor.abrir(m[1]);
        if (!p) return; // pediram outra página enquanto esta chegava
        document.title = `${p.titulo || "Sem título"} · Babuxca`;
        this.mostrarMigalhas(p);
        this.mostrarAcoesDaPagina();
        if (this.focarTitulo === p.id) { this.focarTitulo = null; this.editor.focarTitulo(); }
      } catch {
        aviso("Essa página não existe mais.", "erro");
        location.hash = "#/inicio";
        return;
      }
    } else {
      this.editor.vezAbrir = (this.editor.vezAbrir || 0) + 1; // uma página que ainda estava chegando não entra mais
      await this.editor.salvarAgora();
      this.editor.pagina = null;
      if (h === "#/progresso") { this.rotaAtual = "progresso"; this.mostrarProgresso(); }
      else { this.rotaAtual = "inicio"; this.mostrarInicio(); }
    }
    this.chat.atualizarAnexo();
    this.renderLateral();
    $(".centro-rolagem").scrollTop = 0;
  },

  mostrarMigalhas(p) {
    const caminho = [];
    let atual = p;
    while (atual) {
      caminho.unshift(atual);
      atual = atual.pai ? this.estado.paginas.find((x) => x.id === atual.pai) : null;
    }
    this.$migalhas.replaceChildren(...caminho.flatMap((c, k) => [
      k ? el("span", { class: "migalha-sep" }, "/") : "",
      el("a", { class: "migalha", href: `#/p/${c.id}` }, `${c.icone || "📄"} ${c.titulo || "Sem título"}`)]));
  },

  mostrarAcoesDaPagina() {
    const p = this.editor.pagina;
    if (!p) return;
    const info = this.estado.paginas.find((x) => x.id === p.id) || p;
    this.$acoesCentro.replaceChildren(
      el("button", { class: "icone-botao" + (info.favorita ? " ligado" : ""), title: info.favorita ? "Tirar dos favoritos" : "Favoritar",
        html: icone("estrela"), onclick: () => this.favoritar(info) }),
      el("button", { class: "icone-botao", title: "Mais", "data-abre-flutuante": true, html: icone("pontos"),
        onclick: (e) => this.menuDaPagina(info, e.currentTarget) }));
  },

  aoMudarPagina(p) {
    const info = this.estado.paginas.find((x) => x.id === p.id);
    if (info) { info.titulo = p.titulo; info.icone = p.icone; }
    clearTimeout(this.tLateral);
    this.tLateral = setTimeout(() => { this.renderLateral(); this.mostrarMigalhas(p); }, 120);
    document.title = `${p.titulo || "Sem título"} · Babuxca`;
  },

  // A Babuxca escreveu no caderno (erros, vocabulário, aula, anotação nova)
  async aoAnotar(anotacoes, abrir, { silencioso = false } = {}) {
    await this.recarregarPaginas();
    const aberta = this.paginaAberta();
    if (aberta && anotacoes.some((a) => a && a.id === aberta.id)) {
      try { await this.editor.recarregarSeMudou(); } catch { /* fica para a próxima */ }
    }
    if (abrir && aberta?.id !== abrir) this.abrirPagina(abrir);
    if (!silencioso) {
      for (const a of anotacoes) {
        const linha = [...this.$arvore.querySelectorAll(".no-linha")].find((x) => x.onclick && x.title === a.titulo);
        linha?.classList.add("piscar");
      }
    }
  },

  // ------------------------------------------------------------ telas: início e progresso
  saudacao() {
    const h = new Date().getHours();
    if (h < 5) return ["Доброй ночи!", "Boa noite! Estudando até tarde?"];
    if (h < 12) return ["Доброе утро!", "Bom dia! Vamos estudar um pouco de russo?"];
    if (h < 18) return ["Добрый день!", "Boa tarde! Que tal uma aula rápida?"];
    return ["Добрый вечер!", "Boa noite! Vamos praticar russo?"];
  },

  async mostrarInicio(recarregar = true) {
    this.$migalhas.replaceChildren(el("span", { class: "migalha" }, "🏠 Início"));
    this.$acoesCentro.replaceChildren();
    document.title = "Babuxca";
    const [ru, pt] = this.saudacao();
    const cartoes = el("div", { class: "cartoes" }, el("div", { class: "cartao carregando" }, "Carregando o seu progresso…"));
    const recentes = this.listaDePaginas().slice(0, 8);
    const conversas = (this.estado.conversas || []).slice(0, 5);
    this.$conteudo.replaceChildren(el("div", { class: "inicio" },
      el("div", { class: "inicio-saudacao" },
        el("div", { class: "avatar enorme" }, "Б"),
        el("div", {}, el("div", { class: "inicio-ru" }, ru), el("div", { class: "inicio-pt" }, pt))),
      cartoes,
      el("h3", { class: "secao-titulo" }, "Páginas recentes"),
      el("div", { class: "grade-paginas" }, recentes.map((p) => el("a", { class: "cartao-pagina", href: `#/p/${p.id}` },
        el("div", { class: "cartao-pagina-icone" }, p.icone || "📄"),
        el("div", { class: "cartao-pagina-titulo" }, p.titulo || "Sem título"),
        el("div", { class: "cartao-pagina-data" }, dataRelativa(p.atualizada))))),
      conversas.length ? el("h3", { class: "secao-titulo" }, "Conversas recentes") : "",
      conversas.length ? el("div", { class: "lista-conversas" }, conversas.map((c) =>
        el("button", { class: "conversa-linha", onclick: () => this.chat.carregarConversa(c.id) },
          el("span", {}, c.modo === "aula" ? "📘" : "💬"), el("span", { class: "conversa-titulo" }, c.titulo),
          el("span", { class: "conversa-data" }, dataRelativa(c.atualizada))))) : ""));
    if (!recarregar && this.progressoCache) return this.preencherCartoes(cartoes, this.progressoCache);
    try {
      this.progressoCache = await api("GET", "/api/progresso");
      if (this.rotaAtual === "inicio") this.preencherCartoes(cartoes, this.progressoCache);
    } catch {
      cartoes.replaceChildren(el("div", { class: "cartao" }, el("div", { class: "cartao-rotulo" }, "Progresso"),
        el("p", {}, "A professora está desligada, então não consigo mostrar o progresso agora. O caderno funciona normalmente.")));
    }
  },

  preencherCartoes(cartoes, dados) {
    const prog = dados.progresso;
    const total = prog.topicos.length || 1;
    const prox = dados.proximo;
    const fichaProx = prox && prog.topicos.find((t) => t.id === prox.id)?.pagina;
    cartoes.replaceChildren(
      el("div", { class: "cartao cartao-trilha" },
        el("div", { class: "cartao-rotulo" }, prox ? "Próximo passo da trilha" : "Trilha completa! 🎉"),
        el("div", { class: "cartao-titulo" }, prox ? prox.titulo : "Você já estudou todos os tópicos."),
        prox ? el("div", { class: "cartao-botoes" },
          el("button", { class: "botao primario", onclick: () => this.chat.comecarAula(prox.id) }, "📘 Começar aula"),
          fichaProx ? el("button", { class: "botao", onclick: () => this.abrirPagina(fichaProx) }, "Ler a ficha") : "") : ""),
      el("div", { class: "cartao" },
        el("div", { class: "cartao-rotulo" }, "Seu progresso"),
        el("div", { class: "numero-grande" }, `${prog.estudados}`, el("span", {}, ` de ${total} tópicos`)),
        el("div", { class: "barra-progresso" }, el("div", { style: `width:${(100 * prog.estudados) / total}%` })),
        el("div", { class: "cartao-miudo" }, `${prog.palavras_usadas} de ${prog.palavras_total} palavras do curso já usadas · ${prog.erros} ${prog.erros === 1 ? "erro corrigido" : "erros corrigidos"}`),
        el("a", { class: "link", href: "#/progresso" }, "Ver a trilha inteira →")),
      el("div", { class: "cartao" },
        el("div", { class: "cartao-rotulo" }, "Para revisar"),
        dados.revisar.length
          ? el("div", { class: "lista-revisar" }, dados.revisar.map((r) => {
            const ficha = prog.topicos.find((t) => t.id === r.id)?.pagina;
            return el("button", { class: "revisar", onclick: () => ficha && this.abrirPagina(ficha) },
              el("span", {}, r.titulo), el("span", { class: "etiqueta" }, `${r.erros} ${r.erros === 1 ? "erro" : "erros"}`));
          }))
          : el("p", { class: "cartao-miudo" }, "Nenhum erro nos últimos 30 dias. Converse com a Babuxca para ela descobrir o que revisar.")));
  },

  async mostrarProgresso() {
    this.$migalhas.replaceChildren(el("span", { class: "migalha" }, "📈 Progresso"));
    this.$acoesCentro.replaceChildren();
    document.title = "Progresso · Babuxca";
    this.$conteudo.replaceChildren(el("div", { class: "pagina" }, el("p", {}, "Carregando…")));
    let dados;
    try { dados = await api("GET", "/api/progresso"); } catch (e) {
      this.$conteudo.replaceChildren(el("div", { class: "pagina" }, el("h1", { class: "titulo-tela" }, "📈 Seu progresso"),
        el("p", {}, "A professora está desligada, então não consigo ler o progresso: " + e.message)));
      return;
    }
    const prog = dados.progresso;
    const prox = dados.proximo?.id;
    const linhas = prog.topicos.map((t, k) => {
      const estado = t.vezes ? `estudado${t.vezes > 1 ? ` ${t.vezes}×` : ""}` : t.id === prox ? "próximo" : "a estudar";
      return el("div", { class: "trilha-linha" + (t.vezes ? " feito" : "") + (t.id === prox ? " proximo" : "") },
        el("span", { class: "trilha-num" }, t.vezes ? "✓" : String(k + 1)),
        el("span", { class: "trilha-titulo" }, t.titulo),
        el("span", { class: "etiqueta " + (t.vezes ? "verde" : t.id === prox ? "laranja" : "") }, estado),
        el("span", { class: "trilha-botoes" },
          t.pagina ? el("button", { class: "botao pequeno", onclick: () => this.abrirPagina(t.pagina) }, "Ficha") : "",
          el("button", { class: "botao pequeno primario", onclick: () => this.chat.comecarAula(t.id) }, "Aula")));
    });
    this.$conteudo.replaceChildren(el("div", { class: "pagina" },
      el("h1", { class: "titulo-tela" }, "📈 Seu progresso"),
      el("p", { class: "subtitulo-tela" }, `${prog.estudados} de ${prog.topicos.length} tópicos estudados · ${prog.palavras_usadas} palavras usadas · ${prog.erros} ${prog.erros === 1 ? "erro corrigido" : "erros corrigidos"}`),
      el("div", { class: "barra-progresso grande" }, el("div", { style: `width:${(100 * prog.estudados) / (prog.topicos.length || 1)}%` })),
      el("h3", { class: "secao-titulo" }, "A trilha"),
      el("div", { class: "trilha" }, linhas)));
  },

  // ------------------------------------------------------------ busca e lixeira
  buscar() {
    const fundo = el("div", { class: "modal-fundo busca-fundo" });
    const entrada = el("input", { class: "busca-entrada", placeholder: "Buscar nas páginas…  (Esc fecha)" });
    const lista = el("div", { class: "busca-resultados" });
    let resultados = [];
    let sel = 0;
    const fechar = () => fundo.remove();
    const desenhar = () => {
      lista.replaceChildren(...resultados.map((r, k) => el("button", { class: "busca-item" + (k === sel ? " ativo" : ""),
        onclick: () => { fechar(); this.abrirPagina(r.id); } },
        el("span", { class: "busca-icone" }, r.icone || "📄"),
        el("span", { class: "busca-texto" }, el("span", { class: "busca-titulo" }, r.titulo || "Sem título"),
          r.trecho ? el("span", { class: "busca-trecho" }, r.trecho) : ""))));
      if (!resultados.length) {
        lista.append(el("div", { class: "busca-vazia" }, entrada.value.trim() ? "Nada encontrado." : "Digite para buscar. Ex.: genitivo, книга, aula"));
      }
    };
    let t;
    entrada.addEventListener("input", () => {
      clearTimeout(t);
      t = setTimeout(async () => {
        const q = entrada.value.trim();
        resultados = q ? await api("GET", "/api/buscar?q=" + encodeURIComponent(q)) : this.listaDePaginas().slice(0, 8);
        sel = 0;
        desenhar();
      }, 120);
    });
    entrada.addEventListener("keydown", (e) => {
      if (e.key === "Escape") fechar();
      else if (e.key === "ArrowDown") { e.preventDefault(); sel = Math.min(sel + 1, resultados.length - 1); desenhar(); }
      else if (e.key === "ArrowUp") { e.preventDefault(); sel = Math.max(sel - 1, 0); desenhar(); }
      else if (e.key === "Enter" && resultados[sel]) { fechar(); this.abrirPagina(resultados[sel].id); }
    });
    fundo.addEventListener("mousedown", (e) => { if (e.target === fundo) fechar(); });
    fundo.append(el("div", { class: "busca" }, el("div", { class: "busca-topo", html: icone("busca") }, entrada), lista));
    document.body.append(fundo);
    resultados = this.listaDePaginas().slice(0, 8);
    desenhar();
    entrada.focus();
  },

  async mostrarLixeira() {
    const itens = await api("GET", "/api/lixeira");
    const lista = el("div", { class: "menu lixeira" }, el("div", { class: "menu-titulo" }, "Lixeira"),
      itens.length ? itens.map((p) => el("div", { class: "lixeira-item" },
        el("span", { class: "lixeira-titulo" }, `${p.icone} ${p.titulo || "Sem título"}`),
        el("button", { class: "botao pequeno", onclick: async () => {
          await api("POST", `/api/paginas/${p.id}/restaurar`);
          fecharFlutuante();
          aviso("Página restaurada.", "ok");
          await this.recarregarPaginas();
          this.abrirPagina(p.id);
        } }, "Restaurar"),
        el("button", { class: "icone-botao pequeno", title: "Apagar de vez", html: icone("lixo", 15), onclick: async () => {
          fecharFlutuante();
          if (await confirmar("Apagar de vez?", `«${p.titulo || "Sem título"}» vai ser apagada para sempre. Isso não dá para desfazer.`, "Apagar de vez")) {
            await api("DELETE", `/api/lixeira/${p.id}`);
            aviso("Apagada de vez.");
          }
        } })))
        : el("div", { class: "menu-vazio" }, "A lixeira está vazia."));
    flutuante(lista, $("#bt-lixeira"), { lado: "cima", largura: 340 });
  },
};

window.babuxca = app;
app.iniciar();
export { escapar };
