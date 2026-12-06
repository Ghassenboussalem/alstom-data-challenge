# Le notebook expliqué, section par section

Fichier : `DataChallenge_Alstom_Vibrations_v2.ipynb` (128 cellules, dont 64 de code).
Tout le code lourd est dans `alstom_vib.py`, la « boîte à outils » : le notebook l'importe (`import alstom_vib as av`) et se lit comme un raisonnement.

> **En une phrase pour le jury :** le notebook va du signal brut à la liste d'interventions ; chaque étape est justifiée, et chaque chiffre est validé sur des données jamais vues.

---

## 0–1. Mode d'emploi et configuration

- Rôle de chaque fichier du projet (notebook, `alstom_vib.py`, `modeles/`, `presentation/`, etc.).
- Pour relancer : `pip install -r requirements.txt`, puis déposer les données dans `data/`.
- Les données Alstom sont confidentielles : elles ne sont pas sur GitHub.

## 2. Chargement des données

- Lecture des CSV des **7 capteurs moteur** : **24,2 millions de mesures à 200 Hz**.
- On ne garde que les colonnes utiles : accéléromètres, GPS, vitesse.

## 3. Qualité et nettoyage

La partie « on ne fait pas confiance aux données brutes ».

- **Temps reconstruit** à 200 Hz : l'horloge du boîtier a des doublons et des sauts.
- **L'accéléromètre corrige le GPS** : quand le GPS dit que la rame roule alors que le capteur ne vibre pas, on croit le capteur. 18 231 points GPS contredits, 4 503 positions corrigées, 13 133 comblées.
- **Preuve que les vibrations viennent de la voie** : les deux bogies, à 11 m l'un de l'autre, ressentent les mêmes chocs au même endroit.

## 4. Analyse exploratoire

Premier regard sur les signaux, la vitesse et la couverture de la ligne.

## 5. Construction de la cible

- **Filtrage** : passe-haut à 2 Hz. On retire la traction, le freinage et la gravité pour ne garder que la vibration subie par le moteur. Ce choix est justifié par les spectres.
- **Découpage** : la ligne est coupée en **590 tronçons de 20 m**. Une « fenêtre » = un capteur qui traverse un tronçon pendant un passage : **63 910 fenêtres**.
- **Indicateurs** par fenêtre : la vibration moyenne (**Vrms**) et le pic (**a_peak**).

## 6. Étude statistique (la méthode « classique »)

- Un **choc** doit être à la fois :
  - **fort** : au-dessus de la médiane + 4 écarts robustes, soit environ 1,23 g ;
  - **impulsif** : facteur de crête ≥ 4 (un pic que le niveau moyen n'explique pas).
- Un choc est **habituel** s'il revient sur au moins 50 % des passages.
- On en tire un score par tronçon : 34 tronçons ont des chocs habituels, 84 une vibration forte récurrente.
- Un **test de robustesse** vérifie que les résultats changent peu quand on modifie les paramètres.

## 7. Jumeau numérique (la partie IA)

C'est le cœur de la question « l'IA apporte-t-elle quelque chose ? ».

- **Ce que fait le modèle** : il apprend la vibration *normale* à partir des conditions de circulation (vitesse, accélération, sens) et de la position du capteur (bogie, moteur).
- **Choix volontaire : aucune variable de position** (pas de PK, pas de coordonnées). Un modèle qui saurait où il se trouve apprendrait les défauts comme « normaux ». La courbure GPS a aussi été retirée : la section montre qu'elle servait d'empreinte de l'endroit.
- **Cinq modèles comparés** : référence « loi de la vitesse », régression linéaire, forêt aléatoire, gradient boosting… Le **gradient boosting robuste** est retenu.
- **Validation honnête**, toujours sur des endroits ou des passages jamais vus :
  - passages jamais vus : **R² = 0,88**, contre 0,45 pour la référence ;
  - portions de 1,2 km retirées une à une : le modèle bat la référence **10 fois sur 10**.
- **Transfert à l'autre rame** : appliqué tel quel, il ne marche pas (R² ≈ 0). Avec un facteur de calibration par capteur, estimé sur la première heure, on remonte à R² = 0,64. Cette limite est écrite dans le notebook.
- **Explicabilité** : SHAP montre que c'est surtout la vitesse qui compte. Le diagramme de Campbell montre une raie de rotation qui s'amplifie au-delà d'environ 74 km/h.

## 8. Détection d'anomalies

- On calcule **z**, l'écart standardisé entre le mesuré et ce que le jumeau attend. **z ≥ 2 = plus fort que prévu pour la vitesse.**
- **Calibration** : 1,6 % de fausses alertes au seuil des agents, 99 % des chocs détectés.
- **Fidélité test-retest** : on coupe les passages en deux moitiés. Le top 20 de l'IA se retrouve à **18 sur 20** d'une moitié à l'autre, contre 10 sur 20 pour le Vrms brut.

## 9. Statistique contre jumeau, tronçon par tronçon

- **11** points chauds confirmés par les deux méthodes.
- **159** tronçons signalés par la statistique seule : expliqués par la vitesse, donc rien à réparer.
- **14** anomalies vues par l'IA seule, masquées dans les valeurs brutes.

## 10. Système multi-agent embarqué

- Un agent par capteur, un coordinateur qui recoupe les alertes : **2 071 alertes → 840 évènements → 9 zones de priorité 1**.
- **Test de panne** : on simule un capteur qui dérive. Sans quarantaine, 7 fausses zones P1 ; avec quarantaine, aucune.

## 11. Top 10 des sites à inspecter (la réponse au client)

- **Le chemin** : les 4 méthodes signalent **238 tronçons**, regroupés en **40 sites candidats**.
- **Le classement** : 4 critères à poids égaux, entre 0 et 1 : sévérité, anomalie pour la vitesse, répétition d'un passage à l'autre, confirmation par les 2 bogies.
- **La décision** dépend du type de problème : un choc mesuré désigne la voie. Résultat : **6 sites à inspecter, 4 à surveiller**.
- **Les preuves** :
  - le tableau de preuves site par site ;
  - la stabilité : si on retire un des 4 critères, 8 à 10 des sites restent dans le top 10 ;
  - le **profil de la ligne** : chocs en rouge au-dessus de l'axe, vibrations anormales en orange en dessous. Une barre haute des deux côtés, au même endroit, c'est la voie (sites 1 à 4) ;
  - l'explication SHAP, site par site.

## 12. Coût de calcul et environnement

- Énergie consommée mesurée avec CodeCarbon.
- Coût du modèle seul (apprentissage, prédiction, taille).
- Volume de données à transmettre : alertes seules contre signal brut.

## 13. Conclusions

- **Où le jumeau apporte ce que la statistique ne donne pas** : il retire l'effet de la vitesse, et son classement se reproduit d'une moitié des passages à l'autre.
- Les limites sont listées (transfert entre rames, effet de la vitesse mesuré sur peu de tronçons, etc.).

## 14. Livrables

- Cartes, exports, modèle sauvegardé dans `modeles/`, synthèse chiffrée.
- La note de synthèse et le tableau de bord sont **générés automatiquement à partir des résultats**, sans chiffres recopiés à la main.

## Annexes A–E

Analyses complémentaires :

- A. les chocs (kurtosis et 2ᵉ accéléromètre) ;
- B. le signal qui porte le mieux la signature de la voie ;
- C. la redondance des indicateurs ;
- D. les deux versions du score statistique ;
- E. trois expériences pour améliorer le jumeau, sans tricher sur la validation.
