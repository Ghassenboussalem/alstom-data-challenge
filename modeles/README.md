# Modèles entraînés

Écrits par la section 14 du notebook (`av.save_models`), à partir de toutes les fenêtres de 20 m de la campagne (deux rames, 24 août et 29 septembre).

| Fichier | Modèle | Rôle |
|---|---|---|
| `jumeau_numerique.joblib` | Gradient Boosting robuste (perte absolue : prédit la médiane) | **Jumeau numérique retenu** : niveau vibratoire Vrms attendu en fonctionnement normal. L'écart entre mesuré et attendu est l'indicateur d'anomalie |
| `comparaison/reference_loi_puissance_de_la_vitesse.joblib` | Régression log(Vrms) ~ log(vitesse) | Référence physique |
| `comparaison/regression_lineaire_splines.joblib` | Ridge sur splines | Modèle linéaire |
| `comparaison/random_forest.joblib` | Forêt aléatoire (300 arbres) | Modèle comparé |
| `comparaison/gradient_boosting_hgb.joblib` | Gradient Boosting (moindres carrés) | Modèle comparé |

Leurs scores (MAE, RMSE, R² en validation spatiale, sur un exemple de portion, en test temporel et sur des passages jamais vus) sont dans `../outputs/metriques_modeles.csv` et en section 7 du notebook.

**Variables d'entrée** (aucune position sur la ligne, pour ne pas apprendre les défauts de la voie) : vitesse, accélération et sa valeur absolue, sens de circulation, rame, voiture, bogie et moteur du capteur.

## Utiliser le jumeau

```python
import joblib
import pandas as pd
import alstom_vib as av

J = joblib.load("modeles/jumeau_numerique.joblib")
W = pd.read_csv("outputs/fenetres_20m.csv.gz")          # une ligne par capteur, passage et tronçon de 20 m
W = W[W["vrms"] > 0]
X, _ = av.make_features(W, J["cat_levels"])
W["vrms_attendu"] = J["model"].predict(X[J["features"]].to_numpy(float))   # en g
W["ecart"] = W["vrms"] / W["vrms_attendu"]               # 1 = normal pour la vitesse
```

Le dictionnaire contient aussi `resid_median` et `resid_sigma` (pour passer de l'écart au score z utilisé par les agents), `cfg` (réglages du pipeline) et `test_pk` (portion d'exemple du test spatial).
