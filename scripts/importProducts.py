from pathlib import Path

import pandas as pd
from sqlmodel import Session

from app.database import engine
from app.models import Product

PROJECT_ROOT = Path(__file__).resolve().parents[1]
df = pd.read_csv(PROJECT_ROOT / "data" / "Products.csv")

# Convert MRP to numeric (#REF! becomes NaN)
df["MRP"] = pd.to_numeric(df["MRP"], errors="coerce")

# Remove rows with invalid MRP
df = df.dropna(subset=["MRP"])

# Convert Discount
df["Discount"] = (
    df["Discount"]
    .str.replace("% off", "", regex=False)
    .astype(int)
)

products = [
    Product(
        product_id=row[0],
        product_name=row[1],
        brand_name=row[2],
        brand_desc=row[3],
        category=row[4],
        product_size=row[5],
        currency=row[6],
        mrp=row[7],
        sell_price=row[8],
        discount=row[9],
    )
    for row in df[
        [
            "Product ID",
            "Product Name",
            "BrandName",
            "Brand Desc",
            "Category",
            "Product Size",
            "Currancy",
            "MRP",
            "SellPrice",
            "Discount",
        ]
    ].itertuples(index=False, name=None)
]

BATCH_SIZE = 1000
with Session(engine) as session:
    for start in range(0, len(products), BATCH_SIZE):
        session.add_all(products[start : start + BATCH_SIZE])
        session.commit()

print(f"Imported {len(products)} products successfully!")
