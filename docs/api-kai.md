# API du bot Kai — Planning La Bocca

Kai lit le planning, écrit dans le chat et **propose** des modifications. Il ne modifie jamais une commande lui-même : chaque proposition devient une carte ✅ / ❌ dans le chat, et c'est une personne autorisée qui décide.

- **Adresse de base** : `https://apedxvyezcitbphlzlfr.supabase.co/functions/v1/kai/api`
- **Authentification** : en-tête `Authorization: Bearer <jeton>`. Le jeton se génère dans le planning : **Administration › Bot Kai › Générer un jeton** (affiché une seule fois ; « Régénérer » invalide l'ancien, « Révoquer » coupe l'accès).
- **Limite** : 60 requêtes par minute (au-delà : `429`).
- **Réponses** : JSON en UTF-8. Erreurs : `{ "error": "message" }` avec `400` (requête invalide), `401` (jeton absent ou faux), `403` (Kai désactivé), `404`, `409` (conflit), `429`.
- Chaque appel est noté dans le journal de Kai (Administration › Bot Kai › Journal).

## Lire

### `GET /commandes?from=AAAA-MM-JJ&to=AAAA-MM-JJ`
Commandes du planning entre deux dates (31 jours au plus ; `to` vaut `from` s'il manque). Les commandes supprimées n'apparaissent pas.

```json
{ "from": "2026-11-04", "to": "2026-11-04", "commandes": [ {
  "id": "o1", "date": "2026-11-04", "heure": "07:30",
  "client": { "id": "c1", "nom": "Client", "numero": "600123" },
  "chantier": { "id": "h1", "nom": "Villa", "adresse": "1 rue …" },
  "m3": 12, "complementPossible": false, "formule": "C25/30",
  "camion": "8x4", "camionParDefaut": true, "m3ParCamion": null,
  "sap": "600123", "tours": 2, "toursCharges": 0, "m3Charges": 0,
  "pompe": "Fournisseur 36 m", "commentaires": ["Appeler avant départ"],
  "statut": "attente", "type": "commande", "auteur": "Morgan", "modifieLe": "2026-11-03T10:00:00+00:00"
} ] }
```
`camion` : le type de camion, celui de la commande ou, s'il n'est pas précisé, le type par défaut de la centrale (comme le planning l'affiche) ; `camionParDefaut` vaut alors `true`. `m3ParCamion` : charge forcée par camion (sinon `null`). `sap` : numéro SAP de la commande (`null` s'il n'y en a pas ; `client.numero` reprend la même valeur, ancien nom). `tours` : nombre de tours prévus, `toursCharges` et `m3Charges` : déjà chargés.
`statut` : `attente`, `encours`, `terminee`, `annulee`. `type` : `commande` ou `a_placer` (demande de placement pas encore validée).

### `GET /commandes/{id}`
Une commande (même format).

### `GET /demandes`
`{ "aPlacer": [commande + "souhait"], "demandes": [{ "id", "texte", "de", "role", "le", "type", "commandeId" }] }` — commandes à placer et demandes ouvertes.

### `GET /chat/messages?since=ISO-8601&canal=kai`
Messages créés ou modifiés depuis `since` (par défaut : 24 h). Le chat garde 7 jours.
Le chat a deux onglets : **Kai** (messages écrits pour Kai, ses réponses et ses cartes) et **Équipe** (entre collègues, jamais transmis). Par défaut, seul l'onglet Kai est renvoyé ; `canal=tous` renvoie aussi l'onglet Équipe. Chaque message porte `canal` : `kai` ou `equipe`.
`{ "messages": [{ "id", "createdAt", "updatedAt", "author", "role", "bot", "text", "replyTo", "card": { "actionId", "statut" } | null }] }`

## Écrire dans le chat

### `POST /chat/messages`
`{ "text": "Bonjour", "replyTo": "id-du-message" }` (1000 caractères au plus ; `replyTo` facultatif) → `201 { "id", "createdAt" }`. Le message apparaît dans l'onglet Kai, signé « Kai » avec le badge 🤖.

### `POST /chat/typing`
`{ "typing": true, "seconds": 120 }` (les deux facultatifs) affiche **« Kai écrit… »** en bas du chat, en direct, chez tout le monde. L'indicateur disparaît dès que Kai poste un message, au bout de `seconds` (180 au plus, valeur par défaut), ou avec `{ "typing": false }`. Rien n'est écrit dans le planning.
Le planning l'affiche aussi de lui-même dès qu'un message humain a été remis à Kai par le webhook : inutile de l'appeler tout de suite, mais rappelez-le si le travail dure plus de 3 minutes.

## Proposer une modification

### `POST /actions`
```json
{ "type": "update", "commandeId": "o1",
  "changes": { "heure": "08:00", "m3": 14 },
  "message": "Le client demande 8 h",
  "confirmableBy": ["Morgan"], "expiresInMinutes": 60 }
```
- `type` : `update`, `cancel` ou `create`.
- `changes` :
  - `update` : `date` (AAAA-MM-JJ), `heure` (HH:MM), `m3` (nombre), `formule`, `camion`, `commentaire` (ajouté en info orange), `pompe`, `complementPossible` (true / false : « +1 tour à confirmer ») ;
  - `cancel` : `motif` facultatif ;
  - `create` : `date`, `heure`, `m3`, `client` obligatoires, plus `chantier`, `adresse`, `formule` (peut être vide), `camion`, `commentaire`, `pompe`, `complementPossible`.
  - `pompe` : `null` pour aucune pompe, ou `{ "type": "36", "fournisseur": "Fica", "ml": 0 }`. `type` parmi les pompes de la centrale (ex. `17` … `52`, `BQA`) ; `fournisseur` parmi ses fournisseurs (le premier par défaut) ; `ml` : mètres linéaires de tuyau en plus (0 par défaut). La réservation de la pompe reste « à faire » pour le centraliste. Proposée au commercial, la commande part « à placer » chez le centraliste.
- `confirmableBy` : prénoms ou adresses (facultatif). Par défaut : les personnes cochées dans Administration › Bot Kai › Confirmation. Seules des personnes autorisées sur le planning (hors lecture seule) peuvent l'être.
- `expiresInMinutes` : 720 à 1440 (720 par défaut) : une carte laisse au moins 12 h pour décider, pour qu'une proposition du soir tienne jusqu'au lendemain.

Réponse `201 { "id": "act_…", "statut": "attente", "status": "pending", "expiresAt", "messageId", "confirmableBy" }`.
Refus `409` si une action attend déjà sur la commande, si le chargement a commencé (jour et heure figés), si le cubage passe sous le déjà-chargé, ou si la commande est annulée.

### `GET /actions/{id}`
`{ "id", "type", "commandeId", "changes", "statut", "status", "createdAt", "expiresAt", "decidedBy", "decidedAt", "appliedAt", "error" }`
`status` : `pending`, `confirmed`, `rejected`, `expired`, `conflict`, `failed` (confirmée mais le planning n'a pas pu l'appliquer : voir `error`, la carte affiche l'erreur).

**Conflit** : si la commande a été modifiée entre la proposition et le clic ✅, l'action passe en `conflict` et n'est pas appliquée ; Kai doit relire la commande et reproposer.

## Webhook (le planning prévient Kai)

Réglage : **Administration › Bot Kai › Webhook** (adresse en `https://`) et **Générer le secret** (affiché une seule fois).

Chaque événement est un `POST` JSON :
```json
{ "id": "ev_…", "event": "action.confirmed", "createdAt": "…", "data": { … } }
```
En-têtes : `Content-Type: application/json`, `X-Kai-Event`, `X-Kai-Delivery`, et la signature au format Stripe :

```
X-Signature: t=<horodatage unix en secondes>,v1=<signature>
```
`<signature>` = HMAC-SHA256 en hexadécimal minuscule, avec le secret du webhook, de la chaîne `"<t>.<corps brut>"` (l'horodatage, un point, puis le corps JSON exactement tel que reçu). L'horodatage est l'heure de chaque envoi, nouvelle tentative comprise. Vérifiez la signature (et que `t` est récent, par exemple moins de 5 minutes) avant de traiter. En cas d'échec (erreur réseau, `5xx`, `408`, `429`), 3 nouvelles tentatives après 1 s, 4 s et 16 s.

| Événement | Quand | `data` |
|---|---|---|
| `chat.message.created` | message d'un humain dans l'onglet Kai (jamais ceux de Kai ni ceux de l'onglet Équipe) | `id, createdAt, author, role, text, replyTo` |
| `action.confirmed` | carte confirmée et appliquée | `actionId, type, commandeId, changes, confirmedBy, applied, error, commande` |
| `action.failed` | carte confirmée mais non appliquée (ex. chargement commencé) | `actionId, type, commandeId, changes, confirmedBy, applied: false, error` |
| `action.rejected` | carte refusée, ou en conflit (`raison`) | `actionId, type, commandeId, changes, decidedBy, raison?` |
| `action.expired` | délai dépassé sans décision | `actionId, type, commandeId, changes` |
| `acces.updated` | une personne est autorisée ou retirée, ou la liste de qui valide les cartes change | `membres: [{ nom, role, actif, valideLesCartes }]` |
| `commande.created` / `commande.updated` / `commande.cancelled` | changement fait par un humain | `commande, avant, champs, par` |

## Vérifier la signature (exemple Node.js)
```js
import crypto from 'node:crypto';
const m = /^t=(\d+),v1=([0-9a-f]{64})$/.exec(String(req.headers['x-signature'] || ''));
const attendu = m && crypto.createHmac('sha256', SECRET).update(m[1] + '.' + corpsBrut).digest('hex');
const ok = !!m && Math.abs(Date.now() / 1000 - +m[1]) < 300 && crypto.timingSafeEqual(Buffer.from(attendu), Buffer.from(m[2]));
```
