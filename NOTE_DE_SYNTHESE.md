# Note de synthèse – Data Challenge IA PAU 2026, sujet ALSTOM

*Générée par `build_note.py` à partir des résultats du notebook, sans aucun chiffre recopié à la main. Rame 2 (voiture M1, 3 capteurs) : nuit du 24 août, 22 h 47 – 23 h 49, 8 passages ; Rame 1 (voiture DM2, 4 capteurs) : 29 septembre, 07 h 53 – 15 h 29, 30 passages. 38 passages au total, 215 trajets entre arrêts, 7 capteurs moteur.*

## Top 10 des sites à inspecter

40 sites candidats ; classement par la moyenne à poids égaux de 4 critères (sévérité, anomalie pour la vitesse, répétition, confirmation par les 2 bogies).

| rang | site | décision | problème | preuves | confiance | action |
|---|---|---|---|---|---|---|
| 1 | PK 1 840–1 980 | Inspecter | Chocs répétés | 30/30 passages en alerte ; chocs sur 30/30 ; 2 bogies sur 29/30 ; niveau ×2.8 l'attendu (z = 5.3) ; a_peak max 4.56 g à 49 km/h | Élevée | Inspection voie prioritaire : rechercher un point singulier (joint, appareil de voie, défaut de rail) |
| 2 | PK 10 220–10 340 | Inspecter | Chocs répétés | 31/31 passages en alerte ; chocs sur 31/31 ; 2 bogies sur 30/31 ; niveau ×2.7 l'attendu (z = 5.1) ; a_peak max 4.14 g à 23 km/h | Élevée | Inspection voie prioritaire : rechercher un point singulier (joint, appareil de voie, défaut de rail) |
| 3 | PK 20–200 | Inspecter | Chocs répétés | 30/30 passages en alerte ; chocs sur 30/30 ; 2 bogies sur 30/30 ; niveau ×3.7 l'attendu (z = 6.8) ; a_peak max 4.27 g à 20 km/h | Élevée | Inspection voie prioritaire : rechercher un point singulier (joint, appareil de voie, défaut de rail) |
| 4 | PK 9 980–10 160 | Inspecter | Chocs répétés | 37/37 passages en alerte ; chocs sur 28/37 ; 2 bogies sur 35/37 ; niveau ×1.6 l'attendu (z = 2.5) ; a_peak max 3.78 g à 37 km/h | Élevée | Inspection voie prioritaire : rechercher un point singulier (joint, appareil de voie, défaut de rail) |
| 5 | PK 700–1 240 | Inspecter | Chocs répétés | 18/30 passages en alerte ; chocs sur 3/30 ; 2 bogies sur 15/30 ; niveau ×1.5 l'attendu (z = 2.0) ; a_peak max 1.99 g à 67 km/h | Élevée | Inspection voie prioritaire : rechercher un point singulier (joint, appareil de voie, défaut de rail) |
| 6 | PK 11 500–11 780 | Surveiller | Vibration élevée, un peu au-dessus de l'attendu | 3/3 passages en alerte ; chocs sur 0/3 ; 2 bogies sur 1/3 ; niveau ×1.5 l'attendu (z = 1.9) ; a_peak max 0.92 g à 30 km/h | Moyenne | Surveiller : à confirmer sur les prochains passages, pas d'intervention immédiate |
| 7 | PK 7 040–7 500 | Inspecter | Chocs répétés | 12/37 passages en alerte ; chocs sur 5/37 ; 2 bogies sur 9/37 ; niveau ×1.2 l'attendu (z = 1.0) ; a_peak max 1.81 g à 64 km/h | Moyenne | Inspection voie prioritaire : rechercher un point singulier (joint, appareil de voie, défaut de rail) |
| 8 | PK 2 700–2 860 | Surveiller | Vibration forte, expliquée par la vitesse | 9/29 passages en alerte ; chocs sur 0/29 ; 2 bogies sur 4/29 ; niveau ×1.2 l'attendu (z = 1.0) ; a_peak max 1.72 g à 76 km/h | Moyenne | Pas d'intervention voie : surveiller (niveau dû à la vitesse pratiquée) |
| 9 | PK 5 340–5 920 | Surveiller | Vibration élevée, un peu au-dessus de l'attendu | 8/37 passages en alerte ; chocs sur 0/37 ; 2 bogies sur 4/37 ; niveau ×1.3 l'attendu (z = 1.2) ; a_peak max 1.97 g à 83 km/h | Moyenne | Surveiller : à confirmer sur les prochains passages, pas d'intervention immédiate |
| 10 | PK 8 900–9 240 | Surveiller | Vibration forte, expliquée par la vitesse | 6/37 passages en alerte ; chocs sur 0/37 ; 2 bogies sur 3/37 ; niveau ×1.2 l'attendu (z = 0.8) ; a_peak max 2.01 g à 79 km/h | Moyenne | Pas d'intervention voie : surveiller (niveau dû à la vitesse pratiquée) |

## 1. L'essentiel

* **Priorité 1 – PK 20–160** : défaut de voie habituel ; alerte sur 30/30 passages, dont 29 vus par les 2 bogies ; statistique : choc habituel (30/30 passages, a_peak 4,3 g).
* **Priorité 1 – PK 440–620** : défaut de voie habituel ; alerte sur 20/30 passages, dont 9 vus par les 2 bogies.
* **Priorité 1 – PK 700–960** : défaut de voie habituel ; alerte sur 30/30 passages, dont 11 vus par les 2 bogies ; statistique : choc ponctuel (2/30 passages, a_peak 2,0 g).
* **Priorité 1 – PK 820–1 040** : défaut de voie habituel ; alerte sur 15/30 passages, dont 4 vus par les 2 bogies ; statistique : choc ponctuel (1/30 passages, a_peak 1,4 g).
* **Priorité 1 – PK 1 840–1 980** : défaut de voie habituel ; alerte sur 30/30 passages, dont 29 vus par les 2 bogies ; statistique : choc habituel (30/30 passages, a_peak 4,6 g).
* **Priorité 1 – PK 2 760–2 860** : défaut de voie habituel ; alerte sur 20/29 passages, dont 4 vus par les 2 bogies.
* **Priorité 1 – PK 7 260–7 500** : défaut de voie habituel ; alerte sur 24/37 passages, dont 3 vus par les 2 bogies ; statistique : choc ponctuel (3/37 passages, a_peak 1,3 g).
* **Priorité 1 – PK 9 980–10 160** : défaut de voie habituel ; alerte sur 37/37 passages, dont 35 vus par les 2 bogies ; statistique : choc habituel (28/37 passages, a_peak 3,8 g).
* **Priorité 1 – PK 10 220–10 340** : défaut de voie habituel ; alerte sur 31/31 passages, dont 30 vus par les 2 bogies ; statistique : choc habituel (31/31 passages, a_peak 4,1 g).
* **159 tronçons × sens** classés parmi les 15 % les plus sollicités par la statistique sont normaux pour leur vitesse (jumeau).
* **Fidélité test-retest** (deux moitiés indépendantes de la campagne) : top 20 commun 18/20 pour le jumeau, 10/20 pour le Vrms brut, 15/20 pour a_peak ; classement d'ensemble ρ = 0,89 (jumeau) contre 0,94 (Vrms).
* **Calibration** : 1,6 % de fausses alertes par fenêtre normale à z ≥ 2,5 ; 99 % des fenêtres de choc détectées.

## 2. Construction de la cible

* Signal 200 Hz filtré par un passe-haut de Butterworth à 2 Hz (ordre 4, phase nulle) ; une fenêtre = un capteur × un passage × un tronçon de 20 m.
* **Vrms** = √(moyenne de ax² + ay² + az²) ; **a_peak** = maximum de la norme ; facteur de crête = a_peak / Vrms.
* **Choc** : a_peak ≥ 1,23 g (médiane + 4σ robustes) et crête ≥ 4 ; habituel s'il revient sur ≥ 50 % des passages de sa zone.
* **Drel** = Σ R·(a_RMS/g)²·Δt, R = 1/(1+CV) ; score de criticité (v2) = moyenne des rangs du niveau vibratoire (Vrms acc1, Vrms acc2, RMS gyromètre), de a_peak P90 et de Drel.
* **Jumeau** : cible log Vrms ; modèle retenu Gradient Boosting robuste (médiane) (MAE de validation) ; anomalie z = (log(mesuré/attendu) − médiane) / σ robuste, hors échantillon.

## 3. Variables

* Utilisées : vitesse, accélération longitudinale et sa valeur absolue, sens, bogie et moteur du capteur.
* Exclues : position (PK, coordonnées, tronçon) par construction ; courbure GPS (fuite : empreinte de position) ; altitude (inutilisable) ; température du boîtier (pas une condition de circulation) ; gyromètres et thermocouples (« Oui* ») ; toute grandeur issue du signal vibratoire.

## 4. Résultats

**Zones de choc habituel** : PK 60–140 (30/30 passages, 4,3 g, crête 13,0, ≈ 39 km/h); PK 1 880–1 960 (30/30 passages, 4,6 g, crête 8,1, ≈ 50 km/h); PK 10 060–10 140 (28/37 passages, 3,8 g, crête 11,5, ≈ 38 km/h); PK 10 240–10 340 (31/31 passages, 4,1 g, crête 11,2, ≈ 24 km/h), retrouvées dans 0/19 réglages.

| Test du jumeau | R² référence | R² jumeau | MAE référence | MAE jumeau |
|---|---|---|---|---|
| Validation · 5 blocs spatiaux | 0,35 | 0,81 | 0,077 g | 0,039 g |
| portions de 1,2 km retirées une à une | 0,36 | 0,80 | 0,072 g | 0,037 g |
| Exemple : PK 7 200–8 400 | 0,47 | 0,90 | 0,072 g | 0,034 g |
| Test temporel | −0,16 | 0,01 | 0,101 g | 0,100 g |
| Passages jamais vus · 38 plis | 0,45 | 0,88 | 0,073 g | 0,035 g |

**Contrôle de fuite** : avec la courbure GPS, R² passages jamais vus 0,88 → 0,88, mais MAE endroits jamais vus 0,0364 → 0,0373 g : variable retirée.

**Comparaison au tronçon** (ρ = 0,44) : points chauds confirmés 11, expliqués par l'exploitation 159, anomalies masquées 14, accord normal 994.

**Multi-agent** : 2071 alertes locales → 840 évènements → 9 zones de priorité 1 ; panne simulée de B2-TM2 : 7 fausse(s) zone(s) P1 sans quarantaine, 0 avec.

## 5. Limites

* Deux journées, deux rames qui ne roulent jamais ensemble (8 passages pour la rame 2, 30 passages pour la rame 1) ; un tronçon vu 15 fois par sens en médiane. Rame et jour confondus ; la rame la plus mesurée pèse le plus dans les récurrences.
* Coordonnées déplacées (confidentialité) : hypothèse « appareil de voie » à confirmer sur le plan de voie.
* Vitesse et lieu confondus : effet de la vitesse à lieu égal mesuré sur 9 tronçons seulement.
* Fausses alertes plus fréquentes sous 60 km/h (3,1 % sous 40 km/h).
* Repliement spectral au-delà de 100 Hz, GPS ±5 m, axes d'orientation inconnue, B2 muets sous ≈ 15 km/h ; règles des agents écrites à la main ; Drel relatif.
* Nomenclature : rame 2 / M1 et rame 1 / DM2 dans les fichiers, l'inverse dans le tableau 2 du sujet.

## 6. Recommandations de maintenance

*Zones courtes signalées par les agents. Le top 10 (en tête de note) les regroupe en sites : c’est lui qui dit où envoyer une équipe.*

* **P1 – PK 20–160** (Défaut de voie habituel) → Maintenance voie : Inspection de la voie sur place : appareil de voie s’il y en a un (plan de voie), joints, soudures, état du rail ; relevé de géométrie. Remesurer après intervention.
* **P1 – PK 440–620** (Défaut de voie habituel) → Maintenance voie : Inspection de la voie sur place : appareil de voie s’il y en a un (plan de voie), joints, soudures, état du rail ; relevé de géométrie. Remesurer après intervention.
* **P1 – PK 700–960** (Défaut de voie habituel) → Maintenance voie : Inspection de la voie sur place : appareil de voie s’il y en a un (plan de voie), joints, soudures, état du rail ; relevé de géométrie. Remesurer après intervention.
* **P1 – PK 820–1 040** (Défaut de voie habituel) → Maintenance voie : Inspection de la voie sur place : appareil de voie s’il y en a un (plan de voie), joints, soudures, état du rail ; relevé de géométrie. Remesurer après intervention.
* **P1 – PK 1 840–1 980** (Défaut de voie habituel) → Maintenance voie : Inspection de la voie sur place : appareil de voie s’il y en a un (plan de voie), joints, soudures, état du rail ; relevé de géométrie. Remesurer après intervention.
* **P1 – PK 2 760–2 860** (Défaut de voie habituel) → Maintenance voie : Inspection de la voie sur place : appareil de voie s’il y en a un (plan de voie), joints, soudures, état du rail ; relevé de géométrie. Remesurer après intervention.
* **P1 – PK 7 260–7 500** (Défaut de voie habituel) → Maintenance voie : Inspection de la voie sur place : appareil de voie s’il y en a un (plan de voie), joints, soudures, état du rail ; relevé de géométrie. Remesurer après intervention.
* **P1 – PK 9 980–10 160** (Défaut de voie habituel) → Maintenance voie : Inspection de la voie sur place : appareil de voie s’il y en a un (plan de voie), joints, soudures, état du rail ; relevé de géométrie. Remesurer après intervention.
* **P1 – PK 10 220–10 340** (Défaut de voie habituel) → Maintenance voie : Inspection de la voie sur place : appareil de voie s’il y en a un (plan de voie), joints, soudures, état du rail ; relevé de géométrie. Remesurer après intervention.
* **P2 – PK 80–140** (Défaut de voie ponctuel) → Maintenance voie : Contrôle visuel à la prochaine tournée ; vérifier au prochain passage instrumenté que l’alerte revient.
* **P2 – PK 360–420** (Défaut de voie ponctuel) → Maintenance voie : Contrôle visuel à la prochaine tournée ; vérifier au prochain passage instrumenté que l’alerte revient.
* **P2 – PK 560–640** (Défaut de voie ponctuel) → Maintenance voie : Contrôle visuel à la prochaine tournée ; vérifier au prochain passage instrumenté que l’alerte revient.
* **P2 – PK 1 060–1 240** (Défaut de voie ponctuel) → Maintenance voie : Contrôle visuel à la prochaine tournée ; vérifier au prochain passage instrumenté que l’alerte revient.
* **P2 – PK 1 660–1 780** (Défaut de voie ponctuel) → Maintenance voie : Contrôle visuel à la prochaine tournée ; vérifier au prochain passage instrumenté que l’alerte revient.
* **P2 – PK 2 060–2 100** (Défaut de voie ponctuel) → Maintenance voie : Contrôle visuel à la prochaine tournée ; vérifier au prochain passage instrumenté que l’alerte revient.
* **P2 – PK 4 500–4 560** (Défaut de voie ponctuel) → Maintenance voie : Contrôle visuel à la prochaine tournée ; vérifier au prochain passage instrumenté que l’alerte revient.
* **P2 – PK 4 740–4 800** (Défaut de voie ponctuel) → Maintenance voie : Contrôle visuel à la prochaine tournée ; vérifier au prochain passage instrumenté que l’alerte revient.
* **P2 – PK 4 820–4 900** (Défaut de voie ponctuel) → Maintenance voie : Contrôle visuel à la prochaine tournée ; vérifier au prochain passage instrumenté que l’alerte revient.
* **P2 – PK 5 100–5 120** (Récurrent, vu par un seul bogie) → Maintenance voie (à confirmer) : Confirmer : l’autre bogie doit voir le défaut au prochain passage ; contrôle visuel de la voie.
* **P2 – PK 5 340–5 380** (Récurrent, vu par un seul bogie) → Maintenance voie (à confirmer) : Confirmer : l’autre bogie doit voir le défaut au prochain passage ; contrôle visuel de la voie.
* **P2 – PK 5 400–5 420** (Récurrent, vu par un seul bogie) → Maintenance voie (à confirmer) : Confirmer : l’autre bogie doit voir le défaut au prochain passage ; contrôle visuel de la voie.
* **P2 – PK 5 440–5 540** (Récurrent, vu par un seul bogie) → Maintenance voie (à confirmer) : Confirmer : l’autre bogie doit voir le défaut au prochain passage ; contrôle visuel de la voie.
* **P2 – PK 5 540–5 600** (Récurrent, vu par un seul bogie) → Maintenance voie (à confirmer) : Confirmer : l’autre bogie doit voir le défaut au prochain passage ; contrôle visuel de la voie.
* **P2 – PK 5 680–5 760** (Récurrent, vu par un seul bogie) → Maintenance voie (à confirmer) : Confirmer : l’autre bogie doit voir le défaut au prochain passage ; contrôle visuel de la voie.
* **P2 – PK 5 740–5 920** (Récurrent, vu par un seul bogie) → Maintenance voie (à confirmer) : Confirmer : l’autre bogie doit voir le défaut au prochain passage ; contrôle visuel de la voie.
* **P2 – PK 6 520–6 560** (Récurrent, vu par un seul bogie) → Maintenance voie (à confirmer) : Confirmer : l’autre bogie doit voir le défaut au prochain passage ; contrôle visuel de la voie.
* **P2 – PK 7 040–7 240** (Défaut de voie ponctuel) → Maintenance voie : Contrôle visuel à la prochaine tournée ; vérifier au prochain passage instrumenté que l’alerte revient.
* **P2 – PK 7 540–7 620** (Défaut de voie ponctuel) → Maintenance voie : Contrôle visuel à la prochaine tournée ; vérifier au prochain passage instrumenté que l’alerte revient.
* **P2 – PK 7 540–7 560** (Défaut de voie ponctuel) → Maintenance voie : Contrôle visuel à la prochaine tournée ; vérifier au prochain passage instrumenté que l’alerte revient.
* **P2 – PK 7 620–7 760** (Défaut de voie ponctuel) → Maintenance voie : Contrôle visuel à la prochaine tournée ; vérifier au prochain passage instrumenté que l’alerte revient.
* **P2 – PK 8 900–8 920** (Défaut de voie ponctuel) → Maintenance voie : Contrôle visuel à la prochaine tournée ; vérifier au prochain passage instrumenté que l’alerte revient.
* **P2 – PK 8 940–9 060** (Défaut de voie ponctuel) → Maintenance voie : Contrôle visuel à la prochaine tournée ; vérifier au prochain passage instrumenté que l’alerte revient.
* **P2 – PK 9 060–9 240** (Défaut de voie ponctuel) → Maintenance voie : Contrôle visuel à la prochaine tournée ; vérifier au prochain passage instrumenté que l’alerte revient.
* **P2 – PK 9 700–9 800** (Défaut de voie ponctuel) → Maintenance voie : Contrôle visuel à la prochaine tournée ; vérifier au prochain passage instrumenté que l’alerte revient.
* **P2 – PK 9 820–9 920** (Défaut de voie ponctuel) → Maintenance voie : Contrôle visuel à la prochaine tournée ; vérifier au prochain passage instrumenté que l’alerte revient.
* **P2 – PK 11 260–11 340** (Défaut de voie ponctuel) → Maintenance voie : Contrôle visuel à la prochaine tournée ; vérifier au prochain passage instrumenté que l’alerte revient.
* **P2 – PK 11 500–11 640** (Défaut de voie ponctuel) → Maintenance voie : Contrôle visuel à la prochaine tournée ; vérifier au prochain passage instrumenté que l’alerte revient.
* **P2 – PK 11 660–11 720** (Récurrent, vu par un seul bogie) → Maintenance voie (à confirmer) : Confirmer : l’autre bogie doit voir le défaut au prochain passage ; contrôle visuel de la voie.
* **P2 – PK 11 740–11 780** (Défaut de voie ponctuel) → Maintenance voie : Contrôle visuel à la prochaine tournée ; vérifier au prochain passage instrumenté que l’alerte revient.
* **Matériel roulant** : résonance vers 57 Hz traversée vers 74 km/h (énergie ×13) : à vérifier avec les données moteur.
* **Surveillance continue** de l'écart z par tronçon ; seuils statistiques pour les chocs ; seuil d'alerte adapté au régime de vitesse.
* **Déploiement** : un agent par capteur, un coordinateur à bord, alerte voie sur confirmation des deux bogies ; recaler le jumeau par un facteur par capteur sur la première heure de chaque nouvelle rame.
* **Bogie B2 de la rame 1** : ×2,5 (TM1) et ×1,8 (TM2) par rapport à l'autre rame, même endroit, même vitesse : contrôler la fixation des boîtiers puis l'état mécanique. Transfert du jumeau entre rames : R² 0,02 brut, 0,64 avec un facteur par capteur, plafond 0,88.

## 7. Performance de la détection

Sans vérité terrain, la pseudo-vérité est la statistique : une fenêtre est positive si elle contient un choc, négative si elle est normale (loin de toute zone de choc). On mesure si l'alerte du jumeau les sépare : c'est un contrôle de cohérence, pas une preuve.

| seuil | précision | rappel | F1 | fausses alertes | exactitude équilibrée |
|---|---|---|---|---|---|
| z ≥ 2 | 0,18 | 99,3 % | 0,30 | 3,5 % | 0,98 |
| z ≥ 2.5 | 0,32 | 98,6 % | 0,48 | 1,6 % | 0,99 |
| z ≥ 3 | 0,51 | 97,4 % | 0,67 | 0,7 % | 0,98 |

La précision par fenêtre reste basse parce que les chocs sont rares ; c'est pourquoi aucune décision n'est prise sur une fenêtre seule (confirmation par les 2 bogies et répétition sur plusieurs passages).

## 8. Impacts environnementaux et sociaux

**Alternatives comparées (précision contre coût)**

| modèle | R² validation spatiale | apprentissage | taille |
|---|---|---|---|
| Référence : vitesse seule | 0,35 | 0,2 s | 1 ko |
| Régression linéaire (splines) | 0,49 | 0,1 s | 4 ko |
| Gradient Boosting robuste (médiane) (retenu) | 0,81 | 1,7 s | 402 ko |
| Random Forest | 0,82 | 4,8 s | 136 371 ko |
| Gradient Boosting (HGB) | 0,82 | 1,6 s | 892 ko |

* **Multicritère, cycle de vie** : le calcul est mesuré (CodeCarbon) et négligeable ; l'impact dominant en production est la fabrication des capteurs et calculateurs (ressources abiotiques, eau), d'où le choix d'un modèle léger sur les boîtiers existants. Seules les alertes sortent du train.
* **Effets rebonds** : plus d'alertes, donc plus d'interventions (déplacements, fermetures de voie) ; tentation d'équiper toute la flotte. Garde-fous : fausses alertes calibrées, confirmation par les 2 bogies, priorités 1 et 2, peu de rames instrumentées.
* **Impacts sociaux** : sécurité et confort des voyageurs, bruit pour les riverains, travail des équipes réorienté vers des interventions ciblées ; chaque décision est expliquée, la décision d'intervenir reste humaine.
* L'arbre de conséquences est dans le notebook (section 12, figure `outputs/figures/16_arbre_consequences.png`).

## 9. Après le Data Challenge

1. **Vérité terrain** : inspecter les sites « Inspecter » du top 10 et noter ce qui est trouvé, pour mesurer la précision réelle et régler les seuils.
2. **Pilote** de quelques semaines sur 1 ou 2 rames : agents à bord, alertes vers le poste de maintenance, suivi des fausses alertes.
3. **Maintien** : recalibration par capteur sur la première heure de chaque nouvelle rame ; suivi hebdomadaire de la distribution de z sur les tronçons sains (dérive) ; réentraînement après travaux ou changement de saison (quelques secondes) ; modèle versionné dans `modeles/` ; pages et note régénérées automatiquement.
