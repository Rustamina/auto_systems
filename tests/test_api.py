import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

import rates


@pytest.fixture
def client(tmp_path, monkeypatch):
    database_url = f"sqlite:///{tmp_path / 'test.sqlite3'}"
    monkeypatch.setenv("DATABASE_URL", database_url)
    import main

    monkeypatch.setattr(main, "engine", create_engine(database_url))

    def offline(*args, **kwargs):
        raise AssertionError("Тест попытался обратиться к Банку России")

    monkeypatch.setattr(rates.httpx, "get", offline)
    with TestClient(main.app) as test_client:
        yield test_client


def test_conversion_and_history(client, monkeypatch):
    xml = b"""
    <ValCurs Date="10.12.2026">
        <Valute><CharCode>USD</CharCode><Nominal>1</Nominal><Value>90,0000</Value></Valute>
        <Valute><CharCode>JPY</CharCode><Nominal>100</Nominal><Value>51,4517</Value></Valute>
    </ValCurs>
    """
    with monkeypatch.context() as upstream:
        def daily_rates(url, **kwargs):
            assert url == rates.CBR_URL
            return httpx.Response(200, content=xml, request=httpx.Request("GET", url))

        upstream.setattr(rates.httpx, "get", daily_rates)
        response = client.post("/conversions", json={"currency": "JPY", "amount": "250.00"})
        assert response.status_code == 201
        expected = {
            "id": 1,
            "amount": "250.00",
            "currency": "JPY",
            "rate_date": "2026-12-10",
            "nominal": 100,
            "rate_rub": "51.4517",
            "total_rub": "128.63",
        }
        assert response.json() == expected
        second = client.post("/conversions", json={"currency": "USD", "amount": "2"})
        assert second.json()["total_rub"] == "180.00"

    assert client.get("/conversions/1").json() == expected
    assert client.get("/conversions?limit=1").json() == [second.json()]
    assert client.get("/conversions?limit=1&offset=1").json() == [expected]
    assert client.get("/conversions/999").status_code == 404


@pytest.mark.parametrize("currency,amount", [("XXX", "10"), ("EUR", "0"), ("JPY", "-1"), ("USD", "1.123")])
def test_invalid_input(client, currency, amount):
    response = client.post("/conversions", json={"currency": currency, "amount": amount})
    assert response.status_code == 422
    assert client.get("/conversions").json() == []


def test_upstream_timeout_does_not_save_a_conversion(client, monkeypatch):
    def timeout(*args, **kwargs):
        raise httpx.ReadTimeout("Таймаут")

    monkeypatch.setattr(rates.httpx, "get", timeout)
    response = client.post("/conversions", json={"currency": "EUR", "amount": "12.34"})
    assert response.status_code == 502
    assert client.get("/conversions").json() == []


def test_health_checks_database(client):
    import main

    assert client.get("/health").json() == {"status": "ok"}
    with main.engine.begin() as connection:
        connection.execute(text("DROP TABLE conversions"))
    assert client.get("/health").status_code == 503
