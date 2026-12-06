# Data Challenge IA PAU 2026 · ALSTOM
## Vibrations des moteurs du métro de Pau : où la voie abîme-t-elle les moteurs ?

> Du signal brut des accéléromètres à une **liste de 10 sites à inspecter**, chaque étape étant justifiée et chaque chiffre validé sur des données jamais vues.

---

## 🔐 Démo en ligne (pour le jury)

| | |
|---|---|
| **Lien** | **https://ghassenboussalem.github.io/metro-pau-vibrations-demo/** |
| **Mot de passe** | **`metro-gare-rail-5406`** |

Ce que contient la démo :

1. **Carte et simulation** : la carte détaillée de la ligne, avec les onglets Synthèse (top 10), Statistique, Jumeau IA et Agents. Cliquer sur un site, une zone, un tronçon ou un arrêt ouvre sa fiche, construite à partir de ses propres mesures.
2. **▶ Mode simulation** (bouton en haut, ou touche **S**) : rejeu des mesures réelles des essais, à ×10 par défaut. On y voit :
   - la rame sur la ligne, en 2D ou sur la voie en 3D ;
   - le kilométrage et la vitesse ;
   - les accéléromètres, le « pouls de la voie » ;
   - chaque décision des agents. La carte **« Pourquoi cette décision ? »** affiche ce que le coordinateur a vu, la règle appliquée, vérifiée ✓/✗ avec les chiffres de la zone, et le bilan final.
   - **Échap** revient à la carte.
3. **Note de synthèse** (touche **N**).

Le bouton **Je suis : Expert métier / Expert IA** (touches **M** et **I**) adapte toutes les vues à chaque public.

> Le rejeu est une **simulation** : ce sont les mesures des essais, pas du temps réel. La page est **chiffrée en AES-256** parce qu'elle contient des données issues des mesures confidentielles : sans le mot de passe, le fichier publié est illisible. Le déchiffrement se fait dans le navigateur, et rien n'est envoyé. Une connexion internet est nécessaire pour les fonds de carte.

---

## Sommaire

1. [Les résultats en bref](#1-les-résultats-en-bref)
2. [Les livrables demandés](#2-les-livrables-demandés-règlement-section-6)
3. [La démarche](#3-la-démarche)
4. [Lancer le projet](#4-lancer-le-projet)
5. [Régénérer les pages](#5-régénérer-les-pages)
6. [Structure du dépôt](#6-structure-du-dépôt)
7. [Choix méthodologiques](#7-choix-méthodologiques)
8. [Données et confidentialité](#8-données-et-confidentialité)

---

## 1. Les résultats en bref

| Question | Réponse |
|---|---|
| **Où intervenir ?** | **Top 10 des sites** : 6 à inspecter, 4 à surveiller. Ils sont tirés de 238 tronçons signalés par les 4 méthodes et regroupés en 40 sites candidats, puis classés sur 4 critères à poids égaux (sévérité, anomalie pour la vitesse, répétition, confirmation par les 2 bogies). |
| **Les vibrations viennent-elles de la voie ?** | Oui pour les sites 1 à 4 : les deux bogies, à 11 m l'un de l'autre, ressentent les mêmes chocs au même endroit. |
| **L'IA apporte-t-elle quelque chose ?** | Oui. Le jumeau numérique retire l'effet de la vitesse : 159 tronçons « forts » ne sont que rapides, et 14 anomalies étaient masquées dans les valeurs brutes. Son classement se reproduit **18 fois sur 20** d'une moitié des passages à l'autre, contre 10 sur 20 pour le Vrms brut. |
| **Détection (F1)** | Contre la pseudo-vérité des chocs mesurés : rappel 98,6 %, 1,6 % de fausses alertes, F1 = 0,48 par fenêtre à z ≥ 2,5 (précision basse car les chocs sont rares, d'où la confirmation par 2 bogies et plusieurs passages). Voir `outputs/performance_detection.csv`. |
| **Le modèle est-il fiable ?** | Sur des passages jamais vus, R² = 0,88, contre 0,45 pour la loi de la vitesse. Sur les portions de 1,2 km retirées une à une, il bat la référence **10 fois sur 10**. |
| **Embarquable ?** | Un agent par capteur et un coordinateur : 2 071 alertes → 840 évènements → 9 zones de priorité 1. Si un capteur dérive, la quarantaine fait passer les fausses zones P1 de 7 à 0. |
| **Sobriété** | Le modèle retenu pèse 402 ko et apprend en 1,7 s ; une forêt aléatoire de même précision pèse 136 Mo (`outputs/alternatives_modeles.csv`). Arbre de conséquences, effets rebonds, impacts sociaux : section 12 du notebook. |
| **Après le challenge** | Vérité terrain sur les sites « Inspecter », pilote sur 1 ou 2 rames, recalibration par capteur, suivi de la dérive, réentraînement (section 13 du notebook, note § 9). |
| **Limites** | Le transfert à l'autre rame demande une calibration par capteur (R² ≈ 0 tel quel, 0,64 après calibration). Elles sont toutes listées dans la note et dans le notebook (section 13). |

---

## 2. Les livrables demandés (règlement, section 6)

| Demandé | Où le trouver |
|---|---|
| Notebook Jupyter exécutable, avec mode d'emploi | [`DataChallenge_Alstom_Vibrations.ipynb`](DataChallenge_Alstom_Vibrations.ipynb), mode d'emploi en section 0, exécuté sur tout le dataset. **Version 2** : [`DataChallenge_Alstom_Vibrations_v2.ipynb`](DataChallenge_Alstom_Vibrations_v2.ipynb), avec figures lisibles, F1, alternatives, arbre de conséquences, impacts sociaux, suite du projet et utilisation de l'IA. Lecture guidée : [`EXPLICATION_NOTEBOOK.md`](EXPLICATION_NOTEBOOK.md) |
| Code source et dépendances | [`alstom_vib.py`](alstom_vib.py) (le pipeline), `build_*.py`, `templates/`, [`requirements.txt`](requirements.txt) |
| Modèles entraînés, artefacts de reproduction | [`modeles/`](modeles/) : le jumeau retenu et les 4 autres modèles comparés ; `outputs/parametres.json` (seuils, réglages) |
| Visualisation interactive des zones vibratoires et des chocs | La **[démo en ligne](#-démo-en-ligne-pour-le-jury)**. En local : `outputs/carte_et_simulation.html`, `outputs/tableau_de_bord.html` et `outputs/carte_technique.html` (toutes les couches) |
| Note de synthèse (cible, variables, résultats, limites, recommandations) | [`NOTE_DE_SYNTHESE.md`](NOTE_DE_SYNTHESE.md) |
| Métriques (MAE, RMSE, R², réel contre prédit, erreurs, validation et test séparés) | Notebook, section 7, et `outputs/metriques_modeles.csv` |

---

## 3. La démarche

```
DataLoggers (7 capteurs moteur, 24,2 M mesures à 200 Hz)
   │  nettoyage : temps reconstruit, GPS corrigé par l'accéléromètre, consensus entre boîtiers
   ▼
Ligne coupée en 590 tronçons de 20 m  →  63 910 fenêtres (capteur × passage × tronçon)
   │
   ├─► Étude statistique : Vrms, a_peak, chocs (forts ET impulsifs), récurrence
   ├─► Jumeau numérique : vibration NORMALE attendue pour la vitesse → écart z
   ├─► Système multi-agent : un agent par capteur + un coordinateur qui recoupe
   ▼
Comparaison des méthodes  →  Top 10 des sites, avec preuves  →  Carte, simulation, note
```

| Section du notebook | Contenu |
|---|---|
| 0 – 1 | Mode d'emploi, configuration |
| 2 – 3 | Chargement ; qualité et nettoyage (« on ne fait pas confiance aux données brutes ») |
| 4 – 5 | Analyse exploratoire ; construction de la cible (filtrage, tronçons, Vrms, a_peak) |
| 6 | Étude statistique : chocs, récurrence, robustesse |
| 7 – 8 | Jumeau numérique (5 modèles, validation spatiale, SHAP) ; détection d'anomalies, calibration, test-retest |
| 9 | Statistique contre jumeau, tronçon par tronçon |
| 10 | Système multi-agent embarqué, test de panne |
| 11 | **Top 10 des sites à inspecter** : classement, décision, preuves, stabilité |
| 12 | Coût de calcul et impact environnemental (CodeCarbon) |
| 13 – 14 | Conclusions, limites ; livrables |
| Annexes A – E | Chocs (kurtosis, 2ᵉ accéléromètre), signature de la voie, redondance des indicateurs, versions du score, pistes pour améliorer le jumeau |

---

## 4. Lancer le projet

`alstom_vib.py` est la boîte à outils du projet. Le notebook l'importe (`import alstom_vib as av`) pour rester lisible, et il doit se trouver dans le même dossier.

### En local

```bash
pip install -r requirements.txt
mkdir -p data
# copier dans data/ les archives telles que reçues (ex. "Dataset Vendredi.zip") ; les zips imbriqués sont acceptés
jupyter notebook DataChallenge_Alstom_Vibrations.ipynb   # puis « Run All »
```

### Sur Google Colab

1. Copier le dossier du projet (ce dépôt, plus `data/` avec les archives reçues) dans Google Drive, par exemple `MyDrive/alstom-data-challenge`.
2. Ouvrir le notebook dans Colab (clic droit dans Drive > Ouvrir avec > Google Colaboratory).
3. Si besoin, corriger `PROJECT_DIR` dans la cellule de la section 0, puis lancer *Exécution > Tout exécuter*. La cellule monte Drive et installe les dépendances.

### Bon à savoir

* **Durée** : quelques minutes pour les sections 1 à 14 (mesurée en section 12), et quelques minutes de plus pour les annexes.
* **Versions testées** :
  * Python 3.13 avec pandas 3.0, numpy 2.5 et scikit-learn 1.9 ;
  * Python 3.13 avec pandas 2.3, numpy 1.26 et scikit-learn 1.5 ;
  * Python 3.10 avec pandas 2.3, numpy 2.2, scikit-learn 1.7 et folium 0.20.
* **Windows** : si `jupyter` n'est pas reconnu, lancer `python -m jupyter notebook`.
* **Énergie** : la section 12 utilise CodeCarbon hors ligne. Sans lui, le notebook tourne quand même et ne mesure que la durée.
* **Second dataset** : déposer l'archive dans `data/` et relancer *Run All*. Tous les CSV sont traités ensemble ; la ligne de référence, les seuils et les modèles sont recalculés. Avec plusieurs journées, le test temporel devient « dernière journée ».
* **Données sur un autre disque** (le samedi pèse environ 5 Go décompressé) : définir `ALSTOM_DATA_DIR` vers le dossier des archives (par exemple `D:\alstom_data`) avant de lancer Jupyter. Sans cette variable, le notebook lit `data/`.
* **Textes générés** : les chiffres des sections générées et de la note se mettent à jour automatiquement. Les commentaires rédigés à la main dans les cellules de texte ont été écrits sur le dataset du vendredi.

---

## 5. Régénérer les pages

Tout est produit **à partir de `outputs/`**, sans chiffres recopiés à la main. La dernière cellule du notebook lance les deux premiers scripts.

| Commande | Produit |
|---|---|
| `python build_note.py` | `NOTE_DE_SYNTHESE.md` (et une version HTML illustrée, locale) |
| `python build_dashboard.py` | `outputs/tableau_de_bord.html` : carte détaillée, tableau de bord et note, en 3 onglets |
| `python build_carte_simulation.py` | `outputs/carte_et_simulation.html` : la carte, avec le mode simulation expliqué, et la note |
| `DEMO_PASSWORD=… python build_demo_locked.py` | `outputs/demo_en_ligne/index.html` : la version chiffrée, publiée comme démo en ligne |

**Mettre à jour la démo en ligne** :
1. Régénérer `outputs/demo_en_ligne/index.html` avec le même mot de passe.
2. Copier `index.html` dans le dépôt public [`metro-pau-vibrations-demo`](https://github.com/Ghassenboussalem/metro-pau-vibrations-demo), qui ne contient que cette page chiffrée.
3. Pousser.

---

## 6. Structure du dépôt

```
├── DataChallenge_Alstom_Vibrations.ipynb   notebook principal, exécutable de bout en bout
├── EXPLICATION_NOTEBOOK.md                 le notebook expliqué section par section
├── alstom_vib.py                           toutes les fonctions du pipeline
├── NOTE_DE_SYNTHESE.md                     note de synthèse (lisible sur GitHub)
├── build_note.py, build_dashboard.py       génération de la note et du tableau de bord
├── build_carte_simulation.py               carte + mode simulation
├── build_demo_locked.py                    version chiffrée pour la démo en ligne
├── templates/                              gabarits HTML/CSS/JS (carte, tableau de bord)
├── modeles/                                jumeau numérique retenu + 4 modèles comparés
├── outputs/                                résultats (CSV, JSON, figures, pages HTML)
└── requirements.txt
```

### Les principaux résultats dans `outputs/`

| Fichier | Contenu |
|---|---|
| `top10_sites.csv`, `figures/14_top10_sites.png` | **Top 10 des sites** : problème, preuves, confiance, action, décision ; profil de la ligne |
| `explication_shap_sites.csv`, `figures/09b_shap.png`, `figures/15_shap_sites.png` | **Explicabilité SHAP** (TreeSHAP exact), par fenêtre et par site |
| `troncons_20m.csv` | Indicateurs par tronçon de 20 m et par sens (statistique et IA) |
| `zones_de_choc.csv` | Zones de choc habituel ou ponctuel, récurrence, confirmation multi-capteurs |
| `fenetres_20m.csv.gz` | Une ligne par capteur × passage × tronçon, avec les résidus du jumeau |
| `metriques_modeles.csv` | MAE / RMSE / R² : validation, test temporel, passages jamais vus |
| `test_portions_1200m.csv`, `controle_fuite_courbure.csv` | Test sur les 6 portions de 1,2 km ; contrôle de fuite (courbure GPS) |
| `calibration_alertes.csv`, `fidelite_test_retest.csv` | Fausses alertes par seuil et par régime ; fidélité test-retest |
| `agents_zones.csv`, `agents_journal.csv`, `agents_evenements.csv` | Multi-agent : verdict par zone, journal et évènements du coordinateur |
| `passages_de_la_nuit.csv`, `arrets_detectes.csv` | Les 38 passages des essais ; les arrêts détectés |
| `rapport_qualite_capteurs.csv`, `audit_voies_capteurs.csv` | Bilan qualité par boîtier |
| `cout_calcul_energie.csv`, `reglage_hyperparametres.csv` | Énergie, durée et coût du modèle ; grille d'hyperparamètres |
| `resultats_cles.json`, `parametres.json`, `carte_donnees.json` | Chiffres clés, réglages, données de la carte |
| `carte_technique.html` | Carte d'analyse : toutes les couches, chaque sens séparé |
| `figures/` | Figures du notebook (PNG) |

---

## 7. Choix méthodologiques

**Données**

* **Temps** : une base à 200 Hz monotone est reconstruite à partir du compteur `sync_point` (20 échantillons par point GPS), car le temps brut recule parfois de 0,1 s.
* **GPS** :
  * filtre de Hampel ;
  * l'accéléromètre sert de détecteur d'arrêt (0,004 g à l'arrêt) pour invalider les glitchs (jusqu'à 124 km/h affichés à l'arrêt) ;
  * contrôles d'accélération et de sauts de PK ;
  * correction du biais de chaque boîtier.
* **Consensus de position** : les 3 boîtiers sont sur la même voiture (0,5 m entre les deux moteurs du bogie B2, 11 m entre bogies). Un boîtier qui contredit les autres est corrigé, et ses trous de GPS sont comblés.
* **Trajets et passages** : les récurrences se comptent en *passages* (allers ou retours), sans compter deux fois un passage qui s'arrête dans une zone.

**Signal et chocs**

* **Filtrage** : passe-haut de Butterworth d'ordre 4 à 2 Hz, en phase nulle. Il est justifié par les spectres : mouvements lents < 1 Hz, vibrations moteur et bogie > 5 Hz.
* **Chocs** : a_peak ≥ médiane + 4σ robustes **et** facteur de crête ≥ 4. Un choc est « habituel » s'il touche au moins 50 % des passages d'une zone.

**Jumeau numérique**

* **Ce qu'il modélise** : le log(Vrms), à partir de la vitesse, de l'accélération (et de sa valeur absolue), du sens, du bogie et du moteur.
* **Modèle retenu** : 5 modèles comparés ; le **Gradient Boosting robuste** (perte absolue, donc moins tiré par les chocs) a la meilleure MAE de validation.
* **Aucune variable de position**, pour ne pas apprendre les défauts comme « normaux ». La **courbure GPS est exclue** : le contrôle de fuite montre qu'elle sert d'empreinte de l'endroit.
* **Validation** :
  * choix du modèle sur 5 blocs spatiaux ;
  * test de référence : les **6 portions de 1,2 km retirées tour à tour** ;
  * test temporel ;
  * test « passage jamais vu » ;
  * scores d'anomalie hors échantillon (10 blocs spatiaux).
* **Preuves** :
  * calibration des fausses alertes au seuil des agents (z ≥ 2,5), par régime de vitesse ;
  * **fidélité test-retest** sur deux moitiés indépendantes des passages (ρ de Spearman, top 20 commun).
* **Robustesse et physique** :
  * sensibilité au filtre et aux seuils (`outputs/sensibilite_parametres.csv`) ;
  * effet de la vitesse à lieu égal, sans modèle ;
  * diagramme de Campbell (`outputs/figures/11_campbell.png`).

**Multi-agent**

* **Agents capteurs** : un agent par capteur lève des alertes (choc, ou z ≥ 2,5).
* **Coordinateur** : il recoupe les alertes chronologiquement :
  * 2 bogies au même PK → voie ;
  * même capteur seul → matériel roulant ;
  * capteur incohérent avec les autres → quarantaine.
* **Fonctionnement** : les règles sont explicites (système expert) et tout tourne en local (`alstom_vib.sensor_agents`, `coordinator_agent`).

Les paramètres sont regroupés dans `alstom_vib.CFG`, et la portion de test dans `TEST_PK` (début du notebook).

---

## 8. Données et confidentialité

* Les **données brutes Alstom ne sont pas dans le dépôt** (confidentielles ; `data/` est ignoré par git).
* La **démo en ligne est chiffrée** (AES-256-GCM, clé dérivée du mot de passe par PBKDF2-SHA256, 600 000 itérations). Le dépôt public qui l'héberge ne contient que ce bloc chiffré.
* **Coordonnées** : la ligne ne correspond à aucune voie d'OpenStreetMap (coordonnées vraisemblablement déplacées par confidentialité). Les zones ne peuvent donc pas être vérifiées sur un fond de carte.
