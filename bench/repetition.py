"""Repetição de medições até estabilidade da métrica principal."""

from collections.abc import Callable

from bench.runner import MeasurementResult


def relative_variation(values: list[int]) -> float:
    """Amplitude relativa à média, com zero estável quando todos os valores são zero."""
    if not values:
        raise ValueError("variação exige ao menos um valor")
    mean = sum(values) / len(values)
    if mean == 0:
        return 0.0 if max(values) == min(values) else float("inf")
    return (max(values) - min(values)) / mean


def repeat_until_stable(
    run: Callable[[int], MeasurementResult],
    *,
    min_repetitions: int = 3,
    max_repetitions: int = 10,
    tolerance: float = 0.05,
) -> list[MeasurementResult]:
    """Repete uma célula até as transferências variarem no máximo pela tolerância."""
    if min_repetitions < 1:
        raise ValueError("min_repetitions deve ser positivo")
    if max_repetitions < min_repetitions:
        raise ValueError("max_repetitions deve ser >= min_repetitions")
    if tolerance < 0:
        raise ValueError("tolerance não pode ser negativa")

    results = []
    for repetition in range(1, max_repetitions + 1):
        results.append(run(repetition))
        if repetition < min_repetitions:
            continue
        transfers = [result.counters.reads + result.counters.writes for result in results]
        if relative_variation(transfers) <= tolerance:
            break
    return results
