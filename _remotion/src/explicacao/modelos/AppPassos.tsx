import React from 'react';
import type {BatidaDe, ModeloProps} from '../tipos';

// PLACEHOLDER: este modelo ainda sera desenhado (ver o contrato em ../tipos.ts).
export const AppPassos: React.FC<ModeloProps<BatidaDe<'app_passos'>>> = ({tema, u}) => (
  <div style={{position: 'absolute', inset: 0, display: 'grid', placeItems: 'center', color: tema.texto,
               fontFamily: tema.fonteCorpo, fontSize: u * 5}}>app_passos</div>
);
