-- Vérifications des règles de la base. Chaque ligne fausse arrête tout avec un message clair.
create function pg_temp.doit_echouer(q text, code text, quoi text) returns void language plpgsql as $$
begin
  execute q;
  raise exception 'ÉCHEC : % aurait dû être refusé', quoi;
exception when others then
  if sqlerrm like 'ÉCHEC%' then raise; end if;
  if sqlstate <> code then raise exception 'ÉCHEC : % refusé avec le code % au lieu de %', quoi, sqlstate, code; end if;
end $$;
create function pg_temp.verifier(ok boolean, quoi text) returns void language plpgsql as $$
begin if ok is not true then raise exception 'ÉCHEC : %', quoi; end if; end $$;

insert into public.autorisations(email,nom,role) values ('c@x','Jonathan','centraliste'),('m@x','Morgan','commercial'),('l@x','Léa','labo'),('v@x','Paul','lecture');
insert into auth.users(id,email) values ('00000000-0000-0000-0000-0000000000c1','c@x'),('00000000-0000-0000-0000-0000000000a1','m@x'),
  ('00000000-0000-0000-0000-0000000000b1','l@x'),('00000000-0000-0000-0000-0000000000d1','v@x');
insert into public.documents(collection,id,data) values
  ('orders','o1','{"kind":"cmd","h":"07:30","date":"2026-11-25","tours":[{"v":8,"s":0}]}'),
  ('orders','o4','{"kind":"cmd","h":"09:00","date":"2026-11-27","tours":[{"v":6}]}'),
  ('ref','clients','{"v":[]}'),('ref','demandes','{"v":[]}'),('ref','config','{}'),
  ('days','2026-11-26','{"cloture":{"by":"Jonathan","at":"18:00"}}'),('days','2026-11-27','{}');
set role authenticated;

-- ---------- 09 : une commande ouverte par quelqu'un est bloquée pour les autres ----------
set test.uid='00000000-0000-0000-0000-0000000000a1';
select pg_temp.verifier((select a_moi from public.prendre_verrou('o1','Morgan')), 'le commercial prend le verrou');
set test.uid='00000000-0000-0000-0000-0000000000c1';
select pg_temp.verifier(not (select a_moi from public.prendre_verrou('o1','Jonathan')), 'le centraliste voit la commande prise');
select pg_temp.doit_echouer($$update public.documents set data=jsonb_set(data,'{h}','"09:00"') where collection='orders' and id='o1'$$, '55P03', 'enregistrer une commande verrouillée par un autre');
set test.uid='00000000-0000-0000-0000-0000000000a1';
update public.documents set data=jsonb_set(data,'{h}','"08:00"') where collection='orders' and id='o1';
select public.rendre_verrou('o1');
set test.uid='00000000-0000-0000-0000-0000000000c1';
select pg_temp.verifier((select a_moi from public.prendre_verrou('o1','Jonathan')), 'verrou libre après validation');
select public.rendre_verrou('o1');

-- ---------- 12 : journée clôturée ----------
reset role; update public.documents set data=jsonb_set(data,'{date}','"2026-11-26"') where id='o1'; set role authenticated;
set test.uid='00000000-0000-0000-0000-0000000000a1';
select pg_temp.doit_echouer($$update public.documents set data=jsonb_set(data,'{date}','"2026-11-26"') where id='o4'$$, 'PLB01', 'commercial déplaçant une commande vers un jour clôturé');
select pg_temp.doit_echouer($$update public.documents set data=jsonb_set(data,'{h}','"12:00"') where id='o1'$$, 'PLB01', 'commercial modifiant un jour clôturé');
select pg_temp.doit_echouer($$update public.documents set data=jsonb_set(data,'{semis}','[]') where collection='days' and id='2026-11-26'$$, 'PLB01', 'commercial modifiant la journée clôturée');
select pg_temp.doit_echouer($$update public.documents set data='{"cloture":{"by":"M"}}' where collection='days' and id='2026-11-27'$$, 'PLB01', 'commercial clôturant une journée');
update public.documents set data='{"semis":[]}' where collection='days' and id='2026-11-27';
set test.uid='00000000-0000-0000-0000-0000000000c1';
update public.documents set data=jsonb_set(data,'{h}','"13:00"') where id='o1';
select pg_temp.verifier((select data->>'h' from public.documents where id='o1')='13:00', 'le centraliste modifie un jour clôturé');

-- ---------- 13 : droits sur les réglages ----------
set test.uid='00000000-0000-0000-0000-0000000000a1';
select pg_temp.verifier(public.doc_ecriture_ok('ref','config') and public.doc_ecriture_ok('ref','formcat'), 'le commercial modifie les réglages de la centrale');
set test.uid='00000000-0000-0000-0000-0000000000b1';
select pg_temp.verifier(not public.doc_ecriture_ok('ref','config'), 'le labo ne modifie pas les réglages');
set test.uid='00000000-0000-0000-0000-0000000000d1';
select pg_temp.verifier(not public.doc_ecriture_ok('orders','o1') and not public.doc_ecriture_ok('chat','m1'), 'la lecture seule n''écrit rien');

-- ---------- 10 : notifications ----------
set test.uid='00000000-0000-0000-0000-0000000000a1';
insert into public.push_abonnements(endpoint,p256dh,auth,role,nom) values ('https://push/m','k','a','centraliste','Morgan');
select pg_temp.verifier((select role from public.push_abonnements)='commercial', 'un appareil ne peut pas choisir un autre rôle');
select pg_temp.doit_echouer('select * from public.push_config', '42501', 'lire la clé secrète des notifications');
reset role; truncate net.appels; set role authenticated;
set test.uid='00000000-0000-0000-0000-0000000000c1';
insert into public.documents(collection,id,data) values ('orders','o2','{"kind":"aplacer","h":"10:00","date":"2026-11-27","tours":[{"v":"7,5"}]}');
insert into public.documents(collection,id,data) values ('orders','o3','{"kind":"cmd","h":"10:00","date":"2026-11-27","tours":[{"v":4}]}');
update public.documents set data=jsonb_set(data,'{tours,0,s}','1') where id='o3';
insert into public.documents(collection,id,data) values ('chat','m1','{"t":"salut"}');
update public.documents set data='{"v":[{"id":"z"}]}' where collection='ref' and id='clients';
update public.documents set data='{"v":[{"id":"r1","t":"?"}]}' where collection='ref' and id='demandes';
reset role;
select pg_temp.verifier((select string_agg(body->>'collection'||':'||(body->>'id'), ' ' order by id) from net.appels) = 'orders:o2 chat:m1 ref:demandes',
  'notifications envoyées seulement pour : commande à valider, chat, demande (reçu : '||coalesce((select string_agg(body->>'collection'||':'||(body->>'id'), ' ' order by id) from net.appels),'rien')||')');
select pg_temp.verifier((select bool_and(headers->>'x-secret'=(select secret from public.push_config)) from net.appels), 'chaque appel porte le secret');

-- ---------- 11 : rappel des pompes programmé ----------
select pg_temp.verifier((select count(*) from cron.job where jobname like 'rappel-pompes-%')=2, 'deux horaires du rappel (hiver, été)');

-- ---------- 14 : état de la base (ici, seul 08 manque : le temps réel n'existe que chez Supabase) ----------
set role authenticated;
set test.uid='00000000-0000-0000-0000-0000000000a1';
select pg_temp.verifier(public.etat_base() is null, 'état de la base réservé aux admins');
reset role;
insert into public.autorisations(email,nom,role) values ('adm@x','Admin','admin');
insert into auth.users(id,email) values ('00000000-0000-0000-0000-0000000000e1','adm@x');
set role authenticated;
set test.uid='00000000-0000-0000-0000-0000000000e1';
select pg_temp.verifier((public.etat_base()->'manque') = '["08"]'::jsonb, 'état de la base : seul 08 absent (reçu '||(public.etat_base())::text||')');
reset role;
drop trigger documents_cloture on public.documents;
set role authenticated;
select pg_temp.verifier((public.etat_base()->'manque') = '["08","12"]'::jsonb, 'état de la base : 12 retiré détecté');
select pg_temp.verifier((public.etat_base()->>'version') = '20', 'état de la base : version 20');

-- ---------- 15 : erreurs du planning ----------
set test.uid='00000000-0000-0000-0000-0000000000a1';
select public.erreur_log('{"msg":"TypeError: x is undefined","nom":"Morgan","version":"app 31","vue":"planning"}');
select public.erreur_log('{"msg":"TypeError: x is undefined","nom":"Morgan"}');
select public.erreur_log(jsonb_build_object('msg', repeat('a', 900)));
select pg_temp.verifier((select count(*) from public.erreurs) = 0, 'le commercial ne voit pas les erreurs');
select pg_temp.doit_echouer($$insert into public.erreurs(msg) values ('x')$$, '42501', 'écrire directement dans la table des erreurs');
set test.uid='00000000-0000-0000-0000-0000000000d1';
select public.erreur_log('{"msg":"lecture seule"}');
set test.uid='00000000-0000-0000-0000-0000000000e1';
select pg_temp.verifier((select count(*) from public.erreurs) = 3, 'l''admin voit les erreurs (même erreur regroupée)');
select pg_temp.verifier((select n from public.erreurs where msg like 'TypeError%') = 2 and (select role from public.erreurs where msg like 'TypeError%') = 'commercial', 'erreur répétée comptée, rôle pris dans le compte');
select pg_temp.verifier((select max(length(msg)) from public.erreurs) = 300, 'message tronqué à 300 caractères');
delete from public.erreurs where msg like 'a%';
select pg_temp.verifier((select count(*) from public.erreurs) = 2, 'l''admin efface');
reset role;
select pg_temp.verifier(exists(select 1 from cron.job where jobname='erreurs-menage'), 'ménage des erreurs programmé');

-- ---------- 16 : le labo ne modifie aucune commande ----------
insert into public.documents(collection,id,data) values ('orders','oL','{"kind":"cmd","h":"08:00","date":"2026-11-27","tours":[{"v":8}],"pills":[{"t":"appeler"}]}');
set role authenticated;
set test.uid='00000000-0000-0000-0000-0000000000b1';
select pg_temp.doit_echouer($$update public.documents set data=jsonb_set(data,'{h}','"09:00"') where id='oL'$$, 'PLB01', 'labo modifiant l''heure');
select pg_temp.doit_echouer($$update public.documents set data=jsonb_set(data,'{pay}','{"paye":true}') where id='oL'$$, 'PLB01', 'labo validant un paiement');
select pg_temp.doit_echouer($$update public.documents set data=jsonb_set(data,'{pills}','[{"t":"autre"}]') where id='oL'$$, 'PLB01', 'labo modifiant une info existante');
select pg_temp.doit_echouer($$insert into public.documents(collection,id,data) values ('orders','oL2','{"date":"2026-11-27"}')$$, 'PLB01', 'labo créant une commande');
do $$ begin delete from public.documents where id='oL'; exception when others then null; end $$;
select pg_temp.verifier(exists(select 1 from public.documents where id='oL'), 'labo ne supprime pas une commande');
update public.documents set data=jsonb_set(data,'{pills}','[{"t":"appeler"},{"t":"éprouvettes à 9 h","lab":1}]') where id='oL';
update public.documents set data=jsonb_set(data,'{fLabo}','{"f":"C25/30","by":"Léa"}') where id='oL';
select pg_temp.verifier((select jsonb_array_length(data->'pills') from public.documents where id='oL')=2 and (select data->'fLabo'->>'f' from public.documents where id='oL')='C25/30', 'labo : info ajoutée et formule proposée');
set test.uid='00000000-0000-0000-0000-0000000000a1';
update public.documents set data=jsonb_set(data,'{h}','"09:30"') where id='oL';
select pg_temp.verifier((select data->>'h' from public.documents where id='oL')='09:30', 'le commercial modifie toujours');
reset role;

-- ---------- 17 : un appareil abonné par un autre compte peut être repris ----------
set role authenticated;
set test.uid='00000000-0000-0000-0000-0000000000a1';
select public.push_abonner('{"endpoint":"https://push/tel1","p256dh":"k","auth":"a","role":"commercial","nom":"Morgan (commercial)"}');
update public.push_abonnements set prefs='{"chat":false}' where endpoint='https://push/tel1';
set test.uid='00000000-0000-0000-0000-0000000000e1';
select pg_temp.doit_echouer($$insert into public.push_abonnements(endpoint,p256dh,auth) values ('https://push/tel1','k','a') on conflict (endpoint) do update set auth='b'$$, '42501', 'reprise sans la fonction (ancien comportement)');
select public.push_abonner('{"endpoint":"https://push/tel1","p256dh":"k2","auth":"a2","role":"centraliste","nom":"Jonathan"}');
select pg_temp.verifier((select par from public.push_abonnements where endpoint='https://push/tel1')='00000000-0000-0000-0000-0000000000e1'
  and (select role from public.push_abonnements where endpoint='https://push/tel1')='centraliste'
  and (select prefs from public.push_abonnements where endpoint='https://push/tel1')='{}'::jsonb, 'appareil repris par le compte connecté, réglages remis à zéro');
update public.push_abonnements set prefs='{"chat":false}' where endpoint='https://push/tel1';
select pg_temp.verifier((select prefs->>'chat' from public.push_abonnements where endpoint='https://push/tel1')='false', 'le nouveau propriétaire règle ses notifications');
reset role;
-- 18 : anciennes tables retirées
reset role;
select pg_temp.verifier(to_regclass('public.commandes') is null and to_regclass('public.operateurs') is null and to_regprocedure('public.prenoms_poste()') is null, 'nettoyage 18 : anciennes tables et fonctions retirées');
select pg_temp.verifier(to_regclass('public.historique') is not null and to_regclass('public.documents') is not null, 'nettoyage 18 : documents et historique gardés');
-- 19 : droits resserrés
select pg_temp.verifier(not exists (select 1 from information_schema.role_table_grants where table_schema='public' and grantee='anon'), 'sécurité 19 : aucun droit anon sur les tables');
select pg_temp.verifier(not has_table_privilege('authenticated','public.documents','TRUNCATE') and has_table_privilege('authenticated','public.documents','SELECT'), 'sécurité 19 : pas de TRUNCATE, lecture gardée');

-- 20 : bot Kai
set role authenticated;
set test.uid='00000000-0000-0000-0000-0000000000c1';
select pg_temp.doit_echouer($$select public.kai_nouveau_jeton()$$, '42501', 'kai : jeton réservé à l''admin');
select pg_temp.verifier(public.kai_etat() ? 'actif' and not (public.kai_etat() ? 'webhook_url'), 'kai : un centraliste voit seulement si Kai est là');
set test.uid='00000000-0000-0000-0000-0000000000e1';
select pg_temp.verifier(public.kai_nouveau_jeton() like 'kai\_%', 'kai : jeton créé par l''admin');
select pg_temp.verifier(public.kai_nouveau_secret() like 'whsec\_%', 'kai : secret du webhook créé');
select pg_temp.doit_echouer($$select * from public.kai_config$$, '42501', 'kai : réglages illisibles en direct');
select public.kai_reglages(true, 'https://kai.example/hook', array['M@X ', 'm@x']);
select pg_temp.verifier((public.kai_etat()->'confirmateurs') = '["m@x"]'::jsonb and (public.kai_etat()->>'secret')='true', 'kai : confirmateurs en minuscules, sans doublon');
select pg_temp.doit_echouer($$select public.kai_reglages(true, 'http://kai.example', null)$$, 'P0001', 'kai : webhook en https seulement');
reset role;
select pg_temp.verifier((select token_hash ~ '^[0-9a-f]{64}$' and length(token_debut)=8 from public.kai_config), 'kai : seule l''empreinte du jeton est gardée');
delete from net.appels;
set role authenticated;
set test.uid='00000000-0000-0000-0000-0000000000c1';
insert into public.documents(collection,id,data) values ('chat','k0','{"t":"Entre nous","by":"Jonathan","role":"centraliste"}');
insert into public.documents(collection,id,data) values ('chat','k1','{"t":"Kai test","by":"Jonathan","role":"centraliste","canal":"kai"}');
reset role;
select pg_temp.verifier((select count(*) from net.appels where url like '%/kai/interne/evenement' and body->>'event'='chat.message.created')=1, 'kai : message d''un humain dans l''onglet Kai → webhook, onglet Équipe → rien');
insert into public.documents(collection,id,data) values ('chat','k2','{"t":"Bonjour","by":"Kai","role":"bot"}');
select pg_temp.verifier((select count(*) from net.appels where url like '%/kai/%')=1, 'kai : message de Kai → aucun webhook');
select pg_temp.verifier((select bool_and(public.kai_debit_ok()) from generate_series(1,60)) and not public.kai_debit_ok(), 'kai : 60 requêtes par minute, la 61e refusée');
select pg_temp.verifier(exists (select 1 from cron.job where jobname='kai-expiration'), 'kai : expiration des cartes chaque minute');

-- 20 : Kai prévenu des changements d'accès
delete from net.appels;
update public.kai_config set actif = true, webhook_url = 'https://kai.example/hook' where id = 1;
insert into public.autorisations(email,nom,role,actif) values ('nouveau@x','Nouveau','commercial',true);
select pg_temp.verifier((select count(*) from net.appels where url like '%/kai/interne/evenement' and body->>'event'='acces.updated')=1, 'kai : nouvelle personne autorisée → Kai prévenu');
delete from public.autorisations where email='nouveau@x';
select pg_temp.verifier((select count(*) from net.appels where body->>'event'='acces.updated')=2, 'kai : accès retiré → Kai prévenu');
