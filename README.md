# Data Challenge IA PAU 2026 – ALSTOM : vibrations des moteurs du métro de Pau

**Commencer par `GUIDE_EQUIPE.html`** (en français, à ouvrir dans un navigateur ; version anglaise : `GUIDE_EQUIPE_EN.html`) : explication du sujet, des données, des méthodes, des résultats, des livrables et du plan d'équipe.

Pipeline complet et reproductible :

1. collecte et nettoyage des données des DataLoggers ;
2. découpage de la ligne en tronçons de 20 m ;
3. étude statistique (Vrms, a_peak, chocs, Drel, régimes de fonctionnement) ;
4. jumeau numérique (Vrms nominal attendu, écart = anomalie) ;
5. comparaison des deux approches ;
6. système multi-agent embarqué (un agent par capteur et un coordinateur), avec test de panne de capteur ;
7. cartes interactives : carte de présentation (une vue à la fois, rejeu animé de la rame) et carte technique (toutes les couches).

## Contenu

| Fichier | Rôle |
|---|---|
| `DataChallenge_Alstom_Vibrations.ipynb` | Notebook principal, exécutable de bout en bout, commenté en français |
| `alstom_vib.py` | Module : toutes les fonctions du pipeline (chargement, nettoyage, PK, filtrage, indicateurs, modèles, carte) |
| `requirements.txt` | Dépendances Python |
| `NOTE_DE_SYNTHESE.md` | Note de synthèse : cible, variables, résultats, limites, recommandations de maintenance |
| `outputs/carte_vibrations_metro_pau.html` | **Carte de présentation** autonome (connexion internet requise pour les fonds de carte). 4 onglets : Synthèse, Statistique, Jumeau IA, Agents live (rejeu animé de la rame, alertes illustrées par type) |
| `outputs/carte_technique.html` | Carte d'analyse : toutes les couches superposables, chaque sens tracé séparément |
| `carte_template.html` | Gabarit HTML/CSS/JS de la carte de présentation (rempli par `alstom_vib.build_presentation_map`) |
| `outputs/troncons_20m.csv` | Indicateurs par tronçon de 20 m et par sens (statistique et IA) |
| `outputs/zones_de_choc.csv` | Zones de choc habituel ou ponctuel, avec récurrence et confirmation multi-capteurs |
| `outputs/fenetres_20m.csv.gz` | Une ligne par (capteur × passage × tronçon), avec les résidus du jumeau numérique |
| `outputs/jumeau_numerique.joblib` | Modèle entraîné, liste des variables, paramètres des résidus |
| `outputs/metriques_modeles.csv` | Métriques de validation et de test final |
| `outputs/rapport_qualite_capteurs.csv` | Bilan qualité par boîtier |
| `outputs/agents_zones.csv`, `outputs/agents_journal.csv` | Système multi-agent : verdict par zone (priorité, destinataire, passage de décision) et journal du coordinateur |
| `outputs/figures/` | Figures du notebook (PNG) |

Les données brutes ne sont pas incluses (confidentielles).

## Exécution

```bash
pip install -r requirements.txt
mkdir -p data
# copier dans data/ les archives telles que reçues (ex. "Dataset Vendredi.zip"), zips imbriqués acceptés
jupyter notebook DataChallenge_Alstom_Vibrations.ipynb   # puis "Run All"
```

* Durée : environ 2 minutes pour le dataset du vendredi (2 M d'échantillons).
* Testé avec Python 3.13 (pandas 3.0 / numpy 2.5 / scikit-learn 1.9, et pandas 2.3 / numpy 1.26 / scikit-learn 1.5) et Python 3.10 (pandas 2.3 / numpy 2.2 / scikit-learn 1.7 / folium 0.20).
* Sous Windows, si `jupyter` n'est pas reconnu : `python -m jupyter notebook`.
* **Ajout du second dataset** : déposer la nouvelle archive dans `data/` et relancer *Run All*. Tous les CSV présents sont traités ensemble. La ligne de référence, les seuils et les modèles sont recalculés. Avec plusieurs journées, le test temporel devient automatiquement « dernière journée ».
* Les chiffres du texte généré (sections « Synthèse chiffrée » et commentaires produits par le code) se mettent à jour automatiquement. Les commentaires rédigés à la main, dans les cellules de texte, ont été écrits sur le dataset du vendredi.

## Choix méthodologiques clés

* **Temps** : reconstruction d'une base à 200 Hz monotone à partir du compteur `sync_point` (20 échantillons par point GPS). Le temps brut recule parfois de 0,1 s.
* **GPS** :
  * filtre de Hampel ;
  * l'accéléromètre sert de détecteur d'arrêt (0,004 g à l'arrêt) pour invalider les glitchs GPS (jusqu'à 124 km/h affichés à l'arrêt) ;
  * contrôle d'accélération et de sauts de PK ;
  * correction du biais propre à chaque boîtier.
* **Consensus de position entre capteurs** : les 3 boîtiers sont sur la même voiture (écarts mesurés : 0,5 m entre les deux moteurs du bogie B2, 11 m entre bogies). Un boîtier qui contredit les autres est corrigé, et ses trous de GPS sont comblés.
* **Filtrage** : passe-haut de Butterworth d'ordre 4 à 2 Hz, en phase nulle, justifié par les spectres (mouvements lents < 1 Hz, vibrations moteur et bogie > 5 Hz).
* **Chocs** : a_peak ≥ médiane + 4σ robustes **et** facteur de crête ≥ 4. Les chocs sont « habituels » s'ils touchent au moins 50 % des passages d'une zone.
* **Jumeau numérique** :
  * modèle (Random Forest / Gradient Boosting) du log(Vrms), à partir de la vitesse, de l'accélération, du sens, de la position du capteur et de la courbure ;
  * **aucune variable de position**, pour ne pas apprendre les défauts de la voie ;
  * choix du modèle par validation sur 5 blocs spatiaux ;
  * **test spatial de référence : les 6 portions de 1,2 km retirées tour à tour** (moyenne et pire cas). La portion PK 2 400–3 600 n'est qu'un exemple détaillé, retenu après avoir vu les résultats ;
  * test temporel : la dernière journée quand il y en a plusieurs ;
  * scores d'anomalie hors échantillon par validation croisée sur 10 blocs spatiaux.
* **Robustesse et physique** :
  * sensibilité des zones de choc et du classement à la coupure du filtre et aux seuils (`outputs/sensibilite_parametres.csv`) ;
  * effet de la vitesse mesuré à lieu égal, sans modèle ;
  * diagramme de Campbell (`outputs/figures/11_campbell.png`) ;
  * comparaison des zones de choc d'une journée à l'autre.
* **Multi-agent** :
  * un agent par capteur lève des alertes (choc, ou z ≥ 2,5 σ) ;
  * un coordinateur les recoupe chronologiquement : 2 bogies au même PK → voie ; même capteur seul → matériel roulant ; capteur incohérent avec les autres → quarantaine ;
  * les règles sont explicites (système expert) ; tout tourne en local ;
  * voir `alstom_vib.sensor_agents` et `coordinator_agent`.
* **Coordonnées** : la ligne ne correspond à aucune voie ferrée d'OpenStreetMap (coordonnées vraisemblablement déplacées par confidentialité). Les zones de choc ne peuvent donc pas être vérifiées sur carte.

Les paramètres sont regroupés dans `alstom_vib.CFG`, et la portion de test dans `TEST_PK` (début du notebook).
