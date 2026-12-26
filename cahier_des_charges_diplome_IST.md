# 📋 CAHIER DES CHARGES COMPLET
## Logiciel de Gestion et Distribution de Diplômes Universitaires — IST

---

> **Référence** : CDC-IST-DIPLOME-v1.0  
> **Date de rédaction** : 09 Septembre 2026  
> **Version** : 1.0  
> **Statut** : Document de référence  
> **Client** : Institut des Sciences et Technologies (IST)

---

## TABLE DES MATIÈRES

1. [Contexte et Objectifs](#1-contexte-et-objectifs)
2. [Périmètre du Projet](#2-périmètre-du-projet)
3. [Architecture Technique](#3-architecture-technique)
4. [Spécifications Fonctionnelles](#4-spécifications-fonctionnelles)
5. [Spécifications Techniques](#5-spécifications-techniques)
6. [Base de Données](#6-base-de-données)
7. [Sécurité](#7-sécurité)
8. [Interface Utilisateur](#8-interface-utilisateur)
9. [Module QR Code & Signature Biométrique](#9-module-qr-code--signature-biométrique)
10. [Module Génération & Impression des Diplômes](#10-module-génération--impression-des-diplômes)
11. [Spécifications Non Fonctionnelles](#11-spécifications-non-fonctionnelles)
12. [Livrables](#12-livrables)
13. [Planning Prévisionnel](#13-planning-prévisionnel)
14. [Glossaire](#14-glossaire)

---

## 1. CONTEXTE ET OBJECTIFS

### 1.1 Contexte

L'Institut des Sciences et Technologies (IST) émet chaque année des centaines de diplômes universitaires. Le processus actuel est manuel, sujet aux erreurs, et ne garantit pas une traçabilité fiable des diplômes émis. La falsification de diplômes constitue un problème croissant qui nécessite une solution technologique robuste.

### 1.2 Objectifs Généraux

- **Automatiser** la génération et l'impression des diplômes universitaires officiels de l'IST.
- **Sécuriser** chaque diplôme via un QR code unique contenant des données biométriques chiffrées de l'étudiant.
- **Centraliser** la gestion des étudiants et de leurs diplômes dans une base de données relationnelle.
- **Faciliter** la vérification de l'authenticité d'un diplôme par toute institution tierce.
- **Moderniser** l'image de l'IST avec des diplômes numériques et physiques de haute qualité.

### 1.3 Parties Prenantes

| Acteur | Rôle |
|---|---|
| Administrateur système | Gestion complète du logiciel |
| Responsable scolarité | Saisie et validation des données étudiantes |
| Doyen / Directeur | Signature électronique et validation des diplômes |
| Étudiant | Titulaire du diplôme |
| Institution tierce | Vérification d'authenticité via QR code |

---

## 2. PÉRIMÈTRE DU PROJET

### 2.1 Inclus dans le périmètre

- ✅ Application de bureau (Desktop) en Python — Backend
- ✅ Interface mobile/tablette en React Native — Frontend
- ✅ Base de données relationnelle des diplômes et étudiants
- ✅ Génération de QR codes sécurisés
- ✅ Capture et stockage de signature biométrique (signature manuscrite numérique)
- ✅ Génération de diplômes PDF haute résolution (A3/A4)
- ✅ Impression directe depuis le logiciel
- ✅ Système d'authentification multi-rôles
- ✅ Tableau de bord et statistiques
- ✅ Historique et journalisation des actions

### 2.2 Exclus du périmètre (Phase 1)

- ❌ Reconnaissance faciale (phase ultérieure)
- ❌ Intégration avec des systèmes nationaux d'authentification
- ❌ Module de paiement en ligne
- ❌ Application publique de vérification (développée séparément)

---

## 3. ARCHITECTURE TECHNIQUE

### 3.1 Vue d'ensemble

```
┌─────────────────────────────────────────────────────────────────┐
│                    ARCHITECTURE GLOBALE                         │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│   ┌──────────────────┐         ┌──────────────────────────┐    │
│   │  FRONTEND         │ <──── │  BACKEND API              │    │
│   │  React Native     │  HTTP │  Python (FastAPI)         │    │
│   │  (Mobile/Tablette)│       │  Port 8000               │    │
│   └──────────────────┘       └────────────┬─────────────┘    │
│                                           │                    │
│   ┌──────────────────┐         ┌──────────▼─────────────┐    │
│   │  DESKTOP APP      │ <──── │  BASE DE DONNÉES        │    │
│   │  Python + Tkinter │       │  PostgreSQL / SQLite     │    │
│   │  (Administration) │       │                          │    │
│   └──────────────────┘       └──────────────────────────┘    │
│                                                                 │
│   ┌─────────────────────────────────────────────────────────┐  │
│   │              SERVICES INTERNES                          │  │
│   │  • Générateur PDF (ReportLab / WeasyPrint)              │  │
│   │  • Générateur QR Code (qrcode + cryptography)          │  │
│   │  • Service d'impression (CUPS / Win32print)            │  │
│   │  • Service biométrique (signature digitale)            │  │
│   └─────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────┘
```

### 3.2 Stack Technologique

#### Backend (Python)
| Composant | Technologie | Justification |
|---|---|---|
| Framework API | FastAPI 0.104+ | Performances, async, OpenAPI auto |
| ORM | SQLAlchemy 2.0 | Robustesse, migrations |
| Migration BDD | Alembic | Versionnage du schéma |
| Génération PDF | ReportLab + WeasyPrint | Qualité pro, contrôle total |
| QR Code | `qrcode` + `cryptography` | Sécurité, standard |
| Signature numérique | `Pillow` + `PyQtSignature` | Capture biométrique |
| Impression | `cups` (Linux) / `win32print` (Windows) | Multiplateforme |
| Authentification | JWT (python-jose) | Standard sécurisé |
| Validation | Pydantic v2 | Validation des données |
| Hashage | `bcrypt` | Sécurité des mots de passe |
| Chiffrement | `cryptography` (Fernet/RSA) | Données QR sécurisées |
| Tests | `pytest` + `httpx` | TDD |

#### Frontend (React Native)
| Composant | Technologie | Justification |
|---|---|---|
| Framework | React Native 0.73+ | Cross-platform mobile |
| Navigation | React Navigation v6 | Standard de facto |
| State Management | Redux Toolkit + RTK Query | Gestion état scalable |
| UI Components | React Native Paper | Material Design |
| Formulaires | React Hook Form + Zod | Validation robuste |
| QR Scanner | `react-native-camera` | Lecture QR codes |
| Signature | `react-native-signature-canvas` | Capture signature |
| PDF Viewer | `react-native-pdf` | Prévisualisation |
| Requêtes HTTP | Axios + RTK Query | API calls |
| Tests | Jest + Testing Library | Tests unitaires |

#### Base de Données
| Environnement | BDD | Raison |
|---|---|---|
| Production | PostgreSQL 15+ | Robustesse, performance |
| Développement | SQLite 3 | Légèreté, portabilité |
| Cache | Redis (optionnel) | Performance lecture |

---

## 4. SPÉCIFICATIONS FONCTIONNELLES

### 4.1 Module d'Authentification (AUTH)

#### 4.1.1 Connexion

- **AUTH-01** : L'utilisateur doit s'authentifier avec un identifiant (email) et un mot de passe.
- **AUTH-02** : Le système doit supporter des sessions JWT avec expiration configurable (défaut : 8h).
- **AUTH-03** : Le système doit verrouiller un compte après 5 tentatives échouées.
- **AUTH-04** : Un mécanisme de réinitialisation de mot de passe doit être disponible.
- **AUTH-05** : La déconnexion doit invalider le token JWT côté serveur.

#### 4.1.2 Gestion des Rôles

| Rôle | Permissions |
|---|---|
| `SUPER_ADMIN` | Accès complet, gestion des utilisateurs du système |
| `ADMIN` | Gestion des étudiants, diplômes, impression |
| `SCOLARITE` | Saisie et modification des données étudiantes |
| `VALIDATEUR` | Validation et signature des diplômes uniquement |
| `LECTEUR` | Consultation des données, aucune modification |

---

### 4.2 Module de Gestion des Étudiants (ETU)

#### 4.2.1 Ajout d'un Étudiant

- **ETU-01** : Le système doit permettre l'ajout d'un nouvel étudiant avec les informations suivantes :
  - Numéro d'immatriculation (généré automatiquement ou saisi manuellement)
  - Nom(s) et Prénom(s)
  - Date de naissance
  - Lieu de naissance
  - Nationalité
  - Numéro de Carte Nationale d'Identité
  - Photo d'identité (format JPEG/PNG, résolution min. 300x400px)
  - Spécialité / Filière
  - Niveau d'études (Licence, Master, Doctorat, DUT, BTS, etc.)
  - Année académique d'obtention
  - Date de soutenance / d'obtention
  - Mention obtenue (Passable, Assez Bien, Bien, Très Bien, Félicitations du jury)
  - Note finale / GPA
  - Signature manuscrite numérique (pad de signature intégré)
  - Email de contact
  - Téléphone de contact

- **ETU-02** : Un numéro d'immatriculation unique doit être attribué automatiquement selon le format : `IST-[ANNEE]-[SPECIALITE]-[SEQUENCE]` (ex: `IST-2026-INFO-00234`).

- **ETU-03** : Chaque ajout doit être immédiatement persisté dans la base de données.

- **ETU-04** : Le système doit valider la saisie en temps réel (champs obligatoires, formats).

- **ETU-05** : La photo et la signature doivent être stockées de manière sécurisée.

#### 4.2.2 Modification d'un Étudiant

- **ETU-06** : Toute modification doit être tracée (qui, quand, quoi).
- **ETU-07** : Un historique de toutes les modifications doit être consultable.
- **ETU-08** : La modification des données validées nécessite une autorisation `ADMIN` ou supérieur.

#### 4.2.3 Recherche et Filtrage

- **ETU-09** : Recherche par : nom, prénom, numéro d'immatriculation, spécialité, année.
- **ETU-10** : Filtrage par statut de diplôme (généré, imprimé, remis, en attente).
- **ETU-11** : Export de la liste en CSV/Excel.

---

### 4.3 Module de Gestion des Diplômes (DIP)

#### 4.3.1 Création d'un Diplôme

- **DIP-01** : Un diplôme est créé automatiquement lors de la validation d'un étudiant.
- **DIP-02** : Le diplôme doit contenir :
  - Logo officiel de l'IST (haute résolution)
  - Drapeau national (haute résolution)
  - Armoiries de l'État
  - Nom complet de l'institution
  - Intitulé officiel du diplôme (selon les templates configurés)
  - Nom, prénom, date et lieu de naissance de l'étudiant
  - Spécialité et niveau
  - Mention obtenue
  - Date d'obtention
  - Numéro de série unique du diplôme
  - QR Code sécurisé (voir section 9)
  - Signature du Directeur (numérique ou scannée)
  - Signature du Ministre (image scannée officielle)
  - Cachet officiel de l'IST
  - Zone de signature manuscrite de l'étudiant

- **DIP-03** : Plusieurs templates de diplômes doivent être supportés (Licence, Master, Doctorat, etc.).

- **DIP-04** : Le numéro de série du diplôme doit suivre le format : `DIP-[IST]-[ANNEE]-[SEQUENCE]`.

#### 4.3.2 Modification d'un Diplôme

- **DIP-05** : Un diplôme en statut `BROUILLON` est entièrement modifiable.
- **DIP-06** : Un diplôme en statut `VALIDÉ` nécessite une autorisation `ADMIN`.
- **DIP-07** : Un diplôme en statut `IMPRIMÉ` est verrouillé (modifications interdites sauf annulation).
- **DIP-08** : Toute modification génère un nouveau QR code.

#### 4.3.3 Cycle de Vie d'un Diplôme

```
BROUILLON → EN_VALIDATION → VALIDÉ → IMPRIMÉ → REMIS
                ↓
            REJETÉ → BROUILLON (avec commentaires)
```

#### 4.3.4 Aperçu et Impression

- **DIP-09** : Un aperçu PDF temps réel doit être disponible avant impression.
- **DIP-10** : L'impression doit être directement possible depuis le logiciel (choix de l'imprimante).
- **DIP-11** : L'impression doit supporter les formats A3 et A4.
- **DIP-12** : Un PDF haute résolution (300 DPI minimum) doit être générable pour chaque diplôme.
- **DIP-13** : L'impression en lot (plusieurs diplômes) doit être possible.

---

### 4.4 Module de Tableau de Bord (DASH)

- **DASH-01** : Statistiques globales : nombre total d'étudiants, de diplômes générés, imprimés, remis.
- **DASH-02** : Graphiques par spécialité, par année, par mention.
- **DASH-03** : Alertes : diplômes en attente de validation, impressions en queue.
- **DASH-04** : Activité récente (dernières actions sur le système).
- **DASH-05** : Indicateurs de performance (KPI) configurables.

---

### 4.5 Module de Journalisation (LOG)

- **LOG-01** : Toute action critique doit être enregistrée (connexion, modification, impression, suppression).
- **LOG-02** : Les logs doivent contenir : horodatage, utilisateur, action, données avant/après.
- **LOG-03** : Les logs doivent être consultables et exportables par les administrateurs.
- **LOG-04** : Une rétention des logs de minimum 5 ans est requise.

---

### 4.6 Module de Configuration (CONFIG)

- **CONF-01** : Gestion des templates de diplômes (éditeur intégré).
- **CONF-02** : Gestion des logos, drapeaux, cachets et signatures institutionnelles.
- **CONF-03** : Paramétrage des spécialités et filières de l'IST.
- **CONF-04** : Configuration des clés de chiffrement pour les QR codes.
- **CONF-05** : Paramétrage des imprimantes par défaut.
- **CONF-06** : Configuration des séquences de numérotation.
- **CONF-07** : Sauvegarde et restauration de la configuration.

---

## 5. SPÉCIFICATIONS TECHNIQUES

### 5.1 Structure du Projet Backend (Python)

```
ist-diplome-backend/
├── app/
│   ├── __init__.py
│   ├── main.py                    # Point d'entrée FastAPI
│   ├── config.py                  # Configuration globale
│   ├── database.py                # Connexion BDD
│   │
│   ├── api/                       # Routes API REST
│   │   ├── v1/
│   │   │   ├── auth.py            # Authentification
│   │   │   ├── students.py        # Gestion étudiants
│   │   │   ├── diplomas.py        # Gestion diplômes
│   │   │   ├── qrcodes.py         # QR Codes
│   │   │   ├── print.py           # Impression
│   │   │   ├── dashboard.py       # Statistiques
│   │   │   └── config.py          # Configuration
│   │
│   ├── models/                    # Modèles SQLAlchemy
│   │   ├── user.py
│   │   ├── student.py
│   │   ├── diploma.py
│   │   ├── qrcode_log.py
│   │   └── audit_log.py
│   │
│   ├── schemas/                   # Schémas Pydantic
│   │   ├── user.py
│   │   ├── student.py
│   │   └── diploma.py
│   │
│   ├── services/                  # Logique métier
│   │   ├── auth_service.py        # JWT, hashing
│   │   ├── student_service.py     # CRUD étudiants
│   │   ├── diploma_service.py     # Génération diplômes
│   │   ├── qrcode_service.py      # QR Code + chiffrement
│   │   ├── pdf_service.py         # Génération PDF
│   │   ├── print_service.py       # Service impression
│   │   └── biometric_service.py   # Signature biométrique
│   │
│   ├── core/
│   │   ├── security.py            # Chiffrement, JWT
│   │   ├── dependencies.py        # FastAPI dependencies
│   │   └── exceptions.py          # Gestion erreurs
│   │
│   ├── templates/                 # Templates de diplômes
│   │   ├── licence_template.py
│   │   ├── master_template.py
│   │   └── doctorat_template.py
│   │
│   └── assets/                    # Ressources statiques
│       ├── logos/
│       │   ├── ist_logo.png
│       │   └── ist_logo_hd.png
│       ├── flags/
│       │   ├── flag_national.png
│       │   └── flag_national_hd.png
│       ├── seals/
│       │   └── ist_seal.png
│       └── fonts/
│           ├── diploma_title.ttf
│           └── diploma_body.ttf
│
├── desktop/                       # Application Desktop Python
│   ├── main.py                    # Point d'entrée desktop
│   ├── ui/
│   │   ├── main_window.py
│   │   ├── student_form.py
│   │   ├── diploma_viewer.py
│   │   ├── print_dialog.py
│   │   └── dashboard.py
│   └── services/
│       └── api_client.py
│
├── migrations/                    # Alembic migrations
│   ├── versions/
│   └── env.py
│
├── tests/
│   ├── unit/
│   ├── integration/
│   └── fixtures/
│
├── alembic.ini
├── requirements.txt
├── .env.example
└── docker-compose.yml
```

### 5.2 Structure du Projet Frontend (React Native)

```
ist-diplome-mobile/
├── src/
│   ├── navigation/
│   │   ├── AppNavigator.tsx        # Navigation principale
│   │   ├── AuthNavigator.tsx       # Stack authentification
│   │   └── MainNavigator.tsx       # Stack principal
│   │
│   ├── screens/
│   │   ├── auth/
│   │   │   ├── LoginScreen.tsx
│   │   │   └── ForgotPasswordScreen.tsx
│   │   ├── dashboard/
│   │   │   └── DashboardScreen.tsx
│   │   ├── students/
│   │   │   ├── StudentListScreen.tsx
│   │   │   ├── StudentDetailScreen.tsx
│   │   │   ├── AddStudentScreen.tsx
│   │   │   └── EditStudentScreen.tsx
│   │   ├── diplomas/
│   │   │   ├── DiplomaListScreen.tsx
│   │   │   ├── DiplomaDetailScreen.tsx
│   │   │   ├── DiplomaPreviewScreen.tsx
│   │   │   └── PrintScreen.tsx
│   │   ├── scanner/
│   │   │   └── QRScannerScreen.tsx
│   │   └── settings/
│   │       └── SettingsScreen.tsx
│   │
│   ├── components/
│   │   ├── common/
│   │   │   ├── Button.tsx
│   │   │   ├── Input.tsx
│   │   │   ├── Card.tsx
│   │   │   ├── Avatar.tsx
│   │   │   └── LoadingOverlay.tsx
│   │   ├── student/
│   │   │   ├── StudentCard.tsx
│   │   │   └── StudentForm.tsx
│   │   ├── diploma/
│   │   │   ├── DiplomaCard.tsx
│   │   │   ├── DiplomaPreview.tsx
│   │   │   └── StatusBadge.tsx
│   │   └── signature/
│   │       └── SignatureCapture.tsx
│   │
│   ├── store/
│   │   ├── index.ts
│   │   ├── authSlice.ts
│   │   ├── studentSlice.ts
│   │   └── diplomaSlice.ts
│   │
│   ├── services/
│   │   ├── api.ts                 # Configuration Axios
│   │   ├── authService.ts
│   │   ├── studentService.ts
│   │   └── diplomaService.ts
│   │
│   ├── hooks/
│   │   ├── useAuth.ts
│   │   ├── useStudents.ts
│   │   └── useDiplomas.ts
│   │
│   ├── types/
│   │   ├── student.ts
│   │   ├── diploma.ts
│   │   └── api.ts
│   │
│   ├── utils/
│   │   ├── formatters.ts
│   │   ├── validators.ts
│   │   └── constants.ts
│   │
│   └── theme/
│       ├── colors.ts
│       ├── typography.ts
│       └── spacing.ts
│
├── android/
├── ios/
├── package.json
├── tsconfig.json
└── babel.config.js
```

---

## 6. BASE DE DONNÉES

### 6.1 Schéma Entité-Relation

```
┌───────────────────┐       ┌────────────────────────┐
│      USERS        │       │       STUDENTS          │
├───────────────────┤       ├────────────────────────┤
│ id (PK)           │       │ id (PK)                 │
│ email             │       │ matricule (UNIQUE)      │
│ password_hash     │       │ last_name               │
│ first_name        │       │ first_name              │
│ last_name         │       │ birth_date              │
│ role              │       │ birth_place             │
│ is_active         │       │ nationality             │
│ created_at        │       │ cin_number              │
│ last_login        │       │ photo_path              │
└─────────┬─────────┘       │ signature_path          │
          │                 │ email                   │
          │                 │ phone                   │
          │                 │ speciality_id (FK)      │
          │                 │ created_at              │
          │                 │ updated_at              │
          │                 │ created_by (FK→USERS)   │
          │                 └──────────┬──────────────┘
          │                            │
          │                 ┌──────────▼──────────────┐
          │                 │       DIPLOMAS           │
          │                 ├─────────────────────────┤
          │                 │ id (PK)                  │
          │                 │ serial_number (UNIQUE)   │
          │                 │ student_id (FK)          │
          │                 │ diploma_type_id (FK)     │
          │                 │ speciality_id (FK)       │
          │                 │ mention                  │
          │                 │ gpa_score               │
          │                 │ obtention_date          │
          │                 │ academic_year            │
          │                 │ status (ENUM)            │
          │                 │ pdf_path                 │
          │                 │ qrcode_path              │
          │                 │ qrcode_data_encrypted    │
          │                 │ template_id (FK)         │
          │                 │ created_at               │
          │                 │ validated_at             │
          │                 │ printed_at               │
          │                 │ validated_by (FK→USERS)  │
          └─────────────────│ created_by (FK→USERS)    │
                            └──────────┬───────────────┘
                                       │
          ┌────────────────────────────┼─────────────────────┐
          │                            │                      │
┌─────────▼──────────┐    ┌───────────▼────────┐  ┌─────────▼──────────┐
│   DIPLOMA_TYPES    │    │   QRCODE_SCANS     │  │    AUDIT_LOGS      │
├────────────────────┤    ├────────────────────┤  ├────────────────────┤
│ id (PK)            │    │ id (PK)            │  │ id (PK)            │
│ name               │    │ diploma_id (FK)    │  │ user_id (FK)       │
│ full_title         │    │ scanned_at         │  │ action             │
│ level              │    │ scanner_ip         │  │ table_name         │
│ duration_years     │    │ scan_result        │  │ record_id          │
│ template_id        │    │ location           │  │ old_values (JSON)  │
└────────────────────┘    └────────────────────┘  │ new_values (JSON)  │
                                                   │ timestamp          │
┌────────────────────┐    ┌────────────────────┐  │ ip_address         │
│   SPECIALITIES     │    │    TEMPLATES       │  └────────────────────┘
├────────────────────┤    ├────────────────────┤
│ id (PK)            │    │ id (PK)            │
│ code               │    │ name               │
│ name               │    │ diploma_type_id    │
│ department         │    │ layout_config JSON │
│ is_active          │    │ background_path    │
└────────────────────┘    │ created_at         │
                          │ updated_at         │
                          └────────────────────┘
```

### 6.2 Description des Tables Principales

#### Table `students`
| Colonne | Type | Contrainte | Description |
|---|---|---|---|
| `id` | UUID | PK, NOT NULL | Identifiant unique |
| `matricule` | VARCHAR(30) | UNIQUE, NOT NULL | N° IST-2026-INFO-00234 |
| `last_name` | VARCHAR(100) | NOT NULL | Nom de famille |
| `first_name` | VARCHAR(100) | NOT NULL | Prénom(s) |
| `birth_date` | DATE | NOT NULL | Date de naissance |
| `birth_place` | VARCHAR(200) | NOT NULL | Lieu de naissance |
| `nationality` | VARCHAR(100) | NOT NULL | Nationalité |
| `cin_number` | VARCHAR(50) | UNIQUE | N° CNI |
| `photo_path` | TEXT | | Chemin vers la photo |
| `signature_path` | TEXT | | Chemin vers la signature biométrique |
| `email` | VARCHAR(255) | | Email de contact |
| `phone` | VARCHAR(20) | | Téléphone |
| `speciality_id` | UUID | FK | Référence spécialité |
| `created_at` | TIMESTAMP | NOT NULL | Horodatage création |
| `updated_at` | TIMESTAMP | | Horodatage modification |
| `created_by` | UUID | FK | Utilisateur créateur |

#### Table `diplomas`
| Colonne | Type | Contrainte | Description |
|---|---|---|---|
| `id` | UUID | PK, NOT NULL | Identifiant unique |
| `serial_number` | VARCHAR(50) | UNIQUE, NOT NULL | N° DIP-IST-2026-00456 |
| `student_id` | UUID | FK, NOT NULL | Référence étudiant |
| `diploma_type_id` | UUID | FK, NOT NULL | Type de diplôme |
| `speciality_id` | UUID | FK, NOT NULL | Spécialité |
| `mention` | ENUM | NOT NULL | PASSABLE/ASSEZ_BIEN/BIEN/TRES_BIEN/FELICITATIONS |
| `gpa_score` | DECIMAL(4,2) | | Note sur 20 ou 4.0 |
| `obtention_date` | DATE | NOT NULL | Date d'obtention |
| `academic_year` | VARCHAR(9) | NOT NULL | Ex: 2025-2026 |
| `status` | ENUM | NOT NULL | BROUILLON/EN_VALIDATION/VALIDÉ/IMPRIMÉ/REMIS |
| `pdf_path` | TEXT | | Chemin PDF généré |
| `qrcode_path` | TEXT | | Chemin image QR Code |
| `qrcode_data_encrypted` | TEXT | | Données QR chiffrées (AES-256) |
| `qrcode_public_key` | TEXT | | Clé publique RSA pour vérification |
| `template_id` | UUID | FK | Template utilisé |
| `created_at` | TIMESTAMP | NOT NULL | |
| `validated_at` | TIMESTAMP | | |
| `printed_at` | TIMESTAMP | | |
| `validated_by` | UUID | FK | |
| `created_by` | UUID | FK | |

---

## 7. SÉCURITÉ

### 7.1 Sécurité des QR Codes

#### Algorithme de chiffrement des données QR

```
1. Données brutes du diplôme (JSON) :
   {
     "diploma_serial": "DIP-IST-2026-00456",
     "student_name": "DUPONT Jean",
     "birth_date": "1998-03-15",
     "speciality": "Informatique",
     "mention": "Très Bien",
     "obtention_date": "2026-07-01",
     "issuer": "IST",
     "biometric_hash": "SHA-256 de la signature",
     "version": "1.0",
     "issued_at": "2026-09-09T10:30:00Z"
   }

2. Chiffrement AES-256-GCM des données JSON

3. Signature numérique RSA-2048 (clé privée IST)

4. Encodage Base64URL du résultat chiffré + signature

5. Génération QR Code (Error Correction: H = 30%)

6. QR Code embarqué dans le diplôme PDF
```

#### Vérification (côté lecteur)
```
1. Scan du QR Code → URL de vérification + payload chiffré
2. Déchiffrement AES-256 avec clé publique IST
3. Vérification signature RSA
4. Requête BDD pour cross-vérification
5. Affichage du résultat : AUTHENTIQUE ✅ ou INVALIDE ❌
```

### 7.2 Signature Biométrique

- **BIO-01** : La signature est capturée via un pad numérique (tablet/écran tactile).
- **BIO-02** : La signature est stockée en format PNG haute résolution et en vecteur SVG.
- **BIO-03** : Un hash SHA-256 de la signature est calculé et inclus dans le QR code.
- **BIO-04** : La signature n'est jamais transmise en clair sur le réseau.
- **BIO-05** : L'image de la signature est chiffrée au repos (AES-256).

### 7.3 Sécurité Générale

| Mesure | Description |
|---|---|
| **HTTPS/TLS** | Toutes les communications chiffrées (TLS 1.3) |
| **JWT** | Tokens signés, expiration courte (8h) + refresh tokens |
| **RBAC** | Contrôle d'accès basé sur les rôles |
| **SQL Injection** | Protection via ORM SQLAlchemy (requêtes paramétrées) |
| **XSS** | Validation et sanitisation de toutes les entrées |
| **Rate Limiting** | Max 100 req/min par IP, 5 tentatives login |
| **Audit Trail** | Journalisation complète et immuable |
| **Chiffrement BD** | Colonnes sensibles chiffrées (AES-256) |
| **Backup** | Sauvegardes chiffrées quotidiennes automatiques |

---

## 8. INTERFACE UTILISATEUR

### 8.1 Application Desktop (Python + Tkinter/CustomTkinter)

#### Palette de Couleurs

```
Couleur Primaire      : #1E3A5F (Bleu IST profond)
Couleur Secondaire    : #C8A951 (Or institutionnel)
Couleur d'Accent      : #2E86AB (Bleu clair dynamique)
Arrière-plan          : #F8F9FA (Gris très clair)
Texte principal       : #1A1A2E (Quasi-noir)
Succès                : #28A745 (Vert)
Erreur                : #DC3545 (Rouge)
Avertissement         : #FFC107 (Jaune)
```

#### Écrans Principaux

1. **Tableau de bord** : KPIs, graphiques, activité récente
2. **Liste des étudiants** : Tableau paginé, recherche/filtre
3. **Formulaire étudiant** : Saisie complète + capture photo + signature
4. **Liste des diplômes** : Vue grille ou liste, statuts colorés
5. **Aperçu diplôme** : Prévisualisation PDF intégrée
6. **Module impression** : Sélection imprimante, options, file d'attente
7. **Configuration** : Templates, logos, utilisateurs, paramètres
8. **Journaux** : Historique des actions

### 8.2 Application Mobile (React Native)

#### Navigation

```
└── App
    ├── AuthStack
    │   └── LoginScreen
    └── MainStack (après authentification)
        ├── BottomTabs
        │   ├── Dashboard
        │   ├── Étudiants
        │   ├── Diplômes
        │   ├── Scanner QR
        │   └── Paramètres
        └── Modals
            ├── Ajout Étudiant
            ├── Détail Diplôme
            └── Aperçu PDF
```

---

## 9. MODULE QR CODE & SIGNATURE BIOMÉTRIQUE

### 9.1 Contenu du QR Code

Le QR Code intégré au diplôme contient les données suivantes (chiffrées) :

```json
{
  "v": "1.0",
  "issuer": "IST",
  "serial": "DIP-IST-2026-00456",
  "student": {
    "matricule": "IST-2026-INFO-00234",
    "name": "DUPONT Jean",
    "birth_date": "1998-03-15",
    "birth_place": "Dakar"
  },
  "diploma": {
    "type": "Licence",
    "speciality": "Génie Informatique",
    "mention": "Très Bien",
    "score": 16.5,
    "obtention_date": "2026-07-01",
    "academic_year": "2025-2026"
  },
  "biometric": {
    "signature_hash": "sha256:a3f1b2c4...",
    "captured_at": "2026-09-09T10:30:00Z"
  },
  "verify_url": "https://verify.ist.edu/diploma/DIP-IST-2026-00456",
  "issued_at": "2026-09-09T10:35:00Z",
  "sig": "RSA_SIGNATURE_BASE64"
}
```

### 9.2 Paramètres Techniques du QR Code

| Paramètre | Valeur |
|---|---|
| Version QR | Automatique (ajustée selon le contenu) |
| Correction d'erreur | **H** (30% de récupération) |
| Taille | 400x400 pixels minimum |
| Format | PNG haute résolution |
| Position sur diplôme | Coin inférieur droit |
| Couleur | Noir sur fond blanc |
| Bordure | 4 modules de quiet zone |

### 9.3 Capture de Signature Biométrique

#### Flux de Capture
```
1. Affichage du pad de signature dans l'interface
2. L'étudiant signe avec stylet/doigt sur écran tactile
3. Enregistrement de la trajectoire (points X,Y + pression + temps)
4. Génération image PNG haute résolution (600 DPI)
5. Génération vecteur SVG pour redimensionnement
6. Calcul hash SHA-256 de l'image
7. Stockage sécurisé (chiffré) dans la BD
8. Inclusion du hash dans le payload QR code
```

#### Données de Trajectoire Stockées
```json
{
  "strokes": [
    {
      "points": [{"x": 100, "y": 150, "pressure": 0.8, "t": 1000}, ...]
    }
  ],
  "canvas_width": 800,
  "canvas_height": 400,
  "captured_at": "2026-09-09T10:30:00Z",
  "device": "Wacom Intuos"
}
```

---

## 10. MODULE GÉNÉRATION & IMPRESSION DES DIPLÔMES

### 10.1 Structure Visuelle du Diplôme

```
┌─────────────────────────────────────────────────────────────────┐
│  [DRAPEAU NATIONAL]    [ARMOIRIES]    [LOGO IST]                │
│                                                                 │
│              ═══════════════════════════                        │
│                     RÉPUBLIQUE DE ...                           │
│              MINISTÈRE DE L'ENSEIGNEMENT SUPÉRIEUR              │
│                                                                 │
│         INSTITUT DES SCIENCES ET TECHNOLOGIES (IST)             │
│              ═══════════════════════════                        │
│                                                                 │
│                    ✦ DIPLÔME DE LICENCE ✦                      │
│                    EN GÉNIE INFORMATIQUE                        │
│                                                                 │
│         Est décerné à :                                         │
│                                                                 │
│                   M. DUPONT Jean                                │
│         Né le 15 Mars 1998 à Dakar, Sénégal                     │
│                                                                 │
│         Pour avoir satisfait aux épreuves requises              │
│         avec la mention : TRÈS BIEN (16.50/20)                  │
│                                                                 │
│         Année Académique 2025 - 2026                            │
│         Date d'obtention : 1er Juillet 2026                     │
│                                                                 │
│  ┌──────────────────┐              ┌──────────────────────┐     │
│  │ Le Directeur     │              │ Le Ministre          │     │
│  │ [SIGNATURE]      │              │ [SIGNATURE]          │     │
│  │ [NOM]            │              │ [NOM]                │     │
│  └──────────────────┘              └──────────────────────┘     │
│                                                                 │
│  ┌──────────────┐    N°: DIP-IST-2026-00456    [CACHET IST]     │
│  │  [QR CODE]   │                                               │
│  │              │    Signature de l'étudiant:                   │
│  │              │    [ZONE SIGNATURE]                           │
│  └──────────────┘                                               │
└─────────────────────────────────────────────────────────────────┘
```

### 10.2 Processus de Génération PDF

```python
# Flux de génération (pseudo-code)
def generate_diploma_pdf(diploma_id: UUID) -> Path:
    1. Charger les données de l'étudiant et du diplôme
    2. Charger le template correspondant (Licence/Master/Doctorat)
    3. Charger les assets (logo IST HD, drapeau HD, armoiries, cachet)
    4. Générer le QR code avec données chiffrées
    5. Placer tous les éléments selon le layout du template
    6. Insérer la photo de l'étudiant
    7. Insérer la signature biométrique de l'étudiant
    8. Insérer les signatures institutionnelles
    9. Appliquer le watermark de sécurité (micro-texte)
    10. Générer le PDF A/PDF-A (archivage) à 300 DPI
    11. Sauvegarder le PDF dans le répertoire sécurisé
    12. Mettre à jour la BDD avec le chemin PDF
    13. Retourner le chemin du PDF généré
```

### 10.3 Paramètres d'Impression

| Paramètre | Valeur recommandée |
|---|---|
| Format papier | A3 ou A4 (configurable) |
| Résolution | 300 DPI minimum |
| Mode couleur | CMJN (impression pro) |
| Papier | Papier sécurisé/vergé (configurable) |
| Copies | 1 (configurable) |
| Recto-verso | Non (configurable) |

---

## 11. SPÉCIFICATIONS NON FONCTIONNELLES

### 11.1 Performance

| Indicateur | Cible |
|---|---|
| Génération d'un PDF diplôme | < 3 secondes |
| Génération d'un QR code | < 0.5 secondes |
| Temps de réponse API (95e percentile) | < 500ms |
| Capacité BDD | 100 000+ étudiants |
| Démarrage application desktop | < 5 secondes |
| Recherche dans la BDD | < 1 seconde pour 50 000 enregistrements |

### 11.2 Disponibilité

- L'application desktop doit fonctionner **hors ligne** (mode local) pour la génération et l'impression.
- La synchronisation avec le serveur central se fait quand la connexion est disponible.
- **SLA cible** : 99.5% de disponibilité pour le serveur API.

### 11.3 Compatibilité

#### Backend
- Python 3.11+
- Windows 10/11, Ubuntu 20.04+, macOS 12+

#### Frontend React Native
- Android 8.0 (API 26)+
- iOS 13.0+
- Tablettes : support natif (layout adaptatif)

### 11.4 Accessibilité

- Support multilingue : Français (principal), Anglais (secondaire)
- Taille de texte ajustable dans l'interface
- Contraste élevé disponible (conformité WCAG 2.1 AA)

### 11.5 Maintenance et Évolutivité

- Code documenté (docstrings Python, JSDoc TypeScript)
- Tests unitaires : couverture minimum 80%
- Tests d'intégration : couverture minimum 60%
- Architecture modulaire permettant l'ajout de nouveaux templates
- API RESTful versionnée (v1, v2, ...)

---

## 12. LIVRABLES

### 12.1 Code Source

| Livrable | Description |
|---|---|
| `ist-diplome-backend/` | Code source Python complet (API + Desktop) |
| `ist-diplome-mobile/` | Code source React Native complet |
| `migrations/` | Scripts de migration de la base de données |
| `docker-compose.yml` | Déploiement containerisé |
| `README.md` | Documentation d'installation et d'utilisation |

### 12.2 Documentation

| Livrable | Description |
|---|---|
| Documentation API | OpenAPI/Swagger auto-générée |
| Guide d'installation | Étapes détaillées d'installation |
| Guide utilisateur | Manuel d'utilisation complet |
| Guide administrateur | Configuration et maintenance |
| Documentation technique | Architecture et décisions de conception |

### 12.3 Tests

| Livrable | Description |
|---|---|
| Suite de tests unitaires | Tests Python (`pytest`) |
| Suite de tests React Native | Tests Jest |
| Rapport de couverture | Rapport de couverture des tests |
| Tests de performance | Résultats benchmarks |

### 12.4 Déploiement

| Livrable | Description |
|---|---|
| Scripts d'installation | Pour Windows et Linux |
| Configuration Docker | `Dockerfile` + `docker-compose.yml` |
| `.env.example` | Template de configuration |
| Script de migration | Initialisation et mise à jour BDD |

---

## 13. PLANNING PRÉVISIONNEL

```
PHASE 1 — Fondations (Semaines 1-3)
├── Configuration environnement de développement
├── Mise en place Base de Données (modèles + migrations)
├── API d'authentification (JWT, RBAC)
├── Structure de base React Native
└── Infrastructure de sécurité (chiffrement, clés)

PHASE 2 — Gestion des Étudiants (Semaines 4-6)
├── API CRUD Étudiants
├── Écrans React Native : Liste et Formulaire Étudiant
├── Module de capture de photo
├── Module de capture de signature biométrique
└── Tests unitaires + intégration

PHASE 3 — Génération des Diplômes (Semaines 7-10)
├── Templates de diplômes (Licence, Master, Doctorat)
├── Intégration des assets (logos, drapeaux, cachets)
├── Service de génération PDF (ReportLab)
├── Génération et chiffrement des QR Codes
├── API CRUD Diplômes
├── Écrans React Native : Diplômes + Aperçu
└── Tests

PHASE 4 — Impression & Desktop (Semaines 11-13)
├── Application desktop Python (Tkinter/CustomTkinter)
├── Module d'impression multiplateforme
├── File d'attente d'impression
├── Tableau de bord et statistiques
└── Tests d'impression

PHASE 5 — Finalisation (Semaines 14-16)
├── Tests complets (unitaires, intégration, performance)
├── Correction des bugs
├── Documentation complète
├── Déploiement Docker
└── Formation utilisateurs + livraison finale
```

---

## 14. GLOSSAIRE

| Terme | Définition |
|---|---|
| **IST** | Institut des Sciences et Technologies |
| **QR Code** | Quick Response Code — code-barres 2D encodant des données |
| **JWT** | JSON Web Token — format de token d'authentification sécurisé |
| **RBAC** | Role-Based Access Control — contrôle d'accès basé sur les rôles |
| **AES-256** | Advanced Encryption Standard 256 bits — chiffrement symétrique |
| **RSA-2048** | Algorithme de chiffrement asymétrique 2048 bits |
| **SHA-256** | Secure Hash Algorithm 256 bits — fonction de hachage |
| **PDF/A** | Format PDF pour l'archivage à long terme (norme ISO 19005) |
| **DPI** | Dots Per Inch — résolution d'impression |
| **CRUD** | Create, Read, Update, Delete — opérations de base sur les données |
| **API REST** | Interface de programmation applicative RESTful |
| **ORM** | Object-Relational Mapping — couche d'abstraction de la base de données |
| **TLS** | Transport Layer Security — protocole de sécurisation des communications |
| **Signature biométrique** | Signature manuscrite numérique capturant la pression, vitesse et trajectoire |
| **Mention** | Appréciation de la performance académique (Passable à Félicitations) |
| **Diplôme sécurisé** | Diplôme avec QR code chiffré et watermark anti-contrefaçon |

---

*Document rédigé le 09 Septembre 2026 — Institut des Sciences et Technologies (IST)*  
*Version 1.0 — Tous droits réservés IST*

---

> **Note Importante** : Ce cahier des charges constitue le document de référence pour le développement du logiciel. Toute évolution du périmètre devra faire l'objet d'un avenant validé par les deux parties.
