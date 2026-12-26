# AutoInspect AI — inspection visuelle automobile

Projet académique local-first d’aide à l’inspection automobile pour les agences de location et l’expertise assurance. Le MVP associe audit de données, pipeline YOLO segment, API FastAPI/SQLite, interface React, comparaison prudente, tarifs configurables et rapports PDF.

> **État du modèle : aucun modèle entraîné n’est fourni.** Le backend répond explicitement `weights_missing` tant que `models/best.pt` n’existe pas. Il n’invente aucune prédiction. Les résultats constituent une aide à l’expertise et ne remplacent pas une inspection humaine.

## Diagnostic du dataset présent

Audit effectué sur `datasets/raw/car_damage_yolo_seg_ready` :

- 120 images JPG, toutes lisibles et de dimension 640×640 ; 120 fichiers TXT, toutes les paires sont présentes.
- Les 238 lignes observées contiennent 25 valeurs : classe + 12 sommets de polygone à coordonnées normalisées. C’est du **YOLO segmentation**, pas du YOLO detection bbox.
- Classes source uniquement : `scratch` (69 instances), `dent` (52), `crack_glass` (59), `lamp_broken` (58). 79 images multi-instance, aucun fichier label vide, aucune anomalie de parsing ou doublon binaire SHA-256 détecté.
- Les noms de classe ne sont pas réinterprétés artificiellement. La sémantique de `crack_glass` et `lamp_broken` reste à confirmer avec la provenance.
- Le `path` du YAML brut est `/content/car_damage_data/yolo_seg_dataset`, un chemin Colab non disponible sur Windows ; le YAML généré dans le dossier préparé utilise le chemin local adapté.
- Les exemples visuels examinés ont un aspect abstrait/non automobile. Le format est techniquement exploitable, mais la représentativité pour des photos de véhicules réels n’est **pas démontrée**. Ne pas annoncer de performance métier avant validation/remplacement des données.
- Aucune métadonnée fiable de véhicule/session/vidéo n’est livrée : un split par image ne peut pas garantir l’absence de fuite de groupe.

Rapports : [docs/dataset_audit.md](docs/dataset_audit.md), [docs/dataset_audit.json](docs/dataset_audit.json). Visualisations : `datasets/processed/audit/visualizations/`.

## Architecture

- Moteur IA Python, PyTorch/Ultralytics YOLOv8-seg facultatif ; les dépendances lourdes sont isolées dans `ai_engine/requirements.txt`.
- Backend monolithique modulaire FastAPI, Pydantic, SQLAlchemy et SQLite ; OpenAPI/Swagger à `/docs`.
- Médias et rapports stockés localement dans `storage/` avec noms UUID et limites de taille.
- Frontend React/TypeScript/Vite en français ; les indicateurs proviennent des données API/SQLite, sans données de démonstration préchargées.
- Services de gravité heuristique, comparaison conservative, catalogue de prix fictif, VLM offline par défaut et génération PDF/JSON/CSV.
- Diagrammes noir et blanc : [docs/architecture.puml](docs/architecture.puml) et [docs/class_diagram.puml](docs/class_diagram.puml).

## Prérequis observés et installation Windows

Environnement testé dans ce workspace : Python **3.13.14**, Node **v26.1.0**, npm **11.13.0**. Les dépendances API/UI sont isolées ; PyTorch/Ultralytics ne sont pas installés localement pour éviter une installation lourde avant confirmation des données.

Depuis PowerShell, à la racine du dépôt :

```powershell
python --version
node --version
npm --version
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt

Copy-Item .env.example .env
```

Les dépendances backend ont été installées/testées dans le venv local du workspace. Pour un nouvel environnement, la commande ci-dessus reproduit cette installation. Le fichier `.env` est ignoré par Git ; ne mettez jamais de secrets dans le dépôt.

## Audit et préparation des données

Arborescence attendue pour les données brutes :

```text
datasets/raw/<nom_dataset>/
	data.yaml
	images/train|val/...
	labels/train|val/...
```

Chaque label est un fichier `.txt` YOLO avec le même nom de base que l’image. Les coordonnées de segmentation sont `class_id x1 y1 x2 y2 ...`, normalisées dans `[0,1]`. Le script prend aussi en charge des bbox YOLO à cinq champs pour les détecter correctement, mais ne les convertit pas en masques.

```powershell
.\.venv\Scripts\python.exe ai_engine\scripts\audit_dataset.py
.\.venv\Scripts\python.exe -m pytest ai_engine\tests -q
.\.venv\Scripts\python.exe ai_engine\scripts\prepare_dataset.py --output-root datasets\processed\car_damage_yolo_seg_ready_run2
```

La préparation vérifie les paires, les classes et les annotations avant toute copie. Elle ne modifie pas `datasets/raw/`, conserve les labels, écrit un YAML local corrigé et produit `split_manifest.csv`. Seed par défaut 42, ratios 70/20/10. Le dossier de sortie doit être nouveau ou vide. Si un identifiant de groupe réel est contenu dans les noms/chemins, spécifier `--group-regex "vehicle_[A-Za-z0-9]+"`; aucune identité de groupe n’est devinée.

## Entraînement et évaluation

Profil de vérification légère : YOLOv8n-seg, 416 px, batch 2, CPU, workers 0, 20 époques. C’est une configuration initiale, pas une garantie de durée ou de qualité sur ce dataset.

Le script lit le format des labels train : polygones → `yolov8n-seg.pt`, bbox uniquement → `yolov8n.pt`. Les formats mixtes ou une tâche demandée incompatible sont refusés.

L’installation de PyTorch/Ultralytics et l’entraînement ne sont pas lancés automatiquement. Après validation de la provenance et de la pertinence des données, l’installation optionnelle (plusieurs centaines de Mo à plusieurs Go selon les wheels PyTorch) est :

```powershell
.\.venv\Scripts\python.exe -m pip install -r ai_engine\requirements.txt
.\.venv\Scripts\python.exe ai_engine\scripts\train.py --data datasets\processed\car_damage_yolo_seg_ready_run2\data.yaml --epochs 5 --imgsz 416 --batch 1 --device cpu --workers 0
```

Ce démarrage entraîne effectivement le modèle et peut être coûteux en CPU. Ne l’exécuter qu’après confirmation explicite de la qualité/provenance des données. Les poids/courbes/paramètres sont enregistrés sous `ai_engine/runs/`.

Notebook Colab préparé : [ai_engine/notebooks/AutoInspect_AI_Colab_Training.ipynb](ai_engine/notebooks/AutoInspect_AI_Colab_Training.ipynb). Il attend un ZIP du dataset préparé, contrôle les classes et splits, et garde `TRAIN_CONFIRMED = False` et `CONFIRMED_DATASET_IS_REPRESENTATIVE = False` jusqu’à modification manuelle. L’évaluation utilise exclusivement `split=test` et exporte les métriques mesurées.

```powershell
.\.venv\Scripts\python.exe ai_engine\scripts\evaluate.py --weights models\best.pt --data datasets\processed\car_damage_yolo_seg_ready_run2\data.yaml
.\.venv\Scripts\python.exe ai_engine\scripts\predict.py .\photo.jpg --weights models\best.pt --confidence 0.25 --iou 0.45
```

Aucune métrique d’entraînement ou de test n’est disponible tant qu’un entraînement et une évaluation réels n’ont pas été lancés sur des données pertinentes. `ultralytics` n’était pas installé dans l’environnement contrôlé.

## Démarrer l’API et le frontend

Installer les dépendances frontend, puis utiliser deux terminaux PowerShell depuis la racine :

```powershell
Push-Location frontend
npm install
npm run dev
```

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --app-dir backend
```

UI : http://127.0.0.1:5173 · API Swagger : http://127.0.0.1:8000/docs · santé : http://127.0.0.1:8000/api/health.

### Schéma SQLite et migrations

Au démarrage, l’API applique `alembic upgrade head`. Une base de développement antérieure complète est adoptée à la révision initiale après vérification des tables/colonnes ; un schéma partiel provoque une erreur explicite au lieu d’être marqué à tort comme migré. Pour exécuter/consulter les migrations manuellement :

```powershell
Push-Location backend
..\.venv\Scripts\python.exe -m alembic upgrade head
..\.venv\Scripts\python.exe -m alembic current
Pop-Location
```

Workflow : créer/sélectionner un véhicule, créer un check-in/out, importer image ou MP4. Si le modèle est absent, le média est conservé avec `model_unavailable`, sans dommage simulé. Les médias image analysés par un modèle prêt exposent l’original et l’annotation ; l’expert peut corriger catégorie/gravité.

### Docker (optionnel)

Après avoir créé `.env` comme indiqué ci-dessus :

```powershell
docker compose config
docker compose up --build
docker compose down
```

L’API est publiée sur le port 8000 et l’UI sur 5173. Les médias sont dans `storage/` et le dossier `models/` est monté en lecture seule. Le dataset brut n’est pas monté dans les conteneurs.

## API principale

- `GET /api/health`, `GET /api/dashboard`
- `POST /api/vehicles`, `GET /api/vehicles`, `GET /api/vehicles/{id}`
- `POST /api/inspections`, `GET /api/inspections`, `GET /api/inspections/{id}`
- `POST /api/analysis/image`, `POST /api/analysis/video`, `GET /api/analysis/{id}`
- `PATCH /api/damages/{id}`, `POST /api/inspections/compare`, `POST /api/estimates`
- `POST /api/inspections/{id}/summary`, `POST /api/reports/generate`, `GET /api/reports/{id}`
- `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me`, `POST /api/auth/logout`

Les fichiers sont limités par `MAX_UPLOAD_MB` (défaut 20 Mo) et validés par signature/image décodable. Le traitement vidéo local est asynchrone au niveau du processus et utilise une association heuristique classe+IoU entre frames voisines. Une sortie du champ, une occultation ou un changement d’angle peut créer/perdre une piste.

## Gravité, comparaison et prix

La gravité s’appuie sur la surface normalisée du polygone lorsque disponible : seuils de surface documentés dans `backend/app/services/severity.py`; la gravité critique requiert une correction explicite d’expert. La confiance du modèle demeure séparée. Aucune profondeur, taille en centimètres ou réparation cachée n’est inférée.

La comparaison ne compare pas les coordonnées entre photos par défaut. La géométrie exige vues comparables, alignement et confirmation humaine ; autrement la correspondance est incertaine. Un dommage potentiellement nouveau/aggravé n’est jamais une preuve de responsabilité.

Le catalogue [config/repair_prices.json](config/repair_prices.json) déclare explicitement des montants **fictifs** de démonstration en MAD. Aucun taux de conversion n’est supposé : ajouter le multiplicateur dans `currency_multipliers` avant d’utiliser une autre devise. Les opérations d’une même pièce confirmée sont dédoublonnées.

## VLM, confidentialité et sécurité

Le service VLM est offline/déterministe par défaut. Pour une analyse textuelle externe, configurer `VLM_PROVIDER`, `VLM_BASE_URL`, `VLM_MODEL`, `VLM_API_KEY` dans `.env` et envoyer `allow_external_transfer=true` explicitement. Pour joindre une image, `POST /api/inspections/{id}/summary` exige aussi une image annotée issue d’une inférence réelle, `redaction_confirmed=true`, des rectangles normalisés fournis et vérifiés par l’utilisateur, et `VLM_ALLOW_EXTERNAL_IMAGES=true`. Le backend floute ces régions dans une copie temporaire sans métadonnées puis la supprime après l’appel. Il ne détecte pas automatiquement les visages ni les plaques : le réviseur doit localiser toutes les zones sensibles ; si cette vérification n’est pas possible, ne pas autoriser le transfert d’image.

Exemple de corps JSON à transmettre à cette route après avoir vérifié chaque rectangle (coordonnées et tailles normalisées dans `[0,1]`) :

```json
{
	"allow_external_transfer": true,
	"media_id": 12,
	"redaction_confirmed": true,
	"redaction_regions": [
		{"kind": "license_plate", "x": 0.62, "y": 0.72, "width": 0.24, "height": 0.10},
		{"kind": "face", "x": 0.12, "y": 0.08, "width": 0.15, "height": 0.20}
	]
}
```

L’API MVP peut être configurée en mode local ouvert ou avec une clé API opérateur partagée. Elle reste sans authentification utilisateur, rôles, SSO, identités individuelles ni OAuth/OIDC. Avant toute production, remplacer cette clé par une authentification forte, définir RBAC, TLS, rétention, sauvegardes et journalisation des accès.

## Contrôle d’accès MVP

Pour la démonstration locale, laisser `API_AUTH_MODE=disabled`. Pour une exposition réseau ou un déploiement, définir `API_AUTH_MODE=required` et une clé longue dans `API_KEY`. Les routes `/api/*` exigent alors `Authorization: Bearer <clé>`.

```powershell
[Environment]::SetEnvironmentVariable('API_AUTH_MODE','required','Process')
[Environment]::SetEnvironmentVariable('API_KEY','<clé-générée-longue-et-aléatoire>','Process')
```

Le frontend offre le bouton **Accès** pour saisir la clé uniquement dans la session de l’onglet. Cette API-key partagée est une barrière minimale de démonstration, pas une authentification utilisateur/RBAC. Avant production, remplacer par OpenID/SSO, rôles, rotation des secrets, TLS et journalisation des accès.

## Tests et qualité

```powershell
.\.venv\Scripts\python.exe -m pytest backend\tests ai_engine\tests -q
Push-Location frontend
npm test
npm run build
Pop-Location
```

Les tests backend couvrent les parsers, les splits groupés, la gravité, les tarifs/dédoublonnages, la comparaison conservative, les endpoints, les fichiers invalides, le modèle absent, le mode hors ligne et un vrai PDF. Les tests frontend vérifient l’état vide réel, l’avertissement poids absents, la navigation vers nouvelle inspection/historique et l’affichage d’erreur API. L’entraînement n’est pas inclus dans les tests automatisés.

## Conservation locale des fichiers

La purge est volontaire : vérifier les fichiers concernés puis supprimer les médias, annotations et rapports expirés selon les variables de conservation.

```powershell
\.venv\Scripts\python.exe backend\scripts\purge_storage.py --dry-run
\.venv\Scripts\python.exe backend\scripts\purge_storage.py
```

## Limitations et prochaine étape

Le frontend/API fonctionnent sans modèle, mais l’analyse IA réelle est bloquée par l’absence de poids et par le doute sur le caractère automobile des exemples audités. Le notebook Colab et les scripts train/evaluate/predict sont prêts ; aucun poids ni résultat de performance n’a été généré. Confirmer d’abord la provenance du dataset et fournir des images de véhicules réels annotées si le sujet exige une validation métier. Ensuite lancer manuellement une petite expérience GPU/CPU et évaluer sur un test indépendant.

Les évolutions restantes incluent le RBAC/OIDC complet, un détecteur automatique de plaques/visages validé (le masquage disponible est manuel), l’alignement d’images, les exports visuels détaillés et le durcissement production.

## Comptes utilisateurs

Au premier lancement, l’interface affiche une page inscription/connexion. L’inscription crée un compte agent local avec mot de passe dérivé par PBKDF2. Après cinq tentatives échouées, le compte est verrouillé pendant 15 minutes. Une connexion ouvre une session révocable enregistrée dans SQLite et expire après 24 heures. `POST /api/auth/password` permet le changement de mot de passe avec révocation de toutes les sessions; `POST /api/auth/logout-all` déconnecte tous les appareils du compte.
