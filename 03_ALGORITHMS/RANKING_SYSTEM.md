# Ranking System

## Три понятия
1. Geometric Rank — вычисляемый геометрический класс.
2. User-defined Ranking — пользовательская модель.
3. Geological Order — экспертная геологическая классификация.

Они не взаимозаменяемы.

## Стартовая Geometric Score

$$
GScore=0.7P_L+0.3P_S
$$

`P_L` — процентиль длины, `P_S` — процентиль straightness. Straightness:

$$
S=\frac{D_{endpoints}}{L_{line}}
$$

Обе величины нормируются в [0,1]. Формула — стартовый профиль, не научно установленная модель.

## Классы
- G1 — верхняя треть;
- G2 — средняя треть;
- G3 — нижняя треть.

Квантили зависят от выборки. Для межрегионального сравнения нужен фиксированный профиль с абсолютными порогами или эталонной калибровкой. UI показывает метод классификации.

## User-defined Ranking
Пользователь выбирает признаки, нормализацию, веса, пороги и правила. Профиль имеет ID и версию. Результаты сохраняют ID профиля.

## Geological Order
Назначается экспертом или импортируется. Метаданные: scheme, assigned_by, evidence_source, expert_confidence (optional), notes, assigned_at. Автоматическое назначение порядка только по длине, стабильности или LSM запрещено.

### Tie-aware bounded geometric cohort profile

Candidate for independent review. Use the existing 0.7/0.3 weights. Compute
each input percentile as the mean zero-based position of exact ties divided
by `n-1`; use 0.5 for a singleton. Assign classes by the same tie-aware
percentile of the resulting scores: G1 at or above 2/3, G2 at or above 1/3,
G3 below. Equal scores cannot be split. Record the cohort size, rule,
component percentiles and score. This is a geometric class within the
selected cohort and carries no Geological Order. Check tied, tied-boundary,
singleton and nonfinite fixtures.

Use exact integer midrank and weighted-score numerators to detect ties
and classify thirds without floating point boundary splits. Convert to
display percentiles only after assigning the class.

### User-defined ranking profile 1

A local JSON ranking profile has a nonzero UUID, an integer revision and a
name. It selects one or more distinct measured geometry features from
length in metres, straightness, total deflection in degrees and deflection
per metre. The user supplies positive integer relative weights, a benefit or
cost direction for each feature and either cohort midrank normalization or
fixed lower/upper physical bounds. Fixed normalization clips to [0,1].
A cost reverses the normalized value. Sum weighted terms and divide by the
weight sum. Two explicit normalized thresholds define low, middle and high;
a score exactly on a threshold enters the higher class. Interpret the
shortest decimal representations of validated metrics and settings as
exact rational values. Compute the weighted score and classify it before
rounding it for export. The archive keeps
the full profile, ID/revision, canonical checksum and cohort provenance.
Geometric G1/G2/G3 remains available beside this separate classification.
No rule automatically creates a Geological Order. Check equal values,
singletons, version and schema errors, score thresholds and fixed
normalization across cohorts.

The Desktop **Edit ranking profile** action creates a new UUID at revision 1
or loads an existing profile and saves a new revision with the same UUID.
The editor exposes all supported geometry features, direction, weight,
normalization and the two class thresholds. Save each revision to a new
file. Existing files are preserved.

Choose **Export with ranking profile** in Desktop and open a UTF-8 JSON
document such as the following. Duplicate and unknown fields are rejected.
For cohort midranks, set `normalization` to `cohort` and omit `bounds`.

```json
{
  "schema_version": 1,
  "id": "fdabe270-42c1-4196-916a-ece49eb00b24",
  "revision": 1,
  "title": "Local geometry profile",
  "criteria": [
    {
      "feature": "length_m",
      "direction": "benefit",
      "weight": 4,
      "normalization": "fixed",
      "bounds": [20, 100]
    }
  ],
  "thresholds": [0.35, 0.7]
}
```
