-- =========================================================
-- Planning Centraliste – Bot « Kai » (assistant IA externe)
-- Kai lit le planning et écrit dans le chat par une API (fonction Supabase « kai »).
-- Il ne modifie JAMAIS une commande lui-même : il propose une action, affichée en carte dans le chat,
-- qu'une personne autorisée confirme d'un clic. Toute la logique et tous les secrets restent ici, côté serveur.
-- À exécuter une fois (SQL Editor), puis déployer la fonction supabase/functions/kai/index.ts (« Verify JWT » désactivé).
-- =========================================================

create extension if not exists pg_net;
create extension if not exists pg_cron;

-- Réglages : un seul enregistrement, illisible depuis la page (seules les fonctions ci-dessous y accèdent)
create table if not exists public.kai_config (
  id              int primary key default 1 check (id = 1),
  actif           boolean not null default false,
  token_hash      text,                 -- empreinte SHA-256 du jeton de Kai (le jeton lui-même n'est jamais stocké)
  token_debut     text,                 -- 8 premiers caractères, pour le reconnaître dans les réglages
  token_cree      timestamptz,
  webhook_url     text,
  webhook_secret  text,                 -- secret partagé pour la signature HMAC-SHA256 (en-tête X-Signature)
  interne         text not null default replace(gen_random_uuid()::text || gen_random_uuid()::text, '-', ''),
  confirmateurs   text[] not null default '{}',   -- adresses autorisées à confirmer les actions (en minuscules)
  vu_le           timestamptz           -- dernier appel de Kai
);
alter table public.kai_config enable row level security;
revoke all on public.kai_config from anon, authenticated;
insert into public.kai_config (id, confirmateurs)
select 1, coalesce(array_agg(lower(email)) filter (where actif and (nom ilike '%morgan%' or email ilike '%morgan%')), '{}')
from public.autorisations
on conflict (id) do nothing;

-- Actions proposées par Kai, en attente d'un clic humain
create table if not exists public.kai_actions (
  id               text primary key,
  type             text not null check (type in ('create','update','cancel')),
  commande_id      text,
  changes          jsonb not null default '{}'::jsonb,
  message          text,
  confirmable_par  text[] not null default '{}',
  statut           text not null default 'attente' check (statut in ('attente','confirmee','refusee','expiree','conflit')),
  base_le          timestamptz,          -- date de modification de la commande quand la carte a été créée (détection de conflit)
  avant            jsonb,
  cree_le          timestamptz not null default now(),
  expire_le        timestamptz not null,
  decide_par       text,
  decide_le        timestamptz,
  applique_le      timestamptz,
  erreur           text,
  msg_id           text                  -- message du chat qui porte la carte
);
alter table public.kai_actions enable row level security;
revoke all on public.kai_actions from anon, authenticated;

-- Journal d'audit de tout ce que fait Kai (et de qui a confirmé)
create table if not exists public.kai_audit (
  id           bigserial primary key,
  quand        timestamptz not null default now(),
  quoi         text not null,
  action_id    text,
  commande_id  text,
  avant        jsonb,
  apres        jsonb,
  qui          text,
  detail       jsonb
);
alter table public.kai_audit enable row level security;
revoke all on public.kai_audit from anon, authenticated;

-- Limite de débit : 60 requêtes par minute pour le jeton de Kai
create table if not exists public.kai_debit (minute timestamptz primary key, n int not null default 0);
alter table public.kai_debit enable row level security;
revoke all on public.kai_debit from anon, authenticated;
create or replace function public.kai_debit_ok()
returns boolean language plpgsql security definer set search_path = public as $$
declare m timestamptz := date_trunc('minute', now()); c int;
begin
  insert into public.kai_debit (minute, n) values (m, 1)
  on conflict (minute) do update set n = public.kai_debit.n + 1 returning n into c;
  delete from public.kai_debit where minute < m - interval '10 minutes';
  return c <= 60;
end $$;
revoke execute on function public.kai_debit_ok() from public, anon, authenticated;

-- ---------- Réglages depuis l'Administration (admin seulement) ----------
create or replace function public.kai_etat()
returns jsonb language plpgsql stable security definer set search_path = public as $$
declare c public.kai_config; r text := public.mon_role();
begin
  if r is null then raise exception 'Non autorisé' using errcode = '42501'; end if;
  select * into c from public.kai_config where id = 1;
  if r <> 'admin' then   -- les autres voient seulement si Kai est là
    return jsonb_build_object('actif', coalesce(c.actif, false), 'vu_le', c.vu_le);
  end if;
  return jsonb_build_object('actif', coalesce(c.actif, false), 'vu_le', c.vu_le, 'webhook_url', c.webhook_url,
    'confirmateurs', to_jsonb(coalesce(c.confirmateurs, '{}')), 'token_debut', c.token_debut, 'token_cree', c.token_cree,
    'secret', c.webhook_secret is not null,
    'membres', (select coalesce(jsonb_agg(jsonb_build_object('email', lower(email), 'nom', nom, 'role', role) order by nom), '[]'::jsonb) from public.autorisations where actif));
end $$;
revoke execute on function public.kai_etat() from public, anon;
grant execute on function public.kai_etat() to authenticated;

-- Kai est prévenu (webhook « acces.updated ») quand une personne est autorisée ou retirée, ou que les confirmateurs changent
create or replace function public.kai_prevenir_acces()
returns void language plpgsql security definer set search_path = public as $$
declare c public.kai_config;
begin
  select * into c from public.kai_config where id = 1;
  if c.id is null or not c.actif or c.webhook_url is null then return; end if;
  perform net.http_post(
    url := 'https://apedxvyezcitbphlzlfr.supabase.co/functions/v1/kai/interne/evenement',
    body := jsonb_build_object('event', 'acces.updated'),
    headers := jsonb_build_object('Content-Type', 'application/json', 'x-kai-interne', c.interne,
                                  'apikey', 'sb_publishable_M5zlEKqHdyao-lh1lt0rDg_DbimP0TS'),
    timeout_milliseconds := 8000);
exception when others then null;
end $$;
revoke execute on function public.kai_prevenir_acces() from public, anon, authenticated;
create or replace function public.autorisations_kai()
returns trigger language plpgsql security definer set search_path = public as $$
begin perform public.kai_prevenir_acces(); return null; end $$;
revoke execute on function public.autorisations_kai() from public, anon, authenticated;
drop trigger if exists autorisations_kai on public.autorisations;
create trigger autorisations_kai after insert or update or delete on public.autorisations
for each statement execute function public.autorisations_kai();

create or replace function public.kai_reglages(p_actif boolean, p_url text, p_conf text[])
returns void language plpgsql security definer set search_path = public as $$
declare avant text[];
begin
  if public.mon_role() is distinct from 'admin' then raise exception 'Réservé à l''admin' using errcode = '42501'; end if;
  if p_url is not null and p_url <> '' and p_url !~ '^https://' then raise exception 'L''adresse du webhook doit commencer par https://'; end if;
  select confirmateurs into avant from public.kai_config where id = 1;
  update public.kai_config set actif = coalesce(p_actif, actif), webhook_url = nullif(trim(coalesce(p_url, '')), ''),
    confirmateurs = (select coalesce(array_agg(distinct lower(trim(x))), '{}') from unnest(coalesce(p_conf, '{}')) x where trim(x) <> '')
  where id = 1;
  insert into public.kai_audit (quoi, qui, detail) values ('reglages', (select email from public.profils where id = auth.uid()),
    jsonb_build_object('actif', p_actif, 'webhook', p_url is not null and p_url <> '', 'confirmateurs', coalesce(array_length(p_conf, 1), 0)));
  if (select confirmateurs from public.kai_config where id = 1) is distinct from avant then perform public.kai_prevenir_acces(); end if;
end $$;
revoke execute on function public.kai_reglages(boolean, text, text[]) from public, anon;
grant execute on function public.kai_reglages(boolean, text, text[]) to authenticated;

-- Nouveau jeton : affiché une seule fois, l'ancien cesse aussitôt de marcher
create or replace function public.kai_nouveau_jeton()
returns text language plpgsql security definer set search_path = public as $$
declare t text := 'kai_' || encode(extensions.gen_random_bytes(24), 'hex');
begin
  if public.mon_role() is distinct from 'admin' then raise exception 'Réservé à l''admin' using errcode = '42501'; end if;
  update public.kai_config set token_hash = encode(extensions.digest(t, 'sha256'), 'hex'), token_debut = left(t, 8), token_cree = now() where id = 1;
  insert into public.kai_audit (quoi, qui) values ('nouveau jeton', (select email from public.profils where id = auth.uid()));
  return t;
end $$;
revoke execute on function public.kai_nouveau_jeton() from public, anon;
grant execute on function public.kai_nouveau_jeton() to authenticated;

create or replace function public.kai_revoquer_jeton()
returns void language plpgsql security definer set search_path = public as $$
begin
  if public.mon_role() is distinct from 'admin' then raise exception 'Réservé à l''admin' using errcode = '42501'; end if;
  update public.kai_config set token_hash = null, token_debut = null, token_cree = null where id = 1;
  insert into public.kai_audit (quoi, qui) values ('jeton révoqué', (select email from public.profils where id = auth.uid()));
end $$;
revoke execute on function public.kai_revoquer_jeton() from public, anon;
grant execute on function public.kai_revoquer_jeton() to authenticated;

-- Nouveau secret de signature du webhook : affiché une seule fois
create or replace function public.kai_nouveau_secret()
returns text language plpgsql security definer set search_path = public as $$
declare s text := 'whsec_' || encode(extensions.gen_random_bytes(32), 'hex');
begin
  if public.mon_role() is distinct from 'admin' then raise exception 'Réservé à l''admin' using errcode = '42501'; end if;
  update public.kai_config set webhook_secret = s where id = 1;
  insert into public.kai_audit (quoi, qui) values ('nouveau secret webhook', (select email from public.profils where id = auth.uid()));
  return s;
end $$;
revoke execute on function public.kai_nouveau_secret() from public, anon;
grant execute on function public.kai_nouveau_secret() to authenticated;

create or replace function public.kai_journal(p_n int default 50)
returns setof public.kai_audit language plpgsql stable security definer set search_path = public as $$
begin
  if public.mon_role() is distinct from 'admin' then raise exception 'Réservé à l''admin' using errcode = '42501'; end if;
  return query select * from public.kai_audit order by id desc limit least(greatest(coalesce(p_n, 50), 1), 500);
end $$;
revoke execute on function public.kai_journal(int) from public, anon;
grant execute on function public.kai_journal(int) to authenticated;

-- ---------- Webhook sortant : la base prévient la fonction « kai », qui signe et envoie à Kai ----------
-- Messages du chat écrits par un humain (jamais ceux de Kai : pas de boucle) et changements de commandes faits par un humain.
create or replace function public.documents_kai()
returns trigger language plpgsql security definer set search_path = public as $$
declare c public.kai_config; ev text;
begin
  begin
    select * into c from public.kai_config where id = 1;
    if c.id is null or not c.actif or c.webhook_url is null then return new; end if;
    if new.collection = 'chat' then
      -- seulement l'onglet « Kai » du chat : les messages de l'onglet « Équipe » ne partent jamais à Kai
      if tg_op <> 'INSERT' or coalesce(new.data->>'role', '') = 'bot' or new.modifie_par is null
         or coalesce(new.data->>'canal', '') <> 'kai' then return new; end if;
      ev := 'chat.message.created';
    elsif new.collection = 'orders' then
      if new.modifie_par is null then return new; end if;   -- écrit par le serveur : pas un humain
      if tg_op = 'INSERT' then ev := 'commande.created';
      elsif coalesce(new.data->>'st', '') = 'annulee' and coalesce(old.data->>'st', '') <> 'annulee' then ev := 'commande.cancelled';
      elsif old.data is distinct from new.data then ev := 'commande.updated';
      else return new; end if;
    else
      return new;
    end if;
    perform net.http_post(
      url := 'https://apedxvyezcitbphlzlfr.supabase.co/functions/v1/kai/interne/evenement',
      body := jsonb_build_object('event', ev, 'collection', new.collection, 'id', new.id,
                                 'old', case when tg_op = 'UPDATE' then old.data end, 'new', new.data, 'auteur', new.modifie_par),
      headers := jsonb_build_object('Content-Type', 'application/json', 'x-kai-interne', c.interne,
                                    'apikey', 'sb_publishable_M5zlEKqHdyao-lh1lt0rDg_DbimP0TS'),
      timeout_milliseconds := 8000);
  exception when others then
    null;   -- le webhook ne bloque jamais un enregistrement
  end;
  return new;
end $$;
drop trigger if exists documents_kai on public.documents;
create trigger documents_kai after insert or update on public.documents
for each row execute function public.documents_kai();
revoke execute on function public.documents_kai() from public, anon, authenticated;

-- Expiration des actions : chaque minute, s'il y en a, la fonction « kai » les passe en « expirée » et prévient Kai
create or replace function public.kai_tick()
returns void language plpgsql security definer set search_path = public as $$
declare sec text;
begin
  delete from public.kai_audit where quand < now() - interval '90 days';   -- le journal garde 90 jours
  delete from public.kai_actions where cree_le < now() - interval '90 days' and statut <> 'attente';
  if not exists (select 1 from public.kai_actions where statut = 'attente' and expire_le < now()) then return; end if;
  select interne into sec from public.kai_config where id = 1;
  perform net.http_post(
    url := 'https://apedxvyezcitbphlzlfr.supabase.co/functions/v1/kai/interne/expirer',
    body := '{}'::jsonb,
    headers := jsonb_build_object('Content-Type', 'application/json', 'x-kai-interne', sec,
                                  'apikey', 'sb_publishable_M5zlEKqHdyao-lh1lt0rDg_DbimP0TS'),
    timeout_milliseconds := 8000);
end $$;
revoke execute on function public.kai_tick() from public, anon, authenticated;
select cron.schedule('kai-expiration', '* * * * *', 'select public.kai_tick()');

-- L'état de la base (Administration) sait vérifier ce script
create or replace function public.etat_base()
returns jsonb language plpgsql stable security definer set search_path = public as $$
declare manque text[] := '{}';
begin
  if public.mon_role() is distinct from 'admin' then return null; end if;
  if to_regclass('realtime.messages') is null
     or not exists (select 1 from pg_policies where schemaname='realtime' and tablename='messages' and policyname='planning membres recoivent')
    then manque := manque || '08'::text; end if;
  if to_regclass('public.verrous') is null
     or not exists (select 1 from pg_trigger where tgname='documents_verrou' and not tgisinternal)
    then manque := manque || '09'::text; end if;
  if to_regclass('public.push_config') is null
     or not exists (select 1 from pg_trigger where tgname='documents_notifs' and not tgisinternal)
    then manque := manque || '10'::text; end if;
  if to_regprocedure('public.push_rappel_pompes()') is null or to_regclass('cron.job') is null
     or (select count(*) from cron.job where jobname like 'rappel-pompes-%') < 2
    then manque := manque || '11'::text; end if;
  if not exists (select 1 from pg_trigger where tgname='documents_cloture' and not tgisinternal)
    then manque := manque || '12'::text; end if;
  if (select prosrc from pg_proc where oid = to_regprocedure('public.doc_ecriture_ok(text,text)')) not like '%plaquesX%'
     or to_regprocedure('public.doc_ecriture_ok(text,text)') is null
    then manque := manque || '13'::text; end if;
  if to_regclass('public.erreurs') is null or to_regprocedure('public.erreur_log(jsonb)') is null
     or not exists (select 1 from cron.job where jobname = 'erreurs-menage')
    then manque := manque || '15'::text; end if;
  if not exists (select 1 from pg_trigger where tgname='documents_labo' and not tgisinternal)
    then manque := manque || '16'::text; end if;
  if to_regprocedure('public.push_abonner(jsonb)') is null
    then manque := manque || '17'::text; end if;
  if to_regclass('public.commandes') is not null or to_regprocedure('public.ajouter_operateur(text,text)') is not null
    then manque := manque || '18'::text; end if;
  if exists (select 1 from information_schema.role_table_grants where table_schema='public' and grantee='anon')
     or exists (select 1 from information_schema.role_table_grants where table_schema='public' and grantee='authenticated' and privilege_type='TRUNCATE')
    then manque := manque || '19'::text; end if;
  if to_regclass('public.kai_config') is null or to_regprocedure('public.kai_etat()') is null
     or not exists (select 1 from pg_trigger where tgname='documents_kai' and not tgisinternal)
     or not exists (select 1 from pg_trigger where tgname='autorisations_kai' and not tgisinternal)
     or not exists (select 1 from cron.job where jobname = 'kai-expiration')
    then manque := manque || '20'::text; end if;
  return jsonb_build_object('version', 20, 'manque', to_jsonb(manque));
end $$;
revoke execute on function public.etat_base() from public, anon;
grant execute on function public.etat_base() to authenticated;
