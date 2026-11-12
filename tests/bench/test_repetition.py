from bench.costs import EstimatedCost
from bench.repetition import relative_variation, repeat_until_stable
from bench.runner import MeasurementResult, MeasurementSpec
from minidb.monitor.metrics import CounterSnapshot


def result(repetition: int, transfers: int) -> MeasurementResult:
    counters = CounterSnapshot(
        reads=transfers,
        writes=0,
        read_seeks=0,
        write_seeks=0,
        requests=0,
        hits=0,
        misses=0,
        eviction_writes=0,
        forced_writes=0,
    )
    spec = MeasurementSpec("e", "o", "a", "s", 1, repetition, EstimatedCost(0))
    return MeasurementResult(spec, counters, 0.0, 0, {})


def test_repeat_until_stable_runs_at_least_three_times():
    values = iter((100, 102, 101, 300))
    results = repeat_until_stable(lambda repetition: result(repetition, next(values)))

    assert len(results) == 3
    assert [item.spec.repetition for item in results] == [1, 2, 3]
    assert relative_variation([100, 102, 101]) < 0.05


def test_repeat_until_stable_continues_when_variation_is_high():
    values = iter((100, 120, 100, 101))
    results = repeat_until_stable(
        lambda repetition: result(repetition, next(values)),
        max_repetitions=4,
    )

    assert len(results) == 4
    assert relative_variation([100, 120, 100, 101]) > 0.05
