from contextlib import asynccontextmanager
import logging
from math import isfinite
from pathlib import Path
from typing import Annotated, Literal

import numpy as np
import psycopg
import tensorflow as tf
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


MODEL_NAME = "ann_100_50_cepheli"
MODEL_DIR = Path(__file__).resolve().parent / "models" / MODEL_NAME
WEB_DIR = Path(__file__).resolve().parent / "web"
LOGGER = logging.getLogger(__name__)
CATEGORICAL_FIELDS = ("district", "neighborhood", "heating_type", "usage_status", "deed_status")
ORIENTATION_COLUMNS = {
    "North": "cephe_kuzey",
    "South": "cephe_guney",
    "East": "cephe_dogu",
    "West": "cephe_bati",
}

PositiveInt = Annotated[int, Field(gt=0, le=2**31 - 1)]
NonnegativeInt = Annotated[int, Field(ge=0, le=2**31 - 1)]
PositiveArea = Annotated[float, Field(gt=0)]


class PropertyInput(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)

    district: Annotated[str, Field(min_length=1)]
    neighborhood: Annotated[str, Field(min_length=1)]
    rooms: PositiveInt
    halls: NonnegativeInt
    gross_sqm: PositiveArea
    net_sqm: PositiveArea
    building_age: NonnegativeInt
    total_floors: PositiveInt | None = None
    bathroom_count: PositiveInt | None = None
    floor: int | None = None
    floor_category: str | None = None
    heating_type: str | None = None
    usage_status: str | None = None
    deed_status: str | None = None
    furnished: bool = False
    is_in_complex: bool = False
    credit_eligible: bool = False
    exchange: bool = False
    orientation: list[Literal["North", "South", "East", "West"]] | None = Field(
        default=None, max_length=2,
    )

    @field_validator("orientation")
    @classmethod
    def check_orientation(cls, value):
        directions = set(value or [])
        if len(directions) != len(value or []):
            raise ValueError("Aynı cephe birden fazla seçilemez.")
        if directions in ({"North", "South"}, {"East", "West"}):
            raise ValueError("Karşılıklı cepheler birlikte seçilemez.")
        return value

    @model_validator(mode="after")
    def check_area(self):
        if self.net_sqm > self.gross_sqm:
            raise ValueError("Net alan brüt alandan büyük olamaz.")
        return self


class Prediction(BaseModel):
    model: str
    predicted_price_tl: float


class PriceModel:
    def __init__(self, model_dir: Path):
        # Sütun adları bu projede object dizi olarak kaydedildi.
        with np.load(model_dir / "onisleme.npz", allow_pickle=True) as metadata:
            self.columns = metadata["sutunlar"].tolist()
            self.numeric_stats = list(zip(
                metadata["sayisal_sutunlar"].tolist(),
                metadata["ortalama"].tolist(),
                metadata["standart_sapma"].tolist(),
            ))
            self.medians = dict(zip(
                metadata["medyan_sutunlar"].tolist(), metadata["medyanlar"].tolist()
            ))
            self.price_scale = metadata["fiyat_olcegi"].item()

        checkpoint_path = tf.train.latest_checkpoint(str(model_dir))
        if checkpoint_path is None:
            raise FileNotFoundError(f"Model checkpoint'i bulunamadı: {model_dir}")

        checkpoint = tf.train.Checkpoint(
            w1=tf.Variable(tf.zeros((len(self.columns), 100))),
            b1=tf.Variable(tf.zeros(100)),
            w2=tf.Variable(tf.zeros((100, 50))),
            b2=tf.Variable(tf.zeros(50)),
            w3=tf.Variable(tf.zeros((50, 1))),
            b3=tf.Variable(tf.zeros(1)),
        )
        checkpoint.restore(checkpoint_path).assert_consumed()
        self.w1, self.b1 = checkpoint.w1, checkpoint.b1
        self.w2, self.b2 = checkpoint.w2, checkpoint.b2
        self.w3, self.b3 = checkpoint.w3, checkpoint.b3

    def prepare(self, home: PropertyInput) -> np.ndarray:
        # Kat bilgileri, toplam kat sayısına medyan atanmadan önce türetilir.
        features = {
            "furnished": home.furnished,
            "is_in_complex": home.is_in_complex,
            "credit_eligible": home.credit_eligible,
            "exchange": home.exchange,
            "is_top_floor": home.floor_category == "Top Floor"
            or (home.floor is not None and home.floor == home.total_floors),
            "is_ground_floor": home.floor_category == "Ground Floor" or home.floor == 0,
        }

        for column, mean, std in self.numeric_stats:
            value = getattr(home, column)
            if value is None:
                value = self.medians[column]
            features[column] = (value - mean) / std

        for column in CATEGORICAL_FIELDS:
            value = getattr(home, column)
            if value is not None:
                features[f"{column}_{value}"] = 1

        directions = home.orientation or []
        for direction in directions:
            features[ORIENTATION_COLUMNS[direction]] = 1
        features["cephe_unknown"] = int(not directions)

        # Eğitimde görülmeyen kategoriler kayıtlı sütunlara karşılık gelmez.
        with np.errstate(over="ignore"):
            return np.asarray([[features.get(column, 0) for column in self.columns]], dtype=np.float32)

    def predict(self, home: PropertyInput) -> float:
        inputs = self.prepare(home)
        x = tf.nn.relu(tf.matmul(inputs, self.w1) + self.b1)
        x = tf.nn.relu(tf.matmul(x, self.w2) + self.b2)
        output = (tf.matmul(x, self.w3) + self.b3).numpy().item()
        return output * self.price_scale


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.price_model = PriceModel(MODEL_DIR)
    with psycopg.connect(connect_timeout=3) as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS predictions (
                id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                created_at timestamptz NOT NULL DEFAULT now(),
                model text NOT NULL,
                input jsonb NOT NULL,
                predicted_price_tl double precision NOT NULL
            )
        """)
    yield


app = FastAPI(
    title="İstanbul Konut Fiyat Tahmini",
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)
app.mount("/assets", StaticFiles(directory=WEB_DIR), name="assets")


@app.exception_handler(RequestValidationError)
async def invalid_request(_: Request, exc: RequestValidationError):
    details = [
        {key: error[key] for key in ("loc", "msg", "type")}
        for error in exc.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": details})


@app.get("/health")
def health():
    try:
        with psycopg.connect(connect_timeout=3) as connection:
            connection.execute("SELECT 1")
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="Veritabanına ulaşılamıyor.") from exc
    return {"status": "ok", "model": MODEL_NAME}


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(WEB_DIR / "index.html")


@app.get("/options", include_in_schema=False)
def options(request: Request):
    columns = request.app.state.price_model.columns
    return {
        field: [column[len(field) + 1:] for column in columns if column.startswith(field + "_")]
        for field in CATEGORICAL_FIELDS
    }


@app.post("/predict", response_model=Prediction)
def predict(home: PropertyInput, request: Request) -> Prediction:
    price = request.app.state.price_model.predict(home)
    if not isfinite(price):
        raise HTTPException(status_code=422, detail="Bu değerlerle sonlu bir fiyat hesaplanamadı.")
    try:
        with psycopg.connect(connect_timeout=3) as connection:
            connection.execute(
                "INSERT INTO predictions (model, input, predicted_price_tl) VALUES (%s, %s, %s)",
                (MODEL_NAME, Jsonb(home.model_dump(mode="json")), price),
            )
    except psycopg.Error as exc:
        LOGGER.exception("Tahmin veritabanına kaydedilemedi")
        raise HTTPException(status_code=503, detail="Tahmin kaydedilemedi. Tekrar deneyin.") from exc
    return Prediction(model=MODEL_NAME, predicted_price_tl=price)
