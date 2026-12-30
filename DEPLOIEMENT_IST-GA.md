# Déploiement de la plateforme sur `https://ist-ga.com`

Tous les fichiers du projet sont prêts pour héberger la plateforme (API de la Scolarité, page de vérification publique, portail étudiant `/etudiant` et application mobile) sur **`https://ist-ga.com`**.

---

## 1. Configuration DNS du domaine `ist-ga.com`

Chez votre bureau d'enregistrement de nom de domaine, créez les enregistrements suivants vers l'adresse IP de votre serveur (VPS) :

| Type | Nom / Hôte | Valeur |
|---|---|---|
| `A` | `@` (`ist-ga.com`) | `<IP_PUBLIQUE_DU_SERVEUR>` |
| `A` (ou `CNAME`) | `www` | `<IP_PUBLIQUE_DU_SERVEUR>` (ou `ist-ga.com`) |

> Si vous utilisez Render.com au lieu d'un VPS, suivez les enregistrements `A`/`CNAME` affichés dans **Render → Settings → Custom Domains**.

---

## 2. Option A (Recommandée) — Déploiement sur un VPS avec Docker & HTTPS automatique

1. Copiez le projet sur votre serveur Linux (Ubuntu / Debian avec Docker + Docker Compose installés).
2. Créez le fichier `.env` à la racine du projet :
   ```bash
   cp .env.example .env
   ```
3. Modifiez `SECRET_KEY` dans `.env` avec une clé aléatoire longue :
   ```bash
   python3 -c "import secrets; print(secrets.token_urlsafe(48))"
   ```
4. *(Optionnel)* Si vous avez déjà des données locales (`backend/ist_diplomes.db`, `backend/media/`, `backend/.fernet_key`), copiez-les dans `deploy/data/` avant de démarrer pour conserver tous les diplômes et la clé QR existante :
   ```bash
   mkdir -p deploy/data
   cp backend/ist_diplomes.db deploy/data/ist_diplomes.db
   cp backend/.fernet_key deploy/data/.fernet_key
   cp -r backend/media deploy/data/media
   ```
5. Démarrez la plateforme (Caddy obtient automatiquement le certificat SSL Let's Encrypt) :
   ```bash
   docker compose up -d --build
   ```

### URLs disponibles en ligne
- **Vérification publique** : `https://ist-ga.com`
- **Portail Étudiant (QR code par matricule)** : `https://ist-ga.com/etudiant`
- **API Scolarité** : `https://ist-ga.com/api/v1`

---

## 3. Option B — Déploiement via Render (`render.yaml`)

1. Poussez ce dépôt sur GitHub/GitLab et importez-le dans Render via [`render.yaml`](render.yaml).
2. Dans **Render → Settings → Custom Domains**, ajoutez `ist-ga.com` et `www.ist-ga.com`.
3. Le disque persistant `/data` conserve automatiquement la base SQLite, les PDF, les QR codes et la clé Fernet.

---

## 4. Connexion de la Scolarité (`IST_Diplomes.exe`)

1. Lancez **`dist\IST_Diplomes.exe`**.
2. Sur l'écran de connexion, choisissez **`En ligne (https://ist-ga.com)`** dans le sélecteur **Serveur** (ou allez dans **Configuration → Connexion API → 🌍 En ligne (https://ist-ga.com)**).
3. Connectez-vous avec votre compte administrateur / scolarité.
4. Changez immédiatement le mot de passe par défaut (`Admin@IST2026`) depuis **Configuration → Profil & Identifiants Administrateur**.

---

## 5. QR codes existants

Les nouveaux diplômes générés sur le serveur utilisent automatiquement `https://ist-ga.com/verify/...`.  
Pour régénérer d'anciens diplômes afin que leurs QR codes pointent vers `https://ist-ga.com`, ouvrez **Diplômes → 📦 Par promotion**, cochez **« Régénérer tous les PDF et QR codes »** et téléchargez la vague.

---

## 6. Base de données Cloud Supabase (recommandé pour élargir la capacité cloud)

La plateforme supporte nativement **Supabase (PostgreSQL Cloud)** en remplacement ou extension de SQLite :

1. Créez un projet gratuit sur **supabase.com**.
2. Récupérez l'URI de connexion dans **Project Settings → Database → Connection string → URI** (choisissez **Transaction Pooler**, port `6543`).
3. Deux façons de connecter Supabase :
   - **Depuis l'interface web (administrateur)** : ouvrez **Configuration → ☁️ Base de données Cloud (Supabase)**, collez l'URI `SUPABASE_DB_URL`, cliquez sur **🔌 Tester la connexion**, puis **🚀 Migrer les données vers Supabase** (copie toutes vos tables sans rien effacer en local) et enfin **💾 Enregistrer les paramètres**.
   - **Par variables d'environnement (Render / VPS / Vercel)** : renseignez `SUPABASE_DB_URL` (et optionnellement `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_STORAGE_BUCKET=ist-media`).
   - **Via script CLI** :
     ```bash
     py -3 backend/scripts/migrate_to_supabase.py "postgresql://postgres.[ref]:[mot_de_passe]@aws-0-eu-west-3.pooler.supabase.com:6543/postgres"
     ```
4. Le backend ajoute automatiquement `sslmode=require` et `prepare_threshold=None` (compatible PgBouncer Supabase) pour `psycopg` 3.
