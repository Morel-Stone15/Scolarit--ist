# IST Vérificateur mobile

Application Android de vérification des diplômes. Elle utilise la même API
publique que le site web.

## Configuration

Copiez `.env.example` vers `.env` puis renseignez l'URL publique de l'API :

```text
EXPO_PUBLIC_API_BASE_URL=https://votre-api.example.com/api/v1
```

## Développement

```bash
npm install
npm start
```

## Produire l'APK téléchargeable

Une connexion Expo/EAS est nécessaire :

```bash
npx eas-cli login
npm run build:apk
```

Téléchargez ensuite le fichier `.apk` produit et copiez-le dans
`web/public/downloads/ist-verifier.apk`.
