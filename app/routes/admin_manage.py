"""Painel: criação e exclusão de itens do cardápio, visual do site e usuários.

Complementa app/routes/admin.py (mesmo blueprint, mesmas regras de login e CSRF).
"""

import json
import re
from decimal import Decimal

from flask import abort, flash, g, jsonify, redirect, render_template, request, url_for

from app.extensions import db
from app.models import (
    MIN_PASSWORD_LENGTH,
    Addon,
    AdminUser,
    Banner,
    Border,
    Category,
    LoyaltyProgram,
    Neighborhood,
    OrderItemFlavor,
    Product,
    ProductVariant,
    Promotion,
)
from app.routes.admin import (FormError, _category_or_404, _category_url, _name, _optional_money, _price, _reject, _save,
                              admin_bp, save_category_look)
from app.services.business import MAX_PICKS
from app.services.costs import MAX_FEE, PAY_METHODS, fee_rates
from app.services.photos import PhotoError, delete_photo, normalize, save_photo
from app.services.plans import has as has_feature
from app.services.promotions import forget_product

MAX_SIZE_FLAVORS = 6
BANNER_SIDE = 1600
ROLES = {"dono": "Dono (acesso a tudo)", "funcionario": "Funcionário (só pedidos)"}


def _back(category_id=None, anchor=None):
    """Volta para a página da categoria ou, sem categoria, para o resumo do cardápio."""
    return _category_url(category_id, anchor) if category_id else redirect(url_for("admin.menu"))


def _size_max(kind, text, what):
    """Número de cada tamanho: sabores (pizza), complementos grátis (monte o seu) ou 1 (lanche, bebida)."""
    if kind == "montar":
        try:
            n = int(text)
        except (TypeError, ValueError):
            n = -1
        if not 0 <= n <= MAX_PICKS:
            raise FormError(f"{what}: os complementos grátis vão de 0 a {MAX_PICKS}.")
        return n
    if kind in ("bebida", "lanche"):
        return 1
    return _max_flavors(text, what)


def _max_flavors(text, what):
    try:
        n = int(text)
    except (TypeError, ValueError):
        n = 0
    if not 1 <= n <= MAX_SIZE_FLAVORS:
        raise FormError(f"{what}: o máximo de sabores vai de 1 a {MAX_SIZE_FLAVORS}.")
    return n


def _unique_slug(name):
    base = normalize(name).replace(" ", "-") or "linha"
    taken = {c.slug for c in Category.query.filter_by(tenant_id=g.tenant.id)}
    slug, n = base, 2
    while slug in taken:
        slug, n = f"{base}-{n}", n + 1
    return slug


def _ordered_categories():
    cats = Category.query.filter_by(tenant_id=g.tenant.id).order_by(Category.sort_order, Category.id).all()
    for i, c in enumerate(cats):
        c.sort_order = i
    return cats


# ---------- categorias (no código: Category; o dono vê "categoria") ----------

def _new_sizes(form, kind):
    """Tamanhos do formulário de nova categoria: size_label-0, size_max-0, ... (ou o par antigo size_label/size_max)."""
    pairs = [(form.get(f"size_label-{i}", ""), form.get(f"size_max-{i}")) for i in range(20)]
    if form.get("size_label"):
        pairs.insert(0, (form["size_label"], form.get("size_max")))
    sizes = []
    for label, max_text in pairs:
        if not label.strip():
            continue
        label = _name(label, "o nome do tamanho", max_length=30)
        sizes.append({"label": label, "max_flavors": _size_max(kind, max_text, label)})
    if not sizes:
        raise FormError("Informe pelo menos um tamanho (ex.: Inteira, ou Lata 350ml para bebida).")
    labels = [s["label"].lower() for s in sizes]
    if len(set(labels)) != len(labels):
        raise FormError("Há dois tamanhos com o mesmo nome.")
    return sizes


@admin_bp.route("/cardapio/linha/nova", methods=["POST"])
def line_new():
    form = request.form
    try:
        name = _name(form.get("name"), "o nome da categoria", max_length=80)
        kind = form.get("kind") if form.get("kind") in ("pizza", "doce", "lanche", "montar", "bebida") else "pizza"
        sizes = _new_sizes(form, kind)
        cats = _ordered_categories()
        combos = [c for c in cats if c.kind == "metro"]
        position = combos[0].sort_order if combos else len(cats)  # nova linha entra antes do combo
        for c in cats:
            if c.sort_order >= position:
                c.sort_order += 1
        category = Category(
            tenant_id=g.tenant.id, name=name, slug=_unique_slug(name), kind=kind,
            allows_addons=kind != "bebida" and "allows_addons" in form, sort_order=position,
            icon={"lanche": "lanche", "montar": "tigela", "bebida": "copo"}.get(kind, "fatia"),
            sizes_json=json.dumps(sizes, ensure_ascii=False),
        )
        db.session.add(category)
        _save(f"Categoria “{name}” criada. Agora cadastre os itens com os preços.")
        db.session.refresh(category)
        return _back(category.id, "adicionar")
    except FormError as e:
        _reject(e)
    return redirect(url_for("admin.category_new"))


@admin_bp.route("/cardapio/<int:category_id>/linha", methods=["POST"])
def line_save(category_id):
    category = _category_or_404(category_id)
    if category.kind == "metro":
        abort(400)
    form = request.form
    try:
        category.name = _name(form.get("name"), "o nome da categoria", max_length=80)
        save_category_look(category, form)
        category.allows_addons = "allows_addons" in form
        old_sizes = category.sizes()
        new_sizes, renames, removed = [], {}, []
        for i, size in enumerate(old_sizes):
            if f"size-del-{i}" in form:
                removed.append(size["label"])
                continue
            label = _name(form.get(f"size-label-{i}", size["label"]), "o nome do tamanho", max_length=30)
            n = _size_max(category.kind, form.get(f"size-max-{i}"), label)
            new_sizes.append({"label": label, "max_flavors": n})
            pieces = form.get(f"size-slices-{i}", "").strip()
            if pieces.isdigit() and int(pieces) <= 32:  # vazio = automático (Broto 4, Inteira 8)
                new_sizes[-1]["slices"] = int(pieces)
            renames[size["label"]] = new_sizes[-1]
        if form.get("new_size_label", "").strip():
            label = _name(form["new_size_label"], "o nome do novo tamanho", max_length=30)
            n = _size_max(category.kind, form.get("new_size_max"), label)
            new_sizes.append({"label": label, "max_flavors": n})
        labels = [s["label"].lower() for s in new_sizes]
        if not new_sizes:
            raise FormError("A categoria precisa ter pelo menos um tamanho.")
        if len(set(labels)) != len(labels):
            raise FormError("Há dois tamanhos com o mesmo nome.")
        orphans = [p.name for p in category.products if p.variants and all(v.label in removed for v in p.variants)]
        if orphans:
            raise FormError(f"Não dá para remover esse tamanho: {', '.join(orphans[:5])} só tem(êm) ele. "
                            "Coloque o preço de outro tamanho nesses itens primeiro, ou exclua os itens.")
        for product in category.products:
            for variant in list(product.variants):
                if variant.label in removed:
                    product.variants.remove(variant)
                elif variant.label in renames:  # renames: nome antigo -> tamanho novo
                    size = renames[variant.label]
                    variant.label, variant.max_flavors = size["label"], size["max_flavors"]
        _rename_size_everywhere(category, {old: size["label"] for old, size in renames.items() if old != size["label"]})
        category.sizes_json = json.dumps(new_sizes, ensure_ascii=False)
        if category.kind in ("pizza", "doce"):
            valid = {c.slug for c in Category.query.filter(Category.tenant_id == category.tenant_id, Category.id != category.id,
                                                           Category.kind.in_(("pizza", "doce")))}
            chosen = [s for s in dict.fromkeys(form.getlist("mix")) if s in valid]
            category.mix_sources = json.dumps(chosen) if chosen else None
        _save(f"Configurações de “{category.name}” salvas.")
    except FormError as e:
        _reject(e)
    return _back(category.id)


def _rename_size_everywhere(category, renames):
    """Tamanho renomeado: promoções, cartões fidelidade e bordas que citavam o nome antigo passam a usar o novo
    (senão a promoção sai do ar sem aviso, o prêmio fica impossível de usar e a borda volta a aparecer)."""
    if not renames:
        return
    for promo in Promotion.query.filter_by(tenant_id=g.tenant.id, category_id=category.id):
        promo.size_label = renames.get(promo.size_label, promo.size_label)
    for program in LoyaltyProgram.query.filter_by(tenant_id=g.tenant.id, reward_category_id=category.id):
        program.reward_size = renames.get(program.reward_size, program.reward_size)
    still_used = {v.label for c in Category.query.filter(Category.tenant_id == g.tenant.id, Category.id != category.id)
                  for p in c.products for v in p.variants}
    for border in Border.query.filter_by(tenant_id=g.tenant.id):
        rules = border.rules()
        sizes = list(rules["no_sizes"])
        for old, new in renames.items():
            if old in sizes:
                if old not in still_used:
                    sizes.remove(old)
                if new not in sizes:
                    sizes.append(new)
        if sizes != rules["no_sizes"]:
            border.rules_json = json.dumps({**rules, "no_sizes": sizes}, ensure_ascii=False)


def _forget_in_loyalty(category_id=None, product_id=None):
    """Categoria ou sabor excluído: tira dos cartões fidelidade. Cartão sem categoria que vale selo,
    sem a categoria do prêmio ou sem sabor para o prêmio é desligado. Devolve os nomes desligados."""
    off = []
    for program in LoyaltyProgram.query.filter_by(tenant_id=g.tenant.id):
        counted = [c for c in program.counted() if c != category_id]
        products = [p for p in program.reward_products() if p != product_id]
        if category_id is not None and program.reward_category_id == category_id:
            program.reward_category_id, products = None, []
        if counted == program.counted() and products == program.reward_products() and program.reward_category_id:
            continue  # cartão não usava o que foi excluído
        program.count_category_ids = json.dumps(counted)
        program.reward_product_ids = json.dumps(products)
        if program.active and (not counted or not program.reward_category_id or not products):
            program.active = False
            off.append(program.name)
    return off


@admin_bp.route("/cardapio/ordem", methods=["POST"])
def line_order():
    """Nova ordem das categorias, arrastando na aba Cardápio: {"ids": [3, 1, 2]}."""
    ids = (request.get_json(silent=True) or {}).get("ids")
    cats = {c.id: c for c in _ordered_categories()}
    if not isinstance(ids, list) or sorted(ids) != sorted(cats):
        return jsonify(ok=False, error="A lista de categorias mudou. Atualize a página."), 400
    for i, cid in enumerate(ids):
        cats[cid].sort_order = i
    db.session.commit()
    return jsonify(ok=True)


@admin_bp.route("/cardapio/<int:category_id>/mover", methods=["POST"])
def line_move(category_id):
    category = _category_or_404(category_id)
    cats = _ordered_categories()
    i = cats.index(category)
    j = i - 1 if request.form.get("dir") == "up" else i + 1
    if 0 <= j < len(cats):
        cats[i].sort_order, cats[j].sort_order = cats[j].sort_order, cats[i].sort_order
    db.session.commit()
    return _back()


@admin_bp.route("/cardapio/<int:category_id>/excluir", methods=["POST"])
def line_delete(category_id):
    category = _category_or_404(category_id)
    if category.kind == "metro":
        abort(400)
    name, slug = category.name, category.slug
    for promo in Promotion.query.filter_by(tenant_id=g.tenant.id, category_id=category.id):
        delete_photo(promo.image)
        db.session.delete(promo)
    cards_off = _forget_in_loyalty(category_id=category.id)  # antes dos sabores, para avisar quais cartões
    for product in list(category.products):
        _delete_product(product)
    for combo in Category.query.filter_by(tenant_id=g.tenant.id, kind="metro"):
        sources = combo.combo_settings()["sources"]
        if slug in sources:
            combo.combo_sources = json.dumps([s for s in sources if s != slug])
    db.session.delete(category)
    db.session.commit()
    flash(f"Categoria “{name}” e os itens dela foram excluídos."
          + (f" O cartão fidelidade {', '.join(cards_off)} foi desligado: confira em Fidelidade." if cards_off else ""), "ok")
    return _back()


# ---------- sabores ----------

def _delete_product(product):
    OrderItemFlavor.query.filter_by(product_id=product.id).update({"product_id": None})
    forget_product(product.tenant_id, product.id)
    _forget_in_loyalty(product_id=product.id)
    image = product.image
    db.session.delete(product)
    delete_photo(image)


@admin_bp.route("/cardapio/sabor/<int:product_id>/excluir", methods=["POST"])
def product_delete(product_id):
    product = Product.query.filter_by(tenant_id=g.tenant.id, id=product_id).first_or_404()
    name, category_id = product.name, product.category_id
    _delete_product(product)
    db.session.commit()
    flash(f"“{name}” excluído. Os pedidos antigos continuam nos relatórios.", "ok")
    return _back(category_id)


# ---------- bordas e adicionais ----------

@admin_bp.route("/extras/borda/nova", methods=["POST"])
def border_new():
    form = request.form
    try:
        group = _name(form.get("group"), "o tipo da borda", max_length=40)
        name = _name(form.get("name"), "o recheio da borda", max_length=60)
        same_type = Border.query.filter_by(tenant_id=g.tenant.id, group_name=group).first()
        db.session.add(Border(tenant_id=g.tenant.id, group_name=group, name=name, price=_price(form.get("price"), f"borda {name}"),
                              rules_json=same_type.rules_json if same_type else None))  # segue “Onde aparece” do tipo
        _save(f"Borda “{group} — {name}” criada.")
    except FormError as e:
        _reject(e)
    return redirect(url_for("admin.extras"))


@admin_bp.route("/extras/borda/<int:border_id>/excluir", methods=["POST"])
def border_delete(border_id):
    border = Border.query.filter_by(tenant_id=g.tenant.id, id=border_id).first_or_404()
    db.session.delete(border)
    db.session.commit()
    flash(f"Borda “{border.group_name} — {border.name}” excluída.", "ok")
    return redirect(url_for("admin.extras"))


@admin_bp.route("/extras/adicional/novo", methods=["POST"])
def addon_new():
    form = request.form
    try:
        name = _name(form.get("name"), "o nome do adicional", max_length=80)
        db.session.add(Addon(
            tenant_id=g.tenant.id, name=name,
            price_whole=_price(form.get("price_whole"), f"adicional {name} (inteira)"),
            price_half=_price(form.get("price_half"), f"adicional {name} (broto)"),
            price_whole_side=_optional_money(form.get("price_whole_side"), f"adicional {name} (inteira, só metade)"),
            price_half_side=_optional_money(form.get("price_half_side"), f"adicional {name} (broto, só metade)"),
        ))
        _save(f"Adicional “{name}” criado.")
    except FormError as e:
        _reject(e)
    return redirect(url_for("admin.extras"))


@admin_bp.route("/extras/adicional/<int:addon_id>/excluir", methods=["POST"])
def addon_delete(addon_id):
    addon = Addon.query.filter_by(tenant_id=g.tenant.id, id=addon_id).first_or_404()
    db.session.delete(addon)
    db.session.commit()
    flash(f"Adicional “{addon.name}” excluído.", "ok")
    return redirect(url_for("admin.extras"))


# ---------- bairros ----------

@admin_bp.route("/entrega/<int:hood_id>/excluir", methods=["POST"])
def delivery_delete(hood_id):
    hood = Neighborhood.query.filter_by(tenant_id=g.tenant.id, id=hood_id).first_or_404()
    db.session.delete(hood)
    db.session.commit()
    flash(f"Bairro “{hood.name}” excluído.", "ok")
    return redirect(url_for("admin.delivery"))


# ---------- visual: banners e fundo ----------

def _ordered_banners():
    banners = Banner.query.filter_by(tenant_id=g.tenant.id).order_by(Banner.sort_order, Banner.id).all()
    for i, b in enumerate(banners):
        b.sort_order = i
    return banners


@admin_bp.route("/visual")
def visual():
    from app.services.site_options import FONTS, options

    return render_template("admin/visual.html", banners=_ordered_banners(), site=options(g.tenant), fonts=FONTS)


@admin_bp.route("/visual/site", methods=["POST"])
def visual_site():
    """Como o site funciona: filtro, escolha dos sabores, bordas, layout e cor (services/site_options.py)."""
    from app.services.site_options import DEFAULTS, from_form

    opts = DEFAULTS if request.form.get("reset") else from_form(request.form)
    g.tenant.site_options = json.dumps(opts)
    _save("Site voltou ao padrão." if request.form.get("reset") else "Pronto! O site já está com as novas opções.")
    return redirect(url_for("admin.visual") + "#site")


def _uploaded_image():
    file = request.files.get("photo")
    if not file or not file.filename:
        raise PhotoError("Escolha uma imagem para enviar.")
    return save_photo(file.stream, g.tenant.slug, max_side=BANNER_SIDE)


@admin_bp.route("/visual/banner", methods=["POST"])
def banner_new():
    try:
        name = _uploaded_image()
    except PhotoError as e:
        flash(str(e), "error")
        return redirect(url_for("admin.visual"))
    db.session.add(Banner(tenant_id=g.tenant.id, image=name, sort_order=len(_ordered_banners())))
    db.session.commit()
    flash("Banner adicionado ao carrossel.", "ok")
    return redirect(url_for("admin.visual"))


@admin_bp.route("/visual/banner/<int:banner_id>/mover", methods=["POST"])
def banner_move(banner_id):
    banners = _ordered_banners()
    banner = next((b for b in banners if b.id == banner_id), None) or abort(404)
    i = banners.index(banner)
    j = i - 1 if request.form.get("dir") == "up" else i + 1
    if 0 <= j < len(banners):
        banners[i].sort_order, banners[j].sort_order = banners[j].sort_order, banners[i].sort_order
    db.session.commit()
    return redirect(url_for("admin.visual"))


@admin_bp.route("/visual/banner/<int:banner_id>/excluir", methods=["POST"])
def banner_delete(banner_id):
    banner = Banner.query.filter_by(tenant_id=g.tenant.id, id=banner_id).first_or_404()
    image = banner.image
    db.session.delete(banner)
    db.session.commit()
    delete_photo(image)
    flash("Banner removido.", "ok")
    return redirect(url_for("admin.visual"))


@admin_bp.route("/visual/fundo", methods=["POST"])
def background_upload():
    try:
        name = _uploaded_image()
    except PhotoError as e:
        flash(str(e), "error")
        return redirect(url_for("admin.visual"))
    old, g.tenant.background_image = g.tenant.background_image, name
    db.session.commit()
    delete_photo(old)
    flash("Imagem de fundo trocada.", "ok")
    return redirect(url_for("admin.visual"))


@admin_bp.route("/visual/fundo/remover", methods=["POST"])
def background_remove():
    old, g.tenant.background_image = g.tenant.background_image, None
    db.session.commit()
    delete_photo(old)
    flash("Imagem de fundo removida; o site volta ao fundo padrão.", "ok")
    return redirect(url_for("admin.visual"))


# ---------- usuários ----------

USERNAME = re.compile(r"[a-z0-9._-]{1,60}")


@admin_bp.route("/usuarios", methods=["GET", "POST"])
def users():
    if request.method == "POST":
        form = request.form
        username = form.get("username", "").strip().lower()
        role = form.get("role") if form.get("role") in ROLES else "funcionario"
        if role != "dono" and not has_feature(g.tenant, "funcionarios"):
            flash("Acesso para funcionários não faz parte do seu plano.", "error")
        elif not USERNAME.fullmatch(username):
            flash("Usuário inválido: use letras minúsculas, números, ponto, hífen ou _ (sem espaço).", "error")
        elif AdminUser.query.filter_by(tenant_id=g.tenant.id, username=username).first():
            flash(f"Já existe o usuário “{username}”.", "error")
        elif len(form.get("password", "")) < MIN_PASSWORD_LENGTH:
            flash(f"A senha precisa ter pelo menos {MIN_PASSWORD_LENGTH} caracteres.", "error")
        else:
            user = AdminUser(tenant_id=g.tenant.id, username=username, role=role)
            user.set_password(form["password"])
            db.session.add(user)
            db.session.commit()
            flash(f"Usuário “{username}” criado. Passe a senha para a pessoa e peça para ela trocar.", "ok")
        return redirect(url_for("admin.users"))
    accounts = AdminUser.query.filter_by(tenant_id=g.tenant.id).order_by(AdminUser.username).all()
    return render_template("admin/users.html", accounts=accounts, roles=ROLES)


def _user_or_404(user_id):
    return AdminUser.query.filter_by(tenant_id=g.tenant.id, id=user_id).first_or_404()


@admin_bp.route("/usuarios/<int:user_id>/senha", methods=["POST"])
def user_password(user_id):
    user = _user_or_404(user_id)
    password = request.form.get("password", "")
    if len(password) < MIN_PASSWORD_LENGTH:
        flash(f"A senha precisa ter pelo menos {MIN_PASSWORD_LENGTH} caracteres.", "error")
    else:
        user.set_password(password)
        user.password_changed = False  # senha passada por outra pessoa: a dona dela deve trocar
        user.failed_attempts, user.locked_until = 0, None
        db.session.commit()
        flash(f"Senha de “{user.username}” redefinida.", "ok")
    return redirect(url_for("admin.users"))


@admin_bp.route("/usuarios/<int:user_id>/excluir", methods=["POST"])
def user_delete(user_id):
    user = _user_or_404(user_id)
    if user.id == g.admin.id:
        flash("Você não pode excluir o próprio usuário.", "error")
    else:
        db.session.delete(user)
        db.session.commit()
        flash(f"Usuário “{user.username}” excluído.", "ok")
    return redirect(url_for("admin.users"))


# ---------- estoque: liga/desliga rápido, salva na hora ----------

STOCK_TYPES = {"product": Product, "variant": ProductVariant, "border": Border, "addon": Addon}


@admin_bp.route("/estoque")
def stock():
    categories = Category.query.filter_by(tenant_id=g.tenant.id).order_by(Category.sort_order, Category.id).all()
    return render_template(
        "admin/stock.html",
        categories=[c for c in categories if c.products],
        borders=Border.query.filter_by(tenant_id=g.tenant.id).order_by(Border.id).all(),
        addons=Addon.query.filter_by(tenant_id=g.tenant.id).order_by(Addon.id).all(),
    )


def _stock_item(kind, item_id):
    model = STOCK_TYPES.get(kind)
    if model is None or not isinstance(item_id, int):
        abort(400)
    if model is ProductVariant:
        item = ProductVariant.query.join(Product).filter(ProductVariant.id == item_id, Product.tenant_id == g.tenant.id).first()
    else:
        item = model.query.filter_by(tenant_id=g.tenant.id, id=item_id).first()
    return item or abort(404)


@admin_bp.route("/estoque/alternar", methods=["POST"])
def stock_toggle():
    data = request.get_json(silent=True) or {}
    item = _stock_item(data.get("type"), data.get("id"))
    item.active = bool(data.get("active"))
    db.session.commit()
    return jsonify(ok=True, active=item.active)


@admin_bp.route("/estoque/lote", methods=["POST"])
def stock_bulk():
    """Liga ou desliga vários sabores de uma vez (ex.: todos que levam calabresa)."""
    data = request.get_json(silent=True) or {}
    ids = [i for i in data.get("ids") or [] if isinstance(i, int)][:500]
    products = Product.query.filter(Product.tenant_id == g.tenant.id, Product.id.in_(ids)).all() if ids else []
    for p in products:
        p.active = bool(data.get("active"))
    db.session.commit()
    return jsonify(ok=True, changed=len(products))


# ---------- visual novo: foto do título da categoria e foto do topo ----------

@admin_bp.route("/cardapio/<int:category_id>/imagem", methods=["POST"])
def category_banner_upload(category_id):
    category = _category_or_404(category_id)
    try:
        name = _uploaded_image()
    except PhotoError as e:
        flash(str(e), "error")
        return _back(category.id)
    old, category.banner_image = category.banner_image, name
    db.session.commit()
    delete_photo(old)
    flash(f"Foto do título de “{category.name}” trocada.", "ok")
    return _back(category.id)


@admin_bp.route("/cardapio/<int:category_id>/imagem/remover", methods=["POST"])
def category_banner_remove(category_id):
    category = _category_or_404(category_id)
    old, category.banner_image = category.banner_image, None
    db.session.commit()
    delete_photo(old)
    flash(f"Foto do título de “{category.name}” removida.", "ok")
    return _back(category.id)


@admin_bp.route("/visual/topo", methods=["POST"])
def hero_upload():
    try:
        name = _uploaded_image()
    except PhotoError as e:
        flash(str(e), "error")
        return redirect(url_for("admin.visual"))
    old, g.tenant.hero_image = g.tenant.hero_image, name
    db.session.commit()
    delete_photo(old)
    flash("Foto do topo do site trocada.", "ok")
    return redirect(url_for("admin.visual"))


@admin_bp.route("/visual/topo/remover", methods=["POST"])
def hero_remove():
    old, g.tenant.hero_image = g.tenant.hero_image, None
    db.session.commit()
    delete_photo(old)
    flash("Foto do topo removida.", "ok")
    return redirect(url_for("admin.visual"))


# ---------- custos (relatório de lucro) ----------

@admin_bp.route("/custos", methods=["GET", "POST"])
def costs():
    """Quanto custa fazer cada item, % estimado por linha e taxa da maquininha (services/costs.py)."""
    categories = Category.query.filter_by(tenant_id=g.tenant.id).order_by(Category.sort_order, Category.id).all()
    categories = [c for c in categories if c.products]
    borders = Border.query.filter_by(tenant_id=g.tenant.id).order_by(Border.group_name, Border.id).all()
    if request.method == "POST":
        form = request.form
        try:
            fees = {}
            for method in PAY_METHODS:
                value = _cost_value(form.get(f"fee-{method}"), f"a taxa do {method}", MAX_FEE)
                if value is not None:
                    fees[method] = float(value)
            g.tenant.payment_fees = json.dumps(fees, ensure_ascii=False) if fees else None
            for c in categories:
                c.cost_percent = _cost_value(form.get(f"pct-{c.id}"), f"o % de custo de {c.name}", Decimal("100"))
                for p in c.products:
                    for v in p.variants:
                        v.cost = _cost_value(form.get(f"cost-{v.id}"), f"o custo de {p.name} {v.label}")
            for b in borders:
                b.cost = _cost_value(form.get(f"bcost-{b.id}"), f"o custo da borda {b.name}")
            _save("Custos salvos. O relatório Lucro real já usa os valores novos.")
            return redirect(url_for("admin.costs"))
        except FormError as e:
            _reject(e)
    return render_template("admin/costs.html", categories=categories, borders=borders,
                           fees=fee_rates(g.tenant), methods=PAY_METHODS)


def _cost_value(text, what, limit=Decimal("10000")):
    """Valor opcional (vazio = sem custo). Aceita 12,50."""
    if not (text or "").strip():
        return None
    value = _price(text, what)
    if value < 0 or value > limit:
        raise FormError(f"Confira {what}: “{text}”.")
    return value


@admin_bp.route("/cardapio/<int:category_id>/complementos", methods=["POST"])
def picks_save(category_id):
    """Lista de complementos grátis do “monte o seu” (açaí, marmita)."""
    category = _category_or_404(category_id)
    if category.kind != "montar":
        abort(400)
    form = request.form
    try:
        options = [" ".join(line.split()) for line in form.get("pick_options", "").splitlines() if line.strip()]
        if any(len(o) > 60 for o in options):
            raise FormError("Cada complemento pode ter até 60 caracteres.")
        if len({o.lower() for o in options}) != len(options):
            raise FormError("Há complementos repetidos na lista.")
        if len(options) > 80:
            raise FormError("No máximo 80 complementos.")
        category.pick_label = " ".join(form.get("pick_label", "").split())[:60] or None
        category.pick_options = "\n".join(options) or None
        _save(f"{category.name}: complementos salvos.")
    except FormError as e:
        _reject(e)
    return _back(category.id, "complementos")
