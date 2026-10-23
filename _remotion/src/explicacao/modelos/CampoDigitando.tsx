import React from 'react';
import type {BatidaDe, ModeloProps} from '../tipos';
import {Chat} from './campo/Chat';
import {Comentario} from './campo/Comentario';

/** Campo que digita o texto (variante `comentario` ou `chat`): UI genérica, tudo determinístico por quadro.
 *  Sem placeholder pedido, cada variante usa um padrão em português. */
export const CampoDigitando: React.FC<ModeloProps<BatidaDe<'campo_digitando'>>> = (props) => {
  const padrao = props.b.variante === 'chat' ? 'Escreva uma mensagem' : 'Adicione um comentário';
  const b = props.b.placeholder ? props.b : {...props.b, placeholder: padrao};
  return props.b.variante === 'chat' ? <Chat {...props} b={b} /> : <Comentario {...props} b={b} />;
};
