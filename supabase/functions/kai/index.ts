// Planning La Bocca : API du bot « Kai » (assistant IA externe). Fonction Supabase « kai », « Verify JWT » désactivé.
// Toute la logique et tous les secrets restent ici, côté serveur (jamais dans la page publique GitHub Pages).
//
//   Kai (jeton « Authorization: Bearer kai_… », 60 requêtes / minute) :
//     GET  /api/commandes?from=AAAA-MM-JJ&to=AAAA-MM-JJ   (31 jours au plus)
//     GET  /api/commandes/{id}
//     GET  /api/demandes
//     GET  /api/chat/messages?since=ISO&canal=kai|tous   (onglet « Kai » du chat par défaut)
//     POST /api/chat/messages            { text, replyTo? }
//     POST /api/chat/typing              { typing?: true|false, seconds?: 1-180 }  → « Kai écrit… » chez tout le monde
//     POST /api/actions                  { type, commandeId?, changes, message?, confirmableBy?, expiresInMinutes? }
//     GET  /api/actions/{id}
//   Le jeton de Kai ne modifie JAMAIS une commande : une action devient une carte ✅ / ❌ dans le chat,
//   et c'est le planning de la personne autorisée qui applique la modification après son clic.
//
//   Planning (jeton de connexion de la personne) :
//     POST /actions/{id}/confirm | /actions/{id}/reject | /actions/{id}/applied
//   Base (en-tête x-kai-interne, secret connu de la base seule) :
//     POST /interne/evenement   → webhook signé vers Kai (X-Signature: t=…,v1=… format Stripe), 3 nouvelles tentatives
//     POST /interne/expirer     → cartes expirées

const env = (k: string) => (globalThis as any).Deno?.env.get(k) ?? "";
const URL_ = env("SUPABASE_URL");
const KEY = env("SUPABASE_SERVICE_ROLE_KEY") || env("SUPABASE_SECRET_KEY");
const enc = new TextEncoder();

export const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "content-type, apikey, authorization, x-client-info",
  "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
};
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { ...CORS, "Content-Type": "application/json; charset=utf-8" } });
const err = (status: number, error: string, extra: Record<string, unknown> = {}) => json({ error, ...extra }, status);

// ---------- outils (remplaçables dans les tests) ----------
export const io = {
  fetch: (u: string, i?: RequestInit) => fetch(u, i),
  now: () => Date.now(),
  sleep: (ms: number) => new Promise((r) => setTimeout(r, ms)),
  later: (p: Promise<unknown>) => { const ER = (globalThis as any).EdgeRuntime; if (ER?.waitUntil) ER.waitUntil(p); else return p; },
};
async function db(path: string, init: RequestInit = {}) {
  const h: Record<string, string> = { apikey: KEY, "Content-Type": "application/json", ...(init.headers as any || {}) };
  if (KEY.startsWith("eyJ")) h.Authorization = "Bearer " + KEY;
  const r = await io.fetch(`${URL_}/rest/v1/${path}`, { ...init, headers: h });
  if (!r.ok) throw new Error(`${path.split("?")[0]} : ${r.status} ${await r.text()}`);
  const t = r.status === 204 ? "" : await r.text();
  return t ? JSON.parse(t) : null;
}
const post = (path: string, body: unknown, prefer = "return=representation") => db(path, { method: "POST", body: JSON.stringify(body), headers: { Prefer: prefer } });
const patch = (path: string, body: unknown) => db(path, { method: "PATCH", body: JSON.stringify(body), headers: { Prefer: "return=representation" } });

export async function sha256hex(s: string) {
  const d = new Uint8Array(await crypto.subtle.digest("SHA-256", enc.encode(s)));
  return [...d].map((x) => x.toString(16).padStart(2, "0")).join("");
}
export async function hmacHex(secret: string, body: string) {
  const k = await crypto.subtle.importKey("raw", enc.encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const s = new Uint8Array(await crypto.subtle.sign("HMAC", k, enc.encode(body)));
  return [...s].map((x) => x.toString(16).padStart(2, "0")).join("");
}
const egal = (a: string, b: string) => { if (a.length !== b.length) return false; let d = 0; for (let i = 0; i < a.length; i++) d |= a.charCodeAt(i) ^ b.charCodeAt(i); return d === 0; };
const rid = (p: string) => p + io.now().toString(36) + crypto.getRandomValues(new Uint32Array(1))[0].toString(36);
const iso = (ms: number) => new Date(ms).toISOString();
const fmt = (n: number) => String(Math.round(n * 10) / 10).replace(".", ",");
const DATE_RE = /^\d{4}-\d{2}-\d{2}$/, H_RE = /^([01]\d|2[0-3]):[0-5]\d$/;

// ---------- lecture du planning ----------
type Refs = { clients: any[]; chantiers: any[]; camions: any[]; pompes: string[]; fourn: string[] };
const CAMIONS0 = [{ t: "8x4", cap: 7.5 }, { t: "SP6", cap: 6 }, { t: "SP4", cap: 4 }];
const POMPES0 = ["17", "20", "24", "26", "28", "32", "36", "42", "47", "52", "BQA"], FOURN0 = ["Lafarge", "Fica", "BST", "GCA"];
async function refs(): Promise<Refs> {
  const rows = await db("documents?collection=eq.ref&id=in.(clients,chantiers,config)&select=id,data");
  const g = (k: string) => (rows.find((r: any) => r.id === k)?.data?.v);
  const cfg = g("config"), cams = cfg && Array.isArray(cfg.camions) && cfg.camions.length ? cfg.camions : CAMIONS0;
  const L = (k: string, d: string[]) => (cfg && Array.isArray(cfg[k]) && cfg[k].length ? cfg[k].map(String) : d);
  return { clients: g("clients") || [], chantiers: g("chantiers") || [], camions: cams, pompes: L("pompes", POMPES0), fourn: L("fourn", FOURN0) };
}
// camion vide = type par défaut de la centrale (le 1er de la liste), comme le planning l'affiche
export const camionDe = (o: any, R: Refs) => String(o.cam || "").trim() || R.camions[0]?.t || "8x4";
const TR = (o: any) => (o.tours || []).filter((t: any) => !t.mv);
export const total = (o: any) => Math.round(TR(o).reduce((a: number, t: any) => a + (+t.v || 0), 0) * 10) / 10;
export function statut(o: any) {
  if (o.st) return o.st;
  const n = TR(o).length, c = TR(o).filter((t: any) => t.s).length;
  if (n && c === n) return o.plus ? "encours" : "terminee";
  return c ? "encours" : "attente";
}
const pompeLabel = (p: any) => !p ? null : p.t === "BQA" ? `BQA ${p.f || ""}${p.ml ? " +" + p.ml + " ML" : ""}`.trim() : `${p.f || ""} ${p.t} m${p.ml ? " +" + p.ml + " ML" : ""}`.trim();
export function commande(id: string, o: any, R: Refs, meta: any = {}) {
  const c = R.clients.find((x) => x.id === o.cl) || {}, h = R.chantiers.find((x) => x.id === o.ch) || {};
  const com = (o.pills || []).filter((p: any) => !p.lab).map((p: any) => p.t);
  if (o.souhait) com.push("Souhait : " + o.souhait);
  return {
    id, date: o.date, heure: o.h || null,
    client: { id: o.cl || null, nom: c.n || null, numero: String(o.sap || "").trim() || null },   // « numero » : ancien nom du SAP, gardé pour compatibilité
    chantier: { id: o.ch || null, nom: h.nom || null, adresse: h.adr || null },
    m3: total(o), complementPossible: !!o.plus, formule: o.f || null,
    camion: camionDe(o, R), camionParDefaut: !String(o.cam || "").trim(), m3ParCamion: +o.mpc > 0 ? +o.mpc : null,
    sap: String(o.sap || "").trim() || null,
    tours: TR(o).length, toursCharges: TR(o).filter((t: any) => t.s).length,
    m3Charges: Math.round(TR(o).reduce((a: number, t: any) => a + (t.s ? +t.v || 0 : 0), 0) * 10) / 10,
    pompe: pompeLabel(o.pompe), commentaires: com, statut: statut(o),
    type: o.kind === "aplacer" ? "a_placer" : o.kind === "pour" ? "pour" : "commande",
    auteur: (o.maj && o.maj.by) || o.by || null, modifieLe: meta.modifie_le || null,
  };
}
async function ordre(id: string) {
  const [r] = await db(`documents?collection=eq.orders&id=eq.${encodeURIComponent(id)}&select=id,data,modifie_le`);
  return r || null;
}
const visible = (o: any) => o && !o.masq && o.kind !== "pour";
// onglet du chat : « kai » (messages pour Kai, ses réponses et ses cartes) ou « equipe » (entre collègues)
export const canalDe = (m: any) => m?.canal === "kai" || (!m?.canal && m?.role === "bot") ? "kai" : "equipe";

// ---------- cartes du chat ----------
const LBL: Record<string, string> = { date: "Jour", heure: "Heure", m3: "Cubage", formule: "Formule", camion: "Camion", client: "Client", chantier: "Chantier", adresse: "Adresse", commentaire: "Info", pompe: "Pompe", complementPossible: "Complément possible" };
const COMMUNS = ["date", "heure", "m3", "formule", "camion", "commentaire", "pompe", "complementPossible"];
const CHAMPS: Record<string, string[]> = { update: COMMUNS, create: [...COMMUNS, "client", "chantier", "adresse"], cancel: ["motif"] };
// pompe : null (pas de pompe) ou { type: "36" | "BQA" …, fournisseur?, ml? } ; normalisée avec les listes de la centrale
export function pompeNorm(p: any, R: Refs): { v?: any; e?: string } {
  if (p === null) return { v: null };
  if (typeof p !== "object" || Array.isArray(p)) return { e: "pompe : null ou un objet { type, fournisseur?, ml? }" };
  for (const k of Object.keys(p)) if (!["type", "fournisseur", "ml"].includes(k)) return { e: `pompe : champ inconnu ${k} (autorisés : type, fournisseur, ml)` };
  const t = String(p.type ?? "").trim().replace(/\s*m$/i, "");
  const type = R.pompes.find((x) => x.toLowerCase() === t.toLowerCase());
  if (!type) return { e: `pompe.type inconnu (${t || "vide"}) : ${R.pompes.join(", ")}` };
  let f = R.fourn[0];
  if (p.fournisseur != null) { f = R.fourn.find((x) => x.toLowerCase() === String(p.fournisseur).trim().toLowerCase()) as string; if (!f) return { e: `pompe.fournisseur inconnu : ${R.fourn.join(", ")}` }; }
  const ml = p.ml == null ? 0 : +p.ml;
  if (!(Number.isInteger(ml) && ml >= 0 && ml <= 300)) return { e: "pompe.ml : nombre entier de mètres linéaires (0 à 300)" };
  return { v: { type, fournisseur: f, ml } };
}
const pompeTxt = (p: any) => !p ? "aucune" : pompeLabel({ t: p.type, f: p.fournisseur, ml: p.ml });
export function valider(type: string, ch: any): string | null {
  if (!CHAMPS[type]) return "type doit valoir create, update ou cancel";
  if (ch == null || typeof ch !== "object" || Array.isArray(ch)) return "changes doit être un objet";
  for (const k of Object.keys(ch)) if (!CHAMPS[type].includes(k)) return `champ non pris en charge pour ${type} : ${k} (autorisés : ${CHAMPS[type].join(", ")})`;
  if (type === "update" && !Object.keys(ch).length) return "changes est vide";
  if (ch.date != null && !DATE_RE.test(ch.date)) return "date au format AAAA-MM-JJ";
  if (ch.heure != null && !H_RE.test(ch.heure)) return "heure au format HH:MM";
  if (ch.m3 != null && !(typeof ch.m3 === "number" && ch.m3 > 0 && ch.m3 <= 2000)) return "m3 doit être un nombre positif";
  if (ch.complementPossible != null && typeof ch.complementPossible !== "boolean") return "complementPossible doit valoir true ou false";
  for (const k of ["formule", "camion", "commentaire", "client", "chantier", "adresse", "motif"]) if (ch[k] != null && (typeof ch[k] !== "string" || ch[k].length > 300)) return `${k} : texte de 300 caractères au plus`;
  if (type === "create") for (const k of ["date", "heure", "m3", "client"]) if (ch[k] == null || ch[k] === "") return `create demande au moins : date, heure, m3, client (manque ${k})`;
  return null;
}
const val = (k: string, v: any) => k === "pompe" ? (typeof v === "string" ? v : pompeTxt(v)) : k === "complementPossible" ? (v ? "oui" : "non") : v == null || v === "" ? "—" : k === "m3" ? fmt(+v) + " m³" : String(v);
export function lignes(type: string, ch: any, avant: any) {
  if (type === "cancel") return [{ l: "Statut", av: avant ? avant.statut : "—", ap: "annulée" }];
  const cur: Record<string, any> = avant ? { date: avant.date, heure: avant.heure, m3: avant.m3, formule: avant.formule, camion: avant.camionParDefaut ? null : avant.camion, client: avant.client.nom, chantier: avant.chantier.nom, adresse: avant.chantier.adresse, commentaire: null, pompe: avant.pompe || "aucune", complementPossible: avant.complementPossible } : {};
  return Object.keys(ch).map((k) => ({ l: LBL[k] || k, av: type === "create" ? "" : k === "commentaire" ? "+" : val(k, cur[k]), ap: val(k, ch[k]) }));
}
async function majCarte(a: any, statutCarte: string, extra: Record<string, unknown> = {}) {
  if (!a.msg_id) return;
  const [m] = await db(`documents?collection=eq.chat&id=eq.${encodeURIComponent(a.msg_id)}&select=data`);
  if (!m?.data?.card) return;
  m.data.card = { ...m.data.card, statut: statutCarte, ...extra };
  await patch(`documents?collection=eq.chat&id=eq.${encodeURIComponent(a.msg_id)}`, { data: m.data });
}
async function audit(quoi: string, x: Record<string, unknown> = {}) {
  try { await post("kai_audit", { quoi, ...x }, "return=minimal"); } catch (_) { /* le journal ne bloque rien */ }
}
const actionJSON = (a: any) => ({
  id: a.id, type: a.type, commandeId: a.commande_id, changes: a.changes, message: a.message, confirmableBy: a.confirmable_par,
  statut: a.erreur && a.statut === "confirmee" ? "erreur" : a.statut, status: a.erreur && a.statut === "confirmee" ? "failed" : ({ attente: "pending", confirmee: "confirmed", refusee: "rejected", expiree: "expired", conflit: "conflict" } as any)[a.statut],
  createdAt: a.cree_le, expiresAt: a.expire_le, decidedBy: a.decide_par, decidedAt: a.decide_le, appliedAt: a.applique_le, error: a.erreur,
});

// ---------- diffusion en direct (canal du planning, sans rien écrire en base) ----------
export async function diffuser(event: string, payload: unknown) {
  const h: Record<string, string> = { apikey: KEY, "Content-Type": "application/json" };
  if (KEY.startsWith("eyJ")) h.Authorization = "Bearer " + KEY;
  try {
    const r = await io.fetch(`${URL_}/realtime/v1/api/broadcast`, { method: "POST", headers: h, body: JSON.stringify({ messages: [{ topic: "presence-planning", event, payload, private: true }] }) });
    if (!r.ok) await audit("diffusion en échec", { detail: { event, status: r.status } });
    return r.status;
  } catch (_) { await audit("diffusion en échec", { detail: { event, status: 0 } }); return 0; }
}
const ecrit = (secondes = 180) => diffuser("kai-typing", { until: iso(io.now() + Math.min(180, Math.max(1, secondes)) * 1000) });

// ---------- webhook sortant ----------
export async function envoyer(cfg: any, event: string, data: unknown) {
  if (!cfg?.actif || !cfg.webhook_url) return { envoye: false };
  const id = rid("ev_");
  const body = JSON.stringify({ id, event, createdAt: iso(io.now()), data });
  const headers: Record<string, string> = { "Content-Type": "application/json", "X-Kai-Event": event, "X-Kai-Delivery": id, "User-Agent": "planning-la-bocca-kai" };
  let status = 0, essai = 0;
  for (; essai < 4; essai++) {                          // 1 envoi + 3 nouvelles tentatives (1 s, 4 s, 16 s)
    if (essai) await io.sleep(1000 * 4 ** (essai - 1));
    // signature au format Stripe, refaite à chaque envoi : X-Signature: t=<secondes unix>,v1=<HMAC-SHA256 hex de "<t>.<corps brut>">
    if (cfg.webhook_secret) { const t = Math.floor(io.now() / 1000); headers["X-Signature"] = `t=${t},v1=${await hmacHex(cfg.webhook_secret, t + "." + body)}`; }
    try {
      const r = await io.fetch(cfg.webhook_url, { method: "POST", headers, body, signal: AbortSignal.timeout(10000) });
      status = r.status;
      if (r.ok) break;
      if (r.status >= 400 && r.status < 500 && r.status !== 408 && r.status !== 429) break;   // refus définitif
    } catch (_) { status = 0; }
  }
  const ok = status >= 200 && status < 300;
  await audit(ok ? "webhook" : "webhook en échec", { detail: { event, id, status, essais: Math.min(essai + 1, 4) } });
  return { envoye: ok, status };
}

// ---------- routes de Kai ----------
async function routeKai(req: Request, cfg: any, chemin: string[], u: URL): Promise<Response> {
  const tok = (req.headers.get("authorization") || "").replace(/^Bearer\s+/i, "").trim();
  if (!tok || !cfg?.token_hash || !egal(await sha256hex(tok), cfg.token_hash)) return err(401, "Jeton manquant ou invalide");
  if (!cfg.actif) return err(403, "Kai est désactivé dans l'Administration du planning");
  if (!(await db("rpc/kai_debit_ok", { method: "POST", body: "{}" }))) return err(429, "Trop de requêtes : 60 par minute au plus", { retryAfter: 60 });
  await patch("kai_config?id=eq.1", { vu_le: iso(io.now()) });
  const [r0, r1, r2] = chemin, M = req.method;
  const corps = async () => { try { return await req.json(); } catch (_) { return null; } };

  if (M === "GET" && r0 === "commandes" && !r1) {
    const from = u.searchParams.get("from") || "", to = u.searchParams.get("to") || from;
    if (!DATE_RE.test(from) || !DATE_RE.test(to)) return err(400, "from et to au format AAAA-MM-JJ");
    const j = (Date.parse(to) - Date.parse(from)) / 864e5;
    if (!(j >= 0)) return err(400, "to doit être après from");
    if (j > 30) return err(400, "31 jours au plus par requête");
    const [rows, R] = await Promise.all([db(`documents?collection=eq.orders&data->>date=gte.${from}&data->>date=lte.${to}&select=id,data,modifie_le`), refs()]);
    const out = rows.filter((r: any) => visible(r.data)).map((r: any) => commande(r.id, r.data, R, r))
      .sort((a: any, b: any) => a.date.localeCompare(b.date) || String(a.heure || "99").localeCompare(String(b.heure || "99")));
    await audit("lecture", { detail: { route: "commandes", from, to, n: out.length } });
    return json({ from, to, commandes: out });
  }
  if (M === "GET" && r0 === "commandes" && r1) {
    const r = await ordre(r1);
    if (!r || !visible(r.data)) return err(404, "Commande introuvable");
    await audit("lecture", { commande_id: r1, detail: { route: "commande" } });
    return json(commande(r.id, r.data, await refs(), r));
  }
  if (M === "GET" && r0 === "demandes") {
    const [ap, dem, R] = await Promise.all([db("documents?collection=eq.orders&data->>kind=eq.aplacer&select=id,data,modifie_le"), db("documents?collection=eq.ref&id=eq.demandes&select=data"), refs()]);
    const autres = ((dem[0]?.data?.v) || []).filter((d: any) => !d.done).map((d: any) => ({ id: d.id, texte: d.t, de: d.de, role: d.deRole || null, le: d.le || null, type: d.type || null, commandeId: d.oid || null }));
    await audit("lecture", { detail: { route: "demandes" } });
    return json({ aPlacer: ap.filter((r: any) => !r.data.masq).map((r: any) => ({ ...commande(r.id, r.data, R, r), souhait: r.data.souhait || null })), demandes: autres });
  }
  if (r0 === "chat" && r1 === "messages" && M === "GET") {
    const since = u.searchParams.get("since");
    const t = since ? Date.parse(since) : io.now() - 864e5;
    if (isNaN(t)) return err(400, "since au format ISO 8601");
    const canal = u.searchParams.get("canal") || "kai";
    if (!["kai", "tous"].includes(canal)) return err(400, "canal : kai ou tous");
    const rows = (await db(`documents?collection=eq.chat&modifie_le=gt.${encodeURIComponent(iso(t))}&select=id,data,modifie_le&order=modifie_le.asc&limit=500`))
      .filter((r: any) => canal === "tous" || canalDe(r.data) === "kai");
    await audit("lecture", { detail: { route: "chat", canal, n: rows.length } });
    return json({ messages: rows.map((r: any) => ({ id: r.id, canal: canalDe(r.data), createdAt: iso(+r.data.ts || Date.parse(r.modifie_le)), updatedAt: r.modifie_le, author: r.data.by, role: r.data.role || null, bot: r.data.role === "bot", text: r.data.t, replyTo: r.data.ref?.id || null, card: r.data.card ? { actionId: r.data.card.aid, statut: r.data.card.statut } : null })) });
  }
  if (r0 === "chat" && r1 === "typing" && M === "POST") {
    const b = (await corps()) || {};
    if (b.typing != null && typeof b.typing !== "boolean") return err(400, "typing doit valoir true ou false");
    const st = b.typing === false ? await diffuser("kai-typing", { stop: true }) : await ecrit(+b.seconds || 180);
    if (st < 200 || st >= 300) return err(502, "Diffusion impossible", { status: st });
    return json({ ok: true, typing: b.typing !== false });
  }
  if (r0 === "chat" && r1 === "messages" && M === "POST") {
    const b = await corps();
    const text = String(b?.text ?? "").trim();
    if (!text) return err(400, "text est obligatoire");
    if (text.length > 1000) return err(400, "1000 caractères au plus");
    let ref = null;
    if (b.replyTo) {
      const [m] = await db(`documents?collection=eq.chat&id=eq.${encodeURIComponent(b.replyTo)}&select=data`);
      if (!m) return err(404, "replyTo : message introuvable");
      ref = { id: b.replyTo, t: String(m.data.t || "").slice(0, 80) };
    }
    const id = rid("k");
    const msg = { id, ts: io.now(), by: "Kai", role: "bot", canal: "kai", t: text, ref };
    await post("documents", { collection: "chat", id, data: msg }, "return=minimal");
    await audit("message", { detail: { id, n: text.length } });
    return json({ id, createdAt: iso(msg.ts) }, 201);
  }
  if (r0 === "actions" && M === "POST" && !r1) {
    const b = await corps();
    if (!b) return err(400, "Corps JSON attendu");
    const type = b.type, ch = b.changes ?? {};
    const e = valider(type, ch);
    if (e) return err(400, e);
    let base = null, avant = null;
    const R = await refs();
    if (ch.pompe !== undefined) { const n = pompeNorm(ch.pompe, R); if (n.e) return err(400, n.e); ch.pompe = n.v; }
    if (type !== "create") {
      if (!b.commandeId) return err(400, "commandeId est obligatoire pour " + type);
      const r = await ordre(String(b.commandeId));
      if (!r || !visible(r.data)) return err(404, "Commande introuvable");
      if (r.data.st === "annulee") return err(409, "La commande est déjà annulée");
      if (type === "update" && TR(r.data).some((t: any) => t.s) && (ch.date || ch.heure)) return err(409, "Déjà en chargement : le jour et l'heure ne se changent plus");
      if (ch.m3 != null) { const L = TR(r.data).reduce((a: number, t: any) => a + (t.s ? +t.v : 0), 0); if (ch.m3 < L - 0.01) return err(409, `Déjà chargé : ${fmt(L)} m³`); }
      const att = await db(`kai_actions?commande_id=eq.${encodeURIComponent(b.commandeId)}&statut=eq.attente&expire_le=gt.${encodeURIComponent(iso(io.now()))}&select=id`);
      if (att.length) return err(409, "Une action est déjà en attente sur cette commande", { actionId: att[0].id });
      base = r.modifie_le; avant = commande(r.id, r.data, R, r);
    }
    // qui peut confirmer : par défaut les confirmateurs réglés dans l'Administration
    const membres = await db("autorisations?actif=is.true&role=neq.lecture&select=email,nom");
    let conf: string[] = cfg.confirmateurs || [];
    if (b.confirmableBy != null) {
      const v = (Array.isArray(b.confirmableBy) ? b.confirmableBy : [b.confirmableBy]).map((x: any) => String(x).trim().toLowerCase());
      conf = [];
      for (const x of v) {
        const m = membres.filter((p: any) => p.email.toLowerCase() === x || (p.nom || "").toLowerCase() === x);
        if (!m.length) return err(400, `confirmableBy : personne inconnue ou sans droit d'écriture (${x})`);
        m.forEach((p: any) => conf.push(p.email.toLowerCase()));
      }
    }
    conf = [...new Set(conf)];
    if (!conf.length) return err(400, "Aucune personne autorisée à confirmer : réglez-les dans l'Administration ou passez confirmableBy");
    // au moins 12 h pour décider (une carte proposée le soir tient jusqu'au lendemain), 24 h au plus
    const min = Math.min(1440, Math.max(720, Math.round(+b.expiresInMinutes || 720)));
    const id = rid("act_"), msgId = rid("k"), exp = iso(io.now() + min * 6e4);
    const noms = [...new Set(conf.map((e) => membres.find((p: any) => p.email.toLowerCase() === e)?.nom || e.split("@")[0]))];
    const titre = type === "create" ? "Nouvelle commande" : type === "cancel" ? "Annuler la commande" : "Modifier la commande";
    const qui = avant ? `${avant.client.nom || "?"}${avant.chantier.nom ? " · " + avant.chantier.nom : ""} · ${avant.date}${avant.heure ? " " + avant.heure : ""}` : `${ch.client}${ch.chantier ? " · " + ch.chantier : ""} · ${ch.date} ${ch.heure}`;
    const message = String(b.message || "").slice(0, 500);
    await post("kai_actions", { id, type, commande_id: b.commandeId || null, changes: ch, message, confirmable_par: conf, base_le: base, avant, expire_le: exp, msg_id: msgId }, "return=minimal");
    await post("documents", { collection: "chat", id: msgId, data: { id: msgId, ts: io.now(), by: "Kai", role: "bot", canal: "kai", t: message || titre, ref: null, card: { aid: id, type, oid: b.commandeId || null, titre, qui, lignes: lignes(type, ch, avant), statut: "attente", exp, conf, noms } } }, "return=minimal");
    await audit("action proposée", { action_id: id, commande_id: b.commandeId || null, avant, apres: ch, detail: { type, conf, min } });
    return json({ id, statut: "attente", status: "pending", expiresAt: exp, messageId: msgId, confirmableBy: conf }, 201);
  }
  if (r0 === "actions" && r1 && !r2 && M === "GET") {
    const [a] = await db(`kai_actions?id=eq.${encodeURIComponent(r1)}&select=*`);
    if (!a) return err(404, "Action introuvable");
    return json(actionJSON(a));
  }
  return err(404, "Route inconnue");
}

// ---------- routes du planning (clic humain sur la carte) ----------
async function moi(req: Request) {
  const tok = (req.headers.get("authorization") || "").replace(/^Bearer\s+/i, "").trim();
  if (!tok) return null;
  const r = await io.fetch(`${URL_}/auth/v1/user`, { headers: { apikey: KEY, Authorization: "Bearer " + tok } });
  if (!r.ok) return null;
  const u = await r.json();
  if (!u?.email) return null;
  const a = (await db("autorisations?actif=is.true&select=email,nom,role")).find((x: any) => String(x.email).toLowerCase() === String(u.email).toLowerCase());
  return a ? { email: a.email.toLowerCase(), nom: a.nom || a.email, role: a.role } : null;
}
async function routePlanning(req: Request, cfg: any, id: string, quoi: string): Promise<Response> {
  const u = await moi(req);
  if (!u) return err(401, "Connexion requise");
  const [a] = await db(`kai_actions?id=eq.${encodeURIComponent(id)}&select=*`);
  if (!a) return err(404, "Action introuvable");
  const ev = (statut: string, extra: Record<string, unknown> = {}) => ({ actionId: a.id, type: a.type, commandeId: a.commande_id, changes: a.changes, statut, ...extra });

  if (quoi === "applied") {
    if (a.statut !== "confirmee" || a.decide_par !== u.email) return err(409, "Seule la personne qui a confirmé signale l'application");
    if (a.applique_le || a.erreur) return json(actionJSON(a));
    const b = await req.json().catch(() => ({}));
    const ok = !!b.ok, oid = a.commande_id || (typeof b.commandeId === "string" ? b.commandeId : null);
    const [n] = await patch(`kai_actions?id=eq.${encodeURIComponent(id)}`, ok ? { applique_le: iso(io.now()), commande_id: oid } : { erreur: String(b.error || "échec").slice(0, 300) });
    let apres = null;
    if (ok && oid) { const r = await ordre(oid); if (r) apres = commande(r.id, r.data, await refs(), r); }
    await majCarte(a, ok ? "confirmee" : "erreur", ok ? { oid } : { erreur: n.erreur });
    await audit(ok ? "action appliquée" : "action en erreur", { action_id: id, commande_id: oid, avant: a.avant, apres, qui: u.email });
    await io.later(envoyer(cfg, ok ? "action.confirmed" : "action.failed", ev(ok ? "confirmee" : "erreur", { commandeId: oid, confirmedBy: u.nom, applied: ok, error: ok ? null : n.erreur, commande: apres })));
    return json(actionJSON(n));
  }
  if (!(a.confirmable_par || []).includes(u.email)) return err(403, "Vous n'êtes pas autorisé à décider de cette action");
  if (a.statut !== "attente") return err(409, "Action déjà traitée", { statut: a.statut });
  const maintenant = io.now();
  const fin = async (statut: string, carte: string, extra: Record<string, unknown>, event: string, quoiAudit: string, code = 200) => {
    const rows = await patch(`kai_actions?id=eq.${encodeURIComponent(id)}&statut=eq.attente`, { statut, decide_par: u.email, decide_le: iso(maintenant), ...(extra.erreur ? { erreur: extra.erreur } : {}) });
    if (!rows?.length) return err(409, "Action déjà traitée");
    await majCarte(a, carte, { par: u.nom, ...extra });
    await audit(quoiAudit, { action_id: id, commande_id: a.commande_id, qui: u.email, detail: extra });
    if (event) await io.later(envoyer(cfg, event, ev(statut, { decidedBy: u.nom, ...extra })));
    return json({ ...actionJSON(rows[0]), action: statut === "confirmee" ? { id: a.id, type: a.type, commandeId: a.commande_id, changes: a.changes } : undefined }, code);
  };
  if (Date.parse(a.expire_le) < maintenant) {
    await patch(`kai_actions?id=eq.${encodeURIComponent(id)}&statut=eq.attente`, { statut: "expiree" });
    await majCarte(a, "expiree");
    await audit("action expirée", { action_id: id, commande_id: a.commande_id });
    await io.later(envoyer(cfg, "action.expired", ev("expiree")));
    return err(410, "Action expirée");
  }
  if (quoi === "reject") return fin("refusee", "refusee", {}, "action.rejected", "action refusée");
  // confirmer : la commande ne doit pas avoir changé depuis la proposition
  if (a.type !== "create") {
    const r = await ordre(a.commande_id);
    if (!r || r.data.masq) return fin("conflit", "conflit", { raison: "commande supprimée", erreur: "commande supprimée" }, "action.rejected", "action en conflit", 409);
    if (a.base_le && String(r.modifie_le) !== String(a.base_le))
      return fin("conflit", "conflit", { raison: "commande modifiée entre-temps", erreur: "commande modifiée entre-temps" }, "action.rejected", "action en conflit", 409);
  }
  return fin("confirmee", "application", {}, "", "action confirmée");
}

// ---------- routes internes (appelées par la base) ----------
async function routeInterne(req: Request, cfg: any, quoi: string): Promise<Response> {
  if (!cfg?.interne || !egal(req.headers.get("x-kai-interne") || "", cfg.interne)) return err(401, "Non autorisé");
  if (quoi === "expirer") {
    const rows = await patch(`kai_actions?statut=eq.attente&expire_le=lt.${encodeURIComponent(iso(io.now()))}`, { statut: "expiree" });
    for (const a of rows || []) {
      await majCarte(a, "expiree");
      await audit("action expirée", { action_id: a.id, commande_id: a.commande_id });
      await envoyer(cfg, "action.expired", { actionId: a.id, type: a.type, commandeId: a.commande_id, changes: a.changes, statut: "expiree" });
    }
    return json({ expirees: (rows || []).length });
  }
  if (quoi === "evenement") {
    const b = await req.json().catch(() => null);
    if (!b?.event) return err(400, "event manquant");
    let data: any;
    let qui = null;
    if (b.auteur) { const [p] = await db(`profils?id=eq.${encodeURIComponent(b.auteur)}&select=nom`); qui = p?.nom || null; }
    if (b.event === "acces.updated") {
      // qui peut utiliser le planning et qui valide les cartes : envoyé à chaque changement dans l'Administration
      const conf: string[] = cfg.confirmateurs || [];
      const L = await db("autorisations?select=nom,role,actif,email&order=nom");
      data = { membres: L.map((m: any) => ({ nom: m.nom || null, role: m.role, actif: !!m.actif, valideLesCartes: !!m.actif && conf.includes(String(m.email).toLowerCase()) })) };
    } else if (b.event === "chat.message.created") {
      const m = b.new || {};
      if (m.role === "bot") return json({ ignore: "message de Kai" });
      if (canalDe(m) !== "kai") return json({ ignore: "onglet Équipe" });
      data = { id: b.id, createdAt: iso(+m.ts || io.now()), author: m.by, role: m.role || null, text: m.t, replyTo: m.ref?.id || null };
    } else if (/^commande\./.test(b.event)) {
      if (!b.new || b.new.kind === "pour") return json({ ignore: "pas une commande" });
      const R = await refs();
      const nv = commande(b.id, b.new, R), av = b.old ? commande(b.id, b.old, R) : null;
      const champs = av ? Object.keys(nv).filter((k) => !["modifieLe", "auteur"].includes(k) && JSON.stringify((nv as any)[k]) !== JSON.stringify((av as any)[k])) : [];
      if (b.event === "commande.updated" && !champs.length) return json({ ignore: "aucun champ utile modifié" });
      if (b.event === "commande.updated" && b.new.masq && !b.old?.masq) b.event = "commande.cancelled";
      data = { commande: nv, avant: av, champs, par: qui };
    } else return err(400, "event inconnu");
    // un message humain bien remis à Kai : « Kai écrit… » s'affiche tout de suite, avant même qu'il démarre
    await io.later(envoyer(cfg, b.event, data).then((r) => r.envoye && b.event === "chat.message.created" ? ecrit() : null));
    return json({ ok: true }, 202);
  }
  return err(404, "Route inconnue");
}

export async function handle(req: Request): Promise<Response> {
  if (req.method === "OPTIONS") return new Response(null, { headers: CORS });
  const u = new URL(req.url);
  const p = u.pathname.replace(/^.*?\/kai(?=\/|$)/, "").split("/").filter(Boolean).map(decodeURIComponent);
  const [cfg] = await db("kai_config?id=eq.1&select=*");
  if (p[0] === "api") return routeKai(req, cfg, p.slice(1), u);
  if (p[0] === "actions" && p[1] && ["confirm", "reject", "applied"].includes(p[2]) && req.method === "POST") return routePlanning(req, cfg, p[1], p[2]);
  if (p[0] === "interne" && req.method === "POST") return routeInterne(req, cfg, p[1]);
  if (!p.length && req.method === "GET") return json({ nom: "API Kai du Planning La Bocca", doc: "https://github.com/sijocha/planning-la-bocca/blob/main/docs/api-kai.md" });
  return err(404, "Route inconnue");
}

if ((globalThis as any).Deno?.serve) (globalThis as any).Deno.serve((req: Request) => handle(req).catch((e) => { console.error(e); return err(500, "Erreur interne"); }));
