"""Calcula o preço de um item do pedido a partir do banco.

O navegador só informa O QUE foi escolhido (categoria, tamanho, sabores,
borda, adicionais). Qualquer preço enviado por ele é ignorado, então adulterar
a página não muda o valor que chega para a loja.

Regras: meio a meio cobra o sabor mais caro (pizza); lanche e “monte o seu” são um item por vez, sem borda,
e o “monte o seu” aceita até N complementos grátis da lista da categoria (N = max_flavors do tamanho); o combo (kind="metro") tem preço
fixo, sabores só das linhas que o dono escolheu e não leva borda paga;
adicionais só nas categorias com allows_addons, no máximo MAX_ADDONS por pizza; na pizza toda ou, se o dono
cadastrou o preço de metade daquele tamanho, só numa metade (pizza de 1 sabor) ou só num sabor (meio a meio).
Pizza com mix_sources (ex.: Premium com Doces) aceita meio a meio com sabores dessas linhas no mesmo
tamanho, com pelo menos um sabor da própria linha; vale o preço mais caro, como no meio a meio comum.
Promoções no ar (services/promotions.py) baixam o preço do sabor/tamanho antes
dessas regras; borda e adicionais não entram no desconto.
"""

import re
from decimal import Decimal

from sqlalchemy import and_, or_

from app.models import Addon, Border, Category, Product
from app.services.business import PIZZA_KINDS, SINGLE_KINDS
from app.services.hours import store_weekday
from app.services.promotions import best_price, running

MAX_ADDONS = 5
MAX_QUANTITY = 50
# adicional tem preço de pizza pequena (price_half) e de inteira (price_whole); qualquer tamanho que não
# seja pequeno (Broto, Pequena, Mini, Individual) paga o de inteira — Grande, Gigante, Família...
SMALL_PIZZA = re.compile(r"broto|pequen|mini|individual|meia", re.I)


class OrderError(ValueError):
    """Item inválido; a mensagem é exibida ao cliente."""


def _int(value, error):
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise OrderError(error)
    try:
        return int(value)
    except ValueError:
        raise OrderError(error) from None


def _money(value):
    return Decimal(str(value)).quantize(Decimal("0.01"))


def _flavors(raw, query):
    ids = raw.get("flavors")
    if not isinstance(ids, list) or not ids:
        raise OrderError("Escolha o sabor da pizza.")
    by_id = {p.id: p for p in query.filter(Product.id.in_([_int(i, "Sabor inválido.") for i in ids]))}
    try:
        return [by_id[int(i)] for i in ids]
    except KeyError:
        raise OrderError("Um dos sabores escolhidos não está mais disponível. Atualize a página.") from None


def _border(tenant, raw):
    if raw.get("border_id") in (None, ""):
        return None
    border = Border.query.filter_by(
        tenant_id=tenant.id, id=_int(raw["border_id"], "Borda inválida."), active=True
    ).first()
    if not border:
        raise OrderError("A borda escolhida não está mais disponível. Atualize a página.")
    return border


def _addon_part(entry, n_flavors, is_pizza):
    """Onde vai o adicional: None = pizza toda; "meia" = metade de pizza de 1 sabor; k = só no k-ésimo sabor."""
    part = entry.get("part")
    if part in (None, "", "toda"):
        return None
    if not is_pizza:
        raise OrderError("Este item não tem adicional só na metade.")
    if part == "meia":
        if n_flavors != 1:
            raise OrderError("No meio a meio, escolha em qual sabor vai o adicional.")
        return "meia"
    index = _int(part, "Adicional inválido.")
    if n_flavors < 2 or not 0 <= index < n_flavors:
        raise OrderError("Adicional inválido. Atualize a página.")
    return index


def _addons(tenant, category, raw, n_flavors):
    """[(adicional, quantidade, onde)]; o mesmo adicional no mesmo lugar soma a quantidade."""
    chosen = raw.get("addons") or []
    if not chosen:
        return []
    if not category.allows_addons or not isinstance(chosen, list):
        raise OrderError("Esta pizza não aceita adicionais.")
    merged = {}
    for entry in chosen:
        if not isinstance(entry, dict):
            raise OrderError("Adicional inválido.")
        qty = _int(entry.get("qty"), "Adicional inválido.")
        if qty < 1:
            raise OrderError("Adicional inválido.")
        addon = Addon.query.filter_by(
            tenant_id=tenant.id, id=_int(entry.get("id"), "Adicional inválido."), active=True
        ).first()
        if not addon:
            raise OrderError("Um dos adicionais não está mais disponível. Atualize a página.")
        part = _addon_part(entry, n_flavors, category.kind in PIZZA_KINDS)
        key = (addon.id, part)
        merged[key] = (addon, merged.get(key, (None, 0))[1] + qty, part)
    result = list(merged.values())
    if sum(qty for _, qty, _ in result) > MAX_ADDONS:
        raise OrderError(f"Escolha no máximo {MAX_ADDONS} adicionais por pizza.")
    return result


def addon_text(addon_name, qty, part, flavor_names):
    """Como o adicional sai no pedido, no cupom e no WhatsApp: “1x Bacon (só na metade Calabresa)”."""
    text = f"{qty}x {addon_name}"
    if part == "meia":
        return f"{text} (só em meia pizza)"
    if part is not None:
        n = len(flavor_names)
        where = "na metade" if n == 2 else f"no 1/{n}"
        return f"{text} (só {where} {flavor_names[part]})"
    return text


def _picks(category, raw, limit):
    """Complementos grátis marcados no “monte o seu”: só os da lista, sem repetir, no máximo `limit`."""
    chosen = raw.get("picks") or []
    if not isinstance(chosen, list) or not all(isinstance(x, str) for x in chosen):
        raise OrderError("Complementos inválidos. Atualize a página.")
    settings = category.pick_settings()
    if len(set(chosen)) != len(chosen) or any(x not in settings["options"] for x in chosen):
        raise OrderError("Um dos complementos não está mais disponível. Atualize a página.")
    if len(chosen) > limit:
        raise OrderError(f"Este tamanho vem com até {limit} {settings['label'].lower()}.")
    return f"{settings['label']}: {', '.join(chosen)}" if chosen else f"{settings['label']}: nenhum"


def price_item(tenant, raw):
    """Valida um item vindo do navegador e devolve a linha do pedido já precificada."""
    if not isinstance(raw, dict):
        raise OrderError("Item inválido.")
    quantity = _int(raw.get("quantity", 1), "Quantidade inválida.")
    if not 1 <= quantity <= MAX_QUANTITY:
        raise OrderError("Quantidade inválida.")

    category = Category.query.filter_by(
        tenant_id=tenant.id, id=_int(raw.get("category_id"), "Item inválido.")
    ).first()
    if not category:
        raise OrderError("Item inválido. Atualize a página.")
    promos = running(tenant)
    applied = []  # nomes das promoções que baixaram o preço deste item

    if category.kind == "metro":
        combo = next((p for p in category.products if p.active and p.variants), None)
        variant = next((v for v in combo.variants if v.active), None) if combo else None
        if not variant:  # desligado no estoque com o site já aberto no celular do cliente
            raise OrderError("Este item não está mais disponível. Atualize a página.")
        settings = category.combo_settings()
        pool = Product.query.join(Category).filter(
            Product.tenant_id == tenant.id,
            Product.active.is_(True),
            Category.slug.in_(settings["sources"]),
            Category.kind.notin_(("metro", "bebida")),
        )
        flavors = _flavors(raw, pool)
        label, max_flavors = variant.label, variant.max_flavors
        price, promo = best_price(promos, category.id, combo.id, label, variant.price)
        if promo:
            applied.append(promo.name)
        title = f"{category.name}: " + " + ".join(p.name for p in flavors)
        if raw.get("border_id") not in (None, ""):
            raise OrderError("O combo não aceita borda adicional.")
        extras = list(settings["extras"])
        if settings["choice_options"]:
            choice = str(raw.get("combo_choice") or "")
            if choice not in settings["choice_options"]:
                raise OrderError(f"Escolha: {settings['choice_label'] or 'opção do combo'}.")
            extras.append(f"{settings['choice_label'] or 'Escolha'}: {choice}")
    else:
        label = str(raw.get("variant") or "")
        # meio a meio com sabores de outra linha (Premium com Doces), se o dono ligou na categoria
        mix = category.mix_slugs() if category.kind in PIZZA_KINDS else []
        if mix:
            pool = Product.query.join(Category).filter(
                Product.tenant_id == tenant.id,
                Product.active.is_(True),
                or_(Product.category_id == category.id, and_(Category.slug.in_(mix), Category.kind.in_(PIZZA_KINDS))),
            )
        else:
            pool = Product.query.filter_by(category_id=category.id, active=True)
        flavors = _flavors(raw, pool)
        if mix and all(p.category_id != category.id for p in flavors):
            raise OrderError(f"Escolha pelo menos um sabor de {category.name}.")
        weekday = store_weekday(tenant)
        off_day = next((p for p in flavors if not p.sold_on(weekday)), None)
        if off_day:
            raise OrderError(f"{off_day.name} é combo do dia e hoje não está disponível. Atualize a página.")
        variants = [next((v for v in p.variants if v.label == label and v.active), None) for p in flavors]
        if not all(variants):
            raise OrderError("Tamanho indisponível para o sabor escolhido. Atualize a página.")
        if category.kind == "bebida" and (len(flavors) != 1 or raw.get("border_id") not in (None, "")):
            raise OrderError("Bebida inválida. Atualize a página.")
        if category.kind in SINGLE_KINDS and len(flavors) != 1:
            raise OrderError("Item inválido. Atualize a página.")
        # “monte o seu”: max_flavors é o nº de complementos grátis, não de sabores
        max_flavors = 1 if category.kind in SINGLE_KINDS else max(v.max_flavors for v in variants)
        # meio a meio cobra o sabor mais caro, já com o desconto de cada sabor
        prices = [best_price(promos, p.category_id, p.id, label, v.price) for p, v in zip(flavors, variants)]
        price = max(pr for pr, _ in prices)
        if price < max(_money(v.price) for v in variants):
            applied += [promo.name for _, promo in prices if promo]
        extras = []
        if category.kind == "montar":
            extras.append(_picks(category, raw, variants[0].max_flavors))
        n = len(flavors)
        title = flavors[0].name if n == 1 else " + ".join(f"1/{n} {p.name}" for p in flavors)

    if len(flavors) > max_flavors:
        raise OrderError(f"Este tamanho aceita no máximo {max_flavors} sabor(es).")

    base_price = price  # sabor/tamanho já com promoção, sem borda e adicionais (prêmio da fidelidade)
    border = _border(tenant, raw)
    if border and category.kind not in PIZZA_KINDS:
        raise OrderError("Este item não aceita borda.")
    no_border = next((p for p in flavors if not p.accepts_border), None)
    if border and no_border:
        raise OrderError(f"{no_border.name} não aceita borda. Tire a borda e envie de novo.")
    if border and not border.allowed_for(category.slug, label):
        raise OrderError(f"A borda {border.group_name} não está disponível para {label}. Escolha outra borda.")
    if border:
        price += _money(border.price)

    addons = _addons(tenant, category, raw, len(flavors))
    # adicional: preço de pizza pequena só em pizza pequena; lanche, açaí etc. pagam o preço cheio.
    # Só numa metade (ou só num sabor do meio a meio) paga o preço de metade, se o dono cadastrou um.
    small = category.kind in PIZZA_KINDS and bool(SMALL_PIZZA.search(label))
    for addon, qty, part in addons:
        unit = addon.price_for(small, side=part is not None)
        if unit is None:
            raise OrderError(f"{addon.name} não tem a opção só na metade em {label}. Escolha na pizza toda.")
        price += qty * _money(unit)
    names = [p.name for p in flavors]

    return {
        "product_names": title[:255],
        "variant_label": label,
        "border_name": f"{re.sub(r'^Borda ', '', border.group_name)} - {border.name}"[:60] if border else "",
        "addon_names": ", ".join(addon_text(addon.name, qty, part, names) for addon, qty, part in addons)[:255],
        "extras": ", ".join(extras)[:255],
        "promo_name": " + ".join(dict.fromkeys(applied))[:120],
        "kind": category.kind,
        "category_id": category.id,
        "category_name": category.name,
        "base_price": base_price,
        # combo: cada sabor é 1/n da pizza; meio a meio: 1/n de cada
        "flavors": [(p, Decimal(1) / len(flavors)) for p in flavors],
        "notes": str(raw.get("notes") or "").strip()[:255],
        "unit_price": price,
        "quantity": quantity,
        "line_total": price * quantity,
    }
