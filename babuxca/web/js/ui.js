// Peças de interface usadas em todo o app: avisos, menus flutuantes, janelas e ícones.
import { escapar } from "./markdown.js";

export const $ = (sel, raiz = document) => raiz.querySelector(sel);
export const $$ = (sel, raiz = document) => [...raiz.querySelectorAll(sel)];

export function el(tag, atributos = {}, ...filhos) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(atributos)) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "class") e.className = v;
    else if (k === "html") e.innerHTML = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else e.setAttribute(k, v === true ? "" : v);
  }
  for (const f of filhos.flat()) {
    if (f === null || f === undefined || f === false) continue;
    e.append(f instanceof Node ? f : document.createTextNode(String(f)));
  }
  return e;
}

// ------------------------------------------------------------ ícones (traço simples, cor do texto)
const CAMINHOS = {
  busca: '<circle cx="11" cy="11" r="6.5"/><path d="m16 16 4.5 4.5"/>',
  casa: '<path d="M4 11.5 12 5l8 6.5V20a1 1 0 0 1-1 1h-4.5v-6h-5v6H5a1 1 0 0 1-1-1z"/>',
  grafico: '<path d="M5 20V10M12 20V4M19 20v-7"/>',
  mais: '<path d="M12 5v14M5 12h14"/>',
  pontos: '<circle cx="5.5" cy="12" r="1.2"/><circle cx="12" cy="12" r="1.2"/><circle cx="18.5" cy="12" r="1.2"/>',
  arrastar: '<circle cx="9" cy="6" r="1.2"/><circle cx="15" cy="6" r="1.2"/><circle cx="9" cy="12" r="1.2"/>' +
    '<circle cx="15" cy="12" r="1.2"/><circle cx="9" cy="18" r="1.2"/><circle cx="15" cy="18" r="1.2"/>',
  seta: '<path d="m9 6 6 6-6 6"/>',
  lixo: '<path d="M5 7h14M10 7V5h4v2M7 7l1 13h8l1-13"/>',
  tema: '<circle cx="12" cy="12" r="8"/><path d="M12 4a8 8 0 0 1 0 16z" fill="currentColor" stroke="none"/>',
  enviar: '<path d="M5 12h13M13 6l6 6-6 6"/>',
  parar: '<rect x="7" y="7" width="10" height="10" rx="2"/>',
  historico: '<path d="M4 12a8 8 0 1 0 2.3-5.6M4 4v4.5h4.5"/><path d="M12 8v4.5l3 2"/>',
  nova: '<path d="M12 20h8M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/>',
  teclado: '<rect x="3" y="6" width="18" height="12" rx="2"/><path d="M7 10h.01M11 10h.01M15 10h.01M7 14h10"/>',
  pagina: '<path d="M7 3h7l5 5v12a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1z"/><path d="M14 3v5h5"/>',
  expandir: '<path d="M15 4h5v5M9 20H4v-5M20 4l-6 6M4 20l6-6"/>',
  recolher: '<path d="M14 10h5M14 10V5M10 14H5M10 14v5M14 10l6-6M10 14l-6 6"/>',
  fechar: '<path d="M6 6l12 12M18 6 6 18"/>',
  copiar: '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V5a1 1 0 0 0-1-1H5a1 1 0 0 0-1 1v10a1 1 0 0 0 1 1h3"/>',
  alfinete: '<path d="M9 4h6l-1 6 3 3H7l3-3z"/><path d="M12 13v7"/>',
  estrela: '<path d="m12 4 2.4 4.9 5.4.8-3.9 3.8.9 5.4-4.8-2.6-4.8 2.6.9-5.4L4.2 9.7l5.4-.8z"/>',
  lateral: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16"/>',
  livro: '<path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v15H6.5A2.5 2.5 0 0 0 4 20.5z"/><path d="M4 20.5A2.5 2.5 0 0 1 6.5 18H20v3H6.5"/>',
  brilho: '<path d="M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5 18 18M6 18l2.5-2.5M15.5 8.5 18 6"/>',
};

export function icone(nome, tamanho = 18) {
  return `<svg class="ico" width="${tamanho}" height="${tamanho}" viewBox="0 0 24 24" fill="none" stroke="currentColor" ` +
    `stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${CAMINHOS[nome] || ""}</svg>`;
}

// ------------------------------------------------------------ avisos rápidos
export function aviso(texto, tipo = "info", ms = 3200) {
  const caixa = $("#avisos");
  const a = el("div", { class: `aviso aviso-${tipo}` }, texto);
  caixa.append(a);
  requestAnimationFrame(() => a.classList.add("visivel"));
  setTimeout(() => { a.classList.remove("visivel"); setTimeout(() => a.remove(), 300); }, ms);
}

// ------------------------------------------------------------ menu flutuante
let flutuanteAtual = null;

export function fecharFlutuante() {
  if (flutuanteAtual) {
    flutuanteAtual.remove();
    flutuanteAtual = null;
  }
}

export function flutuante(conteudo, ancora, { lado = "baixo", classe = "", largura } = {}) {
  fecharFlutuante();
  const f = el("div", { class: "flutuante " + classe });
  if (largura) f.style.width = largura + "px";
  f.append(conteudo);
  document.body.append(f);
  posicionar(f, ancora, lado);
  flutuanteAtual = f;
  return f;
}

export function posicionar(f, ancora, lado = "baixo") {
  const r = ancora instanceof DOMRect || (ancora && "left" in ancora && !(ancora instanceof Element))
    ? ancora : ancora.getBoundingClientRect();
  const fr = f.getBoundingClientRect();
  let x = r.left;
  let y = lado === "cima" ? r.top - fr.height - 6 : r.bottom + 6;
  if (lado === "direita") { x = r.right + 6; y = r.top; }
  x = Math.max(8, Math.min(x, innerWidth - fr.width - 8));
  if (y + fr.height > innerHeight - 8) y = Math.max(8, r.top - fr.height - 6);
  if (y < 8) y = 8;
  f.style.left = x + "px";
  f.style.top = y + "px";
}

document.addEventListener("mousedown", (e) => {
  if (flutuanteAtual && !flutuanteAtual.contains(e.target) && !e.target.closest("[data-abre-flutuante]")) {
    fecharFlutuante();
  }
});
document.addEventListener("keydown", (e) => { if (e.key === "Escape") fecharFlutuante(); });

// Menu simples: [{rotulo, icone?, acao, perigo?}] ou "-" para separar
export function menu(itens, ancora, opcoes) {
  const lista = el("div", { class: "menu" });
  for (const it of itens) {
    if (it === "-") { lista.append(el("div", { class: "menu-sep" })); continue; }
    if (it.titulo) { lista.append(el("div", { class: "menu-titulo" }, it.titulo)); continue; }
    lista.append(el("button", {
      class: "menu-item" + (it.perigo ? " perigo" : ""),
      onclick: () => { fecharFlutuante(); it.acao(); },
    }, it.emoji ? el("span", { class: "menu-emoji" }, it.emoji) : "", it.rotulo,
    it.atalho ? el("span", { class: "menu-atalho" }, it.atalho) : ""));
  }
  return flutuante(lista, ancora, opcoes);
}

// ------------------------------------------------------------ janela de confirmação
export function confirmar(titulo, texto, rotulo = "Apagar") {
  return new Promise((resolver) => {
    const fundo = el("div", { class: "modal-fundo" });
    const fechar = (v) => { fundo.remove(); resolver(v); };
    const caixa = el("div", { class: "modal" },
      el("h3", {}, titulo),
      el("p", {}, texto),
      el("div", { class: "modal-botoes" },
        el("button", { class: "botao", onclick: () => fechar(false) }, "Cancelar"),
        el("button", { class: "botao perigo", onclick: () => fechar(true) }, rotulo)));
    fundo.append(caixa);
    fundo.addEventListener("mousedown", (e) => { if (e.target === fundo) fechar(false); });
    document.body.append(fundo);
    caixa.querySelector(".perigo").focus();
  });
}

export function dataRelativa(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  const hoje = new Date();
  const dias = Math.round((new Date(hoje.toDateString()) - new Date(d.toDateString())) / 86400000);
  const hora = d.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
  if (dias === 0) return `hoje, ${hora}`;
  if (dias === 1) return `ontem, ${hora}`;
  if (dias < 7) return `há ${dias} dias`;
  return d.toLocaleDateString("pt-BR", { day: "numeric", month: "short" });
}

export const EMOJIS = ["📄", "📝", "📘", "📗", "📕", "📚", "📖", "✏️", "💡", "⭐", "🔥", "🎯", "🧠", "💬", "🗣️", "🎧",
  "🍵", "🪆", "🐻", "❄️", "🏛️", "🚇", "🍽️", "🛒", "✈️", "🏠", "👪", "💼", "🎵", "🎬", "⚽", "🌍", "🔤", "🔢", "⏰", "📅",
  "✅", "❗", "❓", "🌟"];

export { escapar };
