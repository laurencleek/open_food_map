

import pytest
from src.agent.tools import get_top_restaurants, get_city_stats, get_underrated_restaurants


def test_city_stats_returns_dict():
    stats = get_city_stats("amsterdam")
    assert isinstance(stats, dict)
    assert stats["total_restaurants"] > 0
    assert 0 <= stats["avg_rating"] <= 5


def test_top_restaurants_returns_list():
    results = get_top_restaurants("amsterdam", limit=3)
    assert isinstance(results, list)
    assert len(results) <= 3
    for r in results:
        assert "name" in r
        assert "rating" in r


def test_underrated_returns_positive_residual():
    results = get_underrated_restaurants("amsterdam", limit=3)
    for r in results:
        assert r["hype_residual"] > 0


def test_unsupported_city_raises():
    with pytest.raises(ValueError, match="not supported"):
        get_city_stats("tokyo")