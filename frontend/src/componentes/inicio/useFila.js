import { useEffect, useState } from "react";
import { api } from "../../api.js";

const A_CADA_MS = 2000;

/** Acompanha o /api/fila enquanto a tela estiver aberta e visivel.
 *
 *  - `fila`: o ultimo estado (ou null antes da primeira resposta);
 *  - `indisponivel`: o backend nao tem a rota (404) -- para de perguntar;
 *  - `erro`: a ultima falha de rede/servidor, sempre mostrada na tela.
 *  A aba escondida nao consulta: nada de trabalho a toa. */
export default function useFila(ativo = true, intervalo = A_CADA_MS) {
  const [fila, setFila] = useState(null);
  const [erro, setErro] = useState(null);
  const [indisponivel, setIndisponivel] = useState(false);

  useEffect(() => {
    if (!ativo) return undefined;
    let vivo = true;
    let timer = null;

    const consultar = async () => {
      if (typeof document !== "undefined" && document.hidden) return agendar();
      try {
        const f = await api.fila();
        if (!vivo) return undefined;
        setFila(f);
        setErro(null);
      } catch (e) {
        if (!vivo) return undefined;
        if (e.status === 404) { setIndisponivel(true); return undefined; }
        setErro(e.message || "não consegui ler a fila");
      }
      return agendar();
    };
    const agendar = () => { if (vivo) timer = setTimeout(consultar, intervalo); };

    consultar();
    return () => { vivo = false; clearTimeout(timer); };
  }, [ativo, intervalo]);

  return { fila, erro, indisponivel };
}
