from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session, aliased

from app.database.db import with_session
from app.database.models import Category, Client, Nomenclature, Order, OrderItem


# 2.1.
@with_session
def get_client_order_totals(session: Session) -> list[tuple[str, Decimal]]:
    rows = (
        session.query(Client.name, func.sum(OrderItem.quantity * OrderItem.price).label("total"))
        .join(Client.orders)
        .join(Order.items)
        .group_by(Client.id, Client.name)
        .all()
    )
    return [(name, total or Decimal("0")) for name, total in rows]


# 2.2.
@with_session
def get_category_first_level_children_count(session: Session) -> list[tuple[str, int]]:
    rows = (
        session.query(Category.name, func.count())
        .outerjoin(Category.children)
        .group_by(Category.id, Category.name)
        .all()
    )
    return [(name, count or 0) for name, count in rows]


# 2.3.1.
@with_session
def get_top5_products_last_month(session: Session) -> list[tuple[str, str | None, int]]:
    category_root = _category_root_cte()
    last_month_start = datetime.utcnow() - timedelta(days=30)
    stmt = (
        select(
            Nomenclature.name.label("product_name"),
            category_root.c.root_name.label("category_level1"),
            func.sum(OrderItem.quantity).label("total_quantity"),
        )
        .select_from(OrderItem)
        .join(Order, OrderItem.order_id == Order.id)
        .join(Nomenclature, OrderItem.nomenclature_id == Nomenclature.id)
        .outerjoin(category_root, Nomenclature.category_id == category_root.c.id)
        .where(Order.created_at >= last_month_start)
        .group_by(Nomenclature.id, Nomenclature.name, category_root.c.root_name)
        .order_by(func.sum(OrderItem.quantity).desc())
        .limit(5)
    )
    rows = session.execute(stmt).all()
    return [
        (row.product_name, row.category_level1, row.total_quantity or 0)
        for row in rows
    ]

def _category_root_cte():
    anchor = select(
        Category.id,
        Category.name,
        Category.parent_id,
        Category.id.label("root_id"),
        Category.name.label("root_name"),
    ).where(Category.parent_id.is_(None))
    cte = anchor.cte("category_root", recursive=True)
    child = aliased(Category, name="child")
    recursive_part = select(
        child.id,
        child.name,
        child.parent_id,
        cte.c.root_id,
        cte.c.root_name,
    ).select_from(child).where(child.parent_id == cte.c.id)
    return cte.union_all(recursive_part)


# 2.3.2. Анализ и оптимизация запроса 2.3.1 при росте данных (тысячи заказов/день).
#
# Запрос: рекурсивный CTE по дереву категорий + джойны order_item -> orders -> nomenclature,
# фильтр по created_at за месяц, группировка, сортировка по sum(quantity), limit 5.
#
# Оптимизация запроса:
# - Индексы: orders(created_at) — критично для фильтра «последний месяц»; order_item(order_id),
#   order_item(nomenclature_id) — для джойнов и группировки; nomenclature(category_id) —
#   для связи с CTE; category(parent_id) — для рекурсивного CTE.
# - Рекурсивный CTE выполняется при каждом вызове. Если дерево категорий меняется редко —
#   вынести результат в отдельную таблицу (category_id -> root_id/root_name) и обновлять при
#   изменении категорий; в отчёте джойнить по ней вместо CTE.
# - При необходимости — материализованное представление (таблица) «топ-5 за месяц» с
#   периодическим пересчётом (cron/фоновый воркер) вместо расчёта на каждый запрос.
#
# Оптимизация схемы:
# - Денормализация: в nomenclature добавить root_category_id (или root_name), заполнять при
#   создании/изменении категории или номенклатуры. Убирает рекурсию из горячего запроса.
# - Партиционирование таблицы orders по дате (по месяцу/году), если СУБД поддерживает и объём
#   строк большой — ускоряет срезы по created_at и упрощает выгрузку старых данных.
# - Составной индекс (orders.created_at, orders.id) может дать covering index при выборке
#   заказов за период.