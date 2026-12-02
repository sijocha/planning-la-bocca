-- =========================================================
-- Planning Centraliste – Droits resserrés (défense en profondeur)
-- Un visiteur non connecté (rôle « anon ») ne voyait déjà rien : chaque table est protégée par RLS.
-- Ce script retire en plus tous les droits inutiles :
--   - anon : plus aucun droit sur les tables du planning ;
--   - comptes connectés : plus de TRUNCATE / TRIGGER / REFERENCES (TRUNCATE échappe à la RLS) ;
--   - fonctions de déclencheur : non appelables directement.
-- À exécuter une fois dans Supabase → SQL Editor (et à relancer sans risque).
-- =========================================================
do $$
declare t text;
begin
  for t in select tablename from pg_tables where schemaname = 'public' loop
    execute format('revoke all on table public.%I from anon', t);
    execute format('revoke truncate, trigger, references on table public.%I from authenticated', t);
  end loop;
end $$;

do $$
declare f text;
begin
  for f in select p.oid::regprocedure::text from pg_proc p join pg_namespace n on n.oid = p.pronamespace
           where n.nspname = 'public' and p.prorettype = 'trigger'::regtype loop
    execute format('revoke execute on function %s from public, anon, authenticated', f);
  end loop;
end $$;

-- les nouvelles tables n'auront pas non plus de droits pour anon
alter default privileges in schema public revoke all on tables from anon;
alter default privileges in schema public revoke execute on functions from anon;

-- l'état de la base sait vérifier ce script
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
  return jsonb_build_object('version', 19, 'manque', to_jsonb(manque));
end $$;
revoke execute on function public.etat_base() from public, anon;
grant execute on function public.etat_base() to authenticated;
