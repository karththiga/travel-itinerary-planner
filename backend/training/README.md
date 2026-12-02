# Recommendation model training demo

From the repository root, run the following with Python 3.10 or newer.

```sh
python3 backend/training/train.py --output /tmp/explorelanka-training
cat /tmp/explorelanka-training/metrics.json
```

1. Open `backend/training/attractions.csv`. Show the description, manually assigned interests, and fixed train/test split. There are 24 training attractions and eight held-out attractions, with one relevant held-out attraction per interest.
2. Run the training command. It learns word weights from training descriptions and writes them to `model.json`.
3. Show the held-out rankings in `metrics.json`. Hit@1 measures how often the first result is relevant. Precision@3 is the fraction of the first three results that are relevant. Recall@3 is the fraction of all relevant results returned in the first three.
4. Explain that the app currently uses its category-based recommender. This experiment tests whether a model can learn to rank descriptions by interest. Broader evaluation would need more attractions, overlapping themes, and independent judgments of relevance.

With one relevant attraction per interest in this test set, precision@3 can reach at most 0.333 even when the relevant attraction ranks first. The curated examples are a prototype benchmark and give limited evidence about live recommendation quality.
