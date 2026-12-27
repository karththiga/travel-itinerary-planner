::: {custom-style="Title"}
ExploreLanka: A Context-Aware Itinerary Planning System for Sri Lanka
:::

::: {custom-style="Subtitle"}
Final Year Project Report
:::

::: {custom-style="Centered"}
[Student name] · [Student ID]

[Degree programme]

[Department, University]

Supervisor: [Supervisor name]

[Month Year]
:::

# Declaration {.unnumbered}

[Replace with your university's declaration wording. For example: I declare that this report is my own work, that it has not been submitted for any other degree, and that all sources are acknowledged.]

Signature: ____________________ Date: ____________

# Acknowledgements {.unnumbered}

[Add your acknowledgements here: your supervisor, the people who helped test the system, and anyone else you wish to thank.]

# Abstract {.unnumbered}

Planning a multi-day trip in Sri Lanka means choosing attractions that match personal interests and fitting them into days limited by opening hours, travel times, budget and weather. Tourism recommender systems address parts of this problem, but the literature reports six open gaps, among them cold-start relevance, popularity bias and in-trip adaptation. This project designs, builds and evaluates ExploreLanka, a mobile itinerary planner for Sri Lanka with a Flutter app, a Node.js and MongoDB backend, a React administration dashboard and a Python intelligence service.

The intelligence service combines techniques that, as far as the review could identify, have not previously been applied together to tourist itinerary planning: a fine-tuned TabPFN model for cold-start relevance, Plackett-Luce ranking and MAP-Elites for fair and varied shortlists, conformal prediction for calibrated suitability, Hybrid Genetic Search for day planning, CP-SAT minimum-perturbation repair for disruptions during a trip, and a retrieval-augmented assistant.

Each component was evaluated offline against established baselines on a catalogue of 353 attractions in 25 districts. On 7,500 review-derived labels, with features for distance to the traveller's other visits, TabPFN reached a cross-validated ROC AUC of 0.732 (95% CI 0.716–0.746), against 0.582 for Sentence-BERT similarity; LightGBM was statistically tied and fast enough to rank the live app. Plackett-Luce raised the share of traveller profiles within the exposure-fairness band from 11% to 69–81% for about 3% nDCG. Hybrid Genetic Search travelled 9.6–19.3% less than OR-Tools Guided Local Search in the same time. Repair kept every plan feasible and changed 0.14–0.43 unaffected visits per disruption, against 4.3–7.4 for full replanning. The labels are proxies and no traveller study has yet been run, so a user study is planned to validate these results.

**Keywords:** tourism recommender systems, itinerary planning, TabPFN, exposure fairness, quality-diversity, conformal prediction, Hybrid Genetic Search, CP-SAT, retrieval-augmented generation, Sri Lanka


```{=openxml}
<w:p><w:pPr><w:pStyle w:val="TOCHeading"/></w:pPr><w:r><w:t>Contents</w:t></w:r></w:p>
<w:p><w:r><w:fldChar w:fldCharType="begin" w:dirty="true"/></w:r><w:r><w:instrText xml:space="preserve"> TOC \o "1-2" \h \z \u </w:instrText></w:r><w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>Right-click here and choose Update Field to build the table of contents.</w:t></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r></w:p>
```
