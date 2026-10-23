import React from 'react';
import type {BatidaDe, ModeloProps} from '../tipos';

// PLACEHOLDER: este modelo ainda sera desenhado (ver o contrato em ../tipos.ts).
export const CampoDigitando: React.FC<ModeloProps<BatidaDe<'campo_digitando'>>> = ({tema, u}) => (
  <div style={{position: 'absolute', inset: 0, display: 'grid', placeItems: 'center', color: tema.texto,
               fontFamily: tema.fonteCorpo, fontSize: u * 5}}>campo_digitando</div>
);
