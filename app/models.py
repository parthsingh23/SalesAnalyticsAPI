from datetime import date as dt_date
from sqlmodel import SQLModel, Field


class Sale(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)

    date: dt_date = Field(index=True)

    sku: str = Field(index=True)
    brand: str
    segment: str
    category: str = Field(index=True)
    channel: str = Field(index=True)
    region: str = Field(index=True)
    pack_type: str

    price_unit: float
    promotion_flag: bool

    delivery_days: int
    stock_available: int
    delivered_qty: int
    units_sold: int


class Product(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)

    product_id: str = Field(unique=True, index=True)
    product_name: str = Field(index=True)

    brand_name: str = Field(index=True)
    brand_desc: str

    category: str = Field(index=True)
    product_size: str

    currency: str

    mrp: float
    sell_price: float
    discount: int


class User(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)

    email: str = Field(unique=True, index=True)
    hashed_password: str

    role: str = Field(default="viewer")
