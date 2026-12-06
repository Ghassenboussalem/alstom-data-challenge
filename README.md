# RailGuard

Analyse des vibrations et des chocs du métro pour le Data Challenge Alstom / IA Pau 2026. Le projet identifie des secteurs à inspecter à partir des accéléromètres et mesure ce qu’apporte un jumeau numérique pour estimer le niveau vibratoire attendu.

Le tracé reconstruit couvre **12,14 km**, découpés en **607 tronçons complets de 20 m**. Sur les passages et tronçons inédits de la rame 1, le modèle ramène l’erreur absolue moyenne de **0,0578 g à 0,0386 g**. Le gain est plus faible lors du transfert vers la rame 2, où l’erreur passe de **0,0544 g à 0,0529 g** sur les observations comparables.

- [Note de synthèse](docs/Note_de_synthese_RailGuard.pdf)
- [Démonstration hors connexion](docs/Demonstration_RailGuard.html) · ouvrir le fichier dans un navigateur après téléchargement ou clonage
- [Bilan statistique](docs/bilan_statistique.csv) et [métriques de validation et de test](docs/metriques_validation_test.csv)

## Installation

Depuis la racine du dépôt, utilisez **Python 3.11** et installez les dépendances.

```bash
python -m venv .venv
```

Activation sous PowerShell :

```powershell
.\.venv\Scripts\Activate.ps1
```

Activation sous macOS ou Linux :

```bash
source .venv/bin/activate
```

```bash
python -m pip install -r requirements.txt
```

## Reproduire l’analyse

Récupérez séparément les deux lots du challenge. Le vendredi utilise les trois CSV extraits. Pour le samedi, extrayez le ZIP englobant pour disposer des quatre ZIP individuels. Le notebook accepte aussi leurs CSV extraits. Placez les données dans des dossiers locaux, par exemple `data/vendredi` et `data/samedi`, puis renseignez les chemins dans le terminal qui lance Jupyter.

Sous PowerShell :

```powershell
$env:RAILGUARD_DATA_DIR = (Resolve-Path .\data\vendredi).Path
$env:RAILGUARD_SATURDAY_DIR = (Resolve-Path .\data\samedi).Path
python -m notebook
```

Sous macOS ou Linux :

```bash
export RAILGUARD_DATA_DIR="$PWD/data/vendredi"
export RAILGUARD_SATURDAY_DIR="$PWD/data/samedi"
python -m notebook
```

Exécutez les notebooks depuis la racine du dépôt, dans cet ordre :

| Étape | Notebook | Résultat généré |
|---|---|---|
| 1 | [Qualité et préparation](01_Qualite_et_preparation.ipynb) | `donnees_preparees_vendredi_samedi/` |
| 2 | [Tracé commun et couverture](02_Trace_commun_et_couverture.ipynb) | `resultats_etape02/` |
| 3 | [Analyse statistique](03_Analyse_statistique_vibrations_et_chocs.ipynb) | `resultats_etape03/` |
| 4 | [Jumeau numérique et validation](04_Jumeau_numerique_et_validation.ipynb) | `resultats_etape04/` |

Les scripts de [code_source](code_source/) reprennent les cellules Python des notebooks. Pour une exécution sans interface graphique, définissez `MPLBACKEND=Agg` dans le terminal et lancez-les dans le même ordre avec `python code_source/<fichier>.py`, depuis la racine.

## Modèles entraînés

| Fichier | Utilisation |
|---|---|
| [jumeau_samedi.joblib](models/jumeau_samedi.joblib) | Prédiction du Vrms pour les tests internes à la rame 1 |
| [jumeau_transfert.joblib](models/jumeau_transfert.joblib) | Modèle entraîné sur le samedi et évalué sur la rame 2 le vendredi |

Chaque modèle inclut les variables d’entrée, la référence médiane et les seuils calibrés. Le fichier `requirements.txt` fixe les versions de l’environnement utilisé pour entraîner et recharger les modèles.

Les notebooks sont versionnés avec leurs cellules de calcul. Leurs sorties, les données préparées et les résultats détaillés sont à régénérer localement. Le résumé, la démonstration et les tableaux agrégés sont consultables sans exécuter les notebooks. Le partage des données du challenge suit les règles fournies par les organisateurs.
