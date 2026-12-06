// Conversa com o servidor da Babuxca.

export class ErroApi extends Error {
  constructor(mensagem, status, dados) {
    super(mensagem);
    this.status = status;
    this.dados = dados;
  }
}

export async function api(metodo, caminho, corpo) {
  const r = await fetch(caminho, {
    method: metodo,
    headers: corpo !== undefined ? { "Content-Type": "application/json" } : {},
    body: corpo !== undefined ? JSON.stringify(corpo) : undefined,
  });
  let dados = null;
  try { dados = await r.json(); } catch { /* sem corpo */ }
  if (!r.ok) throw new ErroApi((dados && dados.erro) || r.statusText, r.status, dados);
  return dados;
}

// Resposta aos pedaços: cada linha "data: {...}" vira uma chamada de aoEvento.
export async function fluxo(caminho, corpo, aoEvento, sinal) {
  const r = await fetch(caminho, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(corpo),
    signal: sinal,
  });
  if (!r.ok || !r.body) throw new ErroApi(r.statusText, r.status);
  const leitor = r.body.getReader();
  const decodificador = new TextDecoder();
  let resto = "";
  for (;;) {
    const { value, done } = await leitor.read();
    if (done) break;
    resto += decodificador.decode(value, { stream: true });
    let fim;
    while ((fim = resto.indexOf("\n\n")) >= 0) {
      const bloco = resto.slice(0, fim);
      resto = resto.slice(fim + 2);
      for (const linha of bloco.split("\n")) {
        if (linha.startsWith("data: ")) {
          try { aoEvento(JSON.parse(linha.slice(6))); } catch (e) { console.error(e); }
        }
      }
    }
  }
}
