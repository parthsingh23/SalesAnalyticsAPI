from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import func
from sqlmodel import Session, select

from app.cache import TTLCache
from app.database import get_session
from app.models import Sale, User
from app.saleSchema import (
    ByChannel,
    Granularity,
    KPIResponses,
    SalesByCategory,
    SalesByRegionResponses,
    SalesTrendResponse,
    TopProductResponse,
)
from app.security import get_current_user

router = APIRouter(
    prefix="/analytics",
    tags=["Analytics"],
)

ANALYTICS_CACHE_TTL_SECONDS = 60
_analytics_cache = TTLCache(ttl_seconds=ANALYTICS_CACHE_TTL_SECONDS, max_size=256)


def validate_date_range(
    start_date: Optional[date],
    end_date: Optional[date],
):
    if start_date and end_date and start_date > end_date:
        raise HTTPException(
            status_code=400,
            detail="start_date cannot be later than end_date.",
        )


def apply_date_filter(
    query,
    start_date: Optional[date],
    end_date: Optional[date],
):
    if start_date is not None:
        query = query.where(Sale.date >= start_date)

    if end_date is not None:
        query = query.where(Sale.date <= end_date)

    return query


def _set_cache_header(response: Response) -> None:
    response.headers["Cache-Control"] = f"private, max-age={ANALYTICS_CACHE_TTL_SECONDS}"


@router.get(
    "/kpis",
    response_model=KPIResponses,
    summary="Get business KPIs",
    description="Retrieve dashboard KPIs for the selected date range.",
)
def get_kpis(
    response: Response,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
):
    validate_date_range(start_date, end_date)
    _set_cache_header(response)

    cache_key = ("kpis", start_date, end_date)
    hit, cached = _analytics_cache.get(cache_key)
    if hit:
        return cached

    # Single grouped query replaces two separate full-table scans
    query = apply_date_filter(
        select(
            Sale.category,
            func.count(Sale.id).label("sales_records"),
            func.sum(Sale.price_unit * Sale.units_sold).label("revenue"),
            func.sum(Sale.units_sold).label("units_sold"),
        ),
        start_date,
        end_date,
    ).group_by(Sale.category)

    rows = session.exec(query).all()

    sales_records = sum(row.sales_records or 0 for row in rows)
    revenue = sum(row.revenue or 0 for row in rows)
    average_revenue_per_record = revenue / sales_records if sales_records else 0

    if rows:
        top_row = max(rows, key=lambda r: r.units_sold or 0)
        top_category = top_row.category
    else:
        top_category = "N/A"

    result = KPIResponses(
        total_revenue=round(float(revenue), 2),
        sales_records=sales_records,
        average_revenue_per_record=round(float(average_revenue_per_record), 2),
        top_category=top_category,
    )
    _analytics_cache.set(cache_key, result)
    return result


@router.get(
    "/top",
    response_model=list[TopProductResponse],
    summary="Get top-selling products",
    description="Retrieve top-selling products for the selected date range.",
)
def get_top_products(
    response: Response,
    session: Session = Depends(get_session),
    limit: int = Query(default=10, ge=1, le=100),
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    current_user: User = Depends(get_current_user),
):
    validate_date_range(start_date, end_date)
    _set_cache_header(response)

    cache_key = ("top", limit, start_date, end_date)
    hit, cached = _analytics_cache.get(cache_key)
    if hit:
        return cached

    query = select(
        Sale.sku,
        func.sum(Sale.units_sold).label("units_sold"),
    )

    query = apply_date_filter(query, start_date, end_date)

    query = (
        query
        .group_by(Sale.sku)
        .order_by(func.sum(Sale.units_sold).desc())
        .limit(limit)
    )

    results = session.exec(query).all()

    data = [
        TopProductResponse(
            product_id=row[0],
            product_name=None,
            units_sold=row[1],
        )
        for row in results
    ]
    _analytics_cache.set(cache_key, data)
    return data


@router.get(
    "/sales/trend",
    response_model=list[SalesTrendResponse],
    summary="Get sales trend",
    description="Get sales trends grouped by daily, weekly, monthly, or yearly intervals.",
)
def get_sales_trend(
    response: Response,
    session: Session = Depends(get_session),
    granularity: Granularity = Granularity.daily,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    current_user: User = Depends(get_current_user),
):
    validate_date_range(start_date, end_date)
    _set_cache_header(response)

    cache_key = ("trend", granularity.value, start_date, end_date)
    hit, cached = _analytics_cache.get(cache_key)
    if hit:
        return cached

    period_map = {
        Granularity.daily: "day",
        Granularity.weekly: "week",
        Granularity.monthly: "month",
        Granularity.yearly: "year",
    }

    period = period_map[granularity]

    query = select(
        func.date_trunc(period, Sale.date).label("period"),
        func.sum(Sale.units_sold).label("units_sold"),
        func.count(Sale.id).label("sales_records"),
        func.sum(Sale.price_unit * Sale.units_sold).label("total_revenue"),
        func.sum(Sale.delivered_qty).label("total_delivered"),
    )

    query = apply_date_filter(query, start_date, end_date)

    query = query.group_by("period").order_by("period")

    results = session.exec(query).all()

    data = [
        SalesTrendResponse(
            date=row.period.date(),
            sales_records=row.sales_records or 0,
            units_sold=row.units_sold or 0,
            total_revenue=round(float(row.total_revenue or 0), 2),
            total_delivered_qty=row.total_delivered or 0,
        )
        for row in results
    ]
    _analytics_cache.set(cache_key, data)
    return data


@router.get(
    "/sales/by-region",
    response_model=list[SalesByRegionResponses],
    summary="Get sales by region",
    description="Get total units sold grouped by region.",
)
def get_sales_by_region(
    response: Response,
    session: Session = Depends(get_session),
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    current_user: User = Depends(get_current_user),
):
    validate_date_range(start_date, end_date)
    _set_cache_header(response)

    cache_key = ("by-region", start_date, end_date)
    hit, cached = _analytics_cache.get(cache_key)
    if hit:
        return cached

    query = select(Sale.region, func.sum(Sale.units_sold))
    query = apply_date_filter(query, start_date, end_date)
    query = query.group_by(Sale.region).order_by(func.sum(Sale.units_sold).desc())

    results = session.exec(query).all()

    data = [
        SalesByRegionResponses(region=row[0], units_sold=row[1])
        for row in results
    ]
    _analytics_cache.set(cache_key, data)
    return data


@router.get(
    "/sales/by-category",
    response_model=list[SalesByCategory],
    summary="Get sales by category",
    description="Get total units sold grouped by product category.",
)
def get_sales_by_category(
    response: Response,
    session: Session = Depends(get_session),
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    current_user: User = Depends(get_current_user),
):
    validate_date_range(start_date, end_date)
    _set_cache_header(response)

    cache_key = ("by-category", start_date, end_date)
    hit, cached = _analytics_cache.get(cache_key)
    if hit:
        return cached

    query = select(Sale.category, func.sum(Sale.units_sold))
    query = apply_date_filter(query, start_date, end_date)
    query = query.group_by(Sale.category).order_by(func.sum(Sale.units_sold).desc())

    results = session.exec(query).all()

    data = [
        SalesByCategory(category=row[0], units_sold=row[1])
        for row in results
    ]
    _analytics_cache.set(cache_key, data)
    return data


@router.get(
    "/sales/by-channel",
    response_model=list[ByChannel],
    summary="Get sales by channel",
    description="Retrieve revenue, delivered quantity and average selling price grouped by sales channel.",
)
def get_by_channel(
    response: Response,
    session: Session = Depends(get_session),
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    current_user: User = Depends(get_current_user),
):
    validate_date_range(start_date, end_date)
    _set_cache_header(response)

    cache_key = ("by-channel", start_date, end_date)
    hit, cached = _analytics_cache.get(cache_key)
    if hit:
        return cached

    query = select(
        Sale.channel,
        func.sum(Sale.price_unit * Sale.units_sold),
        func.sum(Sale.delivered_qty),
        func.avg(Sale.price_unit),
    )

    query = apply_date_filter(query, start_date, end_date)
    query = query.group_by(Sale.channel)

    results = session.exec(query).all()

    data = [
        ByChannel(
            channel=row[0],
            total_revenue=round(float(row[1] or 0), 2),
            total_delivered_qty=row[2] or 0,
            average_price=round(float(row[3] or 0), 2),
        )
        for row in results
    ]
    _analytics_cache.set(cache_key, data)
    return data
