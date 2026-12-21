from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from app.novaposhta import (
    City,
    NovaPoshtaClient,
    NovaPoshtaError,
    Warehouse,
    get_np_client,
)

router = APIRouter(prefix="/np", tags=["nova poshta"])

Client = Annotated[NovaPoshtaClient, Depends(get_np_client)]
UNAVAILABLE = "Нова Пошта тимчасово не відповідає. Спробуйте ще раз за хвилину."


@router.get("/cities")
async def cities(client: Client, q: Annotated[str, Query(min_length=2, max_length=50)]) -> list[City]:
    try:
        return await client.search_cities(q.strip())
    except NovaPoshtaError:
        raise HTTPException(status_code=502, detail=UNAVAILABLE) from None


@router.get("/warehouses")
async def warehouses(
    client: Client,
    city_ref: Annotated[str, Query(min_length=1, max_length=64)],
    q: Annotated[str, Query(max_length=50)] = "",
) -> list[Warehouse]:
    try:
        return await client.warehouses(city_ref, q.strip())
    except NovaPoshtaError:
        raise HTTPException(status_code=502, detail=UNAVAILABLE) from None
