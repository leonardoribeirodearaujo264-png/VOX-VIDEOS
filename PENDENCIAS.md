# Pendências

## Agente independente (aceitação de 12/10/2026)

**Rodada rápida (12/10/2026, noite).** Edição automática de 35 s: de 17 min /
US$ 0,76 para 8,5 min / US$ 0,50 (medido). Ainda abertas:
- **Meta de 6 min não atingida.** O render final ainda leva ~3,5 min
  (imagem 117 s + legenda queimada à parte 95 s). Próximo passo: queimar a
  legenda no mesmo passo e gravar sem_legenda junto (split no ffmpeg).
- **Custo do ajuste simples (Sonnet, sessão nova) é estimativa**: ~US$ 0,09
  pela conta; falta medir num ajuste real.
- **Correção da legenda escolheu o plural** ("saídas temporárias"); a fala
  é ambígua no áudio. Confirmar com a cliente qual forma prefere.
- **Cards de resultado da pesquisa** continuam sem teste real.

Encontradas no teste de aceitação do novo "Editar com IA"
(`_relatorios/agente-independente-2026-10-12/`). As que travavam a entrega
já foram corrigidas; estas ficam abertas.

- **Sem cortes no automático.** No pedido de 35 s o agente manteve o vídeo
  inteiro ("Oi pessoal" e as pausas de 0,5–0,6 s). A edição de referência
  cortou a saudação e abriu direto na data (32,2 s). Caminho: o guia já pede
  gancho nos 3 primeiros segundos; falta dizer com todas as letras que a
  saudação vazia sai.
- **Legenda repete erro da transcrição.** "saída temporária" virou "da
  temporárias" (transcrição `small`). A referência transcreveu com `medium`
  no modo jurídico e acertou. Caminho: `vox transcrever --modelo medium` no
  kit, ou o agente corrigir palavra óbvia com aviso à pessoa.
- **Card da notícia menor que o da referência.** Fica no peito, legível, mas
  com letra menor que a do card em tela cheia da referência.
- **Pergunta sem resposta espera 10 min.** Se a pessoa não responde, o agente
  segue pela opção mais segura só depois de 10 min. Caminho: 2–3 min.
- **Tempo do automático.** 35 s levaram 17 min (4 motions do Remotion de 50 a
  100 s cada, dois renders e a conferência). Os ajustes levam 12–14 min
  porque re-renderizam os motions mexidos.
- **Ajuste pelo chat tem custo fixo de ~US$ 0,40.** Cada rodada retoma a
  conversa inteira (≈150 mil tokens) e paga para reler: "volta para a versão
  anterior" levou 41 s e custou US$ 0,48. Proposta: rodada nova por pedido,
  com um resumo das versões (pedido + notas + edicao.json) no lugar da
  conversa completa; estimativa US$ 0,05–0,15 por ajuste simples.
- **Título de ênfase encosta na legenda** quando a legenda sobe (v6, 26 s).
- **Recorte da pessoa com borda irregular** no blazer em alguns quadros
  (cenário trocado, sem GPU).
- **Linha do tempo da versão é só leitura.** Mostra trechos, camadas e
  legenda; mexer é pelo chat ou pelo "Ajustar à mão".

## Da 1.2.3 (para a 1.2.4)

Defeitos pequenos encontrados no teste de uso real da 1.2.3 (12/10/2026,
`_relatorios/uso-real-2026-10-12-redesenho/`). Nenhum trava o app, apaga
trabalho ou estraga a exportação; ficaram de fora da 1.2.3 por decisão da
cliente ("defeito pequeno vai para PENDENCIAS.md e corrigimos na 1.2.4").

## Visual

- **Print da manchete com barra do site por cima (ndmais.com.br).** O print
  já esconde elementos `fixed`/`sticky`, mas no ND Mais a barra com o logo
  "nd+" vira fixa por script depois da rolagem e cobre a primeira linha do
  título. O agente percebe, avisa e oferece outra fonte ou o print em tela
  cheia. Caminho: tirar o print sem rolar (recorte por coordenada absoluta)
  ou esconder `header`/`nav` do topo antes do recorte.
- **Card na variante "print" repete o título.** O print já mostra a
  manchete e a moldura escreve o título de novo embaixo. Caminho: na
  variante `print`, mostrar só veículo, data e domínio.
- **Card no tamanho máximo dentro da tela dividida encosta na legenda** (cerca
  de 1 % da altura) e o topo entra uns 2 % na área que a interface do
  Instagram/TikTok cobre. A conferência avisa; o agente reduz. Caminho: teto
  de altura do card pela altura da faixa.

## Ritmo e tempo

- **Re-render do card com print leva de 1 a 3,5 min.** Durante esse tempo o
  quadro de conferência e o preview já mostram o card no tamanho e na posição
  pedidos (diferença aplicada sobre o WebM antigo), mas o texto ainda não foi
  re-diagramado. A conferência espera até 120 s; às vezes o agente diz que
  ainda está renderizando. Caminho: subir a espera para 240 s só para
  `card_noticia` com imagem, ou avisar na tela quando o render novo chegar.
- **Exportação com cenário trocado leva cerca de 9 min para 35 s** nesta
  máquina sem GPU (recorte da pessoa em todos os quadros). Sem cenário, 3,4 min.

## Pequenos

- No manifesto `midia/assets.json`, as entradas de manchete feitas como card
  do Remotion não têm `arquivo` (o card é um motion, não um PNG); só o
  registro de teste mostra `undefined`.
- `testes/test_camadas_render.py` (re-render) falhou uma vez quando rodou ao
  mesmo tempo que a primeira recompilação do site do Remotion (CPU cheia);
  nas três rodadas seguintes passou. Vale aumentar a espera desses dois testes.
- Avisos antigos do oxlint (imports sem uso em `Preview.jsx`, dependências de
  hooks) continuam; nenhum erro.
