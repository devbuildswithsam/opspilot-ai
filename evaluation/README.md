# Evaluation set

Synthetic incidents with known (planted) root causes, used to measure the AI
investigation. Everything here is fictional.

- `scenarios/<NN-name>/`: `incident.json`, generated `logs/`, and a
  hand-written `ground_truth.yaml`.
- `results/<run id>.json` / `.md`: saved evaluation runs
  (`uv run python -m app.ai.evaluation.run` in `backend/`).

See [docs/evaluation.md](../docs/evaluation.md) for the format, the scoring
rubric, and how to add a scenario.
