from contextlib import asynccontextmanager
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Path, Query, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from database import Base, Conversion, engine
from metrics import DATABASE_UP, observe_conversion
from rates import RateServiceError, fetch_quote


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    try:
        yield
    finally:
        engine.dispose()


app = FastAPI(
    title="Конвертер валют в рубли",
    description="Расчёт по последнему опубликованному курсу Банка России и история расчётов.",
    version="1.0.0",
    lifespan=lifespan,
)
app.middleware("http")(observe_conversion)


@app.get("/metrics", include_in_schema=False)
def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


class ConversionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    currency: Literal["USD", "EUR", "CNY", "JPY"] = Field(examples=["JPY"])
    amount: Decimal = Field(gt=0, max_digits=10, decimal_places=2, examples=["250.00"])


class ConversionResult(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    amount: Decimal
    currency: str
    rate_date: date = Field(description="Дата курса в публикации Банка России")
    nominal: int = Field(description="Количество единиц валюты в котировке")
    rate_rub: Decimal = Field(description="Курс в рублях за весь номинал")
    total_rub: Decimal = Field(description="Итог в рублях с округлением до копеек")


@app.get(
    "/health",
    summary="Проверить доступность API и таблицы расчётов",
    responses={503: {"description": "База данных недоступна"}},
)
def health() -> dict[str, str]:
    try:
        with Session(engine) as session:
            session.execute(select(Conversion.id).limit(1))
    except SQLAlchemyError as exc:
        DATABASE_UP.set(0)
        raise HTTPException(503, "База данных недоступна.") from exc
    DATABASE_UP.set(1)
    return {"status": "ok"}


@app.post(
    "/conversions",
    status_code=201,
    summary="Пересчитать сумму в рубли",
    responses={502: {"description": "Не удалось получить котировку"}},
)
def create_conversion(request: ConversionRequest) -> ConversionResult:
    try:
        quote = fetch_quote(request.currency)
    except RateServiceError as exc:
        raise HTTPException(502, str(exc)) from exc

    row = Conversion(
        currency=request.currency,
        amount=request.amount,
        rate_date=quote.rate_date,
        nominal=quote.nominal,
        rate_rub=quote.rate_rub,
        total_rub=quote.convert(request.amount),
    )
    with Session(engine) as session:
        session.add(row)
        session.commit()
        return ConversionResult.model_validate(row)


@app.get("/conversions", summary="Посмотреть историю, начиная с последних расчётов")
def list_conversions(
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[ConversionResult]:
    statement = select(Conversion).order_by(Conversion.id.desc()).offset(offset).limit(limit)
    with Session(engine) as session:
        return [ConversionResult.model_validate(row) for row in session.scalars(statement)]


@app.get(
    "/conversions/{conversion_id}",
    summary="Получить сохранённый расчёт",
    responses={404: {"description": "Расчёт не найден"}},
)
def get_conversion(conversion_id: Annotated[int, Path(ge=1)]) -> ConversionResult:
    with Session(engine) as session:
        row = session.get(Conversion, conversion_id)
        if row is None:
            raise HTTPException(404, "Расчёт не найден.")
        return ConversionResult.model_validate(row)
