"""Adicional na pizza toda ou só numa metade (ou só num sabor do meio a meio), e borda em negrito no cupom."""
from decimal import Decimal

import pytest

from app.extensions import db
from app.models import Addon, Border, Category, Order
from app.services.costs import Menu, cost_of
from app.services.menu_data import data_from_db
from app.services.pricing import OrderError, price_item
from tests.test_admin import admin, panel  # noqa: F401


def premium():
    return Category.query.filter_by(slug="premium").one()


def price(product, label):
    return Decimal(str(next(v.price for v in product.variants if v.label == label)))


@pytest.fixture
def bacon(tenant):
    a = Addon.query.filter_by(tenant_id=tenant.id, name="Bacon").one()  # inteira 20,00 / broto 13,00 (cardapio.json)
    a.price_whole_side, a.price_half_side = Decimal("11.00"), Decimal("7.00")
    db.session.commit()
    return a


def item(category, label, flavors, addons, **extra):
    return {"category_id": category.id, "variant": label, "flavors": [p.id for p in flavors], "quantity": 1,
            "addons": addons, **extra}


def test_whole_pizza_keeps_the_old_price_and_text(tenant, bacon):
    c = premium()
    p = c.products[0]
    line = price_item(tenant, item(c, "Inteira", [p], [{"id": bacon.id, "qty": 1}]))
    assert line["unit_price"] == price(p, "Inteira") + Decimal("20.00")
    assert line["addon_names"] == "1x Bacon"


def test_half_on_single_flavor_pizza(tenant, bacon):
    c = premium()
    p = c.products[0]
    line = price_item(tenant, item(c, "Inteira", [p], [{"id": bacon.id, "qty": 1, "part": "meia"}]))
    assert line["unit_price"] == price(p, "Inteira") + Decimal("11.00")
    assert line["addon_names"] == "1x Bacon (só em meia pizza)"
    broto = price_item(tenant, item(c, "Broto", [p], [{"id": bacon.id, "qty": 1, "part": "meia"}]))
    assert broto["unit_price"] == price(p, "Broto") + Decimal("7.00")


def test_half_on_one_flavor_of_a_half_and_half(tenant, bacon):
    c = premium()
    a, b = c.products[0], c.products[1]
    line = price_item(tenant, item(c, "Inteira", [a, b], [
        {"id": bacon.id, "qty": 1, "part": 1},
        {"id": bacon.id, "qty": 1, "part": 1},  # mesmo lugar: soma
        {"id": bacon.id, "qty": 1},
    ]))
    assert line["unit_price"] == max(price(a, "Inteira"), price(b, "Inteira")) + 2 * Decimal("11.00") + Decimal("20.00")
    assert line["addon_names"] == f"2x Bacon (só na metade {b.name}), 1x Bacon"


def test_half_without_price_is_refused(tenant, bacon):
    c = premium()
    p = c.products[0]
    bacon.price_half_side = None  # broto sem opção de metade
    db.session.commit()
    with pytest.raises(OrderError, match="não tem a opção só na metade em Broto"):
        price_item(tenant, item(c, "Broto", [p], [{"id": bacon.id, "qty": 1, "part": "meia"}]))


@pytest.mark.parametrize("flavors,part,error", [
    (2, "meia", "escolha em qual sabor"),  # meio a meio precisa dizer o sabor
    (1, 0, "Adicional inválido"),  # pizza de 1 sabor não tem “sabor 0”
    (2, 2, "Adicional inválido"),  # só há os sabores 0 e 1
    (2, "esquerda", "Adicional inválido"),
])
def test_invalid_parts(tenant, bacon, flavors, part, error):
    c = premium()
    with pytest.raises(OrderError, match=error):
        price_item(tenant, item(c, "Inteira", c.products[:flavors], [{"id": bacon.id, "qty": 1, "part": part}]))


def test_limit_of_five_counts_halves_too(tenant, bacon):
    c = premium()
    with pytest.raises(OrderError, match="no máximo 5"):
        price_item(tenant, item(c, "Inteira", c.products[:1], [{"id": bacon.id, "qty": 3}, {"id": bacon.id, "qty": 3, "part": "meia"}]))


def test_menu_data_sends_half_prices(tenant, bacon):
    d = data_from_db(tenant, order_url="/x", assets={})
    a = next(x for x in d["addons"] if x["id"] == bacon.id)
    assert (a["side_whole"], a["side_half"]) == (11.0, 7.0)
    other = next(x for x in d["addons"] if x["id"] != bacon.id)
    assert other["side_whole"] is None and other["side_half"] is None


def test_owner_sets_and_clears_half_prices(panel, tenant):
    a = Addon.query.filter_by(tenant_id=tenant.id, name="Milho").one()
    form = {f"addon-whole-{a.id}": "10,00", f"addon-half-{a.id}": "7,00", f"addon-name-{a.id}": "Milho",
            f"addon-active-{a.id}": "on", f"addon-whole-side-{a.id}": "6,00", f"addon-half-side-{a.id}": ""}
    panel.post("/snep/admin/extras", data=form)
    db.session.refresh(a)
    assert a.price_whole_side == Decimal("6.00") and a.price_half_side is None
    panel.post("/snep/admin/extras/adicional/novo", data={"name": "Ninho", "price_whole": "12", "price_half": "8",
                                                           "price_whole_side": "7", "price_half_side": ""})
    new = Addon.query.filter_by(tenant_id=tenant.id, name="Ninho").one()
    assert new.price_whole_side == Decimal("7.00") and new.price_half_side is None
    html = panel.get("/snep/admin/extras").get_data(as_text=True)
    assert f'name="addon-whole-side-{a.id}" value="6,00"' in html


def test_cost_uses_the_half_price(tenant, bacon):
    c = premium()
    c.cost_percent = Decimal("50")
    db.session.commit()
    p = c.products[0]
    menu = Menu(tenant)
    plain = cost_of(menu, c.id, "Inteira", [(p.id, 1)])
    half = cost_of(menu, c.id, "Inteira", [(p.id, 1)], addon_names="1x Bacon (só em meia pizza)")
    assert half - plain == Decimal("5.50")  # 50% de 11,00


def test_receipt_bold_border_and_half_addon(panel, open_store, bacon):
    c = premium()
    a, b = c.products[0], c.products[1]
    border = next(x for x in Border.query.filter_by(active=True) if x.allowed_for("premium", "Inteira"))
    r = panel.post("/snep/api/pedido", json={
        "withdraw": True, "customer_name": "Ana", "customer_phone": "11999990000", "payment_method": "Pix",
        "items": [item(c, "Inteira", [a, b], [{"id": bacon.id, "qty": 1, "part": 0}], border_id=border.id)]})
    assert r.status_code == 200, r.json
    order = db.session.get(Order, r.json["order_id"])
    assert order.items[0].addon_names == f"1x Bacon (só na metade {a.name})"
    html = panel.get(f"/snep/admin/pedidos/{order.id}/etiqueta").get_data(as_text=True)
    assert f'<div class="borda">BORDA {order.items[0].border_name}</div>' in html
    assert f'+ 1x Bacon <b>SÓ NA METADE {a.name.upper()}</b>' in html
