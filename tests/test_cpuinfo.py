from jazz_scribe.cpuinfo import physical_cpu_count


def test_physical_cpu_count_positive() -> None:
    n = physical_cpu_count()
    assert isinstance(n, int)
    assert n >= 1
