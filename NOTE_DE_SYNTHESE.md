# Note de synthèse – Data Challenge IA PAU 2026, sujet ALSTOM

*Résultats obtenus sur le dataset du vendredi (rame 2, nuit du 24 au 25 août 2026, 3 boîtiers, 4 allers-retours). À mettre à jour après exécution sur le dataset complet : la section « Synthèse chiffrée » du notebook se régénère automatiquement.*

## 1. Données : Collect – Combine – Complete

* **Collect**
  * 3 boîtiers posés sur 3 moteurs de la même voiture (M1-B1-TM2, M1-B2-TM1, M1-B2-TM2), enregistrés **simultanément** : 2,1 M d'échantillons à 200 Hz.
  * Le fichier daté « 1970-01-01 » a des horodatages GPS valides (22h40–00h33, heure de Paris).
* **Combine**
  * Une ligne de référence de 7,07 km est construite à partir du GPS ; chaque mesure reçoit un PK.
  * Les écarts entre boîtiers sont constants : 0,5 m entre les deux moteurs du bogie B2, **11 m entre les bogies**.
  * Cette distance est retrouvée **indépendamment par corrélation des vibrations**, ce qui prouve trois choses : les capteurs sont synchronisés, le recalage est au mètre près, et les vibrations sont induites par la voie.
* **Complete**
  * Le temps est reconstruit (il reculait parfois de 0,1 s).
  * 4 933 points GPS sont invalidés : le GPS annonçait jusqu'à 124 km/h alors que l'accéléromètre montrait le train à l'arrêt.
  * 110 PK sont corrigés et 2 276 comblés par consensus entre boîtiers.
  * Au total, 6 566 fenêtres valides (99 %).

## 2. Construction de la cible

* Les signaux sont filtrés par un passe-haut de Butterworth à 2 Hz (ordre 4, phase nulle). Les spectres justifient cette coupure : traction, freinage et mouvements de caisse se situent sous 1 Hz ; les modes de bogie et de moteur, entre 5 et 95 Hz. Le filtre supprime aussi le biais d'étalonnage d'environ −1 g sur les axes Y et Z.
* Une fenêtre correspond à la traversée d'un tronçon de 20 m par un capteur lors d'un passage, soit environ 0,9 s à 80 km/h.
* Indicateurs calculés :
  * **Vrms** = √(RMSx² + RMSy² + RMSz²) ;
  * **a_peak** = maximum de la norme ;
  * facteur de crête ;
  * énergie par bande ;
  * **répétabilité** R = 1/(1+CV) entre passages ;
  * **Drel** = Σ R·(a_RMS/g)²·Δt (indice relatif, pas une durée de vie).
* **Chocs** : a_peak ≥ 1,01 g (médiane + 4σ robustes) **et** facteur de crête ≥ 4 (impulsif). Un choc est **habituel** s'il apparaît dans au moins 50 % des passages de sa zone, et **ponctuel** sinon.

## 3. Variables du jumeau numérique

* Variables utilisées :
  * vitesse ;
  * accélération longitudinale et sa valeur absolue ;
  * sens de marche ;
  * position du capteur (bogie, moteur, rame, voiture) ;
  * courbure de la voie.
* **Aucune variable de position** n'est utilisée : le modèle doit décrire le fonctionnement nominal, pas mémoriser les défauts de la voie.
* Aucune variable n'est dérivée du signal vibratoire, ce qui évite toute fuite entre entrées et cible.
* Les variables « Oui* » (gyromètres, thermocouples) sont exclues.
* Cible : log(Vrms), avec correction de biais au retour en g.

## 4. Résultats

**Statistique.** Deux zones de **choc habituel** sont confirmées par plusieurs capteurs, dans les deux sens :

| Zone | Récurrence | a_peak max | Facteur de crête | Vitesse | Situation |
|---|---|---|---|---|---|
| **PK 5 360 – 5 420** | 6 passages sur 9 (5 confirmés par ≥ 2 capteurs) | 2,9 g | 7,5 | ≈ 48 km/h | 35 à 95 m avant la station est (PK 5 454) |
| **PK 5 560 – 5 620** | 2 sur 2 | 2,4 g | 7,9 | ≈ 37 km/h | liaison station est – dépôt |

Il y a aussi 4 chocs ponctuels isolés (PK 60, 1 800, 3 980 et 4 180).

**Robustesse des chocs.** On a fait varier un par un les paramètres non imposés par le sujet : coupure du filtre (1 à 5 Hz), seuil d'amplitude (3σ à 5σ), seuil de crête (3 à 5) et récurrence minimale (30 à 70 %). Les deux zones de choc habituel sont retrouvées dans **18 configurations sur 19**. La seule exception : avec une récurrence minimale de 70 %, PK 5 360 (6 passages sur 9) repasse en choc ponctuel. Le top 20 des tronçons reste identique à 19 ou 20 près. Avec ou sans pondération par R, Drel garde 18 tronçons sur 20 dans son top 20.

**Jumeau numérique (Random Forest, choisi sur la validation).**

| Jeu d'évaluation | R² | MAE | Référence vitesse seule |
|---|---|---|---|
| Validation, 5 blocs spatiaux (choix du modèle) | 0,46 | 0,030 g | R² ≈ 0 |
| **Test spatial de référence : 6 portions de 1,2 km retirées tour à tour (moyenne)** | **0,50** (pire 0,09) | **0,029 g** | R² 0,02, MAE 0,042 g |
| Exemple : portion PK 2 400–3 600 | 0,67 | 0,026 g | R² 0,37, MAE 0,036 g |
| Test temporel : dernier quart de la campagne | 0,66 | 0,025 g | R² 0,31, MAE 0,039 g |

* Le modèle bat la référence sur **les 6 portions sur 6**.
* Son R² est faible sur la portion PK 4 800–6 000, qui concentre les chocs. C'est voulu : les défauts de voie ne doivent pas être « prédictibles ». Hors de cette portion, le R² moyen est de 0,58.
* **Transparence** : la portion PK 2 400–3 600 a été retenue après avoir regardé les résultats par portion. Elle sert d'exemple ; c'est la moyenne sur les 6 portions qui fait foi.

**Effet de la vitesse.**
* **Physique (diagramme de Campbell)** :
  * une raie proportionnelle à la vitesse (0,77 Hz par km/h, soit une période de 0,36 m) est présente sur les 3 capteurs et partout sur la ligne ;
  * elle correspond à environ 7 cycles par tour de roue, ce qui fait penser au moteur ou à l'engrenage (*hypothèse*) ;
  * son énergie fait un saut de ×25 entre 64-70 et 76-82 km/h, le plus raide vers 74 km/h, au moment où la raie passe par ≈ 57 Hz ;
  * c'est la signature d'une **résonance traversée**.
* **Statistique à lieu égal** :
  * de 64-72 à 76-84 km/h, le Vrms est multiplié par ×1,42 (IC 95 % 1,30–1,89), mais **sur 6 tronçons seulement**, tous dans le sens est ;
  * entre 66-70 et 70-74 km/h, il n'y a aucun saut (66 tronçons) ;
  * le train roule presque toujours à la même vitesse à un endroit donné, donc la vitesse et le lieu restent en partie confondus.

**Comparaison au tronçon de 20 m** (ρ de Spearman = 0,59) :

| Catégorie | Tronçons × sens | Lecture |
|---|---|---|
| Points chauds confirmés | 9 | les zones de choc |
| Expliqués par l'exploitation | 63 | vibrations fortes, mais normales pour une circulation à 78-85 km/h (à confirmer avec plus de passages à vitesses variées) |
| Anomalies masquées | 7 | niveau absolu modéré mais anormal pour la vitesse ; ex. PK 6 960 à 16 km/h, PK 1 060 et 1 820 sens ouest |

**Système multi-agent embarqué** (prototype, visible dans la carte de présentation, onglet « Agents live » : rejeu animé de la rame et alertes illustrées par type).
* **Principe** :
  * un **agent par capteur** lève des alertes locales : choc, ou z ≥ 2,5 σ par rapport à son jumeau numérique ;
  * un **agent coordinateur** rejoue la nuit dans l'ordre chronologique et recoupe ces alertes avec la géométrie connue de la voiture :
    * les 2 bogies au même PK, bogie de tête en premier → défaut de voie ;
    * toujours le même capteur seul → matériel roulant ;
    * un capteur qui s'écarte des 2 autres de plus de 1 σ sur un passage → quarantaine.
* **Résultat** :
  * 126 alertes locales donnent 78 évènements, dont 13 vus par les 2 bogies ; 10 de ces 13 sont sur les 2 zones de choc habituel ;
  * le coordinateur déclare ces **2 zones priorité 1 dès leur 2ᵉ passage** (23h05 pour PK 5 360) ;
  * le bogie de tête alerte le premier dans 11 cas sur 13 ;
  * les chocs ponctuels isolés sont déclassés : PK 3 980 (une fois, un capteur) ; PK 60 (toujours B2-TM1, donc matériel roulant) ; PK 1 800 (5 fois, mais seulement le bogie B2).
* **Test de panne simulée** (B2-TM2 +60 % à partir du 10ᵉ passage) : **3 fausses zones priorité 1 sans contrôle de cohérence, 0 avec**. Le capteur est mis en quarantaine dès le passage suivant.
* **Limites** :
  * règles écrites à la main (système expert, pas d'apprentissage) ;
  * une seule nuit ;
  * la résolution des fenêtres de 20 m ne vérifie que l'ordre des bogies, pas l'écart de 11 m.

## 5. Réponse à la question data science

**Le jumeau numérique apporte :**
* la normalisation par la vitesse, qui évite d'envoyer la maintenance voie sur des tronçons simplement rapides (avec la réserve du § 4 sur l'effet de la vitesse à lieu égal) ;
* la détection d'anomalies à basse vitesse ;
* un jugement dès le premier passage, compatible avec un fonctionnement embarqué en temps réel ;
* la comparaison sur une même échelle de capteurs dont l'installation diffère (B2-TM1 mesure 11 % de plus que B1-TM2 dans les mêmes conditions).

**La statistique reste plus fiable :**
* pour les **chocs** : le modèle de Vrms lisse les impacts, alors que a_peak, le facteur de crête et la récurrence les détectent directement ;
* pour la **fatigue moteur**, qui dépend du niveau absolu ;
* quand on dispose de nombreux passages comparables ;
* hors du domaine d'apprentissage (nouvelle rame, vitesses non vues).

**Conclusion** : une IA embarquée ne remplace pas à elle seule l'étude statistique, mais les deux sont complémentaires.
* **Statistique** pour les alertes de choc et l'exposition.
* **Jumeau numérique** pour hiérarchiser les interventions sur la voie et détecter les dérives.

## 6. Limites

* **Coordonnées GPS déplacées** :
  * la ligne ne correspond à aucune voie ferrée d'OpenStreetMap ; elle traverse Pau en ligne quasi droite, à travers bâtiments et parcs ;
  * les coordonnées ont vraisemblablement été déplacées par confidentialité ;
  * on ne peut donc pas vérifier sur carte ou image satellite que les zones de choc sont des appareils de voie. L'hypothèse « aiguillage » est à confirmer avec le plan de voie d'Alstom ;
  * les PK restent valables.
* **Repliement spectral** : des composantes au-dessus de 100 Hz se replient sous 100 Hz (visible sur le diagramme de Campbell). La bande 60-95 Hz est donc à lire avec prudence.
* Effet de la vitesse à lieu égal mesuré sur peu de tronçons (voir § 4).
* Une seule nuit et une seule rame : 3 à 4 passages par sens sur la ligne, 1 seul vers le dépôt.
* Résolution GPS d'environ ±5 m, soit 1 à 2 tronçons, améliorée par le consensus entre capteurs.
* Altitude GPS inutilisable (décalage de 6 à 12 m entre boîtiers) : la pente n'est pas prise en compte.
* Orientation des axes inconnue : seuls des indicateurs vectoriels sont utilisés.
* Les boîtiers B2 n'enregistrent pas sous environ 15 km/h : les stations sont sous-représentées.
* Le GPS ne permet pas de distinguer les deux voies : les indicateurs sont donnés par sens.
* Drel est relatif.

## 7. Recommandations de maintenance

1. **Priorité 1 – PK 5 360–5 420** (entrée de la station est). Chocs habituels confirmés par les deux bogies, stables quels que soient les réglages : inspecter l'éventuel appareil de voie (à vérifier sur le plan de voie réel), les joints et éclissages, l'état du rail, et faire un relevé de géométrie.
2. **Priorité 1 – PK 5 560–5 620** (liaison vers le dépôt). Choc à chaque passage : même inspection, à confirmer sur davantage de passages.
3. **Priorité 2** – Chocs ponctuels PK 1 800–1 820 (vus par 2 capteurs, à 83 km/h, et anomalie IA juste à côté dans le sens ouest), puis PK 60, 3 980 et 4 180 : surveillance renforcée.
4. **Priorité 3** – Anomalies IA seules (PK 6 960, 1 060, 680, 140) : contrôle visuel lors de la prochaine tournée.
5. **Matériel roulant** – Au-delà d'environ 74 km/h, la raie de rotation (≈ 0,77 Hz par km/h) traverse une résonance vers 57 Hz, et son énergie est multipliée par 25. Avec les données moteur d'Alstom (rapport de réduction, fréquences propres), il faut vérifier quelle pièce résonne. Si c'est confirmé, deux leviers sont possibles : éviter une vitesse de croisière stabilisée à 74-80 km/h, ou modifier la fréquence propre de la pièce. C'est un enjeu de fatigue moteur.
6. **Surveillance continue** – Suivre dans le temps le résidu z de chaque tronçon : une hausse progressive signale une dégradation de la voie. Garder des seuils statistiques pour les alertes de choc.
7. **Déploiement embarqué** – Architecture proposée : un agent par boîtier, qui n'envoie que ses alertes, et un coordinateur à bord de la rame.
   * Une alerte n'est envoyée à la maintenance voie que si **les deux bogies** la confirment.
   * Le contrôle de cohérence entre capteurs isole un capteur défaillant avant qu'il ne génère de fausses alertes.
   * À valider sur plusieurs nuits et plusieurs rames.
