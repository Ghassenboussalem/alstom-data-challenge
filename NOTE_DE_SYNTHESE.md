# Note de synthèse – Data Challenge IA PAU 2026, sujet ALSTOM

*Version texte de `NOTE_DE_SYNTHESE.html` (graphiques interactifs), générée par `build_note.py` à partir des résultats du notebook. Nuit du 24 août 2026, 8 passages (4 allers-retours, 21 trajets entre arrêts), 3 capteurs moteur.*

## Top 10 des sites à inspecter

27 sites candidats ; classement par la moyenne à poids égaux de 4 critères (sévérité, anomalie pour la vitesse, répétition, confirmation par les 2 bogies).

| rang | site | décision | problème | preuves | confiance | action |
|---|---|---|---|---|---|---|
| 1 | PK 5 340–5 440 | Inspecter | Chocs répétés | 8/8 passages en alerte ; chocs sur 6/8 ; 2 bogies sur 8/8 ; niveau ×4.6 l'attendu (z = 7.9) ; a_peak max 2.95 g à 49 km/h | Élevée | Inspection voie prioritaire : rechercher un point singulier (joint, appareil de voie, défaut de rail) |
| 2 | PK 5 560–5 620 | Inspecter | Chocs répétés | 2/2 passages en alerte ; chocs sur 2/2 ; 2 bogies sur 2/2 ; niveau ×4.1 l'attendu (z = 7.3) ; a_peak max 2.41 g à 35 km/h | Moyenne (seulement 2 passages) | Inspection voie prioritaire : rechercher un point singulier (joint, appareil de voie, défaut de rail) |
| 3 | PK 0–160 | Inspecter | Choc isolé + vibration anormale | 8/8 passages en alerte ; chocs sur 1/8 ; 2 bogies sur 5/8 ; niveau ×1.7 l'attendu (z = 2.7) ; a_peak max 1.11 g à 49 km/h | Élevée | Inspection voie : point singulier probable ; confirmer au prochain passage |
| 4 | PK 1 800–1 840 | Inspecter | Chocs répétés | 6/8 passages en alerte ; chocs sur 2/8 ; 2 bogies sur 2/8 ; niveau ×1.4 l'attendu (z = 1.7) ; a_peak max 1.28 g à 76 km/h | Élevée | Inspection voie prioritaire : rechercher un point singulier (joint, appareil de voie, défaut de rail) |
| 5 | PK 6 960–7 000 | Surveiller | Vibration élevée, un peu au-dessus de l'attendu | 2/2 passages en alerte ; chocs sur 0/2 ; 2 bogies sur 0/2 ; niveau ×1.4 l'attendu (z = 1.7) ; a_peak max 0.67 g à 17 km/h | Moyenne (seulement 2 passages) | Surveiller : à confirmer sur les prochains passages, pas d'intervention immédiate |
| 6 | PK 5 100–5 160 | Surveiller | Vibration élevée, un peu au-dessus de l'attendu | 4/8 passages en alerte ; chocs sur 0/8 ; 2 bogies sur 1/8 ; niveau ×1.4 l'attendu (z = 1.9) ; a_peak max 0.87 g à 73 km/h | Moyenne | Surveiller : à confirmer sur les prochains passages, pas d'intervention immédiate |
| 7 | PK 3 580–3 640 | Surveiller | Vibration élevée, un peu au-dessus de l'attendu | 4/8 passages en alerte ; chocs sur 0/8 ; 2 bogies sur 0/8 ; niveau ×1.4 l'attendu (z = 1.6) ; a_peak max 0.97 g à 85 km/h | Moyenne | Surveiller : à confirmer sur les prochains passages, pas d'intervention immédiate |
| 8 | PK 1 180–1 200 | Surveiller | Vibration élevée, un peu au-dessus de l'attendu | 3/8 passages en alerte ; chocs sur 0/8 ; 2 bogies sur 0/8 ; niveau ×1.4 l'attendu (z = 1.9) ; a_peak max 1.03 g à 77 km/h | Faible | Surveiller : à confirmer sur les prochains passages, pas d'intervention immédiate |
| 9 | PK 1 040–1 080 | Surveiller | Vibration forte, expliquée par la vitesse | 4/8 passages en alerte ; chocs sur 0/8 ; 2 bogies sur 0/8 ; niveau ×1.2 l'attendu (z = 1.0) ; a_peak max 0.91 g à 78 km/h | Moyenne | Pas d'intervention voie : surveiller (niveau dû à la vitesse pratiquée) |
| 10 | PK 680–700 | Surveiller | Vibration élevée, un peu au-dessus de l'attendu | 3/8 passages en alerte ; chocs sur 0/8 ; 2 bogies sur 0/8 ; niveau ×1.4 l'attendu (z = 1.7) ; a_peak max 1.00 g à 77 km/h | Faible | Surveiller : à confirmer sur les prochains passages, pas d'intervention immédiate |

## 1. L'essentiel

* **Priorité 1 – PK 1 800–1 840** : défaut de voie habituel ; alerte sur 6/8 passages, dont 2 vus par les 2 bogies ; statistique : choc ponctuel (2/8 passages, a_peak 1,3 g).
* **Priorité 1 – PK 5 340–5 440** : défaut de voie habituel ; alerte sur 8/8 passages, dont 8 vus par les 2 bogies ; statistique : choc habituel (6/8 passages, a_peak 2,9 g).
* **Priorité 1 – PK 5 560–5 620** : défaut de voie habituel ; alerte sur 2/2 passages, dont 2 vus par les 2 bogies ; statistique : choc habituel (2/2 passages, a_peak 2,4 g).
* **66 tronçons × sens** classés parmi les 15 % les plus sollicités par la statistique sont normaux pour leur vitesse (jumeau).
* **Fidélité test-retest** (deux moitiés indépendantes de la nuit) : top 20 commun 15/20 pour le jumeau, 7/20 pour le Vrms brut, 14/20 pour a_peak ; classement d'ensemble ρ = 0,73 (jumeau) contre 0,89 (Vrms).
* **Calibration** : 1,1 % de fausses alertes par fenêtre normale à z ≥ 2,5 ; 87 % des fenêtres de choc détectées.

## 2. Construction de la cible

* Signal 200 Hz filtré par un passe-haut de Butterworth à 2 Hz (ordre 4, phase nulle) ; une fenêtre = un capteur × un passage × un tronçon de 20 m.
* **Vrms** = √(moyenne de ax² + ay² + az²) ; **a_peak** = maximum de la norme ; facteur de crête = a_peak / Vrms.
* **Choc** : a_peak ≥ 1,01 g (médiane + 4σ robustes) et crête ≥ 4 ; habituel s'il revient sur ≥ 50 % des passages de sa zone.
* **Drel** = Σ R·(a_RMS/g)²·Δt, R = 1/(1+CV) ; score de criticité (v2) = moyenne des rangs du niveau vibratoire (Vrms acc1, Vrms acc2, RMS gyromètre), de a_peak P90 et de Drel.
* **Jumeau** : cible log Vrms ; modèle retenu Gradient Boosting robuste (médiane) (MAE de validation) ; anomalie z = (log(mesuré/attendu) − médiane) / σ robuste, hors échantillon.

## 3. Variables

* Utilisées : vitesse, accélération longitudinale et sa valeur absolue, sens, bogie et moteur du capteur.
* Exclues : position (PK, coordonnées, tronçon) par construction ; courbure GPS (fuite : empreinte de position) ; altitude (inutilisable) ; température du boîtier (pas une condition de circulation) ; gyromètres et thermocouples (« Oui* ») ; toute grandeur issue du signal vibratoire.

## 4. Résultats

**Zones de choc habituel** : PK 5 360–5 420 (6/8 passages, 2,9 g, crête 7,5, ≈ 48 km/h); PK 5 560–5 620 (2/2 passages, 2,4 g, crête 7,9, ≈ 37 km/h), retrouvées dans 19/19 réglages.

| Test du jumeau | R² référence | R² jumeau | MAE référence | MAE jumeau |
|---|---|---|---|---|
| Validation · 5 blocs spatiaux | −0,07 | 0,48 | 0,045 g | 0,028 g |
| 6 portions de 1,2 km retirées | 0,02 | 0,50 | 0,042 g | 0,028 g |
| Exemple : PK 2 400–3 600 | 0,35 | 0,68 | 0,038 g | 0,026 g |
| Test temporel | 0,32 | 0,60 | 0,039 g | 0,026 g |
| Passages jamais vus · 8 plis | 0,27 | 0,56 | 0,039 g | 0,026 g |

**Contrôle de fuite** : avec la courbure GPS, R² passages jamais vus 0,56 → 0,60, mais MAE endroits jamais vus 0,0267 → 0,0277 g : variable retirée.

**Comparaison au tronçon** (ρ = 0,54) : points chauds confirmés 9, expliqués par l'exploitation 66, anomalies masquées 14, accord normal 598.

**Multi-agent** : 148 alertes locales → 85 évènements → 3 zones de priorité 1 ; panne simulée de B2-TM2 : 3 fausse(s) zone(s) P1 sans quarantaine, 0 avec.

## 5. Limites

* Une nuit, une rame, 8 passages ; 4 par sens jusqu'au PK 5 454, 1 seulement au-delà.
* Coordonnées déplacées (confidentialité) : hypothèse « appareil de voie » à confirmer sur le plan de voie.
* Vitesse et lieu confondus : effet de la vitesse à lieu égal mesuré sur 6 tronçons seulement.
* Fausses alertes plus fréquentes sous 60 km/h (5,1 % sous 40 km/h).
* Repliement spectral au-delà de 100 Hz, GPS ±5 m, axes d'orientation inconnue, B2 muets sous ≈ 15 km/h ; règles des agents écrites à la main ; Drel relatif.
* Nomenclature : rame 2 / M1 dans les fichiers, rame 2 / DM2 dans le sujet.

## 6. Recommandations de maintenance

* **P1 – PK 1 800–1 840** (Défaut de voie habituel) → Maintenance voie : Inspection de la voie sur place : appareil de voie s’il y en a un (plan de voie), joints, soudures, état du rail ; relevé de géométrie. Remesurer après intervention.
* **P1 – PK 5 340–5 440** (Défaut de voie habituel) → Maintenance voie : Inspection de la voie sur place : appareil de voie s’il y en a un (plan de voie), joints, soudures, état du rail ; relevé de géométrie. Remesurer après intervention.
* **P1 – PK 5 560–5 620** (Défaut de voie habituel) → Maintenance voie : Inspection de la voie sur place : appareil de voie s’il y en a un (plan de voie), joints, soudures, état du rail ; relevé de géométrie. Remesurer après intervention.
* **P2 – PK 40–100** (Défaut de voie ponctuel) → Maintenance voie : Contrôle visuel à la prochaine tournée ; vérifier au prochain passage instrumenté que l’alerte revient.
* **P2 – PK 120–160** (Défaut de voie ponctuel) → Maintenance voie : Contrôle visuel à la prochaine tournée ; vérifier au prochain passage instrumenté que l’alerte revient.
* **P2 – PK 1 060–1 080** (Récurrent, vu par un seul bogie) → Maintenance voie (à confirmer) : Confirmer : l’autre bogie doit voir le défaut au prochain passage ; contrôle visuel de la voie.
* **P2 – PK 4 280–4 320** (Défaut de voie ponctuel) → Maintenance voie : Contrôle visuel à la prochaine tournée ; vérifier au prochain passage instrumenté que l’alerte revient.
* **P2 – PK 5 100–5 120** (Défaut de voie ponctuel) → Maintenance voie : Contrôle visuel à la prochaine tournée ; vérifier au prochain passage instrumenté que l’alerte revient.
* **Matériel roulant** : résonance vers 57 Hz traversée vers 74 km/h (énergie ×25) : à vérifier avec les données moteur.
* **Surveillance continue** de l'écart z par tronçon ; seuils statistiques pour les chocs ; seuil d'alerte adapté au régime de vitesse.
* **Déploiement** : un agent par capteur, un coordinateur à bord, alerte voie sur confirmation des deux bogies ; valider sur plusieurs nuits et rames.
