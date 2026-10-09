import { useCallback, useEffect, useRef, useState } from "react";
import { avisarGlobal } from "../avisos.js";

/**
 * <img> que, ao falhar, APARECE em vez de sumir.
 *
 * O comportamento antigo era `onError -> visibility: hidden`. Parecia
 * limpo e era o pior caso possível: quando o rasterizador de ícones quebrou,
 * 63 ícones simplesmente não apareciam, sem um único aviso em lugar nenhum.
 * Quem usava concluía que "o editor não coloca os ícones" — e o defeito real
 * (uma dependência faltando) ficou invisível por dias.
 *
 * Aqui a falha vira:
 *   1. um retângulo tracejado no lugar exato, com "!" — dá para ver ONDE
 *      faltou, o que importa num editor visual;
 *   2. um aviso na interface, UMA vez por causa (não 63 vezes);
 *   3. a mensagem real do servidor, buscada depois da falha, porque o evento
 *      `error` de <img> não carrega corpo nem status.
 */
export default function ImagemSegura({
  src, alt = "", className, style, aoFalhar, ...resto
}) {
  const [falhou, setFalhou] = useState(false);
  const [motivo, setMotivo] = useState("");
  const ultimaSrc = useRef(null);

  // src nova: vale a pena tentar de novo (o usuário pode ter rodado o
  // instalador, trocado a cor, etc.)
  useEffect(() => {
    if (ultimaSrc.current !== src) {
      ultimaSrc.current = src;
      setFalhou(false);
      setMotivo("");
    }
  }, [src]);

  const aoErro = useCallback(async () => {
    setFalhou(true);
    let texto = "";
    try {
      // Buscamos de novo só para LER o erro. O <img> já falhou; esta
      // chamada não conserta nada, serve para dizer o motivo.
      const r = await fetch(src);
      if (!r.ok) {
        try {
          texto = (await r.json()).detail || `HTTP ${r.status}`;
        } catch {
          texto = `HTTP ${r.status}`;
        }
      } else {
        texto = "o arquivo chegou, mas o navegador não conseguiu exibir";
      }
    } catch {
      texto = "não consegui falar com o editor";
    }
    setMotivo(texto);
    avisarGlobal(texto, "erro");
    aoFalhar?.(texto, src);
  }, [src, aoFalhar]);

  if (falhou) {
    return (
      <span
        title={motivo || "não consegui carregar esta imagem"}
        className={className}
        style={{
          ...style,
          display: "grid",
          placeItems: "center",
          border: "1.5px dashed #f59e0b",
          borderRadius: 4,
          background: "rgba(245,158,11,0.10)",
          color: "#f59e0b",
          fontSize: 12,
          fontWeight: 700,
          lineHeight: 1,
          userSelect: "none",
        }}>
        !
      </span>
    );
  }

  return <img src={src} alt={alt} className={className} style={style}
    onError={aoErro} {...resto} />;
}
