"""Binding-energy fits and acquisition policies using only episode-visible targets."""

import random

import numpy as np

from analysis.binding_energy import design

from .acquisition_data import BUDGET, design_rank, order_key


class AcquisitionFitError(ValueError):
    """The protocol requires the episode to end as inconclusive."""


class _RankDeficient(AcquisitionFitError):
    """A bootstrap may discard this particular draw and try again."""


def _design_matrix(coordinates):
    return np.asarray([design(*key) for key in coordinates], dtype=float).reshape(-1, 5)


def _coefficients(matrix, targets):
    if len(matrix) < 5:
        raise _RankDeficient("Too few rows for a five-term fit")
    norms = np.linalg.norm(matrix, axis=0)
    if np.any(norms == 0):
        raise _RankDeficient("A design column has zero norm")
    try:
        u, singular, vh = np.linalg.svd(matrix / norms, full_matrices=False)
    except np.linalg.LinAlgError as error:
        raise AcquisitionFitError("SVD did not converge") from error
    if singular[-1] <= 1e-10 * singular[0]:
        raise _RankDeficient("Design rank below five")
    coefficients = (vh.T @ ((u.T @ targets) / singular)) / norms
    if not np.all(np.isfinite(coefficients)):
        raise AcquisitionFitError("Nonfinite fitted coefficients")
    return coefficients


def _visible_arrays(visible):
    coordinates = sorted(visible)
    matrix = _design_matrix(coordinates)
    targets = np.asarray([visible[key] for key in coordinates], dtype=float)
    if not np.all(np.isfinite(targets)):
        raise AcquisitionFitError("Nonfinite visible binding energy")
    return matrix, targets


def fit(visible):
    """Least-squares coefficients in original units from visible {(Z,N): MeV}."""
    return _coefficients(*_visible_arrays(visible))


def _predictions(matrix, coefficients):
    estimates = matrix @ coefficients
    if not np.all(np.isfinite(estimates)):
        raise AcquisitionFitError("Nonfinite predicted binding energy")
    return estimates


def predict(coefficients, coordinates):
    """Total binding energy in MeV, in the caller's coordinate order."""
    return _predictions(_design_matrix(coordinates), coefficients)


def random_choice(candidates, seed):
    """Next unseen coordinate in the episode's fixed hash order."""
    return min(candidates, key=lambda key: (order_key("random", seed, *key), key))


def uncertainty_scores(visible, candidates, seed, step):
    """Bootstrap sample SD in MeV, keyed by unseen coordinates."""
    candidates = sorted(candidates)
    if not candidates or any(key in visible for key in candidates):
        raise ValueError("Provide nonempty, unrevealed acquisition candidates")
    matrix, targets = _visible_arrays(visible)
    # A failed common fit cannot be rescued by discarding bootstrap draws.
    _coefficients(matrix, targets)
    candidate_design = _design_matrix(candidates)
    rng = random.Random(int(order_key("ensemble", seed, step), 16))
    ensemble = []
    for _ in range(1024):
        sample = [rng.randrange(len(targets)) for _ in targets]
        try:
            coefficients = _coefficients(matrix[sample], targets[sample])
        except _RankDeficient:
            continue
        ensemble.append(_predictions(candidate_design, coefficients))
        if len(ensemble) == 32:
            spread = np.std(ensemble, axis=0, ddof=1)
            if not np.all(np.isfinite(spread)):
                raise AcquisitionFitError("Nonfinite ensemble spread")
            return dict(zip(candidates, map(float, spread)))
    raise AcquisitionFitError(f"Only {len(ensemble)} valid bootstrap fits at seed {seed}, step {step}")


def uncertainty_choice(visible, candidates, seed, step):
    spread = uncertainty_scores(visible, candidates, seed, step)
    return min(spread, key=lambda key: (-spread[key], key))


def _fractional_midranks(values):
    if len(values) == 1:
        return np.array([0.5])
    _, inverse, counts = np.unique(values, return_inverse=True, return_counts=True)
    starts = counts.cumsum() - counts
    return (starts + (counts - 1) / 2)[inverse] / (len(values) - 1)


def _action_scores(visible, candidates, seed, step, weights):
    weights = np.asarray(weights, dtype=float)
    if weights.shape != (4,) or not np.all(np.isfinite(weights)):
        raise ValueError("Provide four finite learned-policy weights")
    if not 0 <= step < BUDGET:
        raise ValueError("Step must be a count of reveals before the budget ends")
    spread = uncertainty_scores(visible, candidates, seed, step)
    coordinates = sorted(spread)
    distances = [
        min(abs(z - seen_z) + abs(n - seen_n) for seen_z, seen_n in visible)
        for z, n in coordinates
    ]
    ranks = np.column_stack((_fractional_midranks([spread[k] for k in coordinates]),
                             _fractional_midranks(distances)))
    features = np.column_stack((ranks, ranks * ((BUDGET - step) / BUDGET)))
    logits = features @ weights
    if not np.all(np.isfinite(logits)):
        raise AcquisitionFitError("Nonfinite learned-policy scores")
    return coordinates, features, logits


def learned_choice(visible, candidates, seed, step, weights):
    """Frozen evaluation action. Coordinate order breaks tied logits."""
    coordinates, _, logits = _action_scores(visible, candidates, seed, step, weights)
    return coordinates[int(np.argmax(logits))]


def training_action(visible, candidates, seed, step, weights, rng):
    """Sample from the softmax with the caller's persistent episode RNG."""
    coordinates, features, logits = _action_scores(visible, candidates, seed, step, weights)
    probabilities = np.exp(logits - logits.max())
    probabilities /= probabilities.sum()
    index = rng.choices(range(len(coordinates)), weights=probabilities, k=1)[0]
    log_gradient = features[index] - probabilities @ features
    return coordinates[index], log_gradient


def reinforce_update(weights, log_gradients, rewards):
    """One development-training update for a complete fixed-budget episode."""
    weights = np.asarray(weights, dtype=float)
    gradients = np.asarray(log_gradients, dtype=float)
    rewards = np.asarray(rewards, dtype=float)
    if weights.shape != (4,) or gradients.shape != (BUDGET, 4) or rewards.shape != (BUDGET,):
        raise ValueError("The update requires four weights and one gradient and reward per reveal")
    steps = np.arange(1, BUDGET + 1)
    weighted_rewards = rewards * ((BUDGET - steps + 0.5) / BUDGET)
    returns = np.cumsum(weighted_rewards[::-1])[::-1]
    updated = weights + 0.01 * (returns @ gradients)
    if not np.all(np.isfinite(updated)):
        raise AcquisitionFitError("Nonfinite learned-policy update")
    return updated
