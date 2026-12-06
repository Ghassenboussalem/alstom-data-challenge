# Data Challenge IA PAU 2026 – ALSTOM : vibrations des moteurs du métro de Pau

## Les livrables demandés par le règlement (section 6)

| Demandé | Où le trouver |
|---|---|
| Un notebook Jupyter Python exécutable, avec instructions d’utilisation | `DataChallenge_Alstom_Vibrations.ipynb` (mode d’emploi en section 0, exécuté sur tout le dataset) |
| Le code source et les dépendances | `alstom_vib.py` (le pipeline), `build_note.py`, `build_dashboard.py`, `templates/`, `requirements.txt` |
| Les modèles entraînés et les artefacts de reproduction | `modeles/` : le jumeau numérique retenu et les 4 autres modèles comparés (voir `modeles/README.md`) ; `outputs/parametres.json` (seuils, réglages) |
| Une visualisation interactive des zones vibratoires et des chocs | `outputs/tableau_de_bord.html` : tableau de bord en direct et carte détaillée, avec le bouton **Expert métier / Expert IA** ; `outputs/carte_technique.html` (toutes les couches) |
| Une courte note de synthèse (cible, variables, résultats, limites, recommandations) | `NOTE_DE_SYNTHESE.md` |
| En plus : la présentation de 10 minutes | `presentation/Presentation_Alstom_Vibrations.pptx`, générée à partir des résultats par `presentation/build_deck.js` (notes orales dans chaque diapositive) |
| Pour l'équipe : le notebook en diapositives | `presentation/Presentation_Equipe_Notebook.pptx`, générée par `presentation/build_deck_equipe.js` |

Les métriques demandées en section 5 (MAE, RMSE, R² ; réel contre prédit ; distribution des erreurs ; validation et test final séparés) sont dans la section 7 du notebook et dans `outputs/metriques_modeles.csv`.

Pipeline complet et reproductible :

1. collecte et nettoyage des données des DataLoggers ;
2. découpage de la ligne en tronçons de 20 m ;
3. étude statistique (Vrms, a_peak, chocs, Drel, régimes de fonctionnement) ;
4. jumeau numérique (Vrms nominal attendu, écart = anomalie) ;
5. comparaison des deux approches, avec preuves : calibration des fausses alertes et fidélité test-retest ;
6. système multi-agent embarqué (un agent par capteur et un coordinateur), avec test de panne de capteur ;
7. cartes interactives : carte de présentation (une vue à la fois, rejeu animé de la rame) et carte technique (toutes les couches) ;
8. note de synthèse générée automatiquement (`build_note.py`) ;
9. tableau de bord en direct pour la présentation (`build_dashboard.py`) : carte 2D ou voie 3D au choix, indicateurs en temps réel, « pouls » vibratoire des capteurs.

## Contenu

| Fichier | Rôle |
|---|---|
| `DataChallenge_Alstom_Vibrations.ipynb` | Notebook principal, exécutable de bout en bout, commenté en français |
| `alstom_vib.py` | Module : toutes les fonctions du pipeline (chargement, nettoyage, PK, filtrage, indicateurs, modèles, carte) |
| `requirements.txt` | Dépendances Python |
| `NOTE_DE_SYNTHESE.md` | **Note de synthèse** : top 10, cible, variables, résultats, limites, recommandations de maintenance (lisible directement sur GitHub) |
| `build_note.py` | Génère la note (`NOTE_DE_SYNTHESE.md`, et une version HTML locale avec graphiques, non versionnée) à partir de `outputs/` (appelé par la dernière cellule du notebook, ou seul : `python build_note.py`) |
| `outputs/carte_donnees.json` | Données de la carte détaillée (gardées pour relancer `build_dashboard.py` seul) |
| `outputs/carte_technique.html` | Carte d'analyse : toutes les couches superposables, chaque sens tracé séparément |
| `outputs/tableau_de_bord.html` | **Tableau de bord, carte et note, en une seule page** (présentation), trois onglets (touches C, D et N) : **Carte détaillée**, ouverte par défaut (Synthèse avec le top 10 seul, Statistique, Jumeau IA, Agents live avec les zones signalées par les agents) et **Tableau de bord en direct** (rejeu des essais, temps morts entre journées sautés, carte 2D / voie 3D, indicateurs en temps réel, « pouls » des capteurs façon électrocardiogramme, lecture guidée) et **Note de synthèse** (version illustrée de `NOTE_DE_SYNTHESE.md` : top 10 placé sur la ligne, critères de chaque site en graphique, explication des décisions). Bouton **Je suis : Expert métier / Expert IA** (touches M et I) : chaque public voit ses couches, ses colonnes et son encadré (« Qui fait quoi » ou « Sous le capot : le jumeau »). Liens vers la note de synthèse. Connexion internet requise (Leaflet, three.js, fonds de carte) |
| `build_dashboard.py`, `templates/dashboard_template.html`, `templates/carte_template.html` | Génèrent la page unique (tableau de bord + carte) à partir de `outputs/` (dernière cellule du notebook, ou seul : `python build_dashboard.py`) |
| `templates/carte_template.html` | Gabarit HTML/CSS/JS de la carte de présentation (rempli par `alstom_vib.build_presentation_map`) |
| `outputs/top10_sites.csv`, `outputs/figures/14_top10_sites.png` | **Top 10 des sites à inspecter** (section 11) : tronçons voisins regroupés en sites, classés sur 4 critères à poids égaux (sévérité, anomalie pour la vitesse, répétition, confirmation par les 2 bogies), avec problème, preuves, confiance, action et décision ; profil de la ligne (part des passages avec choc et avec vibration anormale, sites numérotés) |
| `outputs/explication_shap_sites.csv`, `outputs/figures/09b_shap.png`, `outputs/figures/15_shap_sites.png` | **Explicabilité SHAP** (TreeSHAP, exact) : contribution de chaque variable au niveau attendu, pour chaque fenêtre (section 7), et décomposition niveau attendu / niveau mesuré pour chaque site du top 10 (section 11) |
| `outputs/troncons_20m.csv` | Indicateurs par tronçon de 20 m et par sens (statistique et IA) |
| `outputs/zones_de_choc.csv` | Zones de choc habituel ou ponctuel, avec récurrence et confirmation multi-capteurs |
| `outputs/fenetres_20m.csv.gz` | Une ligne par (capteur × passage × tronçon), avec les résidus du jumeau numérique |
| `modeles/jumeau_numerique.joblib` | Jumeau numérique retenu : modèle entraîné, liste des variables, paramètres des résidus |
| `modeles/comparaison/` | Les 4 autres modèles comparés, réentraînés sur toutes les fenêtres |
| `presentation/` | Présentation au jury de 10 minutes et présentation interne du notebook (`.pptx`), et leurs scripts (`deck_data.py` lit `outputs/`, `build_deck.js` et `build_deck_equipe.js` construisent les diapositives) |
| `outputs/metriques_modeles.csv` | MAE / RMSE / R² : validation, exemple, test temporel, passages jamais vus |
| `outputs/test_portions_1200m.csv`, `outputs/controle_fuite_courbure.csv` | Test sur les 6 portions de 1,2 km ; contrôle de fuite (avec ou sans courbure GPS) |
| `outputs/calibration_alertes.csv`, `outputs/fidelite_test_retest.csv` | Fausses alertes par seuil et régime de vitesse ; fidélité test-retest des indicateurs |
| `outputs/passages_de_la_nuit.csv` | Les passages (allers ou retours) des essais, toutes rames (38 sur le dataset complet) |
| `outputs/resultats_cles.json`, `outputs/agents_evenements.csv` | Tous les chiffres clés et les évènements du coordinateur (lus par `build_note.py`) |
| `outputs/rapport_qualite_capteurs.csv` | Bilan qualité par boîtier |
| `outputs/agents_zones.csv`, `outputs/agents_journal.csv` | Système multi-agent : verdict par zone (priorité, destinataire, passage de décision) et journal du coordinateur |
| `outputs/cout_calcul_energie.csv`, `outputs/reglage_hyperparametres.csv` | Énergie et durée mesurées, coût du modèle (section 12) ; grille de réglage des hyperparamètres (section 7) |
| `outputs/figures/` | Figures du notebook (PNG) |

Les données brutes ne sont pas incluses (confidentielles).

## Exécution

Le notebook est organisé en sections numérotées : 0. mode d'emploi, 1. imports, 2. chargement, 3. qualité et nettoyage, 4. analyse exploratoire, 5. cible et indicateurs, 6. étude statistique, 7. jumeau numérique (modèle IA), 8. détection d'anomalies, 9. comparaison, 10. multi-agent, 11. coût de calcul et impact environnemental, 12. conclusions, 13. livrables, puis des annexes.

`alstom_vib.py` est la boîte à outils du projet : le notebook l'importe (`import alstom_vib as av`) pour rester lisible. Il doit se trouver dans le même dossier que le notebook.

**En local**

```bash
pip install -r requirements.txt
mkdir -p data
# copier dans data/ les archives telles que reçues (ex. "Dataset Vendredi.zip"), zips imbriqués acceptés
jupyter notebook DataChallenge_Alstom_Vibrations.ipynb   # puis "Run All"
```

**Sur Google Colab**

1. Copier le dossier du projet (le contenu de ce dépôt, plus le dossier `data/` avec les archives reçues) dans Google Drive, par exemple `MyDrive/alstom-data-challenge`.
2. Ouvrir `DataChallenge_Alstom_Vibrations.ipynb` dans Colab (clic droit dans Drive > Ouvrir avec > Google Colaboratory).
3. Si besoin, corriger `PROJECT_DIR` dans la cellule de la section 0, puis *Exécution > Tout exécuter*. La cellule monte Drive et installe les dépendances.

**Remarques**

* Durée : quelques minutes pour les sections 1 à 14 (mesurée par le notebook en section 12), plus quelques minutes pour les annexes.
* Testé avec Python 3.13 (pandas 3.0 / numpy 2.5 / scikit-learn 1.9, et pandas 2.3 / numpy 1.26 / scikit-learn 1.5) et Python 3.10 (pandas 2.3 / numpy 2.2 / scikit-learn 1.7 / folium 0.20).
* Sous Windows, si `jupyter` n'est pas reconnu : `python -m jupyter notebook`.
* La mesure d'énergie (section 12) utilise CodeCarbon hors ligne. Sans CodeCarbon, le notebook tourne quand même et ne mesure que la durée.
* **Ajout du second dataset** : déposer la nouvelle archive dans `data/` et relancer *Run All*. Tous les CSV présents sont traités ensemble. La ligne de référence, les seuils et les modèles sont recalculés. Avec plusieurs journées, le test temporel devient automatiquement « dernière journée ».
* **Données sur un autre disque** (le dataset du samedi pèse environ 5 Go une fois décompressé) : définir la variable d'environnement `ALSTOM_DATA_DIR` vers le dossier qui contient les archives (par exemple `D:\alstom_data`) avant de lancer Jupyter. Sans elle, le notebook lit `data/`.
* Les chiffres du texte généré (sections « Synthèse chiffrée », commentaires produits par le code, note de synthèse) se mettent à jour automatiquement. Les commentaires rédigés à la main, dans les cellules de texte, ont été écrits sur le dataset du vendredi.

## Choix méthodologiques clés

* **Temps** : reconstruction d'une base à 200 Hz monotone à partir du compteur `sync_point` (20 échantillons par point GPS). Le temps brut recule parfois de 0,1 s.
* **GPS** :
  * filtre de Hampel ;
  * l'accéléromètre sert de détecteur d'arrêt (0,004 g à l'arrêt) pour invalider les glitchs GPS (jusqu'à 124 km/h affichés à l'arrêt) ;
  * contrôle d'accélération et de sauts de PK ;
  * correction du biais propre à chaque boîtier.
* **Trajets et passages** : la rame fait 21 *trajets* entre arrêts, qui forment 8 *passages* (allers ou retours : un aller complet, 3 allers-retours entre le PK 0 et le demi-tour du PK 5 454, un retour complet). Les récurrences (« choc sur 6 passages sur 8 ») se comptent en passages, sans compter deux fois un passage qui s'arrête dans une zone.
* **Consensus de position entre capteurs** : les 3 boîtiers sont sur la même voiture (écarts mesurés : 0,5 m entre les deux moteurs du bogie B2, 11 m entre bogies). Un boîtier qui contredit les autres est corrigé, et ses trous de GPS sont comblés.
* **Filtrage** : passe-haut de Butterworth d'ordre 4 à 2 Hz, en phase nulle, justifié par les spectres (mouvements lents < 1 Hz, vibrations moteur et bogie > 5 Hz).
* **Chocs** : a_peak ≥ médiane + 4σ robustes **et** facteur de crête ≥ 4. Les chocs sont « habituels » s'ils touchent au moins 50 % des passages d'une zone.
* **Jumeau numérique** :
  * modèle du log(Vrms) à partir de la vitesse, de l'accélération (et de sa valeur absolue), du sens, du bogie et du moteur du capteur ; 5 modèles comparés, le **Gradient Boosting robuste** (perte absolue : il prédit la médiane, moins tirée par les chocs) a la meilleure MAE de validation ;
  * **aucune variable de position**, pour ne pas apprendre les défauts de la voie ; la **courbure GPS est exclue** : le contrôle de fuite montre qu'elle sert d'empreinte de position (elle améliore les tests sur des endroits déjà vus et dégrade les endroits jamais vus) ;
  * choix du modèle par validation sur 5 blocs spatiaux ;
  * **test spatial de référence : les 6 portions de 1,2 km retirées tour à tour** (moyenne et pire cas). La portion PK 2 400–3 600 n'est qu'un exemple détaillé, retenu après avoir vu les résultats ;
  * test temporel : la dernière journée quand il y en a plusieurs (sinon le dernier quart de la nuit) ; test « passage jamais vu » : chacun des passages retiré tour à tour ;
  * scores d'anomalie hors échantillon par validation croisée sur 10 blocs spatiaux ;
  * **calibration** : taux de fausses alertes au seuil des agents (z ≥ 2,5) sur les fenêtres normales, par régime de vitesse ;
  * **fidélité test-retest** : chaque indicateur (Vrms, a_peak, écart au jumeau) est recalculé sur deux moitiés indépendantes des passages (passages pairs et impairs de chaque sens) ; on compare les classements (ρ de Spearman, top 20 commun).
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
