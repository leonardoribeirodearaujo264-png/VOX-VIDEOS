// Config do Remotion Studio/CLI em DESENVOLVIMENTO (npx remotion studio).
// O render de produção não passa por aqui: é o render.cjs, chamado pelo
// backend/remotion.py, que fixa codec/alfa por chamada.
import {Config} from '@remotion/cli/config';

Config.setVideoImageFormat('png');
Config.setPixelFormat('yuva420p');
Config.setCodec('vp8');
Config.setEntryPoint('./src/index.ts');
