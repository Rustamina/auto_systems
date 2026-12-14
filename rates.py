from dataclasses import dataclass
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from xml.etree import ElementTree

import httpx


CBR_URL = "https://www.cbr.ru/scripts/XML_daily.asp"


class RateServiceError(Exception):
    """Банк России недоступен или прислал неполную котировку."""


@dataclass(frozen=True)
class Quote:
    rate_date: date
    nominal: int
    rate_rub: Decimal

    def convert(self, amount: Decimal) -> Decimal:
        total = amount * self.rate_rub / self.nominal
        return total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def parse_quote(xml: bytes, currency: str) -> Quote:
    try:
        root = ElementTree.fromstring(xml)
        rate_date = datetime.strptime(root.attrib["Date"], "%d.%m.%Y").date()
        entry = next(item for item in root.findall("Valute") if item.findtext("CharCode") == currency)
        nominal = int(entry.findtext("Nominal", ""))
        rate = Decimal(entry.findtext("Value", "").replace(",", "."))
        if nominal < 1 or not rate.is_finite() or rate <= 0:
            raise ValueError("Некорректная котировка")
        return Quote(rate_date, nominal, rate)
    except (ElementTree.ParseError, KeyError, ValueError, StopIteration, InvalidOperation) as exc:
        raise RateServiceError("В ответе Банка России отсутствует корректная котировка.") from exc


def fetch_quote(currency: str) -> Quote:
    try:
        response = httpx.get(CBR_URL, timeout=8.0, follow_redirects=True)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise RateServiceError("Не удалось получить курсы Банка России.") from exc
    return parse_quote(response.content, currency)
