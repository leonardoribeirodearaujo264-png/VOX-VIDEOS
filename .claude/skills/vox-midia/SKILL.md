---
name: vox-midia
description: Busca e baixa mídia de licença livre para o Vox (música, B-roll em vídeo e foto, modelos 3D e HDRI) registrando fonte, autor e licença, e baixa vídeos da própria cliente por link. Use quando o plano pede música ou B-roll, quando a pessoa pede "uma música", "um vídeo de fundo", "um 3D de...", ou manda um link do vídeo dela. Nunca baixa música comercial nem vídeo de outros criadores.
---

# Vox: mídia com licença livre

O vídeo é para uma cliente dos EUA: música comercial ou vídeo de outro criador gera bloqueio por
copyright. Por isso **só** estas fontes, todas pelo script `tools/vox/media.mjs`, que grava a
licença ao lado de cada arquivo (`<arquivo>.json`) e salva em `projects/<nome>/assets/`.

| Tipo | Fonte | Licença | Chave |
|---|---|---|---|
| Música | Openverse (catálogo Jamendo, ccMixter, Free Music Archive...) filtrado para uso comercial | CC0, CC BY, CC BY-SA | não precisa |
| Música | Jamendo | só CC que permite uso comercial | `JAMENDO_CLIENT_ID` (opcional) |
| B-roll vídeo e foto | Pexels | Pexels License | `PEXELS_API_KEY` |
| B-roll vídeo e foto | Pixabay | Pixabay Content License | `PIXABAY_API_KEY` |
| Modelos 3D, HDRI | Poly Haven | CC0 | não precisa |
| Vídeo da cliente | yt-dlp | da própria cliente | não precisa |

> **Música do Pixabay**: a API pública do Pixabay só entrega imagens e vídeos; as músicas do
> Pixabay não têm API. Por isso a música vem do Openverse/Jamendo. Se a pessoa baixar uma
> música do Pixabay pelo site, ela pode trazer o arquivo e você registra com `credit`
> (`{"source":"Pixabay Music","author":"...","license":"Pixabay Content License","url":"..."}`).

As chaves ficam no `.env` da raiz (veja `.env.example`). Sem a chave, aquela fonte é pulada.

## Passo a passo

1. **Buscar** (termos em inglês acham mais):
   ```bash
   node tools/vox/media.mjs search music "upbeat corporate" --project <nome> --min 20 --max 180
   node tools/vox/media.mjs search video "city traffic night" --project <nome> --orientation portrait
   node tools/vox/media.mjs search photo "laptop desk" --project <nome>
   node tools/vox/media.mjs search model "trophy" --project <nome>
   node tools/vox/media.mjs search hdri "sunset" --project <nome>
   ```
2. **Escolher**: mostre à pessoa 3 a 5 opções (título, autor, licença, duração e a página para
   ouvir ou ver) e deixe ela escolher, a não ser que ela tenha dito "escolhe você".
3. **Baixar**: `node tools/vox/media.mjs get <tipo> <n> --project <nome>`. Modelos do Poly Haven
   vêm em glTF e o script converte para `.glb` (gltf-pipeline).
4. **Mandar para o Vox**: `add_music` (volume_db -18), `add_broll` (start, length 2-4 s) ou
   `add_3d` (path do .glb). As ferramentas leem a licença do `<arquivo>.json` e recusam
   arquivo sem licença. Depois `prepare_uploads` → `upload_asset` → `set_asset` → `sync` →
   `db_write`.
5. **Créditos**: CC BY e CC BY-SA pedem crédito. `status` lista `creditos`; ao final, entregue
   à pessoa o texto pronto para a legenda do post (ex.: `Music: "Upbeat Corporate" by
   Soundrider/Dope (CC BY 3.0)`).

## Vídeo da cliente por link

```bash
node tools/vox/media.mjs link "<url>" --project <nome>
```

- Links de YouTube, TikTok, Instagram, Facebook, X, Kwai, Vimeo e Twitch são **bloqueados**.
  Só repita com `--own "<explicação>"` quando a pessoa **confirmar na conversa** que o vídeo é
  da própria cliente (ex.: `--own "canal da cliente, confirmado na conversa"`).
- Spotify, SoundCloud, Deezer, Apple Music e Tidal: sempre bloqueados, sem exceção.
- Links diretos (Drive público, Dropbox, WeTransfer, site da cliente) passam direto.

## PROIBIDO

- Baixar música comercial (Spotify, YouTube, rádio, "versão remix", trilha de filme ou de série).
- Baixar vídeo de outros criadores (YouTube, TikTok, Instagram, Spotify) para usar como B-roll.
- Usar arquivo cuja licença você não conseguiu confirmar. Na dúvida, não use e explique.
- Pular o registro de licença ou apagar os arquivos `.json` de crédito.
