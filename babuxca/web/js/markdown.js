// Markdown <-> blocos. As páginas ficam guardadas em markdown; o editor mostra cada bloco (parágrafo,
// título, item de lista, tabela...) separado, como no Notion.

export function escapar(s) {
  return String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
}

// ------------------------------------------------------------ texto dentro do bloco
export function inline(texto) {
  let s = escapar(texto);
  const guardados = [];
  const guardar = (html) => `\u0000${guardados.push(html) - 1}\u0000`;
  s = s.replace(/`([^`\n]+)`/g, (_, c) => guardar(`<code>${c}</code>`));
  s = s.replace(/_{3,}/g, (m) => guardar(`<span class="lacuna">${m}</span>`)); // lacuna de exercício: ___
  s = s.replace(/\[([^\]\n]+)\]\(([^)\s]+)\)/g, (_, t, url) => {
    if (url.startsWith("#p/")) {
      return guardar(`<a href="${url}" class="link-pagina" data-pagina="${url.slice(3)}">`) + t + guardar("</a>");
    }
    if (/^https?:\/\//.test(url)) {
      return guardar(`<a href="${url}" target="_blank" rel="noopener noreferrer">`) + t + guardar("</a>");
    }
    return t;
  });
  s = s.replace(/\*\*(?=\S)([\s\S]*?\S)\*\*/g, "<strong>$1</strong>");
  s = s.replace(/__(?=\S)([\s\S]*?\S)__/g, "<strong>$1</strong>");
  s = s.replace(/~~(?=\S)([\s\S]*?\S)~~/g, "<del>$1</del>");
  s = s.replace(/(?<![\p{L}\p{N}*\\])\*(?=[^\s*])([^*\n]*?[^\s*\\])\*(?![\p{L}\p{N}*])/gu, "<em>$1</em>");
  s = s.replace(/(?<![\p{L}\p{N}_])_(?=[^\s_])([^_\n]*?[^\s_])_(?![\p{L}\p{N}_])/gu, "<em>$1</em>");
  s = s.replace(/\n/g, "<br>");
  return s.replace(/\u0000(\d+)\u0000/g, (_, i) => guardados[+i]);
}

// ------------------------------------------------------------ markdown -> blocos
const RE = {
  titulo: /^(#{1,3})\s+(.*)$/,
  divisor: /^\s*(?:-{3,}|\*{3,}|_{3,})\s*$/,
  tarefa: /^(\s*)[-*+]\s+\[( |x|X)\]\s?(.*)$/,
  lista: /^(\s*)[-*+]\s+(.*)$/,
  numerada: /^(\s*)(\d+)[.)]\s+(.*)$/,
  citacao: /^\s*>\s?(.*)$/,
  cerca: /^\s*```(.*)$/,
  linhaTabela: /^\s*\|.*\|\s*$/,
  sepTabela: /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/,
};
const EMOJI = /^(\p{Extended_Pictographic}️?(?:‍\p{Extended_Pictographic}️?)*)\s*/u;
const LISTAS = ["lista", "numerada", "tarefa"];

function nivelDe(espacos) {
  const n = espacos.replace(/\t/g, "    ").length;
  return n === 0 ? 0 : n <= 3 ? 1 : 2;
}

function item(l) {
  let m;
  if ((m = l.match(RE.tarefa))) return { tipo: "tarefa", nivel: nivelDe(m[1]), marcado: m[2] !== " ", texto: m[3] };
  if ((m = l.match(RE.lista)) && !RE.divisor.test(l)) return { tipo: "lista", nivel: nivelDe(m[1]), texto: m[2] };
  if ((m = l.match(RE.numerada))) return { tipo: "numerada", nivel: nivelDe(m[1]), num: +m[2], texto: m[3] };
  return null;
}

function comecaBloco(linhas, i) {
  const l = linhas[i];
  return RE.titulo.test(l) || RE.divisor.test(l) || RE.citacao.test(l) || RE.cerca.test(l) || !!item(l) ||
    (RE.linhaTabela.test(l) && i + 1 < linhas.length && RE.sepTabela.test(linhas[i + 1]));
}

export function parse(md) {
  const linhas = String(md || "").replace(/\r\n?/g, "\n").split("\n");
  const blocos = [];
  let i = 0;
  while (i < linhas.length) {
    const l = linhas[i];
    if (!l.trim()) { i++; continue; }
    let m;
    if ((m = l.match(RE.cerca))) {
      const corpo = [];
      i++;
      while (i < linhas.length && !RE.cerca.test(linhas[i])) corpo.push(linhas[i++]);
      i++;
      blocos.push({ tipo: "codigo", texto: corpo.join("\n"), lang: m[1].trim() });
      continue;
    }
    if ((m = l.match(RE.titulo))) { blocos.push({ tipo: "h" + m[1].length, texto: m[2].trim() }); i++; continue; }
    if (RE.divisor.test(l)) { blocos.push({ tipo: "divisor", texto: "" }); i++; continue; }
    if (RE.linhaTabela.test(l) && i + 1 < linhas.length && RE.sepTabela.test(linhas[i + 1])) {
      const corpo = [l.trim(), linhas[i + 1].trim()];
      i += 2;
      while (i < linhas.length && RE.linhaTabela.test(linhas[i])) corpo.push(linhas[i++].trim());
      blocos.push({ tipo: "tabela", texto: corpo.join("\n") });
      continue;
    }
    if (RE.citacao.test(l)) {
      const corpo = [];
      while (i < linhas.length && RE.citacao.test(linhas[i])) corpo.push(linhas[i++].match(RE.citacao)[1]);
      const texto = corpo.join("\n");
      const e = texto.match(EMOJI);
      if (e) blocos.push({ tipo: "destaque", emoji: e[1], texto: texto.slice(e[0].length) });
      else blocos.push({ tipo: "citacao", texto });
      continue;
    }
    const it = item(l);
    if (it) {
      i++;
      // linhas seguintes recuadas (sem marcador) continuam o mesmo item
      while (i < linhas.length && linhas[i].trim() && /^\s+/.test(linhas[i]) && !item(linhas[i])) {
        it.texto += "\n" + linhas[i].trim();
        i++;
      }
      blocos.push(it);
      continue;
    }
    const corpo = [l];
    i++;
    while (i < linhas.length && linhas[i].trim() && !comecaBloco(linhas, i)) corpo.push(linhas[i++]);
    blocos.push({ tipo: "paragrafo", texto: corpo.join("\n") });
  }
  return blocos;
}

// números mostrados numa lista numerada (respeita o número do primeiro item: "2." continua "2.")
export function numeracao(blocos) {
  const nums = new Array(blocos.length).fill(0);
  const contadores = [];
  blocos.forEach((b, i) => {
    if (b.tipo !== "numerada") {
      if (!LISTAS.includes(b.tipo)) contadores.length = 0;
      return;
    }
    const n = b.nivel || 0;
    contadores.length = Math.min(contadores.length, n + 1);
    contadores[n] = contadores[n] ? contadores[n] + 1 : (b.num || 1);
    nums[i] = contadores[n];
  });
  return nums;
}

// ------------------------------------------------------------ blocos -> markdown
export function serializar(blocos) {
  const nums = numeracao(blocos);
  let saida = "";
  let anterior = null;
  blocos.forEach((b, i) => {
    if (b.tipo === "pedido" || b.tipo === "gerando") return; // pedido à Babuxca ainda na tela
    const recuo = "  ".repeat(b.nivel || 0);
    const cont = (t) => String(t ?? "").replace(/\n/g, "\n" + recuo + "  ");
    let md;
    switch (b.tipo) {
      case "h1": md = "# " + b.texto; break;
      case "h2": md = "## " + b.texto; break;
      case "h3": md = "### " + b.texto; break;
      case "lista": md = recuo + "- " + cont(b.texto); break;
      case "numerada": md = recuo + nums[i] + ". " + cont(b.texto); break;
      case "tarefa": md = recuo + "- [" + (b.marcado ? "x" : " ") + "] " + cont(b.texto); break;
      case "citacao": md = String(b.texto).split("\n").map((x) => "> " + x).join("\n"); break;
      case "destaque":
        md = String(b.texto).split("\n").map((x, k) => "> " + (k === 0 ? (b.emoji || "💡") + " " : "") + x).join("\n");
        break;
      case "codigo": md = "```" + (b.lang || "") + "\n" + b.texto + "\n```"; break;
      case "tabela": md = b.texto; break;
      case "divisor": md = "---"; break;
      default: md = b.texto;
    }
    if (!String(md).trim() && b.tipo === "paragrafo") return; // parágrafo vazio não vai para o arquivo
    const junto = anterior && LISTAS.includes(anterior.tipo) && LISTAS.includes(b.tipo);
    saida += (saida ? (junto ? "\n" : "\n\n") : "") + md;
    anterior = b;
  });
  return saida;
}

// ------------------------------------------------------------ blocos -> HTML (leitura)
function celulas(l) {
  let s = l.trim();
  if (s.startsWith("|")) s = s.slice(1);
  if (s.endsWith("|")) s = s.slice(0, -1);
  return s.split("|").map((c) => c.trim());
}

export function htmlTabela(texto) {
  const linhas = String(texto).split("\n").filter((l) => l.trim());
  if (linhas.length < 2) return `<p>${inline(texto)}</p>`;
  const cab = celulas(linhas[0]);
  const corpo = linhas.slice(2).map(celulas);
  const th = cab.map((c) => `<th>${inline(c)}</th>`).join("");
  const trs = corpo.map((r) => `<tr>${cab.map((_, k) => `<td>${inline(r[k] ?? "")}</td>`).join("")}</tr>`).join("");
  return `<div class="tabela-rolagem"><table><thead><tr>${th}</tr></thead><tbody>${trs}</tbody></table></div>`;
}

const TODO_ITALICO = /^\s*([*_])(?!\1)[^*_\n][\s\S]*[^*_\s]\1\s*$/;

export function htmlBloco(b, numero) {
  const t = inline(b.texto);
  switch (b.tipo) {
    case "h1": return `<h1>${t}</h1>`;
    case "h2": return `<h2>${t}</h2>`;
    case "h3": return `<h3>${t}</h3>`;
    case "lista": return `<div class="item"><span class="marcador">•</span><div class="texto-item">${t}</div></div>`;
    case "numerada":
      return `<div class="item"><span class="marcador num">${numero}.</span><div class="texto-item">${t}</div></div>`;
    case "tarefa":
      return `<div class="item tarefa${b.marcado ? " feita" : ""}"><span class="marcador"><input type="checkbox" ` +
        `class="caixa-tarefa"${b.marcado ? " checked" : ""}></span><div class="texto-item">${t}</div></div>`;
    case "citacao": return `<blockquote>${t}</blockquote>`;
    case "destaque":
      return `<div class="destaque"><span class="destaque-emoji">${escapar(b.emoji || "💡")}</span>` +
        `<div class="destaque-texto">${t}</div></div>`;
    case "codigo": return `<pre><code>${escapar(b.texto)}</code></pre>`;
    case "tabela": return htmlTabela(b.texto);
    case "divisor": return `<hr>`;
    default:
      return `<p${TODO_ITALICO.test(b.texto) ? ' class="traducao"' : ""}>${t}</p>`;
  }
}

// Markdown inteiro -> HTML, com as listas agrupadas (para as mensagens da conversa)
export function htmlMarkdown(md) {
  const blocos = parse(md);
  const nums = numeracao(blocos);
  return blocos.map((b, i) => {
    const nivel = b.nivel ? ` style="margin-left:${b.nivel * 1.4}em"` : "";
    return `<div class="bloco-leitura tipo-${b.tipo}"${nivel}>${htmlBloco(b, nums[i])}</div>`;
  }).join("");
}

// Texto simples (para copiar ou mandar para outro lugar)
export function textoSimples(md) {
  return String(md || "").replace(/\*\*|__|~~|`/g, "").replace(/\[([^\]]+)\]\([^)]+\)/g, "$1");
}
