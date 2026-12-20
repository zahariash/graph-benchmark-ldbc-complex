from __future__ import annotations

import pytest

import query


@pytest.fixture(scope="session")
def conn():
    conn = query.connect()
    yield conn
    conn.close()


def test_benchmark_query1(benchmark, conn, check_result):
    result = benchmark(query.run_query1, conn)
    check_result("ic1", result)


def test_benchmark_query2(benchmark, conn, check_result):
    result = benchmark(query.run_query2, conn)
    check_result("ic2", result)


def test_benchmark_query3(benchmark, conn, check_result):
    result = benchmark(query.run_query3, conn)
    check_result("ic3", result)


def test_benchmark_query4(benchmark, conn, check_result):
    result = benchmark(query.run_query4, conn)
    check_result("ic4", result)


def test_benchmark_query5(benchmark, conn, check_result):
    result = benchmark(query.run_query5, conn)
    check_result("ic5", result)


def test_benchmark_query6(benchmark, conn, check_result):
    result = benchmark(query.run_query6, conn)
    check_result("ic6", result)


def test_benchmark_query7(benchmark, conn, check_result):
    result = benchmark(query.run_query7, conn)
    check_result("ic7", result)


def test_benchmark_query8(benchmark, conn, check_result):
    result = benchmark(query.run_query8, conn)
    check_result("ic8", result)


def test_benchmark_query9(benchmark, conn, check_result):
    result = benchmark(query.run_query9, conn)
    check_result("ic9", result)


def test_benchmark_query10(benchmark, conn, check_result):
    result = benchmark(query.run_query10, conn)
    check_result("ic10", result)


def test_benchmark_query11(benchmark, conn, check_result):
    result = benchmark(query.run_query11, conn)
    check_result("ic11", result)


def test_benchmark_query12(benchmark, conn, check_result):
    result = benchmark(query.run_query12, conn)
    check_result("ic12", result)


def test_benchmark_query13(benchmark, conn, check_result):
    result = benchmark(query.run_query13, conn)
    check_result("ic13", result)


def test_benchmark_query14(benchmark, conn, check_result):
    result = benchmark(query.run_query14, conn)
    check_result("ic14", result)
