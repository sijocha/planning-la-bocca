-- =========================================================
-- Planning Centraliste – Activer les notifications sur un appareil déjà utilisé par un autre compte
-- Un téléphone abonné une première fois avec un compte (ex. tests avec un autre rôle) gardait ce compte :
-- l'activation avec un autre compte était refusée (« row-level security policy »).
-- Désormais l'appareil appartient au compte connecté au moment de l'activation.
-- À exécuter une fois dans Supabase → SQL Editor (et à relancer sans risque).
-- =========================================================
create or replace function public.push_abonner(p jsonb)
returns void language plpgsql security definer set search_path = public as $$
declare r text := public.mon_role(); e text := p->>'endpoint';
begin
  if r is null then raise exception 'Compte non autorisé' using errcode = '42501'; end if;
  if coalesce(e, '') = '' or coalesce(p->>'p256dh', '') = '' or coalesce(p->>'auth', '') = '' then
    raise exception 'Abonnement incomplet' using errcode = '22023';
  end if;
  insert into public.push_abonnements (endpoint, p256dh, auth, par, role, nom, appareil)
  values (e, p->>'p256dh', p->>'auth', auth.uid(), p->>'role', left(p->>'nom', 60), left(p->>'appareil', 40))
  on conflict (endpoint) do update
     set p256dh = excluded.p256dh, auth = excluded.auth, par = auth.uid(), role = excluded.role, nom = excluded.nom,
         appareil = excluded.appareil,
         prefs = case when push_abonnements.par = auth.uid() then push_abonnements.prefs else '{}'::jsonb end;
end $$;
revoke execute on function public.push_abonner(jsonb) from public, anon;
grant execute on function public.push_abonner(jsonb) to authenticated;

-- État de la base : le planning vérifie aussi ce script.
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
  return jsonb_build_object('version', 17, 'manque', to_jsonb(manque));
end $$;
revoke execute on function public.etat_base() from public, anon;
grant execute on function public.etat_base() to authenticated;
