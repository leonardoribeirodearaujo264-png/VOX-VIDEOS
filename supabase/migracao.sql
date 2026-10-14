-- VOX Videos: ativacao por e-mail.
-- Cole TUDO no Supabase: SQL Editor > New query > Run. Pode rodar de novo
-- sem estragar nada (tudo e "se nao existir").
--
-- O nome e vox_licencas (e nao licencas) de proposito: este projeto do
-- Supabase e o mesmo do site, que ja tem uma tabela "licencas" das compras.
-- Nada aqui mexe nas tabelas do site.

create table if not exists public.vox_licencas (
  id            uuid primary key default gen_random_uuid(),
  user_id       uuid unique references auth.users(id) on delete set null,
  email         text not null unique check (email = lower(email)),
  status        text not null default 'pendente'
                check (status in ('pendente', 'ativo', 'bloqueado')),
  criado_em     timestamptz not null default now(),
  liberado_em   timestamptz,
  versao_app    text,
  ultimo_acesso timestamptz,
  observacao    text,
  -- pagamento (desligado por enquanto): no futuro o webhook do Mercado Pago
  -- grava aqui o id do pagamento e marca status = 'ativo'
  origem        text not null default 'pedido'
                check (origem in ('pedido', 'admin', 'pagamento')),
  pagamento_ref text unique
);

-- Tabela UNICA. A configuracao mora numa linha especial, email '#config'
-- (nao e e-mail, entao nunca colide com cliente; status 'bloqueado' para
-- nunca ativar nada). APROVACAO fica na coluna observacao: manual|automatica.
insert into public.vox_licencas (email, status, observacao, origem)
  values ('#config', 'bloqueado', 'manual', 'admin')
  on conflict (email) do nothing;

-- se uma versao anterior deste script criou vox_config, ela sai (so nossa)
drop table if exists public.vox_config;

-- RLS: cada usuario so LE a propria linha. Ninguem grava pela API publica:
-- toda mudanca passa pela Edge Function vox-licenca (chave de servico, que
-- fica so no servidor), onde o admin e conferido.
alter table public.vox_licencas enable row level security;

drop policy if exists "le a propria ativacao" on public.vox_licencas;
create policy "le a propria ativacao" on public.vox_licencas
  for select to authenticated using (user_id = auth.uid());

