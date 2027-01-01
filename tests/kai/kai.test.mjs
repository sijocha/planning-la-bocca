// Tests de la fonction « kai » (API du bot), sans Supabase : une petite base en mémoire imite PostgREST.
import test from 'node:test';
import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import { handle, io, sha256hex, hmacHex, valider } from './kai.mjs';

const JETON = 'kai_' + 'a'.repeat(48), INTERNE = 'i'.repeat(64), SECRET = 'whsec_test';
let T, B, hooks, users, debit;
const sha = s => crypto.createHash('sha256').update(s).digest('hex');
const isoT = () => new Date(T).toISOString();

function reset() {
  T = Date.parse('2026-11-04T08:00:00Z'); debit = 0; hooks = [];
  users = { 'jeton-morgan': 'morgan@x', 'jeton-jo': 'jo@x' };
  B = {
    kai_config: [{ id: 1, actif: true, token_hash: sha(JETON), webhook_url: 'https://kai.example/hook', webhook_secret: SECRET, interne: INTERNE, confirmateurs: ['morgan@x'], vu_le: null }],
    kai_actions: [], kai_audit: [],
    autorisations: [{ email: 'Morgan@x', nom: 'Morgan', role: 'commercial', actif: true }, { email: 'jo@x', nom: 'Jonathan', role: 'centraliste', actif: true }, { email: 'v@x', nom: 'Paul', role: 'lecture', actif: true }],
    profils: [{ id: 'u-jo', nom: 'Jonathan' }],
    documents: [
      { collection: 'ref', id: 'clients', data: { v: [{ id: 'c1', n: 'Client Démo', t: 'compte' }] }, modifie_le: '2026-11-01T00:00:00.000Z' },
      { collection: 'ref', id: 'chantiers', data: { v: [{ id: 'h1', nom: 'Villa Test', adr: '1 rue Fictive', cl: 'c1' }] }, modifie_le: '2026-11-01T00:00:00.000Z' },
      { collection: 'ref', id: 'demandes', data: { v: [{ id: 'd1', t: 'Créer formule', de: 'Morgan', done: false }, { id: 'd2', t: 'Vieux', done: true }] }, modifie_le: '2026-11-01T00:00:00.000Z' },
      { collection: 'orders', id: 'o1', data: { id: 'o1', date: '2026-11-04', h: '07:30', cl: 'c1', ch: 'h1', f: 'C25/30', cam: '8x4', sap: '600123', tours: [{ v: 8, s: 0 }, { v: 4, s: 0 }], pills: [{ t: 'Appeler avant' }, { t: 'labo', lab: 1 }], kind: 'cmd', by: 'Morgan' }, modifie_le: '2026-11-03T10:00:00.000Z' },
      { collection: 'ref', id: 'config', data: { v: { camions: [{ t: '8x4', cap: 7.5 }, { t: 'SP4', cap: 4 }] } }, modifie_le: '2026-11-01T00:00:00.000Z' },
      { collection: 'orders', id: 'o2', data: { id: 'o2', date: '2026-11-05', h: '09:00', cl: 'c1', ch: 'h1', cam: '', sap: '', mpc: 6.5, tours: [{ v: 8, s: 1 }], kind: 'cmd' }, modifie_le: '2026-11-03T10:00:00.000Z' },
      { collection: 'orders', id: 'o3', data: { id: 'o3', date: '2026-11-04', h: '10:00', cl: 'c1', tours: [], kind: 'cmd', masq: { at: 1 } }, modifie_le: '2026-11-03T10:00:00.000Z' },
      { collection: 'orders', id: 'o4', data: { id: 'o4', date: '2026-11-06', h: '11:00', cl: 'c1', tours: [{ v: 6, s: 0 }], kind: 'aplacer', souhait: 'matin' }, modifie_le: '2026-11-03T10:00:00.000Z' },
      { collection: 'chat', id: 'm1', data: { id: 'm1', ts: T - 6e4, by: 'Jonathan', role: 'centraliste', t: 'Bonjour Kai' }, modifie_le: '2026-11-04T07:59:00.000Z' },
    ],
  };
}
const champ = (r, k) => k.includes('->>') ? (r[k.split('->>')[0]] || {})[k.split('->>')[1]] : r[k];
function filtre(rows, q) {
  for (const [k, v] of q) {
    if (['select', 'order', 'limit'].includes(k)) continue;
    const i = v.indexOf('.'), op = v.slice(0, i), x = v.slice(i + 1);
    rows = rows.filter(r => { const a = champ(r, k); const s = a == null ? a : String(a);
      if (op === 'eq') return s === x; if (op === 'neq') return s !== x; if (op === 'is') return x === 'true' ? a === true : x === 'null' ? a == null : a === false;
      if (op === 'in') return x.slice(1, -1).split(',').includes(s);
      if (op === 'gt') return s != null && s > x; if (op === 'gte') return s != null && s >= x; if (op === 'lt') return s != null && s < x; if (op === 'lte') return s != null && s <= x;
      throw new Error('op ' + op); });
  }
  return rows;
}
const rep = (b, s = 200) => new Response(b == null ? null : JSON.stringify(b), { status: s });
io.now = () => T; io.sleep = async () => {}; io.later = p => p;
io.fetch = async (url, init = {}) => {
  const m = init.method || 'GET';
  if (url.endsWith('/realtime/v1/api/broadcast')) { (B.diffusions ||= []).push(JSON.parse(init.body).messages[0]); return rep({}, 202); }
  if (url.startsWith('https://kai.example')) { hooks.push({ headers: init.headers, body: init.body }); return rep({}, hooks.status || 200); }
  if (url.endsWith('/auth/v1/user')) { const e = users[(init.headers.Authorization || '').slice(7)]; return e ? rep({ email: e }) : rep({}, 401); }
  const u = new URL(url, 'http://x'), t = u.pathname.replace('/rest/v1/', '');
  if (t === 'rpc/kai_debit_ok') return rep(++debit <= 60);
  const tab = B[t]; if (!tab) throw new Error('table ' + t);
  const q = [...u.searchParams.entries()];
  if (m === 'GET') return rep(filtre(tab, q).map(r => structuredClone(r)));
  const corps = JSON.parse(init.body);
  if (m === 'POST') { const r = { ...corps }; if (t === 'documents') r.modifie_le = isoT(); if (t === 'kai_actions') Object.assign(r, { statut: 'attente', cree_le: isoT() }); if (t === 'kai_audit') r.quand = isoT(); tab.push(r); return rep(init.headers.Prefer === 'return=minimal' ? null : [r], 201); }
  if (m === 'PATCH') { const rows = filtre(tab, q); rows.forEach(r => { Object.assign(r, corps); if (t === 'documents') r.modifie_le = isoT(); }); return rep(rows.map(r => structuredClone(r))); }
  throw new Error(m);
};
const kai = (m, p, body, tok = JETON) => handle(new Request('https://h/functions/v1/kai' + p, { method: m, headers: { Authorization: 'Bearer ' + tok, 'Content-Type': 'application/json' }, body: body ? JSON.stringify(body) : undefined }));
const humain = (p, tok, body = {}) => kai('POST', p, body, tok);
const interne = (p, body, s = INTERNE) => handle(new Request('https://h/functions/v1/kai/interne/' + p, { method: 'POST', headers: { 'x-kai-interne': s }, body: JSON.stringify(body) }));
const carte = aid => B.documents.find(d => d.collection === 'chat' && d.data.card?.aid === aid).data.card;

test('sans jeton ou avec un mauvais jeton : 401', async () => {
  reset();
  assert.equal((await kai('GET', '/api/commandes?from=2026-11-04', null, '')).status, 401);
  assert.equal((await kai('GET', '/api/commandes?from=2026-11-04', null, 'kai_faux')).status, 401);
  B.kai_config[0].token_hash = null;   // jeton révoqué
  assert.equal((await kai('GET', '/api/commandes?from=2026-11-04')).status, 401);
});
test('Kai désactivé : 403', async () => { reset(); B.kai_config[0].actif = false; assert.equal((await kai('GET', '/api/demandes')).status, 403); });

test('GET /api/commandes : comme à l\'écran, sans les commandes supprimées', async () => {
  reset();
  const r = await kai('GET', '/api/commandes?from=2026-11-04&to=2026-11-05'); assert.equal(r.status, 200);
  const { commandes } = await r.json();
  assert.deepEqual(commandes.map(c => c.id), ['o1', 'o2']);
  const c = commandes[0];
  assert.deepEqual([c.heure, c.client.nom, c.client.numero, c.chantier.nom, c.chantier.adresse, c.m3, c.formule, c.camion, c.statut], ['07:30', 'Client Démo', '600123', 'Villa Test', '1 rue Fictive', 12, 'C25/30', '8x4', 'attente']);
  assert.deepEqual(c.commentaires, ['Appeler avant']);
  assert.equal(commandes[1].statut, 'terminee');
  assert.deepEqual([c.sap, c.tours, c.toursCharges, c.camionParDefaut], ['600123', 2, 0, false]);
  const d = commandes[1];
  assert.deepEqual([d.camion, d.camionParDefaut, d.sap, d.tours, d.toursCharges, d.m3Charges, d.m3ParCamion], ['8x4', true, null, 1, 1, 8, 6.5], 'camion vide = type par défaut affiché');
  assert.ok(B.kai_config[0].vu_le, 'dernier passage de Kai noté');
  assert.equal((await kai('GET', '/api/commandes?from=2026-11-01&to=2026-12-05')).status, 400, '31 jours au plus');
  assert.equal((await kai('GET', '/api/commandes?from=hier')).status, 400);
  assert.equal((await kai('GET', '/api/commandes/o3')).status, 404, 'commande supprimée invisible');
  assert.equal((await (await kai('GET', '/api/commandes/o1')).json()).id, 'o1');
});

test('GET /api/demandes : commandes à placer et demandes ouvertes', async () => {
  reset();
  const d = await (await kai('GET', '/api/demandes')).json();
  assert.deepEqual(d.aPlacer.map(x => [x.id, x.souhait]), [['o4', 'matin']]);
  assert.deepEqual(d.demandes.map(x => x.id), ['d1']);
});

test('chat : lire depuis une date, écrire en tant que Kai', async () => {
  reset();
  B.documents.push({ collection: 'chat', id: 'm0', data: { id: 'm0', ts: T - 3e4, by: 'Morgan', role: 'commercial', t: 'Entre nous', canal: undefined }, modifie_le: '2026-11-04T07:59:30.000Z' });
  B.documents.find(d => d.id === 'm1').data.canal = 'kai';
  const l = await (await kai('GET', '/api/chat/messages?since=2026-11-04T07:00:00Z')).json();
  assert.deepEqual(l.messages.map(m => [m.id, m.author, m.text, m.canal]), [['m1', 'Jonathan', 'Bonjour Kai', 'kai']], 'onglet Kai seulement, par défaut');
  const tous = await (await kai('GET', '/api/chat/messages?since=2026-11-04T07:00:00Z&canal=tous')).json();
  assert.deepEqual(tous.messages.map(m => [m.id, m.canal]), [['m1', 'kai'], ['m0', 'equipe']]);
  const r = await kai('POST', '/api/chat/messages', { text: 'Bonjour !', replyTo: 'm1' }); assert.equal(r.status, 201);
  const { id } = await r.json(); const m = B.documents.find(d => d.id === id).data;
  assert.deepEqual([m.by, m.role, m.canal, m.t, m.ref.id, m.ref.t], ['Kai', 'bot', 'kai', 'Bonjour !', 'm1', 'Bonjour Kai']);
  assert.equal((await kai('POST', '/api/chat/messages', { text: '' })).status, 400);
  assert.equal((await kai('POST', '/api/chat/messages', { text: 'x', replyTo: 'nope' })).status, 404);
});

test('limite : 60 requêtes par minute', async () => {
  reset(); debit = 60;
  const r = await kai('GET', '/api/demandes'); assert.equal(r.status, 429);
});

test('action : carte dans le chat, confirmée par Morgan, appliquée par son planning, webhook signé', async () => {
  reset();
  const r = await kai('POST', '/api/actions', { type: 'update', commandeId: 'o1', changes: { heure: '08:00', m3: 14 }, message: 'Le client demande 8 h', expiresInMinutes: 30 });
  assert.equal(r.status, 201);
  const a = await r.json();
  const c = carte(a.id);
  assert.deepEqual([c.statut, c.oid, c.conf, c.noms], ['attente', 'o1', ['morgan@x'], ['Morgan']]);
  assert.deepEqual(c.lignes, [{ l: 'Heure', av: '07:30', ap: '08:00' }, { l: 'Cubage', av: '12 m³', ap: '14 m³' }]);
  assert.equal((await (await kai('GET', '/api/actions/' + a.id)).json()).status, 'pending');
  // la commande n'a PAS bougé : seul un clic humain l'appliquera
  assert.equal(B.documents.find(d => d.id === 'o1').data.h, '07:30');
  assert.equal((await kai('POST', '/api/actions', { type: 'update', commandeId: 'o1', changes: { heure: '09:00' } })).status, 409, 'une seule action en attente par commande');
  // Jonathan n'est pas confirmateur, le jeton de Kai non plus
  assert.equal((await humain(`/actions/${a.id}/confirm`, 'jeton-jo')).status, 403);
  assert.equal((await humain(`/actions/${a.id}/confirm`, JETON)).status, 401);
  const ok = await humain(`/actions/${a.id}/confirm`, 'jeton-morgan'); assert.equal(ok.status, 200);
  const o = await ok.json(); assert.deepEqual(o.action.changes, { heure: '08:00', m3: 14 });
  assert.equal(carte(a.id).statut, 'application');
  assert.equal((await humain(`/actions/${a.id}/confirm`, 'jeton-morgan')).status, 409, 'pas deux fois');
  assert.equal(hooks.length, 0, 'webhook seulement une fois appliquée');
  const ap = await humain(`/actions/${a.id}/applied`, 'jeton-morgan', { ok: true }); assert.equal(ap.status, 200);
  assert.equal(carte(a.id).statut, 'confirmee');
  assert.equal(hooks.length, 1);
  const h = hooks[0], b = JSON.parse(h.body);
  assert.equal(b.event, 'action.confirmed'); assert.equal(b.data.confirmedBy, 'Morgan'); assert.equal(b.data.applied, true);
  const sg = /^t=(\d+),v1=([0-9a-f]{64})$/.exec(h.headers['X-Signature']);
  assert.ok(sg, 'format Stripe : ' + h.headers['X-Signature']);
  assert.equal(+sg[1], Math.floor(T / 1000), 'heure de l\'envoi');
  assert.equal(sg[2], crypto.createHmac('sha256', SECRET).update(sg[1] + '.' + h.body).digest('hex'));
  assert.equal(h.headers['Content-Type'], 'application/json');
  assert.equal((await (await kai('GET', '/api/actions/' + a.id)).json()).status, 'confirmed');
  assert.ok(B.kai_audit.some(x => x.quoi === 'action appliquée' && x.qui === 'morgan@x'));
});

test('action refusée, expirée, ou en conflit', async () => {
  reset();
  let a = await (await kai('POST', '/api/actions', { type: 'cancel', commandeId: 'o1', changes: {} })).json();
  assert.equal((await humain(`/actions/${a.id}/reject`, 'jeton-morgan')).status, 200);
  assert.equal(carte(a.id).statut, 'refusee'); assert.equal(JSON.parse(hooks.at(-1).body).event, 'action.rejected');
  // conflit : la commande a changé entre la proposition et le clic
  a = await (await kai('POST', '/api/actions', { type: 'update', commandeId: 'o1', changes: { formule: 'C30/37' } })).json();
  B.documents.find(d => d.id === 'o1').modifie_le = '2026-11-04T08:00:30.000Z';
  const c = await humain(`/actions/${a.id}/confirm`, 'jeton-morgan'); assert.equal(c.status, 409);
  assert.deepEqual([carte(a.id).statut, carte(a.id).raison], ['conflit', 'commande modifiée entre-temps']);
  // expiration par la minuterie de la base
  a = await (await kai('POST', '/api/actions', { type: 'update', commandeId: 'o1', changes: { camion: '6x4' }, expiresInMinutes: 5 })).json();
  assert.equal(Date.parse(a.expiresAt) - T, 12 * 36e5, '12 h au moins pour décider');
  T += 11 * 36e5;
  assert.deepEqual(await (await interne('expirer', {})).json(), { expirees: 0 });
  T += 2 * 36e5;
  assert.equal((await interne('expirer', {}, 'faux')).status, 401);
  assert.deepEqual(await (await interne('expirer', {})).json(), { expirees: 1 });
  assert.equal(carte(a.id).statut, 'expiree'); assert.equal(JSON.parse(hooks.at(-1).body).event, 'action.expired');
  assert.equal((await humain(`/actions/${a.id}/confirm`, 'jeton-morgan')).status, 409);
});

test('action : validations', async () => {
  reset();
  const e = async (b, s = 400) => assert.equal((await kai('POST', '/api/actions', b)).status, s, JSON.stringify(b));
  await e({ type: 'supprimer', commandeId: 'o1', changes: {} });
  await e({ type: 'update', commandeId: 'o1', changes: { prix: 3 } });
  await e({ type: 'update', commandeId: 'o1', changes: { heure: '25:00' } });
  await e({ type: 'update', changes: { heure: '08:00' } });
  await e({ type: 'update', commandeId: 'o3', changes: { heure: '08:00' } }, 404);
  await e({ type: 'update', commandeId: 'o2', changes: { heure: '08:00' } }, 409);   // déjà chargée
  await e({ type: 'update', commandeId: 'o2', changes: { m3: 4 } }, 409);            // moins que le chargé
  await e({ type: 'create', changes: { date: '2026-11-07', heure: '07:00' } });
  await e({ type: 'update', commandeId: 'o1', changes: { heure: '08:00' }, confirmableBy: ['Paul'] });   // lecture seule
  const r = await kai('POST', '/api/actions', { type: 'create', changes: { date: '2026-11-07', heure: '07:00', m3: 10, client: 'Nouveau client', chantier: 'Lot 3' }, confirmableBy: 'Jonathan' });
  assert.equal(r.status, 201); assert.deepEqual((await r.json()).confirmableBy, ['jo@x']);
  assert.equal(valider('update', { heure: '08:00' }), null);
});

test('webhook : messages des humains seulement, signés, 3 nouvelles tentatives', async () => {
  reset();
  assert.equal((await interne('evenement', { event: 'chat.message.created', id: 'm9', new: { by: 'Kai', role: 'bot', t: 'moi' } })).status, 200);
  assert.equal(hooks.length, 0, 'jamais ses propres messages');
  hooks.status = 503;
  await interne('evenement', { event: 'chat.message.created', id: 'm1b', new: { ts: T, by: 'Jonathan', role: 'centraliste', t: 'Entre nous' } });
  assert.equal(hooks.length, 0, 'onglet Équipe : jamais transmis à Kai');
  await interne('evenement', { event: 'chat.message.created', id: 'm2', new: { ts: T, by: 'Jonathan', role: 'centraliste', t: 'Kai, tu es là ?', canal: 'kai' } });
  assert.equal(hooks.length, 4, '1 envoi + 3 nouvelles tentatives');
  B.kai_config[0].webhook_secret && hooks.forEach(x => { const [, t, v] = /^t=(\d+),v1=(\w+)$/.exec(x.headers['X-Signature']); assert.equal(v, crypto.createHmac('sha256', SECRET).update(t + '.' + x.body).digest('hex')); });
  assert.ok(B.kai_audit.some(x => x.quoi === 'webhook en échec'));
  hooks.length = 0; hooks.status = 200;
  const o1 = B.documents.find(d => d.id === 'o1').data;
  await interne('evenement', { event: 'commande.updated', id: 'o1', old: o1, new: { ...o1, tours: [{ v: 8, s: 0 }] }, auteur: 'u-jo' });
  const b = JSON.parse(hooks[0].body);
  assert.deepEqual([b.event, b.data.champs, b.data.par, b.data.commande.m3], ['commande.updated', ['m3', 'tours'], 'Jonathan', 8]);
  await interne('evenement', { event: 'commande.updated', id: 'o1', old: o1, new: { ...o1, maj: { by: 'x' } } });
  assert.equal(hooks.length, 1, 'rien d\'utile changé : pas de webhook');
  B.kai_config[0].webhook_url = null;
  await interne('evenement', { event: 'commande.created', id: 'o1', new: o1 });
  assert.equal(hooks.length, 1, 'sans adresse : rien envoyé');
});

test('outils de signature', async () => {
  assert.equal(await sha256hex('abc'), sha('abc'));
  assert.equal(await hmacHex('k', 'm'), crypto.createHmac('sha256', 'k').update('m').digest('hex'));
});

test('action : pompe et complément possible', async () => {
  reset();
  const e = async (ch, s = 400) => assert.equal((await kai('POST', '/api/actions', { type: 'update', commandeId: 'o1', changes: ch })).status, s, JSON.stringify(ch));
  await e({ pompe: { type: '99' } });
  await e({ pompe: { type: '36', fournisseur: 'Inconnu' } });
  await e({ pompe: { type: '36', couleur: 'rouge' } });
  await e({ pompe: '36' });
  await e({ complementPossible: 'oui' });
  const r = await kai('POST', '/api/actions', { type: 'update', commandeId: 'o1', changes: { pompe: { type: '36 m', fournisseur: 'fica' }, complementPossible: true } });
  assert.equal(r.status, 201);
  const a = B.kai_actions.at(-1);
  assert.deepEqual(a.changes.pompe, { type: '36', fournisseur: 'Fica', ml: 0 }, 'pompe normalisée avec les listes de la centrale');
  assert.deepEqual(carte(a.id).lignes, [{ l: 'Pompe', av: 'aucune', ap: 'Fica 36 m' }, { l: 'Complément possible', av: 'non', ap: 'oui' }]);
  // retirer la pompe
  B.kai_actions.length = 0;
  assert.equal((await kai('POST', '/api/actions', { type: 'create', changes: { date: '2027-01-04', heure: '15:30', m3: 8, client: 'X', formule: '', pompe: null, complementPossible: false } })).status, 201, 'création avec formule vide acceptée');
});

test('échec d\'application : carte en erreur et webhook action.failed', async () => {
  reset();
  const a = await (await kai('POST', '/api/actions', { type: 'update', commandeId: 'o1', changes: { heure: '08:00' } })).json();
  await humain(`/actions/${a.id}/confirm`, 'jeton-morgan');
  assert.equal((await humain(`/actions/${a.id}/applied`, 'jeton-morgan', { ok: false, error: 'chargement commencé' })).status, 200);
  assert.deepEqual([carte(a.id).statut, carte(a.id).erreur], ['erreur', 'chargement commencé']);
  const b = JSON.parse(hooks.at(-1).body);
  assert.deepEqual([b.event, b.data.applied, b.data.error], ['action.failed', false, 'chargement commencé']);
  const g = await (await kai('GET', '/api/actions/' + a.id)).json();
  assert.deepEqual([g.status, g.error], ['failed', 'chargement commencé']);
});

test('« Kai écrit… » : par Kai, et dès qu\'un message humain lui est remis', async () => {
  reset();
  const r = await kai('POST', '/api/chat/typing', {}); assert.equal(r.status, 200);
  let d = B.diffusions.at(-1);
  assert.deepEqual([d.topic, d.event, d.private], ['presence-planning', 'kai-typing', true]);
  assert.equal(Date.parse(d.payload.until) - T, 180000, '3 minutes au plus');
  await kai('POST', '/api/chat/typing', { seconds: 20 }); assert.equal(Date.parse(B.diffusions.at(-1).payload.until) - T, 20000);
  await kai('POST', '/api/chat/typing', { typing: false }); assert.deepEqual(B.diffusions.at(-1).payload, { stop: true });
  assert.equal((await kai('POST', '/api/chat/typing', { typing: 'oui' })).status, 400);
  assert.equal((await kai('POST', '/api/chat/typing', {}, 'kai_faux')).status, 401);
  B.diffusions.length = 0;
  await interne('evenement', { event: 'chat.message.created', id: 'm2', new: { ts: T, by: 'Jonathan', role: 'centraliste', t: 'Kai ?', canal: 'kai' } });
  assert.equal(B.diffusions.length, 1, 'webhook remis : indicateur affiché');
  hooks.status = 503;
  await interne('evenement', { event: 'chat.message.created', id: 'm3', new: { ts: T, by: 'Jonathan', role: 'centraliste', t: 'Kai ?', canal: 'kai' } });
  assert.equal(B.diffusions.length, 1, 'webhook en échec : pas d\'indicateur');
  hooks.status = 200;
  const o1 = B.documents.find(x => x.id === 'o1').data;
  await interne('evenement', { event: 'commande.updated', id: 'o1', old: o1, new: { ...o1, h: '09:00' } });
  assert.equal(B.diffusions.length, 1, 'pas pour une commande');
});

test('accès : Kai reçoit la liste à jour des personnes et de qui valide', async () => {
  reset();
  assert.equal((await interne('evenement', { event: 'acces.updated' })).status, 202);
  const b = JSON.parse(hooks.at(-1).body);
  assert.equal(b.event, 'acces.updated');
  assert.deepEqual(b.data.membres.map(m => [m.nom, m.valideLesCartes]), [['Morgan', true], ['Jonathan', false], ['Paul', false]]);
  assert.ok(!JSON.stringify(b).includes('@'), 'aucune adresse e-mail envoyée');
  assert.equal(B.diffusions?.length || 0, 0, 'pas de « Kai écrit… » pour un changement d\'accès');
});
