# Appendix A: Additional design diagrams {-}

![Figure A.1 Backend class diagram](../architecture/uml/class-backend.png){width=16cm}

![Figure A.2 Intelligence service class diagram](../architecture/uml/class-intelligence.png){height=21cm}

![Figure A.3 Mobile app class diagram](../architecture/uml/class-mobile.png){width=16cm}

![Figure A.4 Stored collections (crow's-foot notation)](../architecture/uml/er.png){height=20cm}

![Figure A.5 Sequence diagram: booking and payment](../architecture/uml/sequence-booking.png){width=16cm}

![Figure A.6 Activity diagram: traveller journey](../architecture/uml/activity-journey.png){height=21cm}

# Appendix B: Reproducing the evaluations {-}

All commands run from the `backend` folder. Each writes its results to a JSON file in `intelligence/artifacts`.

: Table B.1 Evaluation commands

| Evaluation | Command | Output |
|---|---|---|
| Relevance labels from reviews | `npm run reviews:convert` | Labelled CSV |
| TabPFN training and test split | `npm run relevance:train` | Model, metrics and calibration predictions |
| Grouped cross-validation | `npm run relevance:cv -- --folds 5` | `cross_validation.json` |
| TabPFN and LightGBM ensembles | `npm run relevance:ensemble -- --tabpfn-model DIR` | `ensemble_eval.json` |
| Five-model comparison, with and without location features | `npm run relevance:compare -- --tabpfn-cache FILE [--without-anchors]` | `model_comparison.json` |
| Live LightGBM model | `npm run relevance:train-live` | Model, metrics and calibration predictions |
| Exposure-fair ranking and MAP-Elites | `npm run ranking:evaluate` | `ranking_eval.json` |
| Conformal coverage | `npm run conformal:evaluate -- --calibration FILE` | Coverage table |
| HGS against GLS | `npm run route:evaluate` | `route_eval.json` |
| Repair against static plans and full replanning | `npm run repair:evaluate` | `repair_eval.json` |
| Assistant retrieval and faithfulness | `npm run assistant:evaluate` | `assistant_eval.json` and a rating sheet |
| Data source citation table | `npm run data:sources` | Printed table |

: Table B.2 Automated test suites

| Part | Command | Tests |
|---|---|---|
| Intelligence service | `.venv-intelligence/bin/python -m pytest intelligence/tests` | 105 (104 passed, 1 opt-in skipped) |
| Backend | `npm test` | 121 passed |
| Mobile app | `flutter test` (in `mobile`) | 23 passed |
