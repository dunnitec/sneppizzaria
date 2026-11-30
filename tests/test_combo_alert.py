"""Cupom e WhatsApp destacam COMBO e OBSERVAÇÃO no topo, para a recepção avisar os pizzaiolos."""
from urllib.parse import unquote

from app.extensions import db
from app.models import Order
from tests.test_admin import admin, panel  # noqa: F401
from tests.test_combo import combo_item, premium_flavors
from tests.test_orders_flow import site_order


def order(client, item):
    r = client.post("/snep/api/pedido", json={"withdraw": True, "customer_name": "Ana", "customer_phone": "11999990000",
                                              "payment_method": "Pix", "items": [item]})
    assert r.status_code == 200, r.json
    return r.json


def label(panel, oid):
    return panel.get(f"/snep/admin/pedidos/{oid}/etiqueta").get_data(as_text=True)


def test_combo_is_highlighted_on_receipt_and_whatsapp(panel, open_store):
    r = order(panel, combo_item(premium_flavors(2)))
    assert unquote(r["wa_link"]).split("text=")[1].startswith("🚨🚨 *COMBO* 🚨🚨")
    assert "*[COMBO]* 1x" in unquote(r["wa_link"])
    html = label(panel, r["order_id"])
    assert '<div class="alert">★ COMBO ★</div>' in html
    assert '<span class="combo">COMBO</span>' in html
    assert "PEDIDO COM OBS" not in html


def test_notes_are_highlighted(panel, open_store):
    o = site_order(panel)
    o.items[0].notes = "sem cebola"
    db.session.commit()
    html = label(panel, o.id)
    assert "ATENÇÃO: PEDIDO COM OBS" in html
    assert "★ COMBO ★" not in html


def test_plain_order_has_no_alert(panel, open_store):
    html = label(panel, site_order(panel).id)
    assert 'class="alert' not in html and '<span class="combo">' not in html


def test_daily_combo_item_counts_as_combo(panel, open_store):
    o = site_order(panel)
    product = o.items[0].flavor_rows[0]
    from app.models import Product
    db.session.get(Product, product.product_id).daily_days = "5,6"
    db.session.commit()
    assert "★ COMBO ★" in label(panel, o.id)
