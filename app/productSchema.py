import math

from pydantic import field_validator, model_validator
from sqlmodel import Field, SQLModel


def _clean_non_empty_string(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("This field cannot be empty.")
    if value.lower() == "string":
        raise ValueError("Please provide a valid value instead of 'string'.")
    return value


def _ensure_finite_price(value: float) -> float:
    if not math.isfinite(value):
        raise ValueError("Price must be a finite number.")
    return value


class ProductCreate(SQLModel):
    product_id: str = Field(min_length=3, max_length=20)
    product_name: str = Field(min_length=2, max_length=100)

    brand_name: str = Field(min_length=2, max_length=100)
    brand_desc: str = Field(max_length=500)

    category: str = Field(max_length=100)
    product_size: str = Field(max_length=50)

    currency: str = Field(max_length=10)

    mrp: float = Field(gt=0, le=1_000_000_000)
    sell_price: float = Field(gt=0, le=1_000_000_000)

    @field_validator("mrp", "sell_price")
    @classmethod
    def validate_prices(cls, value: float) -> float:
        return _ensure_finite_price(value)

    @field_validator(
        "product_id",
        "product_name",
        "brand_name",
        "brand_desc",
        "category",
        "product_size",
        "currency",
    )
    @classmethod
    def validate_string_fields(cls, value: str) -> str:
        return _clean_non_empty_string(value)


class ProductBase(SQLModel):
    product_id: str
    product_name: str
    brand_name: str
    brand_desc: str
    category: str
    product_size: str
    currency: str
    mrp: float
    sell_price: float
    discount: int


class ProductRead(ProductBase):
    id: int


class ProductUpdate(SQLModel):
    product_name: str | None = Field(default=None, min_length=2, max_length=100)
    brand_name: str | None = Field(default=None, min_length=2, max_length=100)
    brand_desc: str | None = Field(default=None, max_length=500)
    category: str | None = Field(default=None, max_length=100)
    product_size: str | None = Field(default=None, max_length=50)
    currency: str | None = Field(default=None, max_length=10)
    mrp: float | None = Field(default=None, gt=0, le=1_000_000_000)
    sell_price: float | None = Field(default=None, gt=0, le=1_000_000_000)

    @field_validator("mrp", "sell_price")
    @classmethod
    def validate_optional_prices(cls, value: float | None) -> float | None:
        if value is None:
            return None
        return _ensure_finite_price(value)

    @field_validator(
        "product_name",
        "brand_name",
        "brand_desc",
        "category",
        "product_size",
        "currency",
    )
    @classmethod
    def validate_optional_string_fields(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _clean_non_empty_string(value)

    @model_validator(mode="after")
    def validate_update(self):
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided.")
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("Updated fields cannot be null.")
        return self


class ProductListResponse(SQLModel):
    items: list[ProductRead]
    total: int
