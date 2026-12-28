"""Painel do dono da loja: /<slug>/admin/

Cada usuário pertence a uma loja e só enxerga os dados dela. Todas as telas,
menos o login, exigem sessão; todo POST exige o token CSRF (app/extensions.py).
"""

import json
import re
from datetime import date, datetime, timedelta
from decimal import Decimal

from flask import Blueprint, Response, abort, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db
from app.services.order_display import slices
from app.models import (
    MIN_PASSWORD_LENGTH,
    Addon,
    AdminUser,
    Border,
    Category,
    CATEGORY_ACCENTS,
    CATEGORY_ICONS,
    CHANNELS,
    ORDER_STATUSES,
    SOLD_STATUSES,
    Customer,
    Neighborhood,
    Order,
    Product,
    ProductVariant,
    split_options,
    utcnow,
)
from app.routes.public import get_tenant_or_404
from app.services.hours import STORE_TZ, is_open, local_time, status_text, wait_text, work_day
from app.services.business import TYPES as BUSINESS_TYPES
from app.services.business import biz, kind_order
from app.services.plans import blocked_feature
from app.services.plans import has as has_feature
from app.services.menu_data import DAILY_KINDS, WEEKDAYS
from app.services.customers import erase_customer
from app.services.money import brl, parse_money
from app.services.geo import km_near_on
from app.services.photos import PhotoError, delete_photo, save_photo
from app.services.pix import KEY_TYPES as PIX_KEY_TYPES
from app.services.pix import PixKeyError
from app.services.pix import normalize_key as normalize_pix_key
from app.services.promotions import running_count
from app.services.push import notify_loyalty, notify_order
from app.services.reports import month_calendar, sales_report
from app.services.throttle import admin_logins

admin_bp = Blueprint("admin", __name__, url_prefix="/<slug>/admin")

# etapas e origens: ver app/models.py (ORDER_STATUSES, CHANNELS)
STORE_STATUS = {"auto": None, "open": True, "closed": False}
# o que um usuário "funcionario" pode abrir; o "dono" abre tudo
STAFF_ENDPOINTS = {"admin.login", "admin.logout", "admin.index", "admin.orders", "admin.orders_poll",
                   "admin.order_label", "admin.order_printed", "admin.order_new", "admin.order_customer", "admin.order_fee_quote", "admin.dispatches", "admin.dispatch_new",
                   "admin.dispatch_return", "admin.dispatch_remove_order", "admin.dispatch_label",
                   "admin.order_status", "admin.order_pix", "admin.order_ready", "admin.pickup_tv", "admin.pickup_tv_data", "admin.password", "admin.stock", "admin.stock_toggle", "admin.stock_bulk"}
PAYMENT_OPTIONS = ["Dinheiro", "Pix", "Débito", "Crédito"]
# papel da impressora (largura × altura, em mm). Altura 0 = bobina contínua de cupom, que corta no fim do pedido.
LABEL_SIZES = {"80x0": (80, 0), "58x0": (58, 0), "100x150": (100, 150), "100x100": (100, 100), "100x50": (100, 50)}
RECEIPT_FONTS = (70, 80, 90, 100, 110, 120, 130, 140, 150)  # letra do cupom, em % (Loja → Impressora)
LABEL_NAMES = {"80x0": "Bobina 80 mm (cupom) — ex.: Bematech MP-4200 HS", "58x0": "Bobina 58 mm (cupom pequeno)",
               "100x150": "Etiqueta 100 × 150 mm", "100x100": "Etiqueta 100 × 100 mm", "100x50": "Etiqueta 100 × 50 mm"}
# tipos de categoria, com as palavras que o dono vê no painel
KINDS = {
    "pizza": {"icon": "🍕", "label": "Pizza salgada", "help": "Sabores com preço por tamanho. Aceita meio a meio, borda e adicionais."},
    "doce": {"icon": "🍫", "label": "Pizza doce", "help": "Igual à salgada, mas aparece separada no cardápio."},
    "lanche": {"icon": "🍔", "label": "Lanche, porção ou prato",
               "help": "Cada item com seu preço (por tamanho ou único). Aceita adicionais e observação."},
    "montar": {"icon": "🥣", "label": "Monte o seu (açaí, marmita)",
               "help": "O cliente escolhe o tamanho e marca os complementos grátis. Extras pagos são os adicionais."},
    "bebida": {"icon": "🥤", "label": "Bebida", "help": "Refrigerantes, sucos, água. O cliente só escolhe o tamanho."},
    "metro": {"icon": "🎁", "label": "Combo de preço fixo", "help": ""},
}
# gasta o mesmo tempo de uma conferência de senha quando o usuário não existe,
# para a resposta não revelar quais usuários existem
_DUMMY_HASH = generate_password_hash("usuario-inexistente")


class FormError(ValueError):
    """Dado inválido digitado no painel; a mensagem é mostrada ao usuário e nada é salvo."""


@admin_bp.url_value_preprocessor
def _pull_tenant(endpoint, values):
    g.tenant = get_tenant_or_404(values.pop("slug"))


@admin_bp.url_defaults
def _add_slug(endpoint, values):
    if "slug" not in values and g.get("tenant"):
        values["slug"] = g.tenant.slug


def _session_key(user):
    # muda quando a senha muda, derrubando as sessões abertas com a senha antiga
    return user.password_hash[-16:]


@admin_bp.before_request
def _require_login():
    g.admin = None
    user = db.session.get(AdminUser, session.get("admin_id") or 0)
    if user and user.tenant_id == g.tenant.id and session.get("admin_key") == _session_key(user):
        g.admin = user
        if user.role != "dono" and not has_feature(g.tenant, "funcionarios"):
            session.clear()
            flash("O plano da loja não tem acesso para funcionários. Fale com o dono.", "error")
            return redirect(url_for("admin.login"))
        if user.role != "dono" and request.endpoint not in STAFF_ENDPOINTS:
            abort(403)
        if blocked_feature(g.tenant, request.endpoint):
            flash("Esta função não faz parte do seu plano. Para usar, fale com quem te vendeu o sistema.", "error")
            return redirect(url_for("admin.index"))
    elif request.endpoint != "admin.login":
        return redirect(url_for("admin.login"))


PRINT_FRAMES = {"admin.order_label", "admin.dispatch_label"}


@admin_bp.after_request
def _no_cache(response):
    response.headers["Cache-Control"] = "no-store"
    # o cupom abre num iframe escondido da própria página para imprimir sozinho; o resto não abre em iframe
    response.headers["X-Frame-Options"] = "SAMEORIGIN" if request.endpoint in PRINT_FRAMES else "DENY"
    return response


@admin_bp.context_processor
def _template_context():
    pending = Order.query.filter_by(tenant_id=g.tenant.id, status="pendente").count() if g.admin else 0
    return {"tenant": g.tenant, "admin": g.admin, "store_open": is_open(g.tenant),
            "is_owner": bool(g.admin and g.admin.role == "dono"), "pending_count": pending, "kinds": KINDS,
            "biz": biz(g.tenant), "kind_order": kind_order(g.tenant), "business_types": BUSINESS_TYPES,
            "has_feature": lambda feature: has_feature(g.tenant, feature), "wait_text": wait_text,
            "blocked_tab": lambda endpoint: blocked_feature(g.tenant, endpoint)}


def _price(text, what, positive=False):
    try:
        value = parse_money(text)
    except ValueError:
        raise FormError(f"Valor inválido em {what}: “{text}”. Use o formato 65,00.") from None
    if positive and value <= 0:
        raise FormError(f"O preço de {what} precisa ser maior que zero.")
    return value


def _name(text, what, max_length=120):
    name = " ".join(str(text or "").split())
    if not name or len(name) > max_length:
        raise FormError(f"Informe {what} (até {max_length} caracteres).")
    return name


def _save(message):
    """Grava as alterações da requisição; em caso de FormError nada é salvo."""
    db.session.commit()
    flash(message, "ok")


def _reject(error):
    db.session.rollback()
    flash(str(error), "error")


# ---------- login ----------

@admin_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip().lower()
        password = request.form.get("password", "")
        ip, account = request.remote_addr or "?", f"{g.tenant.id}:{username}"
        # o bloqueio é da conexão que errou, não do usuário: ninguém consegue trancar o dono por fora,
        # e usuário inexistente recebe as mesmas respostas (não dá para descobrir quais existem)
        if admin_logins.blocked(ip, account):
            flash("Muitas tentativas seguidas. Aguarde 15 minutos e tente de novo.", "error")
            return render_template("admin/login.html")
        user = AdminUser.query.filter_by(tenant_id=g.tenant.id, username=username).first()
        if user is None:
            check_password_hash(_DUMMY_HASH, password)
        elif user.check_password(password):
            admin_logins.success(ip, account)
            session.clear()
            session.permanent = True
            session["admin_id"] = user.id
            session["admin_key"] = _session_key(user)
            return redirect(url_for("admin.index"))
        admin_logins.fail(ip, account)
        flash("Usuário ou senha incorretos.", "error")
    return render_template("admin/login.html")


@admin_bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("admin.login"))


@admin_bp.route("/")
def index():
    if g.admin.role != "dono":
        return redirect(url_for("admin.orders"))
    today = work_day(g.tenant)
    tenant_products = Product.query.filter_by(tenant_id=g.tenant.id)
    sold_out = (tenant_products.filter_by(active=False).count()
                + Border.query.filter_by(tenant_id=g.tenant.id, active=False).count()
                + Addon.query.filter_by(tenant_id=g.tenant.id, active=False).count())
    without_photo = tenant_products.join(Category).filter(Product.image.is_(None), Category.kind != "metro").count()
    has_drinks = tenant_products.join(Category).filter(Category.kind == "bebida").first() is not None
    steps = [
        {"done": g.admin.password_changed, "text": "Trocar a senha temporária do painel por uma só sua",
         "url": url_for("admin.password"), "action": "Trocar senha"},
        {"done": without_photo == 0, "text": f"Pôr as fotos dos itens ({without_photo} ainda sem foto)",
         "url": url_for("admin.photos"), "action": "Pôr fotos"},
        {"done": has_drinks, "text": "Cadastrar as bebidas (refrigerantes, sucos...)",
         "url": url_for("admin.category_new"), "action": "Cadastrar bebidas"},
    ]
    from app.services.report_book import closing

    return render_template(
        "admin/home.html", today=today, report=sales_report(g.tenant, today, today), sold_out=sold_out,
        closing=closing(g.tenant, today, has_feature(g.tenant, "financeiro")),
        steps=steps, status_line=status_text(g.tenant), promos_running=running_count(g.tenant),
    )


@admin_bp.route("/loja/agora", methods=["POST"])
def store_now():
    """Abrir/fechar com um toque na tela Início."""
    status = request.form.get("status")
    if status not in STORE_STATUS:
        abort(400)
    g.tenant.is_open_override = STORE_STATUS[status]
    db.session.commit()
    flash({"open": "Loja aberta. O site já aceita pedidos.", "closed": "Loja fechada. O site não aceita pedidos até você abrir.",
           "auto": "Pronto: a loja volta a abrir e fechar sozinha no horário."}[status], "ok")
    return redirect(url_for("admin.index"))


@admin_bp.route("/senha", methods=["GET", "POST"])
def password():
    if request.method == "POST":
        new = request.form.get("new", "")
        if not g.admin.check_password(request.form.get("current", "")):
            flash("A senha atual não confere.", "error")
        elif len(new) < MIN_PASSWORD_LENGTH:
            flash(f"A nova senha precisa ter pelo menos {MIN_PASSWORD_LENGTH} caracteres.", "error")
        elif new != request.form.get("confirm", ""):
            flash("A confirmação não é igual à nova senha.", "error")
        else:
            g.admin.set_password(new)
            g.admin.password_changed = True
            db.session.commit()
            session["admin_key"] = _session_key(g.admin)
            flash("Senha alterada.", "ok")
        return redirect(url_for("admin.password"))
    return render_template("admin/password.html")


# ---------- pedidos ----------

@admin_bp.route("/pedidos")
def orders():
    status = request.args.get("status")
    query = Order.query.filter_by(tenant_id=g.tenant.id)
    if status in ORDER_STATUSES:
        query = query.filter_by(status=status)
    latest = db.session.query(db.func.max(Order.id)).filter(Order.tenant_id == g.tenant.id).scalar() or 0
    return render_template(
        "admin/orders.html",
        latest_id=latest,
        orders=query.order_by(Order.id.desc()).limit(100).all(),
        status=status if status in ORDER_STATUSES else None,
        statuses=ORDER_STATUSES,
        channel_labels=CHANNELS,
        print_id=request.args.get("imprimir", type=int),
    )


@admin_bp.route("/pedidos/novos")
def orders_poll():
    """Consultado pelo painel a cada 15 s: pedidos com número maior que ?desde= e total de pendentes."""
    try:
        since = int(request.args.get("desde", ""))
    except ValueError:
        since = None
    base = Order.query.filter_by(tenant_id=g.tenant.id)
    new = base.filter(Order.id > since).order_by(Order.id).limit(20).all() if since is not None else []
    latest = db.session.query(db.func.max(Order.id)).filter(Order.tenant_id == g.tenant.id).scalar() or 0
    return {
        "latest": latest,
        "pending": base.filter_by(status="pendente").count(),
        "new": [{"id": o.id, "ticket": o.ticket, "name": o.customer_name, "total": brl(o.total)} for o in new],
    }


@admin_bp.route("/pedidos/<int:order_id>/status", methods=["POST"])
def order_status(order_id):
    order = Order.query.filter_by(tenant_id=g.tenant.id, id=order_id).first_or_404()
    status = request.form.get("status")
    if status not in ORDER_STATUSES:
        abort(400)
    changed = status != order.status
    # 1ª confirmação: avisa o cliente, conta os selos e imprime. Reabrir um pedido (“Voltar para
    # confirmado”) não repete nada disso.
    first_confirmation = status == "confirmado" and not order.confirmed_at
    order.status = status
    if first_confirmation:
        order.confirmed_at = utcnow()
    if status == "entregue" and not order.delivered_at:
        order.delivered_at = utcnow()
    if status == "cancelado" and order.dispatch_id:  # sai da comanda do motoboy e da conta do dinheiro
        order.dispatch_id = None
    db.session.commit()
    if first_confirmation or (status == "cancelado" and changed):  # avisa no celular do cliente (se ele ativou)
        notify_order(g.tenant, order, status)
        if first_confirmation:
            notify_loyalty(g.tenant, order)
    current_filter = request.form.get("filter")
    # confirmou: manda o cupom para a impressora (a página de pedidos imprime sozinha)
    to_print = order.id if first_confirmation and g.tenant.auto_print else None
    return redirect(url_for("admin.orders", status=current_filter if current_filter in ORDER_STATUSES else None,
                            imprimir=to_print))


@admin_bp.route("/pedidos/<int:order_id>/pronto", methods=["POST"])
def order_ready(order_id):
    """Retirada: avisa o cliente que a pizza está pronta (aviso no celular, se ele ativou; o painel
    também abre o WhatsApp do cliente com a mensagem pronta)."""
    order = Order.query.filter_by(tenant_id=g.tenant.id, id=order_id).first_or_404()
    if order.delivery or order.status != "confirmado":
        abort(400)
    order.ready_at = utcnow()
    db.session.commit()
    notify_order(g.tenant, order, "pronto")
    if request.headers.get("X-Requested-With") == "fetch":
        return ("", 204)
    flash(f"Pedido #{order.ticket}: cliente avisado que está pronto.", "ok")
    current_filter = request.form.get("filter")
    return redirect(url_for("admin.orders", status=current_filter if current_filter in ORDER_STATUSES else None))


PICKUP_TV_HOURS = 12  # pedidos mais velhos que isso não aparecem na tela (esquecidos sem “Entregue”)
PICKUP_TV_READY_MINUTES = 60  # pronto há mais de 1 hora sai da tela, mesmo sem tocar em “Entregue ao cliente”


def pickup_board(tenant):
    """Tela da TV: retiradas confirmadas, separadas em preparando e prontas (número e primeiro nome)."""
    now = utcnow()
    orders = (Order.query.filter(Order.tenant_id == tenant.id, Order.status == "confirmado", Order.delivery.is_(False),
                                 Order.channel != "mesa", Order.created_at >= now - timedelta(hours=PICKUP_TV_HOURS))
              .order_by(Order.id).all())
    def card(o):
        first = (o.customer_name or "").split(" ")[0]
        return {"ticket": o.ticket, "name": "" if first in ("Balcão", "Mesa") else first[:14]}
    preparing = [card(o) for o in orders if not o.ready_at]
    ready = [card(o) for o in sorted((o for o in orders if o.ready_at), key=lambda o: o.ready_at, reverse=True)
             if o.ready_at >= now - timedelta(minutes=PICKUP_TV_READY_MINUTES)]
    return {"preparing": preparing, "ready": ready}


@admin_bp.route("/retirada/tv")
def pickup_tv():
    """Tela para TV/monitor da loja: “Preparando” e “Pronto, pode retirar”, como em fast food."""
    return render_template("admin/pickup_tv.html", board=pickup_board(g.tenant))


@admin_bp.route("/retirada/tv/dados")
def pickup_tv_data():
    return pickup_board(g.tenant)


@admin_bp.route("/pedidos/<int:order_id>/pix", methods=["POST"])
def order_pix(order_id):
    """Dono conferiu no app do banco: marca (ou desmarca) o Pix como recebido."""
    order = Order.query.filter_by(tenant_id=g.tenant.id, id=order_id).first_or_404()
    if order.payment_method != "Pix":
        abort(400)
    order.pix_paid_at = None if order.pix_paid_at else utcnow()
    db.session.commit()
    if order.pix_paid_at:
        notify_order(g.tenant, order, "pix")
    flash(f"Pedido #{order.ticket}: " + ("Pix marcado como recebido." if order.pix_paid_at else "Pix voltou para “conferir”."), "ok")
    current_filter = request.form.get("filter")
    return redirect(url_for("admin.orders", status=current_filter if current_filter in ORDER_STATUSES else None))


@admin_bp.route("/pedidos/<int:order_id>/etiqueta")
def order_label(order_id):
    order = Order.query.filter_by(tenant_id=g.tenant.id, id=order_id).first_or_404()
    return render_template("admin/label.html", o=order, channel_labels=CHANNELS)


@admin_bp.route("/pedidos/<int:order_id>/impresso", methods=["POST"])
def order_printed(order_id):
    order = Order.query.filter_by(tenant_id=g.tenant.id, id=order_id).first_or_404()
    order.printed_at = utcnow()
    db.session.commit()
    return {"ok": True}


# ---------- cardápio ----------

def category_sizes(category):
    """Tamanhos da linha como [(rótulo, máx. de sabores)], na ordem definida no painel."""
    return [(s["label"], s["max_flavors"]) for s in category.sizes()]


def _category_or_404(category_id):
    return Category.query.filter_by(tenant_id=g.tenant.id, id=category_id).first_or_404()


def save_category_look(category, form):
    """Subtítulo, ícone e cor do título da categoria no site (valor desconhecido volta ao padrão)."""
    if "icon" not in form:
        return
    category.subtitle = " ".join(form.get("subtitle", "").split())[:80] or None
    category.icon = form["icon"] if form["icon"] in CATEGORY_ICONS else "fatia"
    category.accent = form.get("accent") if form.get("accent") in CATEGORY_ACCENTS else "vermelho"


def _category_url(category_id, anchor=None):
    return redirect(url_for("admin.category_page", category_id=category_id, _anchor=anchor))


@admin_bp.route("/cardapio")
def menu():
    categories = Category.query.filter_by(tenant_id=g.tenant.id).order_by(Category.sort_order, Category.id).all()
    return render_template("admin/menu_overview.html", categories=categories)


@admin_bp.route("/cardapio/nova")
def category_new():
    return render_template("admin/category_new.html")


@admin_bp.route("/cardapio/<int:category_id>")
def category_page(category_id):
    category = _category_or_404(category_id)
    combo_lines = Category.query.filter(
        Category.tenant_id == g.tenant.id, Category.kind.notin_(("metro", "bebida"))
    ).order_by(Category.sort_order).all()
    return render_template("admin/category.html", c=category, sizes=category_sizes(category), combo_lines=combo_lines,
                           icons=CATEGORY_ICONS, accents=CATEGORY_ACCENTS, slices_auto=slices,
                           daily=category.kind in DAILY_KINDS, weekdays=WEEKDAYS)


@admin_bp.route("/cardapio/<int:category_id>", methods=["POST"])
def menu_save(category_id):
    category = _category_or_404(category_id)
    form = request.form
    try:
        for product in category.products:
            if f"name-{product.id}" not in form:
                continue
            product.name = _name(form[f"name-{product.id}"], "o nome do sabor")
            product.description = form.get(f"desc-{product.id}", "").strip()[:500]
            product.active = f"active-{product.id}" in form
            if "border_field" in form:
                product.accepts_border = f"border-{product.id}" in form
            if "daily_field" in form:  # combo do dia: dias marcados (0 = domingo)
                days = sorted({int(x) for x in form.getlist(f"daily-{product.id}") if x in "0123456" and len(x) == 1})
                product.daily_days = ",".join(map(str, days)) or None
            for variant in list(product.variants):
                if f"price-{variant.id}" not in form:
                    continue
                if form[f"price-{variant.id}"].strip():
                    variant.price = _price(form[f"price-{variant.id}"], f"{product.name} ({variant.label})", positive=True)
                else:  # preço em branco: o sabor deixa de ter esse tamanho
                    product.variants.remove(variant)
            have = {v.label for v in product.variants}
            for i, (label, max_flavors) in enumerate(category_sizes(category)):
                text = form.get(f"newv-{product.id}-{i}", "").strip()
                if text and label not in have:
                    price = _price(text, f"{product.name} ({label})", positive=True)
                    product.variants.append(ProductVariant(label=label, max_flavors=max_flavors, price=price))
            if not product.variants:
                raise FormError(f"“{product.name}” precisa ter preço em pelo menos um tamanho. Para tirar do ar, use a aba Estoque.")
        _save(f"{category.name}: alterações salvas.")
    except FormError as e:
        _reject(e)
    return _category_url(category.id)


@admin_bp.route("/cardapio/<int:category_id>/novo", methods=["POST"])
def product_new(category_id):
    category = _category_or_404(category_id)
    if category.kind == "metro":
        abort(400)
    form = request.form
    try:
        name = _name(form.get("name"), "o nome do sabor")
        if any(p.name.lower() == name.lower() for p in category.products):
            raise FormError(f"Já existe “{name}” em {category.name}.")
        variants = [
            ProductVariant(label=label, max_flavors=max_flavors, price=_price(form[f"newprice-{i}"], f"{name} ({label})", positive=True))
            for i, (label, max_flavors) in enumerate(category_sizes(category))
            if form.get(f"newprice-{i}", "").strip()
        ]
        if not variants:
            raise FormError("Informe o preço de pelo menos um tamanho.")
        db.session.add(
            Product(
                tenant_id=g.tenant.id,
                category_id=category.id,
                name=name,
                description=form.get("desc", "").strip()[:500],
                accepts_border="border" in form if "border_field" in form else True,
                variants=variants,
            )
        )
        _save(f"“{name}” adicionado em {category.name}.")
    except FormError as e:
        _reject(e)
    return _category_url(category.id)


MAX_COMBO_FLAVORS = 6


@admin_bp.route("/cardapio/<int:category_id>/combo", methods=["POST"])
def combo_save(category_id):
    category = _category_or_404(category_id)
    if category.kind != "metro":
        abort(400)
    form = request.form
    try:
        category.name = _name(form.get("name"), "o nome do combo", max_length=80)
        save_category_look(category, form)
        lines = Category.query.filter(Category.tenant_id == g.tenant.id, Category.kind.notin_(("metro", "bebida")))
        valid = {c.slug for c in lines}
        sources = [s for s in form.getlist("sources") if s in valid]
        if not sources:
            raise FormError("Marque pelo menos uma categoria de onde o cliente escolhe os sabores do combo.")
        try:
            max_flavors = int(form.get("max_flavors", ""))
        except ValueError:
            max_flavors = 0
        if not 1 <= max_flavors <= MAX_COMBO_FLAVORS:
            raise FormError(f"A quantidade de sabores do combo vai de 1 a {MAX_COMBO_FLAVORS}.")
        extras = [" ".join(line.split()) for line in form.get("extras", "").splitlines() if line.strip()]
        if any(len(line) > 80 for line in extras):
            raise FormError("Cada item que acompanha o combo pode ter até 80 caracteres.")
        category.combo_sources = json.dumps(sources)
        category.combo_extras = "\n".join(extras)
        category.combo_choice_label = " ".join(form.get("choice_label", "").split())[:60] or None
        category.combo_choice_options = ", ".join(split_options(form.get("choice_options")))[:255] or None
        for product in category.products:
            for variant in product.variants:
                variant.max_flavors = max_flavors
        _save(f"{category.name}: configuração do combo salva.")
    except FormError as e:
        _reject(e)
    return _category_url(category.id)


# ---------- relatórios ----------

MONTHS = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
          "novembro", "dezembro"]


def _date(text):
    try:
        return date.fromisoformat(text or "")
    except ValueError:
        return None


def _period_label(start, end):
    if start == end:
        return f"{start.day} de {MONTHS[start.month - 1]} de {start.year}"
    if (start.year, start.month) == (end.year, end.month):
        return f"{start.day} a {end.day} de {MONTHS[start.month - 1]} de {start.year}"
    return f"{start.strftime('%d/%m/%Y')} a {end.strftime('%d/%m/%Y')}"


# relatórios que o dono escolhe: (chave, nome, explicação, função do plano que precisa)
REPORT_KINDS = [
    ("resumo", "Resumo", "Vendido, pedidos, ticket médio e comparação com o período anterior", None),
    ("fechamento", "Fechamento do dia", "Quanto vendeu no dia, em quê, dinheiro na gaveta e o que sobrou", None),
    ("lucro", "Lucro real", "Faturamento, custo dos produtos, taxas, gastos, margem e markup", None),
    ("produtos", "Produtos (curva ABC)", "O que mais vende e o que mais dá lucro", None),
    ("vendas", "Vendas por horário e canal", "Horários, dias da semana, site × balcão, bairros", None),
    ("pagamentos", "Pagamentos e descontos", "Pix, cartão, dinheiro, taxa da maquininha e promoções", None),
    ("clientes", "Clientes", "Novos, que voltaram, os que mais compram e os sumidos", "clientes"),
    ("entregas", "Entregas e motoboys", "Entregas, km, tempo médio, taxas cobradas × pagas", None),
    ("gastos", "Gastos e equipe", "Gastos por tipo e o que cada motoboy e funcionário recebeu", "financeiro"),
    ("cancelados", "Cancelados", "Pedidos cancelados e pendentes no período", None),
]
WEEKDAY_SHORT = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]


def _report_data(kind, tenant, start, end):
    from app.services import report_book as book

    money = has_feature(tenant, "financeiro")
    if kind == "resumo":
        span = (end - start).days + 1
        b_start, b_end = start - timedelta(days=span), start - timedelta(days=1)
        return {"r": sales_report(tenant, start, end), "before": sales_report(tenant, b_start, b_end),
                "p": book.profit(tenant, start, end, money), "p_before": book.profit(tenant, b_start, b_end, money),
                "compare": book.compare, "before_label": _period_label(b_start, b_end)}
    if kind == "fechamento":
        return {"c": book.closing(tenant, end, money)}
    if kind == "lucro":
        return {"p": book.profit(tenant, start, end, money)}
    if kind == "produtos":
        return {"pr": book.products(tenant, start, end)}
    if kind == "vendas":
        r = sales_report(tenant, start, end)
        weekdays = {i: {"label": WEEKDAY_SHORT[i], "orders": 0, "revenue": Decimal("0"), "days": 0} for i in range(7)}
        for d in r["by_day"]:
            w = weekdays[d["date"].weekday()]
            w["orders"] += d["orders"]
            w["revenue"] += d["revenue"]
            w["days"] += 1
        return {"r": r, "weekdays": list(weekdays.values())}
    if kind == "pagamentos":
        return {"pay": book.payments(tenant, start, end)}
    if kind == "clientes":
        return {"cu": book.customers(tenant, start, end)}
    if kind == "entregas":
        return {"de": book.deliveries(tenant, start, end)}
    if kind == "gastos":
        return {"sp": book.spending(tenant, start, end)}
    return {"ca": book.cancelled(tenant, start, end)}


@admin_bp.route("/fechamento/imprimir")
def closing_label():
    """Cupom do fechamento do dia na bobina (mesmo papel do cupom do pedido)."""
    from app.services.report_book import closing

    today = work_day(g.tenant)
    day = min(_date(request.args.get("dia")) or today, today)
    return render_template("admin/closing_label.html", c=closing(g.tenant, day, has_feature(g.tenant, "financeiro")),
                           printed_at=datetime.now(STORE_TZ).strftime("%d/%m/%Y %H:%M"))


def _report_csv(kind, data):
    """Tabela principal do relatório para abrir no Excel: (cabeçalho, linhas)."""
    if kind == "produtos":
        return (["Produto", "Classe", "Quantidade", "Vendido", "% do vendido", "Custo", "Lucro", "Margem %", "Markup"],
                [[r["name"], r["cls"], r["qty"], r["sales"], round(r["share"], 1),
                  "" if r["cost"] is None else r["cost"], "" if r["profit"] is None else r["profit"],
                  "" if r["margin"] is None else round(r["margin"], 1),
                  "" if r["markup"] is None else round(r["markup"], 2)] for r in data["pr"]["rows"]])
    if kind == "lucro":
        p = data["p"]
        rows = [["Faturamento (produtos + entregas)", p["revenue"]], ["Descontos", -p["discounts"]],
                ["Vendido", p["sold"]], ["Taxa da maquininha", -p["card_fees"]], ["Custo dos produtos", -p["cmv"]],
                ["Lucro bruto", p["gross_profit"]]]
        rows += [[f"Gasto: {o['label']}", -o["total"]] for o in p["operating"]]
        rows += [["Lucro real", p["net"]], ["Margem real %", round(p["net_margin"], 1)]]
        return ["Linha", "Valor"], rows
    if kind == "pagamentos":
        return (["Forma", "Pedidos", "Vendido", "Taxa", "Líquido"],
                [[r["label"], r["orders"], r["total"], r["fee"], r["net"]] for r in data["pay"]["rows"]])
    if kind == "clientes":
        return (["Cliente", "Telefone", "Pedidos", "Gastou"],
                [[r["customer"].name if r["customer"] else "", r["customer"].phone if r["customer"] else "",
                  r["orders"], r["total"]] for r in data["cu"]["top"]])
    if kind == "entregas":
        return (["Motoboy", "Saídas", "Entregas", "Km", "Taxas"],
                [[r["name"], r["trips"], r["deliveries"], r["km"], r["fees"]] for r in data["de"]["couriers"]])
    if kind == "gastos":
        return (["Dia", "Tipo", "Descrição", "Valor"],
                [[e.day.strftime("%d/%m/%Y"), e.category_name, e.description or "", e.amount]
                 for e in data["sp"]["expenses"]])
    if kind == "cancelados":
        return (["Pedido", "Quando", "Cliente", "Total"],
                [[o.ticket, local_time(o.created_at).strftime("%d/%m/%Y %H:%M"), o.customer_name, o.total]
                 for o in data["ca"]["orders"]])
    if kind == "fechamento":
        c = data["c"]
        rows = [["Faturamento total do dia", c["sold"]], ["Quantidade de pedidos", c["orders"]]]
        rows += [[p["label"], p["total"]] for p in c["payment_lines"]]
        rows += [["Taxas de entrega", c["delivery"]]]
        if c["ingredients"] is not None:
            rows += [["Compras de ingredientes", c["ingredients"]]]
        rows += [[c["main_label"], c["pizza_total"]]] + [[l["label"], l["qty"]] for l in c["pizza_lines"]]
        rows += [[l["label"], l["qty"]] for l in c["other_lines"]]
        for g in c["sold_list"]:
            rows += [[f"{g['label']}: {r['name']}", r["qty"]] for r in g["rows"]]
        return ["Item", "Valor"], rows
    return (["Dia", "Pedidos", "Vendido"],
            [[d["date"].strftime("%d/%m/%Y"), d["orders"], d["revenue"]] for d in data["r"]["by_day"]])


def _csv_response(name, header, rows):
    """CSV com ; e vírgula decimal (o Excel em português abre direto)."""
    import csv
    import io

    from flask import Response

    out = io.StringIO()
    writer = csv.writer(out, delimiter=";")
    writer.writerow(header)
    for row in rows:
        writer.writerow([str(v).replace(".", ",") if isinstance(v, (Decimal, float)) else v for v in row])
    return Response("﻿" + out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{name}.csv"'})


@admin_bp.route("/relatorios")
def reports():
    today = work_day(g.tenant)
    month_start = today.replace(day=1)
    last_month_end = month_start - timedelta(days=1)
    presets = [
        ("Hoje", today, today),
        ("Ontem", today - timedelta(days=1), today - timedelta(days=1)),
        ("Esta semana", today - timedelta(days=today.weekday()), today),
        ("Últimos 7 dias", today - timedelta(days=6), today),
        ("Últimos 30 dias", today - timedelta(days=29), today),
        ("Este mês", month_start, today),
        ("Mês passado", last_month_end.replace(day=1), last_month_end),
        ("Este ano", today.replace(month=1, day=1), today),
    ]
    kinds = {k: (name, hint, feature) for k, name, hint, feature in REPORT_KINDS}
    kind = request.args.get("tipo") if request.args.get("tipo") in kinds else "resumo"
    locked = bool(kinds[kind][2]) and not has_feature(g.tenant, kinds[kind][2])
    if kind == "fechamento":  # um dia só
        start = end = min(_date(request.args.get("dia") or request.args.get("fim")) or today, today)
    else:
        start = _date(request.args.get("inicio")) or month_start
        end = _date(request.args.get("fim")) or today
        if end < start:
            start, end = end, start
        end = min(end, start + timedelta(days=366))  # no máximo um ano por consulta
    data = {} if locked else _report_data(kind, g.tenant, start, end)
    if request.args.get("formato") == "csv" and not locked:
        header, rows = _report_csv(kind, data)
        return _csv_response(f"{kind}-{start.isoformat()}-a-{end.isoformat()}", header, rows)
    cal = {}
    if kind == "resumo":
        cal_month = _date((request.args.get("mes") or "") + "-01") or end.replace(day=1)
        cal = {"weeks": month_calendar(g.tenant, cal_month.year, cal_month.month),
               "cal_label": f"{MONTHS[cal_month.month - 1]} de {cal_month.year}", "cal_month": cal_month,
               "prev_month": (cal_month - timedelta(days=1)).replace(day=1),
               "next_month": (cal_month + timedelta(days=32)).replace(day=1)}
    return render_template(
        "admin/reports.html", kind=kind, kinds=REPORT_KINDS, kind_name=kinds[kind][0], locked=locked,
        start=start, end=end, period=_period_label(start, end), presets=presets, today=today,
        prev_day=start - timedelta(days=1), next_day=end + timedelta(days=1) if end < today else None,
        **data, **cal,
    )


# ---------- clientes ----------

def customer_rows(tenant_id, q=""):
    """Clientes com nº de pedidos confirmados, total gasto e data do último pedido."""
    stats = dict(
        (cid, (n, total, last))
        for cid, n, total, last in db.session.query(
            Order.customer_id, db.func.count(Order.id), db.func.sum(Order.total), db.func.max(Order.created_at)
        )
        .filter(Order.tenant_id == tenant_id, Order.status.in_(SOLD_STATUSES), Order.customer_id.isnot(None))
        .group_by(Order.customer_id)
    )
    last_any = dict(
        db.session.query(Order.customer_id, db.func.max(Order.created_at))
        .filter(Order.tenant_id == tenant_id, Order.customer_id.isnot(None))
        .group_by(Order.customer_id)
    )
    query = Customer.query.filter_by(tenant_id=tenant_id)
    q = q.strip()
    if q:
        digits = "".join(ch for ch in q if ch.isdigit())
        cond = Customer.name.ilike(f"%{q}%")
        if digits:
            cond = cond | Customer.phone_key.like(f"%{digits}%")
        query = query.filter(cond)
    rows = []
    for c in query:
        n, total, _ = stats.get(c.id, (0, None, None))
        rows.append({
            "customer": c,
            "orders": n,
            "spent": Decimal(str(total)) if total is not None else Decimal("0"),
            "last_order": last_any.get(c.id),
        })
    rows.sort(key=lambda r: r["last_order"] or datetime.min, reverse=True)
    return rows


@admin_bp.route("/clientes")
def customers():
    q = request.args.get("q", "")
    rows = customer_rows(g.tenant.id, q)
    from app.routes.loyalty_admin import loyalty_cards

    return render_template("admin/customers.html", rows=rows[:300], total=len(rows), q=q, loyalty_cards=loyalty_cards)


@admin_bp.route("/clientes/<int:customer_id>/apagar", methods=["POST"])
def customer_erase(customer_id):
    customer = Customer.query.filter_by(tenant_id=g.tenant.id, id=customer_id).first_or_404()
    name = customer.name
    erase_customer(customer)
    db.session.commit()
    flash(f"Dados de “{name}” apagados. Os valores dos pedidos continuam nos relatórios.", "ok")
    return redirect(url_for("admin.customers"))


# ---------- fotos ----------

@admin_bp.route("/fotos")
def photos():
    categories = Category.query.filter(Category.tenant_id == g.tenant.id, Category.kind != "metro")
    return render_template("admin/photos.html", categories=categories.order_by(Category.sort_order, Category.id).all())


def _product_or_404(product_id):
    return Product.query.filter_by(tenant_id=g.tenant.id, id=product_id).first_or_404()


@admin_bp.route("/fotos/<int:product_id>", methods=["POST"])
def photo_upload(product_id):
    product = _product_or_404(product_id)
    # foto enviada da página da categoria volta para ela; da aba Fotos, volta para a aba
    back = (_category_url(product.category_id) if request.form.get("back")
            else redirect(url_for("admin.photos", _anchor=f"p-{product.id}")))
    file = request.files.get("photo")
    if not file or not file.filename:
        flash("Escolha uma foto para enviar.", "error")
        return back
    try:
        new = save_photo(file.stream, g.tenant.slug)
    except PhotoError as e:
        flash(str(e), "error")
        return back
    old, product.image = product.image, new
    db.session.commit()
    delete_photo(old)
    flash(f"Foto de “{product.name}” salva.", "ok")
    return back


@admin_bp.route("/fotos/<int:product_id>/remover", methods=["POST"])
def photo_remove(product_id):
    product = _product_or_404(product_id)
    old, product.image = product.image, None
    db.session.commit()
    delete_photo(old)
    flash(f"Foto de “{product.name}” removida.", "ok")
    return redirect(url_for("admin.photos", _anchor=f"p-{product.id}"))


# ---------- bordas e adicionais ----------

@admin_bp.route("/extras", methods=["GET", "POST"])
def extras():
    borders = Border.query.filter_by(tenant_id=g.tenant.id).order_by(Border.id).all()
    addons = Addon.query.filter_by(tenant_id=g.tenant.id).order_by(Addon.id).all()
    if request.method == "POST":
        form = request.form
        try:
            for border in borders:
                if f"border-price-{border.id}" in form:
                    if f"border-name-{border.id}" in form:
                        if f"border-group-{border.id}" in form:
                            border.group_name = _name(form[f"border-group-{border.id}"], "o tipo da borda", max_length=40)
                        border.name = _name(form[f"border-name-{border.id}"], "o recheio da borda", max_length=60)
                    border.price = _price(form[f"border-price-{border.id}"], f"borda {border.name}")
                    border.active = f"border-active-{border.id}" in form
            _save_border_groups(form, borders)
            for addon in addons:
                if f"addon-whole-{addon.id}" in form:
                    if f"addon-name-{addon.id}" in form:
                        addon.name = _name(form[f"addon-name-{addon.id}"], "o nome do adicional", max_length=80)
                    addon.price_whole = _price(form[f"addon-whole-{addon.id}"], f"adicional {addon.name} (inteira)")
                    addon.price_half = _price(form.get(f"addon-half-{addon.id}"), f"adicional {addon.name} (broto)")
                    # só metade: em branco = o cliente não tem essa opção naquele tamanho
                    if f"addon-whole-side-{addon.id}" in form:
                        addon.price_whole_side = _optional_money(
                            form[f"addon-whole-side-{addon.id}"], f"adicional {addon.name} (inteira, só metade)")
                        addon.price_half_side = _optional_money(
                            form.get(f"addon-half-side-{addon.id}"), f"adicional {addon.name} (broto, só metade)")
                    addon.active = f"addon-active-{addon.id}" in form
            _save("Bordas e adicionais salvos.")
        except FormError as e:
            _reject(e)
        return redirect(url_for("admin.extras"))
    sizes, lines = pizza_sizes_and_lines()
    groups = {}
    for b in borders:
        groups.setdefault(b.group_name, []).append(b)
    return render_template(
        "admin/extras.html", borders=borders, addons=addons, sizes=sizes, lines=lines,
        groups=[{"name": name, "borders": bs, "rules": bs[0].rules()} for name, bs in groups.items()],
    )


def pizza_sizes_and_lines():
    """Tamanhos (sem repetir) e categorias de pizza, onde borda faz sentido; bebida e combo ficam de fora."""
    lines = Category.query.filter(Category.tenant_id == g.tenant.id, Category.kind.in_(("pizza", "doce"))).order_by(
        Category.sort_order, Category.id).all()
    sizes = []
    for c in lines:
        for s in c.sizes():
            if s["label"] not in sizes:
                sizes.append(s["label"])
    return sizes, lines


def _save_border_groups(form, borders):
    """Caixinhas “Onde aparece” de cada tipo de borda: grp-ids-N, grp-size-N, grp-cat-N."""
    sizes, lines = pizza_sizes_and_lines()
    by_id = {b.id: b for b in borders}
    for i in range(100):
        if f"grp-ids-{i}" not in form:
            continue
        group = [by_id[int(x)] for x in form[f"grp-ids-{i}"].split(",") if x.isdigit() and int(x) in by_id]
        if not group:
            continue
        on_sizes, on_lines = form.getlist(f"grp-size-{i}"), form.getlist(f"grp-cat-{i}")
        if not on_sizes or not on_lines:
            raise FormError(f"{group[0].group_name}: marque pelo menos um tamanho e uma categoria em “Onde aparece”. "
                            "Para tirar a borda do site, desmarque “à venda”.")
        if f"grp-name-{i}" in form:  # o nome do tipo aparece uma vez só, no topo do quadro
            group_name = _name(form[f"grp-name-{i}"], "o tipo da borda", max_length=40)
            for b in group:
                b.group_name = group_name
        rules = json.dumps({"no_sizes": [s for s in sizes if s not in on_sizes],
                            "no_categories": [c.slug for c in lines if c.slug not in on_lines]}, ensure_ascii=False)
        for b in group:
            b.rules_json = rules


# ---------- entrega ----------

@admin_bp.route("/entrega", methods=["GET", "POST"])
def delivery():
    hoods = Neighborhood.query.filter_by(tenant_id=g.tenant.id).order_by(Neighborhood.name).all()
    if request.method == "POST":
        form = request.form
        try:
            for hood in hoods:
                if f"fee-{hood.id}" in form:
                    if f"name-{hood.id}" in form:
                        hood.name = _name(form[f"name-{hood.id}"], "o nome do bairro")
                    hood.fee = _price(form[f"fee-{hood.id}"], f"taxa de {hood.name}")
                    hood.active = f"active-{hood.id}" in form
            _save("Taxas de entrega salvas.")
        except FormError as e:
            _reject(e)
        return redirect(url_for("admin.delivery"))
    return render_template("admin/delivery.html", hoods=hoods, km_near=km_near_on(g.tenant))


MAX_KM = Decimal("100")


def _optional_money(text, what):
    return None if not str(text or "").strip() else _price(text, what)


def _optional_km(text, what):
    text = str(text or "").strip().replace(",", ".")
    if not text:
        return None
    try:
        km = Decimal(text)
    except ArithmeticError:
        km = None
    if km is None or not km.is_finite() or not 0 < km <= MAX_KM:
        raise FormError(f"Valor inválido {what}: “{text}”. Use um número de km, ex.: 8 ou 7,5.")
    return km.quantize(Decimal("0.1"))


def _locate_store(tenant, coords_text, cep_text="", number_text=""):
    """Põe a loja no mapa: coordenadas coladas do Google Maps, o CEP + número ou o endereço da aba Loja."""
    from app.services.geo import cep_digits, find_point, geocode, lookup_cep, parse_coords, photon

    if coords_text.strip():
        coords = parse_coords(coords_text)
        if not coords:
            raise FormError("Coordenadas inválidas. No Google Maps, toque e segure no ponto da pizzaria e copie "
                            "os números que aparecem, ex.: -23.2641, -47.2995.")
        tenant.store_lat, tenant.store_lng = coords
        return
    address = (tenant.address or "").strip()
    cep = cep_digits(cep_text) if str(cep_text or "").strip() else None
    if str(cep_text or "").strip() and not cep:
        raise FormError("CEP da pizzaria inválido: são 8 números, ex.: 13310-530.")
    number = str(number_text or "").strip()[:20] or (re.search(r",\s*(\d+)", address) or [None, ""])[1]
    point, info = None, {}
    if cep:
        info = lookup_cep(cep) or {}
        if not info:
            raise FormError("Não achamos este CEP. Confira os números ou cole as coordenadas do Google Maps abaixo.")
        point = find_point(info["street"], number, info["city"], info["uf"], cep)
    elif address:
        point = geocode(q=address) or photon(address) or geocode(q=re.sub(r"\d+", " ", address))
    else:
        raise FormError("Digite o CEP e o número da pizzaria para acharmos ela no mapa.")
    if not point:
        raise FormError("Não achamos a pizzaria no mapa. Confira o CEP e o número, ou cole as coordenadas do "
                        "Google Maps no campo abaixo.")
    tenant.store_cep, tenant.store_number = cep or tenant.store_cep, number or tenant.store_number
    tenant.store_lat, tenant.store_lng = point["lat"], point["lng"]
    tenant.store_city = info.get("city") or point["city"] or tenant.store_city
    tenant.store_uf = info.get("uf") or point["uf"] or tenant.store_uf


def _new_place(tenant, form):
    """O dono mudou o CEP ou o número da pizzaria: procura no mapa de novo."""
    from app.services.geo import cep_digits

    cep, number = cep_digits(form.get("store_cep")), (form.get("store_number") or "").strip()
    return bool(cep and (cep != tenant.store_cep or number != (tenant.store_number or "")))


def _save_km_near(tenant, form):
    """Preço por km de perto: os dois campos juntos, e depois da taxa fixa (senão nunca seria usado)."""
    near_km = _optional_km(form.get("km_near_km"), "na distância do preço de perto")
    near_price = _optional_money(form.get("km_near_price"), "o preço por km de perto")
    if (near_km is None) != (near_price is None):
        raise FormError("Para o preço por km de perto, preencha os dois campos: até quantos km e o valor. "
                        "Para não usar, deixe os dois em branco.")
    if near_price is not None and near_price <= 0:
        raise FormError("O preço por km de perto precisa ser maior que zero.")
    if near_km is not None and tenant.km_base_km is not None and near_km <= tenant.km_base_km:
        raise FormError("A distância do preço por km de perto precisa ser maior que a da taxa fixa.")
    tenant.km_near_km, tenant.km_near_price = near_km, near_price


@admin_bp.route("/entrega/modo", methods=["POST"])
def delivery_mode():
    """Como cobrar a entrega: por bairro (tabela) ou por distância (km até a loja)."""
    tenant, form = g.tenant, request.form
    mode = form.get("delivery_mode")
    try:
        if mode not in ("bairro", "km"):
            raise FormError("Escolha como cobrar a entrega.")
        if mode == "km" and not has_feature(tenant, "km"):
            raise FormError("A entrega por distância (km) não faz parte do seu plano.")
        if mode == "km":
            tenant.km_price = _price(form.get("km_price"), "o preço por km", positive=True)
            tenant.km_base_km = _optional_km(form.get("km_base_km"), "na distância da taxa fixa")
            tenant.km_base_fee = _optional_money(form.get("km_base_fee"), "a taxa fixa")
            if (tenant.km_base_km is None) != (tenant.km_base_fee is None):
                raise FormError("Para a taxa fixa de perto, preencha os dois campos: até quantos km e o valor. "
                                "Para cobrar só pelo km, deixe os dois em branco.")
            if km_near_on(tenant):
                _save_km_near(tenant, form)
            tenant.km_max = _optional_km(form.get("km_max"), "na distância máxima")
            if form.get("store_coords", "").strip() or form.get("relocate") or tenant.store_lat is None or _new_place(tenant, form):
                _locate_store(tenant, form.get("store_coords", ""), form.get("store_cep", ""), form.get("store_number", ""))
        elif form.get("store_coords", "").strip() or form.get("relocate") or _new_place(tenant, form):
            # por bairro: só para o cupom mostrar os km
            _locate_store(tenant, form.get("store_coords", ""), form.get("store_cep", ""), form.get("store_number", ""))
        tenant.delivery_mode = mode
        _save("Entrega pela distância salva." if mode == "km" else "Entrega por bairro salva.")
    except FormError as e:
        _reject(e)
    return redirect(url_for("admin.delivery"))


@admin_bp.route("/entrega/endereco", methods=["POST"])
def delivery_residence():
    """Acréscimo na entrega para apartamento e condomínio (o cliente escolhe o tipo de endereço)."""
    tenant, form = g.tenant, request.form
    try:
        tenant.fee_apartment = _optional_money(form.get("fee_apartment"), "o acréscimo de apartamento")
        tenant.fee_condo = _optional_money(form.get("fee_condo"), "o acréscimo de condomínio")
        _save("Acréscimos por tipo de endereço salvos.")
    except FormError as e:
        _reject(e)
    return redirect(url_for("admin.delivery"))


@admin_bp.route("/entrega/novo", methods=["POST"])
def delivery_new():
    try:
        name = _name(request.form.get("name"), "o nome do bairro")
        exists = Neighborhood.query.filter(
            Neighborhood.tenant_id == g.tenant.id, db.func.lower(Neighborhood.name) == name.lower()
        ).first()
        if exists:
            raise FormError(f"O bairro “{exists.name}” já está na lista.")
        db.session.add(Neighborhood(tenant_id=g.tenant.id, name=name, fee=_price(request.form.get("fee"), f"taxa de {name}")))
        _save(f"Bairro “{name}” adicionado.")
    except FormError as e:
        _reject(e)
    return redirect(url_for("admin.delivery"))


# ---------- loja ----------

MIN_TIME, MAX_TIME = 5, 180


def _minutes_field(text, what):
    try:
        value = int(str(text).strip())
    except (TypeError, ValueError):
        value = 0
    if not MIN_TIME <= value <= MAX_TIME:
        raise FormError(f"{what}: use um número de minutos entre {MIN_TIME} e {MAX_TIME}.")
    return value


def _min_field(text, top, what):
    """Tempo mínimo (opcional): vazio = um tempo só; tem que ser menor que o máximo."""
    if not str(text or "").strip():
        return None
    low = _minutes_field(text, f"Tempo mínimo de {what}")
    if low >= top:
        raise FormError(f"O tempo mínimo de {what} tem que ser menor que o máximo ({top} min).")
    return low


@admin_bp.route("/loja/tempo", methods=["POST"])
def store_time():
    """Botões −5 / +5 do Início: ajusta o tempo de entrega ou de retirada na hora (mínimo e máximo juntos)."""
    which = request.form.get("which")
    field = {"entrega": "eta_minutes", "retirada": "pickup_minutes"}.get(which)
    low_field = {"entrega": "eta_min_minutes", "retirada": "pickup_min_minutes"}.get(which)
    try:
        delta = int(request.form.get("delta", "0"))
    except ValueError:
        delta = 0
    if not field or abs(delta) > 60:
        abort(400)
    value = min(MAX_TIME, max(MIN_TIME, getattr(g.tenant, field) + delta))
    low = getattr(g.tenant, low_field)
    if low:  # a faixa anda junto: 40 a 60 → 45 a 65
        low = min(value - 5, max(MIN_TIME, low + delta))
        setattr(g.tenant, low_field, low if low >= MIN_TIME else None)
    setattr(g.tenant, field, value)
    db.session.commit()
    flash(f"Tempo de {which} agora: {wait_text(g.tenant, which == 'retirada')}. Vale para os próximos pedidos.", "ok")
    return redirect(url_for("admin.index"))


def _minutes(text):
    match = re.fullmatch(r"([01]\d|2[0-3]):([0-5]\d)", str(text or ""))
    return int(match[1]) * 60 + int(match[2]) if match else None


LATEST_NEXT_DAY_CLOSE = 6 * 60  # fechar até as 06:00 = madrugada do dia seguinte; depois disso é engano


# abre o painel com impressão direta. Perfil próprio do navegador: com o Chrome já aberto, a opção
# --kiosk-printing seria ignorada e voltaria a aparecer a janela de impressão.
PRINT_SHORTCUT = r"""@echo off
rem Abre o painel da loja imprimindo direto na impressora padrao do Windows, sem a janela de impressao.
set "PAINEL={url}"
set "PERFIL=%LOCALAPPDATA%\PainelLoja-{slug}"
set "NAVEGADOR="
for %%N in (
  "%ProgramFiles%\Google\Chrome\Application\chrome.exe"
  "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"
  "%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"
  "%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"
  "%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"
) do if not defined NAVEGADOR if exist "%%~N" set "NAVEGADOR=%%~N"
if not defined NAVEGADOR goto semnavegador
start "" "%NAVEGADOR%" --kiosk-printing --user-data-dir="%PERFIL%" --no-first-run --no-default-browser-check "%PAINEL%"
exit /b 0
:semnavegador
echo Nao achei o Google Chrome nem o Microsoft Edge neste computador.
echo Instale o Google Chrome e abra este arquivo de novo.
pause
exit /b 1
"""


@admin_bp.route("/loja/atalho-impressao")
def print_shortcut():
    """Arquivo para o computador da loja: dois cliques abrem o painel com o cupom saindo direto."""
    scheme = request.headers.get("X-Forwarded-Proto", request.scheme)
    body = PRINT_SHORTCUT.format(url=url_for("admin.orders", _external=True, _scheme=scheme), slug=g.tenant.slug)
    return Response(body.replace("\n", "\r\n"), mimetype="application/octet-stream",
                    headers={"Content-Disposition": 'attachment; filename="Abrir painel com impressao direta.cmd"'})


@admin_bp.route("/loja", methods=["GET", "POST"])
def store():
    tenant = g.tenant
    if request.method == "POST":
        form = request.form
        try:
            if form.get("status") not in STORE_STATUS:
                raise FormError("Escolha se a loja segue o horário, fica aberta ou fica fechada.")
            whatsapp = re.sub(r"\D", "", form.get("whatsapp", ""))
            if not re.fullmatch(r"55\d{10,11}", whatsapp):
                raise FormError("WhatsApp inválido. Use 55 + DDD + número, ex.: 5511973937104.")
            hours = {}
            for day in range(7):
                opens, closes = _minutes(form.get(f"open-{day}")), _minutes(form.get(f"close-{day}"))
                if opens is not None and closes is not None and closes < opens and closes <= LATEST_NEXT_DAY_CLOSE:
                    closes += 1440  # fecha depois da meia-noite, na madrugada do dia seguinte
                valid = opens is not None and closes is not None and opens < closes
                if f"closed-{day}" in form:
                    # dia fechado guarda o horário digitado, para valer quando o dono reabrir o dia
                    hours[str(day)] = [opens, closes, 0] if valid else None
                    continue
                if not valid:
                    raise FormError(
                        f"Horário inválido em {WEEKDAYS[day]}: o fechamento precisa ser depois da abertura "
                        "(ou de madrugada, até as 06:00)."
                    )
                hours[str(day)] = [opens, closes]
            if "name" in form:
                tenant.name = _name(form.get("name"), "o nome da loja")
                if form.get("business_type") in BUSINESS_TYPES:
                    tenant.business_type = form["business_type"]
                tenant.address = form.get("address", "").strip()[:255]
                tenant.instagram = form.get("instagram", "").strip().lstrip("@")[:120]
            if "slogan" in form:
                tenant.slogan = " ".join(form["slogan"].split())[:120] or None
            if "other_payments" in form:
                chosen = [p for p in PAYMENT_OPTIONS if p in form.getlist("payments")]
                chosen += [p.strip()[:30] for p in form["other_payments"].split(",") if p.strip()]
                if not chosen:
                    raise FormError("Marque pelo menos uma forma de pagamento.")
                tenant.accepted_payments = ",".join(dict.fromkeys(chosen))
            if "pix_key_type" in form:
                _save_pix(tenant, form)
            if "notices" in form:
                lines = [" ".join(line.split())[:200] for line in form["notices"].splitlines() if line.strip()]
                tenant.notices = "\n".join(lines[:10])
            if "min_order" in form:
                text = form["min_order"].strip()
                tenant.min_order = _price(text, "pedido mínimo") if text else None
            if form.get("label_size") in LABEL_SIZES:
                tenant.label_width_mm, tenant.label_height_mm = LABEL_SIZES[form["label_size"]]
                tenant.auto_print = "auto_print" in form
                tenant.print_dispatch = "print_dispatch" in form
                font = form.get("receipt_font", type=int)
                if font in RECEIPT_FONTS:
                    tenant.receipt_font = font
            if "eta_minutes" in form:
                tenant.eta_minutes = _minutes_field(form["eta_minutes"], "Tempo de entrega")
                tenant.pickup_minutes = _minutes_field(form.get("pickup_minutes"), "Tempo para retirada")
                tenant.eta_min_minutes = _min_field(form.get("eta_min_minutes"), tenant.eta_minutes, "entrega")
                tenant.pickup_min_minutes = _min_field(form.get("pickup_min_minutes"), tenant.pickup_minutes, "retirada")
            tenant.whatsapp = whatsapp
            tenant.is_open_override = STORE_STATUS[form["status"]]
            tenant.hours_json = json.dumps(hours)
            _save("Dados da loja salvos.")
        except FormError as e:
            _reject(e)
        return redirect(url_for("admin.store"))

    hours = json.loads(tenant.hours_json) if tenant.hours_json else {}
    fmt = lambda m: f"{m % 1440 // 60:02d}:{m % 60:02d}"  # noqa: E731
    days = [
        {"n": d, "name": WEEKDAYS[d],
         "closed": not hours.get(str(d)) or (len(hours[str(d)]) > 2 and not hours[str(d)][2]),
         "open": fmt(hours[str(d)][0]) if hours.get(str(d)) else "18:00",
         "close": fmt(hours[str(d)][1]) if hours.get(str(d)) else "22:00"}
        for d in (1, 2, 3, 4, 5, 6, 0)
    ]
    status = next(k for k, v in STORE_STATUS.items() if v is tenant.is_open_override)
    payments = [p for p in (tenant.accepted_payments or "").split(",") if p]
    return render_template(
        "admin/store.html", days=days, status=status, payment_options=PAYMENT_OPTIONS, label_sizes=LABEL_NAMES,
        label_size=f"{tenant.label_width_mm}x{tenant.label_height_mm}",
        receipt_fonts=RECEIPT_FONTS,
        payments=payments, other_payments=", ".join(p for p in payments if p not in PAYMENT_OPTIONS),
        pix_types=PIX_KEY_TYPES,
    )


def _save_pix(tenant, form):
    """Chave Pix do QR Code do site. Chave em branco desliga o Pix pelo site."""
    text = form.get("pix_key", "").strip()
    if not text:
        tenant.pix_key = tenant.pix_key_type = tenant.pix_name = tenant.pix_city = None
        return
    try:
        tenant.pix_key = normalize_pix_key(form.get("pix_key_type"), text)
    except PixKeyError as e:
        raise FormError(str(e)) from None
    tenant.pix_key_type = form.get("pix_key_type")
    tenant.pix_name = " ".join(form.get("pix_name", "").split())[:25] or None
    city = " ".join(form.get("pix_city", "").split())[:15]
    if not city:
        raise FormError("Pix: informe a cidade da loja (ex.: Itu).")
    tenant.pix_city = city
