"""Reproduce the Wuhan 120-candidate hotspot rankings."""
import argparse
from pathlib import Path

import numpy as np
from scipy.stats import rankdata
from sklearn.ensemble import HistGradientBoostingRegressor
from threadpoolctl import threadpool_limits

from core import DATA, HERE, alternative_pool, inputs, order, read_inputs, write

CUTOFFS = (1995, 2000, 2005, 2010)
POOL_SIZE = 120


def forecast(cutoff, ids, epochs):
    known = [year for year in epochs if year + 5 <= cutoff]
    x, priority, _, _ = epochs[cutoff]
    candidates = order(priority, ids)[:POOL_SIZE]
    train, ranks = [], []
    for year in known:
        features, proposal, ranks_in_year, _ = epochs[year]
        pool = order(proposal, ids)[:POOL_SIZE]
        train.append(features[pool])
        ranks.append(ranks_in_year[pool])
    model = HistGradientBoostingRegressor(
        loss="poisson", max_iter=95, max_leaf_nodes=7, min_samples_leaf=12,
        l2_regularization=3, early_stopping=False, random_state=84,
    )
    model.fit(np.concatenate(train), np.exp(-np.concatenate(ranks) / 18))
    candidate_scores = model.predict(x[candidates])
    scores = priority.copy()
    scores[candidates] = (
        1 + .8 * rankdata(candidate_scores) / POOL_SIZE + .2 * priority[candidates]
    )
    return scores, candidates


def run(output):
    ids, epochs = inputs()
    data_ids, xy, *_ = read_inputs(DATA)
    np.testing.assert_array_equal(ids, data_ids)
    epochs = alternative_pool(epochs, xy, ids)

    metrics = []
    for t in CUTOFFS:
        scores, pool = forecast(t, ids, epochs)
        observed = epochs[t][3]
        observed_order = order(observed, ids)
        forecast_order = order(scores, ids)
        top10 = observed_order[:10]
        assert np.isin(forecast_order[:10], pool).all()
        metrics.append(dict(
            cutoff_year=t, first_year=t+1, last_year=t+5, evaluated_grids=len(ids),
            candidate_grids=len(pool), actual_top10_in_candidates=int(np.isin(top10, pool).sum()),
            hits_top10=int(np.isin(top10, forecast_order[:10]).sum()),
            hits_top30=int(np.isin(top10, forecast_order[:30]).sum()),
            hits_top50=int(np.isin(top10, forecast_order[:50]).sum()),
        ))

    hidden = {year:(x, p, r[::-1], y[::-1]) if year+5>t else (x, p, r, y)
              for year, (x,p,r,y) in epochs.items()}
    alternative, alternative_pool_ids = forecast(t, ids, hidden)
    np.testing.assert_array_equal(scores, alternative)
    np.testing.assert_array_equal(pool, alternative_pool_ids)

    initial_rank = order(epochs[t][1], ids).argsort()+1
    observed_rank = observed_order.argsort()+1
    ranking = [dict(
        grid_id=ids[i], cutoff_year=t, hotspot_rank=j, candidate_rank=int(initial_rank[i]),
        in_candidate_pool=int(initial_rank[i]<=POOL_SIZE), hotspot_score=float(scores[i]),
        obs_km2=float(observed[i]), observed_rank=int(observed_rank[i]),
        observed_top10=int(observed_rank[i]<=10),
    ) for j,i in enumerate(forecast_order,1)]
    output.mkdir(parents=True, exist_ok=True)
    write(output / "metrics.csv", metrics)
    write(output / "ranking.csv", ranking)
    write(output / "top10.csv", ranking[:10])
    write(output / "observed_top10_audit.csv", sorted(
        (row for row in ranking if row["observed_top10"]), key=lambda row:row["observed_rank"]))
    print(metrics[-1])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE / "out")
    options = parser.parse_args()
    with threadpool_limits(limits=2):
        run(options.output)
