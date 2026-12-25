from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, func, select

from app.database import get_session
from app.models import Product, User
from app.productSchema import (
    ProductCreate,
    ProductListResponse,
    ProductRead,
    ProductUpdate,
)
from app.security import get_current_user, require_admin

router = APIRouter(
    prefix="/products",
    tags=["Products"],
)

SessionDep = Annotated[Session, Depends(get_session)]


def _escape_like(term: str) -> str:
    """Escape SQL LIKE/ILIKE wildcard characters so user input is matched literally."""
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _apply_product_search(statement, search: str | None):
    if not search:
        return statement
    cleaned = search.strip()
    if not cleaned:
        return statement
    search_term = f"%{_escape_like(cleaned)}%"
    return statement.where(
        Product.product_id.ilike(search_term, escape="\\")
        | Product.product_name.ilike(search_term, escape="\\")
        | Product.brand_name.ilike(search_term, escape="\\")
        | Product.category.ilike(search_term, escape="\\")
    )


def get_product_or_404(product_id: int, session: Session) -> Product:
    statement = select(Product).where(Product.id == product_id)
    product = session.exec(statement).first()
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return product


@router.get(
    "/",
    response_model=ProductListResponse,
    summary="Get products",
    description="Get a paginated list of products with optional search.",
)
def get_products(
    session: SessionDep,
    current_user: User = Depends(get_current_user),
    offset: int = Query(
        default=0,
        ge=0,
        description="Number of products to skip.",
    ),
    limit: int = Query(
        default=100,
        ge=1,
        le=500,
        description="Number of products to return.",
    ),
    search: str | None = Query(
        default=None,
        max_length=100,
        description="Search by product ID, product name, brand name, or category.",
    ),
):
    # Fetch items and total count in a single query using a window function
    products_statement = _apply_product_search(
        select(Product, func.count().over().label("total_count")),
        search,
    )
    products_statement = (
        products_statement
        .order_by(Product.id)
        .offset(offset)
        .limit(limit)
    )

    rows = session.exec(products_statement).all()

    if rows:
        products = [row[0] for row in rows]
        total = rows[0][1]
    else:
        products = []
        # If offset is past the end (or no matches), fall back to COUNT(*)
        if offset == 0:
            total = 0
        else:
            count_statement = _apply_product_search(
                select(func.count()).select_from(Product),
                search,
            )
            total = session.exec(count_statement).one()

    return {
        "items": products,
        "total": total,
    }


@router.get(
    "/{product_id}",
    response_model=ProductRead,
    summary="Get product by ID",
    description="Retrieve detailed information for a specific product using its database ID.",
)
def get_product(
    product_id: int,
    session: SessionDep,
    current_user: User = Depends(get_current_user),
):
    return get_product_or_404(product_id, session)


@router.post(
    "/",
    response_model=ProductRead,
    status_code=201,
    summary="Create a new product",
    description="Create a new product in the database. Product IDs must be unique.",
)
def create_product(
    product: ProductCreate,
    session: SessionDep,
    current_user: User = Depends(require_admin),
):
    existing_product = session.exec(
        select(Product).where(Product.product_id == product.product_id)
    ).first()
    if existing_product:
        raise HTTPException(
            status_code=409,
            detail="A product with this product id already exists.",
        )

    mrp = Decimal(str(product.mrp))
    sell_price = Decimal(str(product.sell_price))

    if sell_price > mrp:
        raise HTTPException(
            status_code=400,
            detail="Selling price cannot be greater than MRP.",
        )

    discount = round(((mrp - sell_price) / mrp) * 100)

    payload = product.model_dump()
    payload["mrp"] = mrp
    payload["sell_price"] = sell_price
    db_product = Product(**payload, discount=discount)
    session.add(db_product)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(
            status_code=409,
            detail="A product with this product id already exists.",
        )
    session.refresh(db_product)
    return db_product


@router.put(
    "/{product_id}",
    response_model=ProductRead,
    summary="Update a product",
    description="Update one or more fields of an existing product using its database ID.",
)
def update_product(
    product_id: int,
    product: ProductUpdate,
    session: SessionDep,
    current_user: User = Depends(require_admin),
):
    db_product = get_product_or_404(product_id, session)

    update_data = product.model_dump(exclude_unset=True)
    if "mrp" in update_data:
        update_data["mrp"] = Decimal(str(update_data["mrp"]))
    if "sell_price" in update_data:
        update_data["sell_price"] = Decimal(str(update_data["sell_price"]))
    db_product.sqlmodel_update(update_data)

    if "sell_price" in update_data or "mrp" in update_data:
        if db_product.sell_price > db_product.mrp:
            raise HTTPException(
                status_code=400,
                detail="Selling Price cannot be greater than MRP",
            )
        db_product.discount = round(
            ((db_product.mrp - db_product.sell_price) / db_product.mrp) * 100
        )

    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(
            status_code=409,
            detail="Product update conflicts with existing data.",
        )
    session.refresh(db_product)

    return db_product


@router.delete(
    "/{product_id}",
    summary="Delete a product",
    description="Delete a product from the database using its database ID.",
)
def delete_product(
    product_id: int,
    session: SessionDep,
    current_user: User = Depends(require_admin),
):
    product = get_product_or_404(product_id, session)
    session.delete(product)
    session.commit()

    return {"message": "Product deleted successfully"}
