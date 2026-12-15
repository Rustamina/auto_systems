from datetime import date
from decimal import Decimal

import pytest

from rates import Quote, RateServiceError, parse_quote


def test_round_half_kopeck_up():
    quote = Quote(date(2026, 12, 10), 100, Decimal("50.2500"))
    assert quote.convert(Decimal(2)) == Decimal("1.01")


@pytest.mark.parametrize("nominal,value", [("0", "50"), ("1", "-1"), ("1", "NaN"), ("1", "oops")])
def test_invalid_quote(nominal, value):
    xml = f"""
    <ValCurs Date="10.12.2026">
        <Valute><CharCode>JPY</CharCode><Nominal>{nominal}</Nominal><Value>{value}</Value></Valute>
    </ValCurs>
    """
    with pytest.raises(RateServiceError):
        parse_quote(xml.encode(), "JPY")


@pytest.mark.parametrize("xml", [b"invalid XML", b'<ValCurs Date="10.12.2026"/>'])
def test_missing_quote(xml):
    with pytest.raises(RateServiceError):
        parse_quote(xml, "JPY")
