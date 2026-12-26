# Rapport d’audit du dataset AutoInspect AI

> Généré automatiquement. Les données sous `datasets/raw/` n’ont pas été modifiées.

## Résumé

- Racine auditée : `datasets/raw/car_damage_yolo_seg_ready`
- Chemin `path` déclaré dans le YAML source : `/content/car_damage_data/yolo_seg_dataset` (le YAML préparé remplace ce chemin par le dossier local de sortie)
- Images trouvées : **120** (120 lisibles, 0 corrompues/illisibles)
- Annotations texte : **120**
- Images sans label correspondant : **0**
- Labels sans image correspondante : **0**
- Type d’annotation observé : **YOLO segmentation par polygones**
- Objets annotés : **238**
- Images avec plusieurs objets : **79**
- Images avec label vide : **0**
- Répartition de dossiers source : {'train': 96, 'val': 24}

## Images

- Extensions : {'.jpg': 120}
- Dimensions : {'640x640': 120}
- Images corrompues : aucune détectée
- Doublons binaires SHA-256 : aucun détecté

Le contrôle de doublons porte sur les fichiers strictement identiques. Il ne détecte pas les images visuellement similaires ré-encodées.

## Format et classes

Les lignes non vides contiennent **[25] champs** (identifiant de classe suivi de coordonnées normalisées). Le comptage des champs est {25: 238}. Des lignes avec 5 champs correspondent à `classe cx cy largeur hauteur` ; des lignes plus longues avec un nombre pair de coordonnées après la classe correspondent à des sommets de polygone.

| ID | Classe déclarée dans data.yaml | Instances valides |
|---:|---|---:|
| 0 | scratch | 69 |
| 1 | dent | 52 |
| 2 | crack_glass | 59 |
| 3 | lamp_broken | 58 |

Formats parsés : {'yolo_segmentation_polygon': 238}. Les champs de coordonnées ont été testés comme finis et dans `[0, 1]`; les bbox sont aussi vérifiées pour taille positive et limites image, les polygones pour au moins trois sommets distincts.

## Anomalies et correspondances

- Labels manquants : aucun
- Labels orphelins : aucun
- Lignes vides dans les fichiers label : 0
- Fichiers label vides (images négatives possibles) : aucun
- Annotations invalides : aucune

## Visualisations

Les exemples rendus sont enregistrés dans `datasets/processed/audit/visualizations`. Ils superposent les polygones présents dans les annotations ; les rectangles n’apparaissent que si des bbox sont réellement présentes.

## Décision technique

Les polygones fournissent une supervision de segmentation d’instances ; YOLOv8-seg peut être entraîné après validation de la provenance et de la qualité sémantique des labels.

Le mapping source conserve les quatre classes telles que déclarées. `crack_glass` et `lamp_broken` ne sont pas renommées en classes métier différentes sans preuve dans le dataset.

Les noms observés n’identifient pas de groupe véhicule/session fiable. Un split aléatoire reproductible ne peut donc pas garantir l’absence de fuite entre véhicules ; fournir une métadonnée de groupe si elle existe.
