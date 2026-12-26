# IST — Système de Gestion des Diplômes Universitaires

## 🚀 Démarrage Rapide

### Option 1 — Script automatique (Windows)
Double-cliquez sur **`DEMARRER.bat`** — tout s'installe et se lance automatiquement.

### Option 2 — EXE portable
Le fichier **`dist\IST_Diplomes.exe`** est autonome.
Copiez uniquement ce fichier sur un autre PC Windows, puis lancez-le.
Les données utilisateur sont enregistrées dans `%APPDATA%\IST_Diplomes`.

Le diplôme s'ouvre en modification avant génération PDF, aperçu ou impression.
Les informations étudiant imprimées (identité, matricule et naissance), la
filière et la spécialité sont modifiables avant validation. Les textes légaux et
les noms des signataires se règlent depuis **Configuration > Contenu des
Diplômes**.

Pour reconstruire l'EXE avec les sources desktop et leurs ressources :
```bat
py -3 -m PyInstaller --clean --noconfirm build.spec
```

### Option 3 — Manuel

#### Backend (API FastAPI)
```bash
cd backend
pip install -r requirements.txt
python run.py
# API disponible sur http://localhost:8000
# Documentation Swagger: http://localhost:8000/docs
```

#### Application Desktop
```bash
cd desktop
pip install -r requirements.txt
python main.py
```

#### Application Mobile (React Native)
```bash
cd mobile
npm install
npm start
```

#### Version web de vérification
```bash
cd web
npm install
npm run dev
```

La version web vérifie les diplômes via la même API publique que l'application
mobile. Configurez `VITE_API_BASE_URL` dans `web/.env` avant le déploiement.

---

## 🌐 Déploiement web + APK Android

Le fichier [`render.yaml`](render.yaml) prépare le déploiement de :

- l'API FastAPI avec une base PostgreSQL ;
- le site web de vérification ;
- la configuration de l'URL API utilisée par le site et l'application mobile.

Après avoir importé le dépôt dans Render, lancez le blueprint `render.yaml`.
Pour un autre hébergeur, utilisez le [`Dockerfile`](Dockerfile) de l'API et
construisez le site avec `npm run web:build`.

Pour produire l'APK Android :

```bash
cd mobile
npm install
npx eas-cli login
npm run build:apk
```

Copiez ensuite le fichier `.apk` obtenu dans
`web/public/downloads/ist-verifier.apk` puis redéployez le site web. La page
web proposera automatiquement son téléchargement.

---

## 🔐 Connexion par défaut
| Email | Mot de passe |
|---|---|
| admin@ist.edu | Admin@IST2026 |

---

## 📁 Structure du Projet

```
Projet DG/
├── backend/                # API FastAPI Python
│   ├── app/
│   │   ├── main.py         # Application principale + toutes les routes
│   │   ├── models.py       # Modèles SQLAlchemy
│   │   ├── schemas.py      # Schémas Pydantic
│   │   ├── security.py     # JWT + Hashing
│   │   ├── database.py     # Configuration BDD (SQLite)
│   │   └── services/
│   │       ├── pdf_service.py     # Génération PDF diplômes
│   │       └── qrcode_service.py # QR codes chiffrés
│   ├── assets/             # Logos, drapeaux, cachets (à placer ici)
│   │   ├── logos/          → ist_logo.png
│   │   ├── flags/          → flag_national.png
│   │   └── seals/          → ist_seal.png
│   ├── media/              # Fichiers générés (photos, PDFs, QRcodes)
│   │   ├── photos/
│   │   ├── signatures/
│   │   ├── pdfs/
│   │   └── qrcodes/
│   └── requirements.txt
│
├── desktop/                # Application bureau (CustomTkinter)
│   ├── main.py             # Application complète
│   └── requirements.txt
│
├── mobile/                 # Application React Native
│   ├── src/
│   │   ├── App.tsx         # Application complète (all screens)
│   │   └── services/
│   │       └── api.ts      # Client API
│   └── package.json
│
└── DEMARRER.bat            # Script de démarrage Windows
```

---

## 🖼️ Assets à Fournir

Placez vos fichiers officiels dans `backend/assets/` :

| Fichier | Emplacement | Description |
|---|---|---|
| Logo IST | `backend/assets/logos/ist_logo.png` | Logo officiel IST (fond transparent) |
| Drapeau | `backend/assets/flags/flag_national.png` | Drapeau national |
| Cachet | `backend/assets/seals/ist_seal.png` | Cachet/Sceau officiel IST |

> Sans ces fichiers, le logiciel génère des diplômes avec des placeholders colorés.

---

## 🎓 Fonctionnalités

| Module | Fonctionnalité |
|---|---|
| **Authentification** | Login JWT, rôles (Admin, Scolarité, Validateur, Lecteur) |
| **Étudiants** | Ajout, modification, suppression, photo, signature biométrique |
| **Diplômes** | Création, validation, génération PDF, impression directe |
| **Types de diplômes** | DUT, Licence, Master, Doctorat, BTS, Ingénieur et Management |
| **Configuration** | Modification des textes officiels, lois, filières et contenus PDF |
| **Spécialités Management** | Ajout rapide depuis Configuration, avec création/modification manuelle |
| **Historique** | Consultation protégée par mot de passe des créations de diplômes |
| **Aperçu** | Visualisation du diplôme avant impression |
| **Sauvegarde** | Export sécurisé en Excel, base SQLite ou JSON |
| **QR Codes** | Génération automatique avec données chiffrées (AES/Fernet) |
| **Vérification** | Scanner le QR code ou entrer le numéro de série |
| **Tableau de bord** | Statistiques globales, activité récente |
| **Configuration** | Gestion des spécialités, utilisateurs, connexion API |
| **Mobile** | Application React Native complète (Android + iOS) |

---

## 🔒 Sécurité

- Chiffrement des données QR codes (AES-256 via Fernet)
- Mots de passe hashés (bcrypt)
- Authentification JWT (expiration 8h)
- Contrôle d'accès basé sur les rôles (RBAC)
- Journalisation des actions

---

## 📋 API Endpoints

| Méthode | Endpoint | Description |
|---|---|---|
| POST | `/api/v1/auth/login` | Connexion |
| GET  | `/api/v1/students` | Liste des étudiants |
| POST | `/api/v1/students` | Créer un étudiant |
| POST | `/api/v1/students/{id}/photo` | Uploader une photo |
| POST | `/api/v1/students/{id}/signature` | Uploader une signature |
| GET  | `/api/v1/diplomas` | Liste des diplômes |
| POST | `/api/v1/diplomas` | Créer un diplôme |
| POST | `/api/v1/diplomas/{id}/generate-pdf` | Générer le PDF |
| GET  | `/api/v1/diplomas/{id}/pdf` | Télécharger le PDF |
| POST | `/api/v1/diplomas/{id}/validate` | Valider un diplôme |
| POST | `/api/v1/diplomas/{id}/mark-printed` | Marquer comme imprimé |
| GET  | `/api/v1/verify/{serial}` | Vérifier un diplôme (public) |
| GET  | `/api/v1/dashboard` | Statistiques |

Documentation complète : http://localhost:8000/docs
