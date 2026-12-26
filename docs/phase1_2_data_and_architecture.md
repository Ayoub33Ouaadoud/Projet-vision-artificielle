# Phases 1–2 — Diagnostic des données et architecture retenue

## Diagnostic réellement exécuté

L’audit a été exécuté sur `datasets/raw/car_damage_yolo_seg_ready` avec le script `ai_engine/scripts/audit_dataset.py`.

| Contrôle | Résultat observé |
|---|---:|
| Images JPG | 120 |
| Dimensions | 120 images en 640 × 640 |
| Images lisibles | 120 / 120 |
| Fichiers label TXT | 120 |
| Paires image/label | 120 / 120, mêmes noms de base et partition |
| Fichiers sans annotation / orphelins | 0 / 0 |
| Annotations vides | 0 |
| Lignes non vides valides | 238 |
| Images annotées avec plusieurs instances | 79 |
| Doublons binaires SHA-256 | aucun trouvé |
| Lignes invalides | 0 |
| Source `train` / `val` | 96 / 24 images |

Toutes les lignes observées comportent 25 champs : un identifiant de classe et 24 coordonnées, soit 12 sommets polygonaux. Les coordonnées sont normalisées dans `[0, 1]`. Le format est donc **YOLO segmentation par polygones**, pas YOLO detection bbox. Aucune conversion bbox→masque n’a été faite.

Le `path` déclaré dans le YAML brut pointe vers `/content/car_damage_data/yolo_seg_dataset`, un emplacement Colab non portable sur ce Windows. Le script de préparation écrit un nouveau `data.yaml` dont `path` pointe vers la copie locale, sans réécrire le fichier source.

Mapping réel du fichier `data.yaml` :

| ID | Nom source | Instances |
|---:|---|---:|
| 0 | `scratch` | 69 |
| 1 | `dent` | 52 |
| 2 | `crack_glass` | 59 |
| 3 | `lamp_broken` | 58 |

Les catégories métier ne sont pas substituées arbitrairement : `lamp_broken` n’est pas renommé en une autre classe, et la sémantique exacte de `crack_glass` doit être confirmée par la provenance. Le modèle éventuel devra conserver ces quatre classes telles quelles. Le dataset ne contient pas de catégorie `crack` générique distincte.

### Réserve de validité métier

L’inspection visuelle des exemples annotés exportés montre des fonds abstraits en dégradé et des formes isolées, sans contexte automobile reconnaissable dans les exemples consultés. Les noms `syn_train_*` / `syn_val_*` suggèrent aussi des données synthétiques, sans en constituer une preuve de provenance. En conséquence, **la validité technique des polygones est bonne, mais la représentativité pour des dommages de véhicules réels n’est pas établie**. Aucun entraînement ni aucune métrique de performance métier ne doit être présenté avant vérification de la source et ajout/validation d’images réelles représentatives.

Un split train/validation/test par image ne peut pas garantir l’indépendance véhicule/session : aucun identifiant de véhicule, vidéo ou session n’est livré. Le script permet de fournir une expression régulière de groupe (`--group-regex`) si une telle information est encodée dans les chemins ou noms.

## Artefacts phase 1–2

- Rapport détaillé : `docs/dataset_audit.md` et `docs/dataset_audit.json`.
- Visualisations des polygones : `datasets/processed/audit/visualizations/`.
- Parseur/validateur YOLO : `ai_engine/scripts/dataset_utils.py`.
- Audit reproductible : `ai_engine/scripts/audit_dataset.py`.
- Split non destructif : `ai_engine/scripts/prepare_dataset.py`.
- Tests du parseur : `ai_engine/tests/test_dataset_utils.py`.
- Le fichier `data.yaml` source n’est pas réécrit ; la préparation génère un YAML avec chemin local portable pour l’entraînement.

## Architecture retenue

MVP en application modulaire unique, sans microservices :

1. **Moteur IA hors ligne** — PyTorch/Ultralytics YOLOv8-seg quand la provenance et la qualité métier sont validées ; scripts séparés d’audit, préparation, entraînement, évaluation et prédiction. Les poids restent des artefacts locaux et ne sont jamais simulés.
2. **Backend** — FastAPI, Pydantic, SQLAlchemy et SQLite en local. Le backend charge les poids une fois au démarrage ; si le chemin des poids est absent, l’API expose un état explicite « modèle indisponible » au lieu de renvoyer de faux résultats.
3. **Stockage local** — fichiers d’inspection sous `storage/`, base SQLite ; chemins générés côté serveur, limites de taille et validation des types MIME/extensions.
4. **Frontend** — React/TypeScript/Vite en français, consommant l’API REST documentée.
5. **Services métier** — comparaison prudente des inspections, gravité basée sur règles, tarif catalogue clairement fictif, génération PDF/JSON/CSV et VLM désactivable avec consentement explicite avant tout transfert externe.
6. **Entraînement** — configuration de faible charge CPU pour valider le pipeline ; Colab GPU pour les expériences d’apprentissage. Aucun entraînement long ne sera lancé sans confirmation.

Le découpage de réalisation restant est : (3–4) pipeline et évaluation seulement après validation de données représentatives ; (5) backend/base de données ; (6) frontend ; (7) comparaison et vidéo ; (8) tarif, VLM et rapports ; (9) intégration, tests, documentation et scénario de démonstration.

## Commandes PowerShell — audit et préparation

Depuis la racine du dépôt, avec Python 3.10+ et les dépendances `Pillow` et `PyYAML` présentes :

```powershell
python ai_engine/scripts/audit_dataset.py
python -m pytest ai_engine/tests -q
python ai_engine/scripts/prepare_dataset.py
```

Par défaut, la préparation produit `datasets/processed/car_damage_yolo_seg_ready/`, un `data.yaml` adapté à l’emplacement local et un `split_manifest.csv`. La répartition par défaut est 70/20/10, seed 42. Le script refuse les anomalies et un dossier de destination non vide ; il ne modifie jamais `datasets/raw/`.

Pour regrouper les fichiers par un identifiant encodé dans le chemin, par exemple un préfixe commun :

```powershell
python ai_engine/scripts/prepare_dataset.py --group-regex "vehicle_[A-Za-z0-9]+"
```

L’expression doit correspondre aux noms/chemins réels ; sinon le split est refusé. Des groupes absents des fichiers source ne peuvent pas être devinés.

## Blocages à lever avant apprentissage utile

- Confirmer la provenance/licence et la signification des quatre catégories.
- Fournir ou annoter des photos de véhicules réels si le cas d’usage réel est attendu.
- Vérifier l’absence de doublons visuels et de fuite de véhicule/session avec métadonnées de groupes ; l’audit actuel ne prouve que l’absence de doublons binaires.
- Installer ensuite une version d’Ultralytics et de PyTorch compatible avec l’interpréteur/OS retenu. Dans l’environnement observé, Python est 3.13.14, PyTorch est détectable, mais `ultralytics` n’est pas installé ; aucune dépendance n’a été installée dans cette phase.