# Ativação do VOX por e-mail: configurar o Supabase

Projeto: `kowvirpomwjkusskahag`. Já está criado e o login por e-mail está ligado (conferido em 14/10/2026).
Nada aqui vai para o chat nem para o repositório: chaves secretas são coladas **só no painel do Supabase**.

## 1. Gerar o par de chaves (2 min)

No PowerShell, dentro de `D:\VOX-VIDEOS`:

```
_python\python.exe _ferramentas\gerar_chave_ativacao.py
```

- A chave **privada** vai para `D:\VOX-segredos\ativacao-chave-privada.txt` e fica **copiada** (Ctrl+V no passo 5).
- A chave **pública** vai para `backend\ativacao_chave_publica.txt`. Ela pode ir para o app.
- Rode **uma vez só**. Gerar de novo invalida todas as ativações já feitas.

## 2. Criar as tabelas (1 min)

Supabase → **SQL Editor** → **New query** → cole todo o arquivo `supabase\migracao.sql` → **Run**.
O resultado esperado é "Success. No rows returned".

## 3. E-mail com código de 6 dígitos pelo Resend (5 min)

1. **Resend**: o domínio `voxvideo.com` precisa aparecer como **Verified** em Domains.
   Sem isso, nenhum e-mail sai.
2. Supabase → **Authentication** → **Emails** → aba **SMTP Settings** → **Enable custom SMTP**:
   - Sender email: `acesso@voxvideo.com`
   - Sender name: `VOX Videos`
   - Host: `smtp.resend.com`
   - Port: `465`
   - Username: `resend`
   - Password: a **API Key do Resend**. Cole aqui no painel. Use uma chave nova, com permissão *Sending access*.
   - Clique em **Save**.
3. Na mesma tela, aba **Templates**, edite **Confirm signup** e **Magic Link** da mesma forma:
   - Subject: `Seu código do VOX`
   - Body (apague o que estiver lá e cole):

     ```
     <h2>Seu código do VOX Videos</h2>
     <p>Digite este código no VOX para ativar:</p>
     <p style="font-size:28px;font-weight:bold;letter-spacing:4px">{{ .Token }}</p>
     <p>Ele vale por 1 hora. Se não foi você que pediu, ignore este e-mail.</p>
     ```

   - Clique em **Save** em cada um.
4. **Authentication** → **Sign In / Providers** → **Email**:
   - **Email OTP Expiration**: `3600`
   - **Email OTP Length**: `6`
   - Clique em **Save**.
5. **Authentication** → **Rate Limits**. Isto é o limite de pedidos de código por e-mail e por IP:
   - *Rate limit for sending emails*: `30` por hora.
   - *Rate limit for sign-ups and sign-ins*: `10` a cada 5 minutos por IP.
   - *Rate limit for token verifications*: `10` a cada 5 minutos por IP.
   - O Supabase já impede pedir mais de **1 código por minuto para o mesmo e-mail**, e o VOX também segura isso.

## 4. Publicar a função do servidor (3 min)

No PowerShell, dentro de `D:\VOX-VIDEOS`:

```
npx supabase@latest login
```

Abre o navegador. Autorize e volte para o PowerShell.

```
npx supabase@latest functions deploy smart-action --project-ref kowvirpomwjkusskahag --no-verify-jwt --use-api
```

O "no-verify-jwt" é de propósito: a função confere o login sozinha, por dentro.

## 5. Segredos da função (2 min)

Supabase → **Edge Functions** → **Secrets** → **Add new secret**. Crie um de cada vez:

| Nome | Valor |
|---|---|
| `LICENCA_CHAVE_PRIVADA` | Ctrl+V. É a chave copiada no passo 1, ou o conteúdo de `D:\VOX-segredos\ativacao-chave-privada.txt`. |
| `EMAIL_ADMIN` | o seu e-mail de administrador |
| `RESEND_API_KEY` | a mesma API Key do Resend do passo 3 |
| `EMAIL_REMETENTE` | `VOX Videos <acesso@voxvideo.com>` |

`SUPABASE_URL` e `SUPABASE_SERVICE_ROLE_KEY` o Supabase já cria sozinho. Não mexa nelas.
A chave *service_role* **nunca** vai para o VOX.

## 6. Avisar

Diga **PRONTO**. Aí:
- o arquivo da chave pública entra no VOX;
- eu faço o teste real com o seu e-mail;
- a nova versão só sai com a sua aprovação.

## Aprovação manual × automática

Começa em **manual**. Para trocar, abra o VOX e vá em **Configurações → Administrador → Aprovação**.
