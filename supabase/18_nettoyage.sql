-- =========================================================
-- Planning Centraliste – Nettoyage de la base
-- Retire ce qui ne sert plus depuis que le planning range tout dans « documents » :
--   les tables du tout premier schéma (clients, chantiers, formules, camions, commandes,
--   tours, planning_camions, journal, operateurs), vides, et leurs fonctions ;
--   la fonction prenoms_poste, plus appelée.
-- Resserre aussi deux réglages signalés par Supabase (search_path, rls_auto_enable).
-- Sans risque : le script s'arrête si l'une de ces tables contient une ligne.
-- À exécuter une fois dans Supabase → SQL Editor (et à relancer sans risque).
-- =========================================================
do $$
declare t text; n bigint;
begin
  foreach t in array array['operateurs','clients','chantiers','formules','camions','commandes','tours','planning_camions','journal'] loop
    if to_regclass('public.'||t) is not null then
      execute format('select count(*) from public.%I', t) into n;
      if n > 0 then raise exception 'La table % contient % ligne(s) : nettoyage arrêté, rien n''a été retiré.', t, n; end if;
    end if;
  end loop;
end $$;

drop table if exists public.tours, public.planning_camions, public.journal, public.commandes,
  public.formules, public.chantiers, public.clients, public.camions, public.operateurs cascade;

drop function if exists public.ajouter_operateur(text, text);
drop function if exists public.definir_code_operateur(uuid, text);
drop function if exists public.verifier_code_operateur(uuid, text);
drop function if exists public.tracer_historique();
drop function if exists public.prenoms_poste();

-- fonctions de déclencheur : chemin de recherche fixe
do $$ begin
  if to_regprocedure('public.maj_modifie_le()') is not null then alter function public.maj_modifie_le() set search_path = public; end if;
  if to_regprocedure('public.documents_maj()') is not null then alter function public.documents_maj() set search_path = public; end if;
  -- fonction interne de Supabase : pas appelable depuis l'API
  if to_regprocedure('public.rls_auto_enable()') is not null then
    revoke execute on function public.rls_auto_enable() from public, anon, authenticated;
  end if;
end $$;

-- l'état de la base sait vérifier ce nettoyage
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
  return jsonb_build_object('version', 18, 'manque', to_jsonb(manque));
end $$;
revoke execute on function public.etat_base() from public, anon;
grant execute on function public.etat_base() to authenticated;
