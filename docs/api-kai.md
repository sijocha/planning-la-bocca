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
  "m3": 12, "complementPossible": false, "formule": "C25/30", "camion": "8x4",
  "pompe": "Fournisseur 36 m", "commentaires": ["Appeler avant départ"],
  "statut": "attente", "type": "commande", "auteur": "Morgan", "modifieLe": "2026-11-03T10:00:00+00:00"
} ] }
```
`statut` : `attente`, `encours`, `terminee`, `annulee`. `type` : `commande` ou `a_placer` (demande de placement pas encore validée).

### `GET /commandes/{id}`
Une commande (même format).

### `GET /demandes`
`{ "aPlacer": [commande + "souhait"], "demandes": [{ "id", "texte", "de", "role", "le", "type", "commandeId" }] }` — commandes à placer et demandes ouvertes.

### `GET /chat/messages?since=ISO-8601`
Messages créés ou modifiés depuis `since` (par défaut : 24 h). Le chat garde 7 jours.
`{ "messages": [{ "id", "createdAt", "updatedAt", "author", "role", "bot", "text", "replyTo", "card": { "actionId", "statut" } | null }] }`

## Écrire dans le chat

### `POST /chat/messages`
`{ "text": "Bonjour", "replyTo": "id-du-message" }` (1000 caractères au plus ; `replyTo` facultatif) → `201 { "id", "createdAt" }`. Le message apparaît signé « Kai » avec le badge 🤖.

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
  - `update` : `date` (AAAA-MM-JJ), `heure` (HH:MM), `m3` (nombre), `formule`, `camion`, `commentaire` (ajouté en info orange) ;
  - `cancel` : `motif` facultatif ;
  - `create` : `date`, `heure`, `m3`, `client` obligatoires, plus `chantier`, `adresse`, `formule`, `camion`, `commentaire`. Proposée au commercial, la commande part « à placer » chez le centraliste.
- `confirmableBy` : prénoms ou adresses (facultatif). Par défaut : les personnes cochées dans Administration › Bot Kai › Confirmation. Seules des personnes autorisées sur le planning (hors lecture seule) peuvent l'être.
- `expiresInMinutes` : 1 à 1440 (60 par défaut).

Réponse `201 { "id": "act_…", "statut": "attente", "status": "pending", "expiresAt", "messageId", "confirmableBy" }`.
Refus `409` si une action attend déjà sur la commande, si le chargement a commencé (jour et heure figés), si le cubage passe sous le déjà-chargé, ou si la commande est annulée.

### `GET /actions/{id}`
`{ "id", "type", "commandeId", "changes", "statut", "status", "createdAt", "expiresAt", "decidedBy", "decidedAt", "appliedAt", "error" }`
`status` : `pending`, `confirmed`, `rejected`, `expired`, `conflict`.

**Conflit** : si la commande a été modifiée entre la proposition et le clic ✅, l'action passe en `conflict` et n'est pas appliquée ; Kai doit relire la commande et reproposer.

## Webhook (le planning prévient Kai)

Réglage : **Administration › Bot Kai › Webhook** (adresse en `https://`) et **Générer le secret** (affiché une seule fois).

Chaque événement est un `POST` JSON :
```json
{ "id": "ev_…", "event": "action.confirmed", "createdAt": "…", "data": { … } }
```
En-têtes : `X-Kai-Event`, `X-Kai-Delivery`, et `X-Signature: sha256=<HMAC-SHA256 hexadécimal du corps brut, avec le secret>`. Vérifiez la signature avant de traiter. En cas d'échec (erreur réseau, `5xx`, `408`, `429`), 3 nouvelles tentatives après 1 s, 4 s et 16 s.

| Événement | Quand | `data` |
|---|---|---|
| `chat.message.created` | message d'un humain (jamais ceux de Kai) | `id, createdAt, author, role, text, replyTo` |
| `action.confirmed` | carte confirmée et appliquée (ou échec d'application) | `actionId, type, commandeId, changes, confirmedBy, applied, error, commande` |
| `action.rejected` | carte refusée, ou en conflit (`raison`) | `actionId, type, commandeId, changes, decidedBy, raison?` |
| `action.expired` | délai dépassé sans décision | `actionId, type, commandeId, changes` |
| `commande.created` / `commande.updated` / `commande.cancelled` | changement fait par un humain | `commande, avant, champs, par` |

## Vérifier la signature (exemple Node.js)
```js
import crypto from 'node:crypto';
const attendu = 'sha256=' + crypto.createHmac('sha256', SECRET).update(corpsBrut).digest('hex');
const recu = String(req.headers['x-signature'] || '');
const ok = recu.length === attendu.length && crypto.timingSafeEqual(Buffer.from(attendu), Buffer.from(recu));
```
