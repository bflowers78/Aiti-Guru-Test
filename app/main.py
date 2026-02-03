from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from app.exceptions import (
    NomenclatureNotFoundError,
    OrderNotFoundError,
    OutOfStockError,
)
from app.services.order import add_product_to_order

app = FastAPI()


class AddItemBody(BaseModel):
    product_id: int
    quantity: int


@app.post("/orders/{order_id}/items")
def add_item_to_order(order_id: int, body: AddItemBody) -> dict:
    try:
        add_product_to_order(order_id=order_id, product_id=body.product_id, quantity=body.quantity)
        return {"status": "ok"}
    except OrderNotFoundError:
        raise HTTPException(status_code=404, detail="Order not found")
    except NomenclatureNotFoundError:
        raise HTTPException(status_code=404, detail="Product not found")
    except OutOfStockError:
        raise HTTPException(status_code=400, detail="Product out of stock")
