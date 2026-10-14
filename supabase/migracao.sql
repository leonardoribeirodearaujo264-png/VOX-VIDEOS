-- VOX Videos: ativacao por e-mail.
-- Cole TUDO no Supabase: SQL Editor > New query > Run. Pode rodar de novo
-- sem estragar nada (tudo e "se nao existir").

create table if not exists public.licencas (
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

create table if not exists public.vox_config (
  chave text primary key,
  valor text not null
);
insert into public.vox_config (chave, valor) values ('APROVACAO', 'manual')
  on conflict (chave) do nothing;

-- RLS: cada usuario so LE a propria linha. Ninguem grava pela API publica:
-- toda mudanca passa pela Edge Function vox-licenca (chave de servico, que
-- fica so no servidor), onde o admin e conferido.
alter table public.licencas enable row level security;
alter table public.vox_config enable row level security;

drop policy if exists "le a propria licenca" on public.licencas;
create policy "le a propria licenca" on public.licencas
  for select to authenticated using (user_id = auth.uid());

-- vox_config: sem politica nenhuma = so o servidor le e grava.
