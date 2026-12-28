"""Public page routes for main blueprint."""

from flask import render_template, url_for, abort, request
from datetime import datetime, timezone
from app.main import bp
from app import db
from app.models import Product, Category, Review, PromoBanner, Order, OrderItem
from sqlalchemy import func


@bp.route('/')
def index():
    # "Paket Pilihan": one card per category that has an active product (max 4)
    paket_pilihan = []
    for cat in Category.query.order_by(Category.name).all():
        product = Product.query.filter_by(is_active=True, category_id=cat.id).first()
        if product:
            paket_pilihan.append({
                'id': cat.id,
                'name': cat.name,
                'description': cat.description or '',
                'image': product.image,
            })
        if len(paket_pilihan) >= 4:
            break

    featured_reviews = (
        Review.query
        .filter_by(is_featured=True)
        .order_by(Review.created_at.desc())
        .all()
    )

    return render_template('index.html', paket_pilihan=paket_pilihan, featured_reviews=featured_reviews)


@bp.route('/produk')
def produk():
    # Query active promo banners within date window
    now = datetime.now(timezone.utc)
    promo_banners = PromoBanner.query.filter(
        PromoBanner.is_active == True,
        (PromoBanner.starts_at == None) | (PromoBanner.starts_at <= now),
        (PromoBanner.ends_at == None) | (PromoBanner.ends_at >= now)
    ).order_by(PromoBanner.display_order, PromoBanner.id).all()

    slides = []
    for b in promo_banners:
        # Build CTA link on the server
        if b.product_id and b.product and b.product.is_active:
            cta_url = url_for('main.detail_produk', id=b.product_id)
        elif b.cta_url:
            cta_url = b.cta_url
        else:
            cta_url = url_for('main.produk')

        slides.append({
            'badge': b.badge,
            'headline': b.headline,
            'subtitle': b.subtitle,
            'price': b.price,
            'unit': b.unit,
            'cta_label': b.cta_label,
            'cta_url': cta_url,
            'image': b.image,
            'alt_text': b.alt_text,
        })

    categories = Category.query.order_by(Category.name).all()
    # Filter tabs only show categories that have at least one active product
    tab_categories = (Category.query.join(Product)
                      .filter(Product.is_active == True)
                      .distinct().order_by(Category.name).all())

    # --- Combined customer catalog filters ---
    search = request.args.get('q', '').strip()
    category_id = request.args.get('category', type=int)
    min_price = request.args.get('min_price', type=int)
    max_price = request.args.get('max_price', type=int)
    availability = request.args.get('availability', 'all').strip()
    sort = request.args.get('sort', 'newest').strip()

    # Validate prices
    if min_price is not None and min_price < 0:
        min_price = None
    if max_price is not None and max_price < 0:
        max_price = None
    if min_price is not None and max_price is not None and min_price > max_price:
        min_price, max_price = max_price, min_price

    # Validate sort
    valid_sorts = {'newest', 'name_asc', 'name_desc', 'price_asc', 'price_desc'}
    if sort not in valid_sorts:
        sort = 'newest'

    # Validate availability
    if availability not in ('all', 'in_stock'):
        availability = 'all'

    # Validate category_id
    if category_id:
        cat = Category.query.get(category_id)
        if not cat:
            category_id = None

    # Build query
    query = Product.query.filter(Product.is_active == True)

    if search:
        query = query.filter(Product.name.ilike(f'%{search}%'))

    if category_id:
        query = query.filter(Product.category_id == category_id)

    if min_price is not None:
        query = query.filter(Product.price >= min_price)

    if max_price is not None:
        query = query.filter(Product.price <= max_price)

    if availability == 'in_stock':
        query = query.filter(Product.stock > 0)

    # Sort
    if sort == 'newest':
        query = query.order_by(Product.created_at.desc(), Product.id.desc())
    elif sort == 'name_asc':
        query = query.order_by(Product.name.asc(), Product.id.asc())
    elif sort == 'name_desc':
        query = query.order_by(Product.name.desc(), Product.id.desc())
    elif sort == 'price_asc':
        query = query.order_by(Product.price.asc(), Product.id.asc())
    elif sort == 'price_desc':
        query = query.order_by(Product.price.desc(), Product.id.desc())

    products = query.all()

    # Compute average ratings for all products in one query
    from sqlalchemy import func
    avg_ratings = db.session.query(
        Review.product_id,
        func.avg(Review.rating).label('avg_rating'),
        func.count(Review.id).label('review_count')
    ).group_by(Review.product_id).all()
    avg_rating_map = {r.product_id: (float(r.avg_rating), r.review_count) for r in avg_ratings}

    # Convert DB products to dict format for template compatibility
    def product_to_dict(p):
        avg_rating, review_count = avg_rating_map.get(p.id, (0, 0))
        return dict(
            id=p.id,
            name=p.name,
            desc=p.description or '',
            price=p.price,
            unit='1 porsi' if p.stock > 0 else 'Habis',
            stock=p.stock,
            rating=avg_rating,
            reviews=review_count,
            img=p.image.replace('static/', '') if p.image else 'img/assets1.png',
            category=p.category.name if p.category else 'Lainnya',
            is_whole_goat=bool(p.is_whole_goat),
        )

    all_products = [product_to_dict(p) for p in products]

    # --- Popular products based on actual sales ---
    valid_statuses = [Order.STATUS_PAID, Order.STATUS_PROCESSING, Order.STATUS_DELIVERED]
    popular_query = db.session.query(
        Product,
        func.coalesce(func.sum(OrderItem.quantity), 0).label('total_sold')
    ).join(OrderItem, OrderItem.product_id == Product.id
    ).join(Order, Order.id == OrderItem.order_id
    ).filter(
        Product.is_active == True,
        Order.status.in_(valid_statuses)
    ).group_by(Product.id
    ).order_by(func.sum(OrderItem.quantity).desc(), Product.id.asc()
    ).limit(2).all()

    popular_products = [product_to_dict(p) for p, _ in popular_query]

    # Fallback: fill with featured products if not enough
    if len(popular_products) < 2:
        featured = Product.query.filter_by(is_active=True, is_featured=True).all()
        existing_ids = {p['id'] for p in popular_products}
        for p in featured:
            if p.id not in existing_ids and len(popular_products) < 2:
                popular_products.append(product_to_dict(p))
                existing_ids.add(p.id)

    # Final fallback: newest active products
    if len(popular_products) < 2:
        newest = Product.query.filter_by(is_active=True).order_by(Product.created_at.desc()).all()
        existing_ids = {p['id'] for p in popular_products}
        for p in newest:
            if p.id not in existing_ids and len(popular_products) < 2:
                popular_products.append(product_to_dict(p))
                existing_ids.add(p.id)

    # Keep featured_products for "Produk Pilihan" section
    featured_products = Product.query.filter_by(is_active=True, is_featured=True).limit(2).all()
    featured_products = [product_to_dict(p) for p in featured_products]

    return render_template('produk.html',
                           promo_slides=slides,
                           categories=categories,
                           tab_categories=tab_categories,
                           featured_products=featured_products,
                           popular_products=popular_products,
                           all_products=all_products,
                           search=search,
                           category_id=category_id,
                           min_price=min_price,
                           max_price=max_price,
                           availability=availability,
                           sort=sort)


@bp.route('/detail-produk/<int:id>')
def detail_produk(id):
    product = db.session.get(Product, id)
    if not product or not product.is_active:
        from flask import abort
        abort(404)

    # Get related products (same category, excluding current)
    related_products = Product.query.filter(
        Product.category_id == product.category_id,
        Product.is_active == True,
        Product.id != product.id
    ).limit(4).all()

    # Get reviews for this product
    reviews = Review.query.filter_by(product_id=product.id).order_by(Review.created_at.desc()).all()

    # Calculate average rating
    avg_rating = 0
    if reviews:
        avg_rating = sum(r.rating for r in reviews) / len(reviews)

    from app.constants import GOAT_CUTS, get_default_cut_selections
    return render_template('detail-produk.html',
                           product=product,
                           related_products=related_products,
                           reviews=reviews,
                           avg_rating=avg_rating,
                           goat_cuts=GOAT_CUTS,
                           default_cut_selections=get_default_cut_selections())


@bp.route('/tentang')
def tentang():
    return render_template('tentang.html')