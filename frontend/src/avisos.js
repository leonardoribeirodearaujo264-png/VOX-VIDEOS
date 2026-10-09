// Canal de avisos para componentes que não recebem `avisar` por prop.
//
// Existe por um motivo específico: as imagens que falham estão espalhadas em
// Preview, PainelElementos e Galeria — três componentes que não têm relação
// entre si e que precisariam receber `avisar` atravessando outros tantos.
// Enfiar uma prop por toda essa cadeia só para um aviso de erro deixaria a
// assinatura dos componentes pior do que o problema que resolve.
//
// É deliberadamente minúsculo: um ouvinte só (o App), registrado uma vez.
// Não vire um barramento de eventos — se outra coisa precisar avisar, passe
// por prop.

let ouvinte = null;

/** O App chama isto uma vez. Devolve a função de cancelar. */
export function registrarAviso(fn) {
  ouvinte = fn;
  return () => { if (ouvinte === fn) ouvinte = null; };
}

// Mesma falha repetida não vira dez avisos: um ícone quebrado costuma
// aparecer em várias camadas ao mesmo tempo (preview + miniaturas), e sem
// isto o usuário levaria 63 toasts de uma vez.
const recentes = new Map();
const JANELA_MS = 10000;

export function avisarGlobal(texto, tipo = "erro") {
  if (!ouvinte || !texto) return;
  const agora = Date.now();
  for (const [k, t] of recentes) if (agora - t > JANELA_MS) recentes.delete(k);
  if (recentes.has(texto)) return;
  recentes.set(texto, agora);
  ouvinte(texto, tipo);
}
