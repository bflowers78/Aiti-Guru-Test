from sqlalchemy.orm import Session

from app.database.db import with_session
from app.database.models import Nomenclature, Order, OrderItem
from app.exceptions import NomenclatureNotFoundError, OrderNotFoundError, OutOfStockError


@with_session
def add_product_to_order(session: Session, order_id: int, product_id: int, quantity: int) -> None:
    order = session.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise OrderNotFoundError()
    nomenclature = session.query(Nomenclature).filter(Nomenclature.id == product_id).first()
    if not nomenclature:
        raise NomenclatureNotFoundError()
    if nomenclature.quantity < quantity:
        raise OutOfStockError()
    
    order_item = (
        session.query(OrderItem)
        .filter(OrderItem.order_id == order_id, OrderItem.nomenclature_id == product_id)
        .first()
    )
    if order_item:
        order_item.quantity += quantity
    else:
        session.add(
            OrderItem(
                order_id=order_id,
                nomenclature_id=product_id,
                quantity=quantity,
                price=nomenclature.price,
            )
        )
    nomenclature.quantity -= quantity
