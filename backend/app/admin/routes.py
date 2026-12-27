"""Admin Routes - Dashboard & Management"""

from functools import wraps
from flask import render_template, redirect, url_for, flash, request, current_app
from flask_login import login_required, current_user
from app import db
from app.models import Category, Product, PromoBanner, Order, OrderItem, User
from app.admin import bp
from app.security_logging import log_auth_event
from werkzeug.utils import secure_filename
from PIL import Image
import os
import uuid
from urllib.parse import urlparse
from datetime import datetime, timedelta, timezone


# Image upload constants
MAX_FILE_SIZE = 20 * 1024 * 1024  # 20MB (input cap; output is always a compressed <=800px WebP)
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'webp'}
UPLOAD_FOLDER = 'static/uploads/products'
PROMO_UPLOAD_FOLDER = 'static/uploads/promo'

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def save_image(file, folder, prefix='item'):
    """Process and save image as WebP, return relative path or None."""
    if not file or not file.filename:
        return None
    if not allowed_file(file.filename):
        raise ValueError('Format file tidak didukung. Gunakan PNG, JPG, atau WebP.')

    # Check file size
    file.seek(0, os.SEEK_END)
    file_length = file.tell()
    file.seek(0)
    if file_length > MAX_FILE_SIZE:
        raise ValueError('Ukuran file maksimal 20MB.')

    try:
        # Process image with Pillow
        img = Image.open(file.stream)
        img.verify()
        file.seek(0)
        img = Image.open(file.stream)

        # Convert to RGB if needed (for WebP)
        if img.mode in ('RGBA', 'LA', 'P'):
            background = Image.new('RGB', img.size, (255, 255, 255))
            if img.mode == 'P':
                img = img.convert('RGBA')
            background.paste(img, mask=img.split()[-1] if img.mode in ('RGBA', 'LA') else None)
            img = background
        elif img.mode != 'RGB':
            img = img.convert('RGB')

        # Resize to max 800px on longest side, maintain aspect ratio
        max_dim = 800
        if max(img.size) > max_dim:
            img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)

        # Generate unique filename
        ext = 'webp'
        unique_id = uuid.uuid4().hex[:8]
        filename = f'{prefix}_{unique_id}.{ext}'
        filepath = os.path.join(current_app.root_path, folder, filename)

        # Ensure upload directory exists
        os.makedirs(os.path.dirname(filepath), exist_ok=True)

        # Save as WebP
        img.save(filepath, 'WEBP', quality=85, optimize=True)

        return f'{folder}/{filename}'
    except Exception as e:
        raise ValueError('Gagal memproses gambar. Pastikan file adalah gambar valid.')


def save_product_image(file, product_id=None):
    """Process and save product image as WebP, return relative path or None."""
    return save_image(file, UPLOAD_FOLDER, f'product_{product_id}' if product_id else 'product_new')


def save_product_original(file, product_id, original_name):
    """Archive the admin's raw upload as-is, outside static/.

    The displayed image is a re-encoded WebP; this keeps the untouched source
    file for future re-processing. Returns the stored filename, or None when
    there is nothing to archive. Raises ValueError when archiving fails.
    """
    if not original_name or '.' not in original_name:
        return None
    ext = original_name.rsplit('.', 1)[-1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        return None

    folder = current_app.config['PRODUCT_ORIGINAL_UPLOAD_FOLDER']
    os.makedirs(folder, exist_ok=True)
    filename = f'product_{product_id}_{uuid.uuid4().hex[:8]}.{ext}'
    try:
        file.seek(0)
        file.save(os.path.join(folder, filename))
    except (OSError, ValueError) as e:
        raise ValueError(f'Gagal menyimpan file asli: {e}')
    return filename


def remove_product_files(image_path=None, original_name=None):
    """Best-effort removal of a product's stored WebP and archived original."""
    if image_path:
        path = os.path.join(current_app.root_path, image_path)
        if os.path.exists(path):
            try:
                os.remove(path)
            except OSError:
                pass
    if original_name:
        folder = current_app.config['PRODUCT_ORIGINAL_UPLOAD_FOLDER']
        path = os.path.join(folder, original_name)
        if os.path.exists(path):
            try:
                os.remove(path)
            except OSError:
                pass


def save_promo_image(file, banner_id=None):
    """Process and save promo banner image as WebP, return relative path or None."""
    return save_image(file, PROMO_UPLOAD_FOLDER, f'promo_{banner_id}' if banner_id else 'promo_new')


def validate_cta_url(url):
    """Validate cta_url - allow only relative paths starting with / or http/https URLs."""
    if not url:
        return True, None
    parsed = urlparse(url)
    if parsed.scheme in ('', 'http', 'https'):
        if parsed.scheme == '' and not url.startswith('/'):
            return False, 'URL relatif harus dimulai dengan "/"'
        return True, None
    return False, 'Skema URL tidak diizinkan. Gunakan URL relatif (awali dengan "/") atau https://'


def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role != 'admin':
            flash('Akses ditolak. Hanya admin.', 'error')
            return redirect(url_for('main.index'))
        return f(*args, **kwargs)
    return decorated_function


@bp.route('/')
@bp.route('/dashboard')
@login_required
@admin_required
def dashboard():
    """Dashboard with real-time statistics."""
    from sqlalchemy import func
    from datetime import date, timedelta

    # Today's date
    today = date.today()
    week_ago = today - timedelta(days=7)
    month_ago = today - timedelta(days=30)
    today_str = today.strftime('%Y-%m-%d')

    # Orders waiting verification
    waiting_verification_count = Order.query.filter_by(status=Order.STATUS_WAITING_VERIFICATION).count()

    # Orders in process (processing)
    processing_count = Order.query.filter_by(status=Order.STATUS_PROCESSING).count()

    # Today's revenue from paid/processing/delivered orders
    today_revenue = db.session.query(func.sum(Order.total_price)).filter(
        func.date(Order.created_at) == today,
        Order.status.in_([Order.STATUS_PAID, Order.STATUS_PROCESSING, Order.STATUS_DELIVERED])
    ).scalar() or 0

    # This week's revenue
    week_revenue = db.session.query(func.sum(Order.total_price)).filter(
        func.date(Order.created_at) >= week_ago,
        Order.status.in_([Order.STATUS_PAID, Order.STATUS_PROCESSING, Order.STATUS_DELIVERED])
    ).scalar() or 0

    # Previous week's revenue for comparison
    prev_week_start = week_ago - timedelta(days=7)
    prev_week_revenue = db.session.query(func.sum(Order.total_price)).filter(
        func.date(Order.created_at) >= prev_week_start,
        func.date(Order.created_at) < week_ago,
        Order.status.in_([Order.STATUS_PAID, Order.STATUS_PROCESSING, Order.STATUS_DELIVERED])
    ).scalar() or 0

    # Total active orders (not delivered, not cancelled)
    active_orders_count = Order.query.filter(
        Order.status.notin_([Order.STATUS_DELIVERED, Order.STATUS_CANCELLED])
    ).count()

    # Total customers
    total_customers = User.query.filter_by(role='customer').count()

    # New customers this month
    new_customers_month = User.query.filter(
        User.role == 'customer',
        func.date(User.created_at) >= month_ago
    ).count()

    # Recent orders (last 5)
    recent_orders = Order.query.order_by(Order.created_at.desc()).limit(5).all()

    # Best-selling products this week
    from sqlalchemy import func
    best_products = db.session.query(
        OrderItem.product_name,
        func.sum(OrderItem.quantity).label('total_qty'),
    ).join(Order).filter(
        Order.status.in_([Order.STATUS_PAID, Order.STATUS_PROCESSING, Order.STATUS_DELIVERED]),
        func.date(Order.created_at) >= week_ago,
    ).group_by(OrderItem.product_name).order_by(func.sum(OrderItem.quantity).desc()).limit(3).all()

    # Week-over-week change percentage
    if prev_week_revenue > 0:
        wow_change = ((week_revenue - prev_week_revenue) / prev_week_revenue) * 100
    else:
        wow_change = 100 if week_revenue > 0 else 0

    # Daily sales for the past 7 days (real DB data)
    import math
    ID_DAYS_SHORT = ['Sen', 'Sel', 'Rab', 'Kam', 'Jum', 'Sab', 'Min']
    ID_MONTHS_SHORT = ['Jan', 'Feb', 'Mar', 'Apr', 'Mei', 'Jun', 'Jul', 'Agu', 'Sep', 'Okt', 'Nov', 'Des']

    def _nice_ceil(val):
        if val <= 0:
            return 1_000_000
        exp = 10 ** int(math.floor(math.log10(val)))
        frac = val / exp
        if frac <= 1:
            nice = 1
        elif frac <= 2:
            nice = 2
        elif frac <= 2.5:
            nice = 2.5
        elif frac <= 5:
            nice = 5
        else:
            nice = 10
        return int(round(nice * exp))

    def _format_compact_rp(val, strip_zero=False):
        if val <= 0:
            return '0'
        if val >= 1_000_000:
            num = f'{val / 1_000_000:.1f}'.replace('.', ',')
            if strip_zero and num.endswith(',0'):
                num = num[:-2]
            return f'{num} jt'
        if val >= 1_000:
            num = f'{val / 1_000:.0f}'
            return f'{num} rb'
        return str(int(val))

    chart_start = today - timedelta(days=6)
    daily_rows = db.session.query(
        func.date(Order.created_at).label('order_day'),
        func.sum(Order.total_price).label('total'),
        func.count(Order.id).label('order_count'),
    ).filter(
        func.date(Order.created_at) >= chart_start,
        Order.status.in_([Order.STATUS_PAID, Order.STATUS_PROCESSING, Order.STATUS_DELIVERED]),
    ).group_by(func.date(Order.created_at)).all()
    daily_map = {
        str(row.order_day): (float(row.total or 0), int(row.order_count or 0))
        for row in daily_rows
    }

    daily_sales = []
    for i in range(7):
        d = chart_start + timedelta(days=i)
        rev, count = daily_map.get(d.isoformat(), (0.0, 0))
        rev_int = int(round(rev))
        day_short = ID_DAYS_SHORT[d.weekday()]
        daily_sales.append({
            'day': day_short,
            'full_date': f'{day_short}, {d.day} {ID_MONTHS_SHORT[d.month - 1]} {d.year}',
            'revenue': rev_int,
            'revenue_label': 'Rp ' + f'{rev_int:,}'.replace(',', '.'),
            'short_label': _format_compact_rp(rev_int) if rev_int > 0 else '',
            'count': count,
        })
    max_daily_revenue = max((item['revenue'] for item in daily_sales), default=0)
    chart_y_max = _nice_ceil(max_daily_revenue)
    for item in daily_sales:
        if item['revenue'] > 0:
            item['pct'] = max(2, round((item['revenue'] / chart_y_max) * 100, 1))
        else:
            item['pct'] = 0

    chart_y_max_label = _format_compact_rp(chart_y_max, strip_zero=True)
    chart_y_mid_label = _format_compact_rp(chart_y_max / 2, strip_zero=True)

    # Store/kitchen name from settings (if configured)
    from app.models import Setting
    store_setting = Setting.query.get('store_name')
    store_name = (store_setting.value.strip() if store_setting and store_setting.value else '') or 'Catering Batam'

    return render_template('dashboard/ringkasan.html',
        waiting_verification_count=waiting_verification_count,
        processing_count=processing_count,
        today_revenue=today_revenue,
        week_revenue=week_revenue,
        wow_change=round(wow_change, 1),
        active_orders_count=active_orders_count,
        total_customers=total_customers,
        new_customers_month=new_customers_month,
        recent_orders=recent_orders,
        best_products=best_products,
        today_date=today_str,
        daily_sales=daily_sales,
        chart_y_max_label=chart_y_max_label,
        chart_y_mid_label=chart_y_mid_label,
        store_name=store_name,
    )


@bp.route('/pesanan')
@login_required
@admin_required
def pesanan():
    """List orders with filtering, search, and pagination."""
    from sqlalchemy import or_, func
    from datetime import datetime, date

    # Query parameters
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    if per_page not in (10, 20, 50, 100):
        per_page = 10
    status_filter = request.args.get('status', '').strip()
    search = request.args.get('q', '').strip()
    date_from = request.args.get('date_from', '').strip()
    date_to = request.args.get('date_to', '').strip()

    # Base query with joins
    query = Order.query.join(User, Order.user_id == User.id)

    # Status filter - map Indonesian labels to status constants
    status_map = {
        'pending_payment': Order.STATUS_PENDING_PAYMENT,
        'waiting_verification': Order.STATUS_WAITING_VERIFICATION,
        'paid': Order.STATUS_PAID,
        'processing': Order.STATUS_PROCESSING,
        'delivered': Order.STATUS_DELIVERED,
        'cancelled': Order.STATUS_CANCELLED,
    }

    # Also map Indonesian display labels
    status_display_map = {
        'menunggu pembayaran': Order.STATUS_PENDING_PAYMENT,
        'menunggu verifikasi': Order.STATUS_WAITING_VERIFICATION,
        'dibayar': Order.STATUS_PAID,
        'diproses': Order.STATUS_PROCESSING,
        'selesai': Order.STATUS_DELIVERED,
        'dibatalkan': Order.STATUS_CANCELLED,
    }

    if status_filter:
        # Try exact match first, then case-insensitive display label match
        status_key = status_filter.lower().replace(' ', '_')
        if status_key in status_map:
            query = query.filter(Order.status == status_map[status_key])
        elif status_filter.lower() in status_display_map:
            query = query.filter(Order.status == status_display_map[status_filter.lower()])

    # Search by order_code or customer name
    if search:
        query = query.filter(
            or_(
                Order.order_code.ilike(f'%{search}%'),
                User.fullname.ilike(f'%{search}%'),
                User.email.ilike(f'%{search}%'),
            )
        )

    # Date range filter
    if date_from:
        try:
            dt_from = datetime.strptime(date_from, '%Y-%m-%d').date()
            query = query.filter(func.date(Order.created_at) >= dt_from)
        except ValueError:
            pass
    if date_to:
        try:
            dt_to = datetime.strptime(date_to, '%Y-%m-%d').date()
            query = query.filter(func.date(Order.created_at) <= dt_to)
        except ValueError:
            pass

    # Order by created_at desc
    query = query.order_by(Order.created_at.desc())

    # Paginate
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    orders = pagination.items

    # Summary counts for dashboard
    waiting_verification_count = Order.query.filter_by(status=Order.STATUS_WAITING_VERIFICATION).count()
    processing_count = Order.query.filter_by(status=Order.STATUS_PROCESSING).count()
    # Today's revenue from paid/processing/delivered orders
    today = date.today()
    today_revenue = db.session.query(func.sum(Order.total_price)).filter(
        func.date(Order.created_at) == today,
        Order.status.in_([Order.STATUS_PAID, Order.STATUS_PROCESSING, Order.STATUS_DELIVERED])
    ).scalar() or 0

    return render_template('dashboard/pesanan.html',
        orders=orders,
        pagination=pagination,
        per_page=per_page,
        status_filter=status_filter,
        search=search,
        date_from=date_from,
        date_to=date_to,
        waiting_verification_count=waiting_verification_count,
        processing_count=processing_count,
        today_revenue=today_revenue,
    )


@bp.route('/pesanan/<order_code>')
@login_required
@admin_required
def pesanan_detail(order_code):
    """Admin order detail view."""
    order = Order.query.filter_by(order_code=order_code).first_or_404()
    return render_template('dashboard/pesanan_detail.html', order=order)


@bp.route('/pesanan/<order_code>/approve', methods=['POST'])
@login_required
@admin_required
def pesanan_approve(order_code):
    """Approve payment proof: waiting_verification -> paid."""
    order = Order.query.filter_by(order_code=order_code).first_or_404()

    if not order.can_transition_to(Order.STATUS_PAID):
        flash('Tidak bisa menyetujui pesanan ini. Status tidak valid untuk transisi.', 'error')
        return redirect(url_for('admin.pesanan_detail', order_code=order_code))

    old_status = order.status
    order.transition_to(Order.STATUS_PAID)
    # Clear rejection reason on approval
    order.rejection_reason = None
    db.session.commit()

    # Audit log
    log_auth_event(
        event='payment_approved',
        user_id=current_user.id,
        username=current_user.username,
        role=current_user.role,
        status='success',
        reason=f'Order {order_code} approved: {old_status} -> {Order.STATUS_PAID}'
    )

    flash('Pembayaran disetujui. Status pesanan menjadi Dibayar.', 'success')
    return redirect(url_for('admin.pesanan_detail', order_code=order_code))


@bp.route('/pesanan/<order_code>/reject', methods=['POST'])
@login_required
@admin_required
def pesanan_reject(order_code):
    """Reject payment proof: waiting_verification -> pending_payment with reason."""
    order = Order.query.filter_by(order_code=order_code).first_or_404()

    if not order.can_transition_to(Order.STATUS_PENDING_PAYMENT):
        flash('Tidak bisa menolak pesanan ini. Status tidak valid untuk transisi.', 'error')
        return redirect(url_for('admin.pesanan_detail', order_code=order_code))

    reason = request.form.get('rejection_reason', '').strip()
    if not reason:
        flash('Alasan penolakan wajib diisi.', 'error')
        return redirect(url_for('admin.pesanan_detail', order_code=order_code))

    old_status = order.status
    order.transition_to(Order.STATUS_PENDING_PAYMENT)
    order.rejection_reason = reason
    # Keep payment_proof file but customer can re-upload
    order.payment_uploaded_at = None
    db.session.commit()

    # Audit log
    log_auth_event(
        event='payment_rejected',
        user_id=current_user.id,
        username=current_user.username,
        role=current_user.role,
        status='success',
        reason=f'Order {order_code} rejected: {old_status} -> {Order.STATUS_PENDING_PAYMENT}. Reason: {reason}'
    )

    flash('Pembayaran ditolak. Pelanggan dapat mengunggah bukti baru.', 'success')
    return redirect(url_for('admin.pesanan_detail', order_code=order_code))


@bp.route('/pesanan/<order_code>/cek-midtrans', methods=['POST'])
@login_required
@admin_required
def pesanan_check_midtrans(order_code):
    """Check Midtrans status for an order."""
    order = Order.query.filter_by(order_code=order_code).first_or_404()
    if not order.midtrans_order_id:
        flash('Tidak ada transaksi Midtrans untuk pesanan ini.', 'warning')
        return redirect(url_for('admin.pesanan_detail', order_code=order_code))

    try:
        from app.payments import sync_midtrans_status
        result = sync_midtrans_status(order, source='admin')
        # Refresh order from DB
        db.session.refresh(order)
        flash(f'Status Midtrans disinkronkan. Status: {order.status}', 'info')
    except Exception as e:
        flash(f'Gagal mengecek status Midtrans: {str(e)}', 'error')

    return redirect(url_for('admin.pesanan_detail', order_code=order_code))


@bp.route('/pesanan/<order_code>/process', methods=['POST'])
@login_required
@admin_required
def pesanan_process(order_code):
    """Process order: paid -> processing."""
    order = Order.query.filter_by(order_code=order_code).first_or_404()

    if not order.can_transition_to(Order.STATUS_PROCESSING):
        flash('Tidak bisa memproses pesanan ini. Status tidak valid untuk transisi.', 'error')
        return redirect(url_for('admin.pesanan_detail', order_code=order_code))

    old_status = order.status
    order.transition_to(Order.STATUS_PROCESSING)
    db.session.commit()

    # Audit log
    log_auth_event(
        event='order_status_changed',
        user_id=current_user.id,
        username=current_user.username,
        role=current_user.role,
        status='success',
        reason=f'Order {order_code} status changed: {old_status} -> {Order.STATUS_PROCESSING}'
    )

    flash('Pesanan diproses.', 'success')
    return redirect(url_for('admin.pesanan_detail', order_code=order_code))


@bp.route('/pesanan/<order_code>/complete', methods=['POST'])
@login_required
@admin_required
def pesanan_complete(order_code):
    """Complete order: processing -> delivered."""
    order = Order.query.filter_by(order_code=order_code).first_or_404()

    if not order.can_transition_to(Order.STATUS_DELIVERED):
        flash('Tidak bisa menyelesaikan pesanan ini. Status tidak valid untuk transisi.', 'error')
        return redirect(url_for('admin.pesanan_detail', order_code=order_code))

    old_status = order.status
    order.transition_to(Order.STATUS_DELIVERED)
    db.session.commit()

    # Audit log
    log_auth_event(
        event='order_status_changed',
        user_id=current_user.id,
        username=current_user.username,
        role=current_user.role,
        status='success',
        reason=f'Order {order_code} status changed: {old_status} -> {Order.STATUS_DELIVERED}'
    )

    flash('Pesanan selesai.', 'success')
    return redirect(url_for('admin.pesanan_detail', order_code=order_code))


@bp.route('/pesanan/<order_code>/cancel', methods=['POST'])
@login_required
@admin_required
def pesanan_cancel(order_code):
    """Admin cancel order: restore stock if before delivered."""
    order = Order.query.filter_by(order_code=order_code).first_or_404()

    # Admin can cancel only before delivered
    if order.status in [Order.STATUS_DELIVERED, Order.STATUS_CANCELLED]:
        flash('Tidak bisa membatalkan pesanan yang sudah selesai atau dibatalkan.', 'error')
        return redirect(url_for('admin.pesanan_detail', order_code=order_code))

    old_status = order.status

    # Restore stock for each item
    for item in order.items:
        product = db.session.get(Product, item.product_id)
        if product:
            product.stock += item.quantity

    order.transition_to(Order.STATUS_CANCELLED)
    db.session.commit()

    # Audit log
    log_auth_event(
        event='order_status_changed',
        user_id=current_user.id,
        username=current_user.username,
        role=current_user.role,
        status='success',
        reason=f'Order {order_code} cancelled by admin: {old_status} -> {Order.STATUS_CANCELLED}. Stock restored.'
    )

    flash('Pesanan dibatalkan. Stok dikembalikan.', 'success')
    return redirect(url_for('admin.pesanan_detail', order_code=order_code))


@bp.route('/produk')
@login_required
@admin_required
def produk():
    from sqlalchemy import or_

    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 12, type=int)
    if per_page not in (12, 24, 48):
        per_page = 12

    search = request.args.get('q', '').strip()
    category_id = request.args.get('category', type=int)
    sort = request.args.get('sort', 'newest').strip()

    valid_sorts = {'newest', 'oldest', 'name_asc', 'name_desc',
                   'price_asc', 'price_desc', 'stock_asc', 'stock_desc'}
    if sort not in valid_sorts:
        sort = 'newest'

    categories = Category.query.order_by(Category.name).all()

    # Build filtered query
    query = Product.query
    if search:
        query = query.filter(
                Product.name.ilike(f'%{search}%')
            )
    if category_id:
        cat = Category.query.get(category_id)
        if cat:
            query = query.filter(Product.category_id == category_id)

    # Sort
    if sort == 'newest':
        query = query.order_by(Product.created_at.desc(), Product.id.desc())
    elif sort == 'oldest':
        query = query.order_by(Product.created_at.asc(), Product.id.asc())
    elif sort == 'name_asc':
        query = query.order_by(Product.name.asc(), Product.id.asc())
    elif sort == 'name_desc':
        query = query.order_by(Product.name.desc(), Product.id.desc())
    elif sort == 'price_asc':
        query = query.order_by(Product.price.asc(), Product.id.asc())
    elif sort == 'price_desc':
        query = query.order_by(Product.price.desc(), Product.id.desc())
    elif sort == 'stock_asc':
        query = query.order_by(Product.stock.asc(), Product.id.asc())
    elif sort == 'stock_desc':
        query = query.order_by(Product.stock.desc(), Product.id.desc())

    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    products = pagination.items

    # Range summary
    total = pagination.total
    start = (pagination.page - 1) * per_page + 1 if total > 0 else 0
    end = min(pagination.page * per_page, total)
    total_products = Product.query.count()

    return render_template('dashboard/produk.html',
        categories=categories,
        products=products,
        pagination=pagination,
        search=search,
        category_id=category_id,
        sort=sort,
        per_page=per_page,
        total=total,
        start=start,
        end=end,
        total_products=total_products,
    )


# --- Kategori CRUD ---
@bp.route('/kategori')
@login_required
@admin_required
def kategori():
    from sqlalchemy import or_
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    if per_page not in (10, 20, 50, 100):
        per_page = 10
    search = request.args.get('q', '').strip()

    query = Category.query
    if search:
        query = query.filter(
            or_(
                Category.name.ilike(f'%{search}%'),
                Category.slug.ilike(f'%{search}%'),
                Category.description.ilike(f'%{search}%'),
            )
        )
    pagination = query.order_by(Category.name).paginate(page=page, per_page=per_page, error_out=False)
    categories = pagination.items
    return render_template('dashboard/kategori.html',
        categories=categories,
        pagination=pagination,
        search=search,
        per_page=per_page,
    )


@bp.route('/kategori/create', methods=['GET', 'POST'])
@login_required
@admin_required
def kategori_create():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        description = request.form.get('description', '').strip()
        if not name:
            flash('Nama kategori wajib diisi.', 'error')
        else:
            slug = name.lower().replace(' ', '-')
            existing = Category.query.filter_by(slug=slug).first()
            if existing:
                flash('Kategori dengan nama serupa sudah ada.', 'error')
            else:
                cat = Category(name=name, slug=slug, description=description)
                db.session.add(cat)
                db.session.commit()
                flash('Kategori berhasil ditambahkan.', 'success')
                return redirect(url_for('admin.kategori'))
    return render_template('dashboard/kategori_form.html', category=None)


@bp.route('/kategori/<int:id>/edit', methods=['GET', 'POST'])
@login_required
@admin_required
def kategori_edit(id):
    category = Category.query.get_or_404(id)
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        description = request.form.get('description', '').strip()
        if not name:
            flash('Nama kategori wajib diisi.', 'error')
        else:
            slug = name.lower().replace(' ', '-')
            existing = Category.query.filter(Category.slug == slug, Category.id != id).first()
            if existing:
                flash('Kategori dengan nama serupa sudah ada.', 'error')
            else:
                category.name = name
                category.slug = slug
                category.description = description
                db.session.commit()
                flash('Kategori berhasil diperbarui.', 'success')
                return redirect(url_for('admin.kategori'))
    return render_template('dashboard/kategori_form.html', category=category)


@bp.route('/kategori/<int:id>/delete', methods=['POST'])
@login_required
@admin_required
def kategori_delete(id):
    category = Category.query.get_or_404(id)
    if category.products:
        flash('Kategori tidak bisa dihapus karena masih memiliki produk.', 'error')
    else:
        db.session.delete(category)
        db.session.commit()
        flash('Kategori berhasil dihapus.', 'success')
    return redirect(url_for('admin.kategori'))


# --- Produk CRUD ---
@bp.route('/produk/create', methods=['GET', 'POST'])
@login_required
@admin_required
def produk_create():
    categories = Category.query.order_by(Category.name).all()
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        category_id = request.form.get('category_id', type=int)
        description = request.form.get('description', '').strip()
        price = request.form.get('price', type=int)
        stock = request.form.get('stock', type=int)
        image = request.files.get('image')

        errors = []
        if not name:
            errors.append('Nama produk wajib diisi.')
        if not category_id:
            errors.append('Kategori wajib dipilih.')
        if price is None or price < 0:
            errors.append('Harga tidak valid.')
        if stock is None or stock < 0:
            errors.append('Stok tidak valid.')

        if errors:
            for e in errors:
                flash(e, 'error')
        else:
            slug = name.lower().replace(' ', '-')
            existing = Product.query.filter_by(slug=slug).first()
            if existing:
                flash('Produk dengan nama serupa sudah ada.', 'error')
            else:
                # Create product first to get ID for image filename
                prod = Product(
                    category_id=category_id,
                    name=name,
                    slug=slug,
                    description=description,
                    price=price,
                    stock=stock,
                    is_active=True,
                    is_featured=bool(request.form.get('is_featured')),
                    is_whole_goat=bool(request.form.get('is_whole_goat')),
                )
                db.session.add(prod)
                db.session.flush()  # Get ID without committing

                # Handle image upload: compressed WebP for display,
                # raw upload archived outside static/
                image_upload_ok = True
                try:
                    image_path = save_product_image(image, prod.id)
                    if image_path:
                        prod.image = image_path
                        original_name = save_product_original(image, prod.id, image.filename)
                        if original_name:
                            prod.image_original = original_name
                except ValueError as e:
                    flash(str(e), 'error')
                    image_upload_ok = False

                if image_upload_ok:
                    db.session.commit()
                    flash('Produk berhasil ditambahkan.', 'success')
                    return redirect(url_for('admin.produk'))
                else:
                    db.session.rollback()
    return render_template('dashboard/produk_form.html', categories=categories, product=None)


@bp.route('/produk/<int:id>/edit', methods=['GET', 'POST'])
@login_required
@admin_required
def produk_edit(id):
    product = Product.query.get_or_404(id)
    categories = Category.query.order_by(Category.name).all()
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        category_id = request.form.get('category_id', type=int)
        description = request.form.get('description', '').strip()
        price = request.form.get('price', type=int)
        stock = request.form.get('stock', type=int)
        image = request.files.get('image')

        errors = []
        if not name:
            errors.append('Nama produk wajib diisi.')
        if not category_id:
            errors.append('Kategori wajib dipilih.')
        if price is None or price < 0:
            errors.append('Harga tidak valid.')
        if stock is None or stock < 0:
            errors.append('Stok tidak valid.')

        if errors:
            for e in errors:
                flash(e, 'error')
        else:
            slug = name.lower().replace(' ', '-')
            existing = Product.query.filter(Product.slug == slug, Product.id != id).first()
            if existing:
                flash('Produk dengan nama serupa sudah ada.', 'error')
            else:
                product.category_id = category_id
                product.name = name
                product.slug = slug
                product.description = description
                product.price = price
                product.stock = stock
                product.is_featured = (request.form.get('is_featured') or '').strip().lower() in ('on', 'true', '1', 'yes')
                product.is_whole_goat = (request.form.get('is_whole_goat') or '').strip().lower() in ('on', 'true', '1', 'yes')

                # Handle image upload (only if new file provided)
                if image and image.filename:
                    try:
                        # Process replacements first; the old WebP and archive
                        # are only removed once the new pair exists on disk
                        image_path = save_product_image(image, product.id)
                        if image_path:
                            original_name = save_product_original(image, product.id, image.filename)
                            remove_product_files(product.image, product.image_original)
                            product.image = image_path
                            product.image_original = original_name
                    except ValueError as e:
                        flash(str(e), 'error')

                db.session.commit()
                flash('Produk berhasil diperbarui.', 'success')
                return redirect(url_for('admin.produk'))
    return render_template('dashboard/produk_form.html', categories=categories, product=product)


@bp.route('/produk/<int:id>/toggle', methods=['POST'])
@login_required
@admin_required
def produk_toggle(id):
    product = Product.query.get_or_404(id)
    product.is_active = not product.is_active
    db.session.commit()
    flash(f'Produk {"diaktifkan" if product.is_active else "dinonaktifkan"}.', 'success')
    return redirect(url_for('admin.produk'))


@bp.route('/produk/<int:id>/delete', methods=['POST'])
@login_required
@admin_required
def produk_delete(id):
    product = Product.query.get_or_404(id)
    # Delete stored files: display WebP + archived original
    remove_product_files(product.image, product.image_original)
    db.session.delete(product)
    db.session.commit()
    flash('Produk berhasil dihapus.', 'success')
    return redirect(url_for('admin.produk'))


@bp.route('/pelanggan')
@login_required
@admin_required
def pelanggan():
    """List customers with filtering, search, and pagination."""
    from sqlalchemy import or_, func

    # Query parameters
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    if per_page not in (10, 20, 50, 100):
        per_page = 10
    role_filter = request.args.get('role', '').strip()
    status_filter = request.args.get('status', '').strip()
    search = request.args.get('q', '').strip()

    # Base query
    query = User.query

    # Role filter
    if role_filter in ['customer', 'admin']:
        query = query.filter(User.role == role_filter)

    # Status filter (is_active)
    if status_filter == 'active':
        query = query.filter(User.is_active == True)
    elif status_filter == 'inactive':
        query = query.filter(User.is_active == False)

    # Search by name, username, email
    if search:
        query = query.filter(
            or_(
                User.fullname.ilike(f'%{search}%'),
                User.username.ilike(f'%{search}%'),
                User.email.ilike(f'%{search}%'),
            )
        )

    # Order by created_at desc
    query = query.order_by(User.created_at.desc())

    # Paginate
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    users = pagination.items

    # Get order counts for each user
    user_order_counts = {}
    if users:
        user_ids = [u.id for u in users]
        order_counts = db.session.query(
            Order.user_id, func.count(Order.id)
        ).filter(
            Order.user_id.in_(user_ids)
        ).group_by(Order.user_id).all()
        user_order_counts = {uc[0]: uc[1] for uc in order_counts}

    # Summary counts
    total_customers = User.query.filter_by(role='customer').count()
    active_customers = User.query.filter_by(role='customer', is_active=True).count()
    inactive_customers = User.query.filter_by(role='customer', is_active=False).count()
    total_admins = User.query.filter_by(role='admin').count()

    return render_template('dashboard/pelanggan.html',
        users=users,
        pagination=pagination,
        per_page=per_page,
        role_filter=role_filter,
        status_filter=status_filter,
        search=search,
        user_order_counts=user_order_counts,
        total_customers=total_customers,
        active_customers=active_customers,
        inactive_customers=inactive_customers,
        total_admins=total_admins,
    )


@bp.route('/pelanggan/<int:user_id>/activate', methods=['POST'])
@login_required
@admin_required
def pelanggan_activate(user_id):
    """Activate a user account."""
    user = db.session.get(User, user_id)
    if not user:
        flash('Pengguna tidak ditemukan.', 'error')
        return redirect(url_for('admin.pelanggan'))

    # Prevent self-deactivation
    if user.id == current_user.id:
        flash('Tidak bisa mengaktifkan akun sendiri.', 'error')
        return redirect(url_for('admin.pelanggan'))

    if user.is_active:
        flash('Pengguna sudah aktif.', 'info')
        return redirect(url_for('admin.pelanggan'))

    user.is_active = True
    db.session.commit()

    # Audit log
    log_auth_event(
        event='user_activated',
        user_id=current_user.id,
        username=current_user.username,
        role=current_user.role,
        status='success',
        reason=f'User {user.username} (ID: {user.id}) activated by admin'
    )

    flash('Pengguna diaktifkan.', 'success')
    return redirect(url_for('admin.pelanggan'))


@bp.route('/pelanggan/<int:user_id>/deactivate', methods=['POST'])
@login_required
@admin_required
def pelanggan_deactivate(user_id):
    """Deactivate a user account."""
    user = db.session.get(User, user_id)
    if not user:
        flash('Pengguna tidak ditemukan.', 'error')
        return redirect(url_for('admin.pelanggan'))

    # Prevent self-deactivation
    if user.id == current_user.id:
        flash('Tidak bisa menonaktifkan akun sendiri.', 'error')
        return redirect(url_for('admin.pelanggan'))

    # Prevent deactivating last admin
    if user.role == 'admin':
        admin_count = User.query.filter_by(role='admin', is_active=True).count()
        if admin_count <= 1:
            flash('Tidak bisa menonaktifkan admin terakhir.', 'error')
            return redirect(url_for('admin.pelanggan'))

    if not user.is_active:
        flash('Pengguna sudah nonaktif.', 'info')
        return redirect(url_for('admin.pelanggan'))

    user.is_active = False
    db.session.commit()

    # Audit log
    log_auth_event(
        event='user_deactivated',
        user_id=current_user.id,
        username=current_user.username,
        role=current_user.role,
        status='success',
        reason=f'User {user.username} (ID: {user.id}) deactivated by admin'
    )

    flash('Pengguna dinonaktifkan.', 'success')
    return redirect(url_for('admin.pelanggan'))


@bp.route('/pelanggan/<int:user_id>/delete', methods=['POST'])
@login_required
@admin_required
def pelanggan_delete(user_id):
    """Delete a user account (only if no orders)."""
    user = db.session.get(User, user_id)
    if not user:
        flash('Pengguna tidak ditemukan.', 'error')
        return redirect(url_for('admin.pelanggan'))

    # Prevent self-deletion
    if user.id == current_user.id:
        flash('Tidak bisa menghapus akun sendiri.', 'error')
        return redirect(url_for('admin.pelanggan'))

    # Prevent deleting last admin
    if user.role == 'admin':
        admin_count = User.query.filter_by(role='admin').count()
        if admin_count <= 1:
            flash('Tidak bisa menghapus admin terakhir.', 'error')
            return redirect(url_for('admin.pelanggan'))

    # Check if user has orders
    order_count = Order.query.filter_by(user_id=user.id).count()
    if order_count > 0:
        flash('Tidak bisa menghapus pengguna yang memiliki pesanan. Gunakan nonaktifkan sebagai gantinya.', 'error')
        return redirect(url_for('admin.pelanggan'))

    # Delete related OTPs first (avoid FK constraint violation)
    from app.models import EmailOTP
    EmailOTP.query.filter_by(user_id=user.id).delete()

    username = user.username
    user_id_val = user.id
    db.session.delete(user)
    db.session.commit()

    # Audit log
    log_auth_event(
        event='user_deleted',
        user_id=current_user.id,
        username=current_user.username,
        role=current_user.role,
        status='success',
        reason=f'User {username} (ID: {user_id_val}) deleted by admin'
    )

    flash('Pengguna dihapus.', 'success')
    return redirect(url_for('admin.pelanggan'))


@bp.route('/laporan')
@login_required
@admin_required
def laporan():
    """Transaction reports with date range filter and export."""
    from sqlalchemy import func
    from datetime import date, datetime, timedelta
    import io
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, Border, Side, numbers
    from openpyxl.utils import get_column_letter

    # Indonesian month names
    ID_MONTHS = [
        'Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni',
        'Juli', 'Agustus', 'September', 'Oktober', 'November', 'Desember'
    ]

    def format_id_date(d):
        """Format date with Indonesian month name."""
        return f'{d.day} {ID_MONTHS[d.month - 1]} {d.year}'

    # Default date range: current month
    today = date.today()
    default_start = today.replace(day=1)
    default_end = today

    # Get query parameters
    date_from = request.args.get('date_from', '').strip()
    date_to = request.args.get('date_to', '').strip()
    export_format = request.args.get('export', '').strip()

    # Parse dates
    try:
        if date_from:
            start_date = datetime.strptime(date_from, '%Y-%m-%d').date()
        else:
            start_date = default_start
    except ValueError:
        start_date = default_start

    try:
        if date_to:
            end_date = datetime.strptime(date_to, '%Y-%m-%d').date()
        else:
            end_date = default_end
    except ValueError:
        end_date = default_end

    # Validate date range
    if start_date > end_date:
        start_date, end_date = end_date, start_date

    # Base query for completed orders (paid, processing, delivered)
    completed_statuses = [Order.STATUS_PAID, Order.STATUS_PROCESSING, Order.STATUS_DELIVERED]
    base_query = Order.query.filter(
        Order.status.in_(completed_statuses),
        func.date(Order.created_at) >= start_date,
        func.date(Order.created_at) <= end_date
    )

    # Total revenue
    total_revenue = base_query.with_entities(func.sum(Order.total_price)).scalar() or 0

    # Order count
    order_count = base_query.count()

    # Average order value
    avg_order_value = total_revenue / order_count if order_count > 0 else 0

    # Revenue per day
    days_in_range = (end_date - start_date).days + 1
    revenue_per_day = total_revenue / days_in_range if days_in_range > 0 else 0

    # Revenue by actual payment channel (match pesanan.html: midtrans_payment_type or payment_method)
    effective_method = func.coalesce(
        func.nullif(Order.midtrans_payment_type, ''),
        Order.payment_method,
    )
    revenue_by_method = db.session.query(
        effective_method.label('effective_method'),
        func.sum(Order.total_price),
        func.count(Order.id),
    ).filter(
        Order.status.in_(completed_statuses),
        func.date(Order.created_at) >= start_date,
        func.date(Order.created_at) <= end_date,
    ).group_by(effective_method).order_by(func.sum(Order.total_price).desc()).all()

    # Best-selling products (from OrderItem snapshots)
    best_products = db.session.query(
        OrderItem.product_name,
        func.sum(OrderItem.quantity).label('total_qty'),
        func.sum(OrderItem.subtotal).label('total_revenue')
    ).join(Order).filter(
        Order.status.in_(completed_statuses),
        func.date(Order.created_at) >= start_date,
        func.date(Order.created_at) <= end_date
    ).group_by(OrderItem.product_name).order_by(func.sum(OrderItem.quantity).desc()).limit(10).all()

    # Daily revenue for chart & reports (including order count)
    daily_revenue = db.session.query(
        func.date(Order.created_at).label('order_date'),
        func.sum(Order.total_price).label('daily_total'),
        func.count(Order.id).label('order_count'),
    ).filter(
        Order.status.in_(completed_statuses),
        func.date(Order.created_at) >= start_date,
        func.date(Order.created_at) <= end_date
    ).group_by(func.date(Order.created_at)).order_by(func.date(Order.created_at)).all()

    # Indonesian formatted timestamp (Asia/Jakarta, UTC+7)
    jakarta_tz = timezone(timedelta(hours=7))
    now_jkt = datetime.now(jakarta_tz)
    printed_at_id = f'{now_jkt.day} {ID_MONTHS[now_jkt.month - 1]} {now_jkt.year} {now_jkt.strftime("%H:%M")}'

    # Payment label helper for Excel/PDF
    PAYMENT_LABELS = {
        'bank_transfer': 'Transfer Bank',
        'transfer': 'Transfer Bank',
        'qris': 'QRIS',
        'midtrans': 'Midtrans',
        'gopay': 'GoPay',
        'shopeepay': 'ShopeePay',
        'echannel': 'Mandiri Bill',
        'cstore': 'Minimarket',
        'credit_card': 'Kartu Kredit',
        'cod': 'COD',
    }

    def _pay_label(m):
        if not m:
            return '-'
        return PAYMENT_LABELS.get(str(m).strip().lower(), str(m).replace('_', ' ').title())

    # Handle export
    if export_format in ('excel', 'xlsx'):
        from openpyxl.styles import PatternFill

        wb = Workbook()

        # Catering Batam Excel styles
        maroon_fill = PatternFill(fill_type='solid', start_color='A73121', end_color='A73121')
        zebra_odd_fill = PatternFill(fill_type='solid', start_color='FFFDF4', end_color='FFFDF4')
        zebra_even_fill = PatternFill(fill_type='solid', start_color='F9F5E8', end_color='F9F5E8')
        total_fill = PatternFill(fill_type='solid', start_color='F2E8C6', end_color='F2E8C6')

        title_font = Font(bold=True, size=14, color='8A2618')
        subtitle_font = Font(italic=True, size=10, color='5B4639')
        header_font = Font(bold=True, size=10, color='FFFFFF')
        bold_font = Font(bold=True, color='2B1A12')
        total_font = Font(bold=True, color='8A2618')
        body_font = Font(color='2B1A12')

        thin_grey = Side(style='thin', color='D6CFC0')
        top_maroon = Side(style='thin', color='A73121')
        bottom_maroon = Side(style='medium', color='A73121')
        cell_border = Border(left=thin_grey, right=thin_grey, top=thin_grey, bottom=thin_grey)
        total_border = Border(left=thin_grey, right=thin_grey, top=top_maroon, bottom=bottom_maroon)

        idr_format = '"Rp "#,##0'
        pct_format = '0.0%'
        int_format = '#,##0'

        def _style_header_row(ws, row_idx, headers, alignments=None):
            for col_idx, h in enumerate(headers, 1):
                c = ws.cell(row=row_idx, column=col_idx, value=h)
                c.font = header_font
                c.fill = maroon_fill
                c.border = cell_border
                align = alignments[col_idx - 1] if alignments else 'left'
                c.alignment = Alignment(horizontal=align, vertical='center', wrap_text=True)
            ws.row_dimensions[row_idx].height = 24

        def _auto_fit(ws, min_width=10, max_width=44, extra=4):
            for col_cells in ws.columns:
                col_letter = get_column_letter(col_cells[0].column)
                max_len = 0
                for c in col_cells:
                    val = c.value
                    if val is None or (isinstance(val, str) and val.startswith('=')):
                        continue
                    s = str(val)
                    if c.row <= 3:
                        continue
                    if len(s) > max_len:
                        max_len = len(s)
                # Ensure currency columns stay wide enough for formulas
                width = max(min_width, min(max_width, max_len + extra))
                ws.column_dimensions[col_letter].width = width

        # Fetch orders & category/unit price metadata for detailed sheets
        orders = base_query.order_by(Order.created_at.desc()).all()
        cancelled_count = Order.query.filter(
            Order.status == Order.STATUS_CANCELLED,
            func.date(Order.created_at) >= start_date,
            func.date(Order.created_at) <= end_date,
        ).count()
        pending_count_period = Order.query.filter(
            Order.status.in_([Order.STATUS_PENDING_PAYMENT, Order.STATUS_WAITING_VERIFICATION]),
            func.date(Order.created_at) >= start_date,
            func.date(Order.created_at) <= end_date,
        ).count()

        best_products_detail = db.session.query(
            OrderItem.product_name,
            Category.name.label('category_name'),
            func.avg(OrderItem.unit_price).label('avg_price'),
            func.sum(OrderItem.quantity).label('total_qty'),
            func.sum(OrderItem.subtotal).label('total_revenue'),
        ).join(Order, OrderItem.order_id == Order.id
        ).outerjoin(Product, OrderItem.product_id == Product.id
        ).outerjoin(Category, Product.category_id == Category.id
        ).filter(
            Order.status.in_(completed_statuses),
            func.date(Order.created_at) >= start_date,
            func.date(Order.created_at) <= end_date,
        ).group_by(OrderItem.product_name, Category.name
        ).order_by(func.sum(OrderItem.quantity).desc()).all()

        # --- Sheet 1: Ringkasan (linked with formulas to Transaksi) ---
        ws1 = wb.active
        ws1.title = 'Ringkasan'
        ws1['A1'] = 'Laporan Transaksi Catering Batam'
        ws1['A1'].font = title_font
        ws1['A2'] = f'Periode: {format_id_date(start_date)} s.d. {format_id_date(end_date)}'
        ws1['A2'].font = subtitle_font
        ws1['A3'] = f'Dicetak pada: {printed_at_id} WIB'
        ws1['A3'].font = subtitle_font

        _style_header_row(ws1, 5, ['Indikator', 'Nilai'], ['left', 'right'])
        tx_last_row = 4 + len(orders)
        kpi_rows = [
            ('Total Omzet (Dibayar/Diproses/Selesai)',
             f'=SUM(Transaksi!H5:H{tx_last_row})' if orders else 0, idr_format),
            ('Jumlah Pesanan Selesai/Aktif',
             f'=COUNTA(Transaksi!B5:B{tx_last_row})' if orders else 0, int_format),
            ('Rata-rata / Pesanan',
             '=IF(B7>0,B6/B7,0)', idr_format),
            (f'Rata-rata / Hari ({days_in_range} hari)',
             f'=B6/{days_in_range}' if days_in_range > 0 else 0, idr_format),
            ('Pesanan Menunggu Pembayaran / Verifikasi', pending_count_period, int_format),
            ('Pesanan Dibatalkan', cancelled_count, int_format),
        ]
        for offset, (label, val, fmt) in enumerate(kpi_rows):
            r = 6 + offset
            fill = zebra_odd_fill if offset % 2 == 0 else zebra_even_fill
            c1 = ws1.cell(row=r, column=1, value=label)
            c1.font = bold_font if offset < 4 else body_font
            c1.fill = fill
            c1.border = cell_border
            c2 = ws1.cell(row=r, column=2, value=val)
            c2.font = total_font if offset == 0 else body_font
            c2.fill = fill
            c2.border = cell_border
            c2.number_format = fmt
            c2.alignment = Alignment(horizontal='right', vertical='center')
        ws1.freeze_panes = 'A6'
        ws1.column_dimensions['A'].width = 40
        ws1.column_dimensions['B'].width = 24

        # --- Sheet 2: Transaksi ---
        ws2 = wb.create_sheet('Transaksi')
        ws2['A1'] = 'Detail Transaksi (Status: Dibayar, Diproses, Selesai)'
        ws2['A1'].font = title_font
        ws2['A2'] = f'Periode: {format_id_date(start_date)} s.d. {format_id_date(end_date)}'
        ws2['A2'].font = subtitle_font

        tx_headers = [
            'No', 'Kode Pesanan', 'Tanggal Pesan', 'Tanggal Acara',
            'Pelanggan', 'Metode Bayar', 'Status', 'Total', 'Catatan / Alamat'
        ]
        tx_align = ['center', 'left', 'center', 'center', 'left', 'left', 'center', 'right', 'left']
        _style_header_row(ws2, 4, tx_headers, tx_align)
        r = 5
        for idx, order in enumerate(orders, 1):
            fill = zebra_odd_fill if idx % 2 == 1 else zebra_even_fill
            note_addr = ' | '.join(p for p in [
                (order.address or '').strip(),
                (order.notes or '').strip()
            ] if p)
            row_vals = [
                (idx, int_format, 'center'),
                (order.order_code, None, 'left'),
                (order.created_at.replace(tzinfo=None) if order.created_at else None, 'DD/MM/YYYY HH:MM', 'center'),
                (order.delivery_date, 'DD/MM/YYYY', 'center'),
                (order.user.fullname if order.user else order.recipient_name, None, 'left'),
                (_pay_label(order.midtrans_payment_type or order.payment_method), None, 'left'),
                (order.status_label, None, 'center'),
                (float(order.total_price or 0), idr_format, 'right'),
                (note_addr or '-', None, 'left'),
            ]
            for col_idx, (val, fmt, align) in enumerate(row_vals, 1):
                c = ws2.cell(row=r, column=col_idx, value=val)
                c.font = body_font
                c.fill = fill
                c.border = cell_border
                c.alignment = Alignment(horizontal=align, vertical='center', wrap_text=(col_idx == 9))
                if fmt:
                    c.number_format = fmt
            r += 1
        if orders:
            ws2.cell(row=r, column=1, value='TOTAL').font = total_font
            for col_idx in range(1, 10):
                c = ws2.cell(row=r, column=col_idx)
                c.fill = total_fill
                c.border = total_border
            ct = ws2.cell(row=r, column=8, value=f'=SUM(H5:H{r - 1})')
            ct.font = total_font
            ct.number_format = idr_format
            ct.alignment = Alignment(horizontal='right', vertical='center')
            ws2.auto_filter.ref = f'A4:I{r - 1}'
        else:
            ws2.auto_filter.ref = 'A4:I4'
        ws2.freeze_panes = 'A5'
        _auto_fit(ws2)
        ws2.column_dimensions['H'].width = max(ws2.column_dimensions['H'].width, 20)
        ws2.column_dimensions['I'].width = max(ws2.column_dimensions['I'].width, 32)

        # --- Sheet 3: Omzet per Metode ---
        ws3 = wb.create_sheet('Omzet per Metode')
        ws3['A1'] = 'Omzet per Metode Pembayaran'
        ws3['A1'].font = title_font
        ws3['A2'] = f'Periode: {format_id_date(start_date)} s.d. {format_id_date(end_date)}'
        ws3['A2'].font = subtitle_font

        _style_header_row(ws3, 4, ['Metode', 'Jumlah Pesanan', 'Total Omzet', 'Persentase'],
                          ['left', 'right', 'right', 'right'])
        r = 5
        m_total_row = 5 + len(revenue_by_method)
        for idx, (method, rev, cnt) in enumerate(revenue_by_method, 1):
            fill = zebra_odd_fill if idx % 2 == 1 else zebra_even_fill
            vals = [
                (_pay_label(method), None, 'left'),
                (int(cnt or 0), int_format, 'right'),
                (float(rev or 0), idr_format, 'right'),
                (f'=IF($C${m_total_row}>0,C{r}/$C${m_total_row},0)', pct_format, 'right'),
            ]
            for col_idx, (val, fmt, align) in enumerate(vals, 1):
                c = ws3.cell(row=r, column=col_idx, value=val)
                c.font = body_font
                c.fill = fill
                c.border = cell_border
                c.alignment = Alignment(horizontal=align, vertical='center')
                if fmt:
                    c.number_format = fmt
            r += 1
        if revenue_by_method:
            for col_idx, (val, fmt, align) in enumerate([
                ('Total', None, 'left'),
                (f'=SUM(B5:B{r - 1})', int_format, 'right'),
                (f'=SUM(C5:C{r - 1})', idr_format, 'right'),
                (f'=SUM(D5:D{r - 1})', pct_format, 'right'),
            ], 1):
                c = ws3.cell(row=r, column=col_idx, value=val)
                c.font = total_font
                c.fill = total_fill
                c.border = total_border
                c.alignment = Alignment(horizontal=align, vertical='center')
                if fmt:
                    c.number_format = fmt
        ws3.freeze_panes = 'A5'
        _auto_fit(ws3)
        ws3.column_dimensions['C'].width = max(ws3.column_dimensions['C'].width, 20)

        # --- Sheet 4: Produk Terlaris ---
        ws4 = wb.create_sheet('Produk Terlaris')
        ws4['A1'] = 'Produk Terlaris'
        ws4['A1'].font = title_font
        ws4['A2'] = f'Periode: {format_id_date(start_date)} s.d. {format_id_date(end_date)}'
        ws4['A2'].font = subtitle_font

        _style_header_row(ws4, 4,
                          ['No', 'Produk', 'Kategori', 'Harga Satuan', 'Qty Terjual', 'Omzet', 'Kontribusi %'],
                          ['center', 'left', 'left', 'right', 'right', 'right', 'right'])
        r = 5
        p_total_row = 5 + len(best_products_detail)
        for idx, item in enumerate(best_products_detail, 1):
            fill = zebra_odd_fill if idx % 2 == 1 else zebra_even_fill
            vals = [
                (idx, int_format, 'center'),
                (item.product_name, None, 'left'),
                (item.category_name or '-', None, 'left'),
                (float(item.avg_price or 0), idr_format, 'right'),
                (int(item.total_qty or 0), int_format, 'right'),
                (float(item.total_revenue or 0), idr_format, 'right'),
                (f'=IF($F${p_total_row}>0,F{r}/$F${p_total_row},0)', pct_format, 'right'),
            ]
            for col_idx, (val, fmt, align) in enumerate(vals, 1):
                c = ws4.cell(row=r, column=col_idx, value=val)
                c.font = body_font
                c.fill = fill
                c.border = cell_border
                c.alignment = Alignment(horizontal=align, vertical='center')
                if fmt:
                    c.number_format = fmt
            r += 1
        if best_products_detail:
            for col_idx, (val, fmt, align) in enumerate([
                ('', None, 'center'),
                ('Total', None, 'left'),
                ('', None, 'left'),
                ('', None, 'right'),
                (f'=SUM(E5:E{r - 1})', int_format, 'right'),
                (f'=SUM(F5:F{r - 1})', idr_format, 'right'),
                (f'=SUM(G5:G{r - 1})', pct_format, 'right'),
            ], 1):
                c = ws4.cell(row=r, column=col_idx, value=val)
                c.font = total_font
                c.fill = total_fill
                c.border = total_border
                c.alignment = Alignment(horizontal=align, vertical='center')
                if fmt:
                    c.number_format = fmt
            ws4.auto_filter.ref = f'A4:G{r - 1}'
        else:
            ws4.auto_filter.ref = 'A4:G4'
        ws4.freeze_panes = 'A5'
        _auto_fit(ws4)
        ws4.column_dimensions['B'].width = max(ws4.column_dimensions['B'].width, 30)
        ws4.column_dimensions['F'].width = max(ws4.column_dimensions['F'].width, 20)

        # --- Sheet 5: Omzet Harian ---
        ws5 = wb.create_sheet('Omzet Harian')
        ws5['A1'] = 'Omzet Harian'
        ws5['A1'].font = title_font
        ws5['A2'] = f'Periode: {format_id_date(start_date)} s.d. {format_id_date(end_date)}'
        ws5['A2'].font = subtitle_font

        _style_header_row(ws5, 4, ['Tanggal', 'Jumlah Pesanan', 'Omzet'], ['left', 'right', 'right'])
        r = 5
        for idx, dr in enumerate(daily_revenue, 1):
            fill = zebra_odd_fill if idx % 2 == 1 else zebra_even_fill
            vals = [
                (dr.order_date, 'DD MMM YYYY', 'left'),
                (int(dr.order_count or 0), int_format, 'right'),
                (float(dr.daily_total or 0), idr_format, 'right'),
            ]
            for col_idx, (val, fmt, align) in enumerate(vals, 1):
                c = ws5.cell(row=r, column=col_idx, value=val)
                c.font = body_font
                c.fill = fill
                c.border = cell_border
                c.alignment = Alignment(horizontal=align, vertical='center')
                if fmt:
                    c.number_format = fmt
            r += 1
        if daily_revenue:
            data_end = r - 1
            for col_idx, (val, fmt, align) in enumerate([
                ('Total', None, 'left'),
                (f'=SUM(B5:B{data_end})', int_format, 'right'),
                (f'=SUM(C5:C{data_end})', idr_format, 'right'),
            ], 1):
                c = ws5.cell(row=r, column=col_idx, value=val)
                c.font = total_font
                c.fill = total_fill
                c.border = total_border
                c.alignment = Alignment(horizontal=align, vertical='center')
                if fmt:
                    c.number_format = fmt
            r += 1
            for col_idx, (val, fmt, align) in enumerate([
                ('Rata-rata / Hari Aktif', None, 'left'),
                (f'=AVERAGE(B5:B{data_end})', '0.0', 'right'),
                (f'=AVERAGE(C5:C{data_end})', idr_format, 'right'),
            ], 1):
                c = ws5.cell(row=r, column=col_idx, value=val)
                c.font = bold_font
                c.fill = zebra_odd_fill
                c.border = cell_border
                c.alignment = Alignment(horizontal=align, vertical='center')
                if fmt:
                    c.number_format = fmt
        ws5.freeze_panes = 'A5'
        _auto_fit(ws5)
        ws5.column_dimensions['A'].width = max(ws5.column_dimensions['A'].width, 22)
        ws5.column_dimensions['C'].width = max(ws5.column_dimensions['C'].width, 20)

        # Save to bytes
        output = io.BytesIO()
        wb.save(output)
        output.seek(0)

        from flask import make_response
        response = make_response(output.getvalue())
        response.headers['Content-Type'] = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        response.headers['Content-Disposition'] = f'attachment; filename=laporan_{start_date.strftime("%Y%m%d")}_{end_date.strftime("%Y%m%d")}.xlsx'
        return response

    if export_format == 'pdf':
        return render_template('dashboard/laporan_pdf.html',
            start_date=start_date,
            end_date=end_date,
            total_revenue=total_revenue,
            order_count=order_count,
            avg_order_value=avg_order_value,
            revenue_per_day=revenue_per_day,
            revenue_by_method=revenue_by_method,
            best_products=best_products,
            daily_revenue=daily_revenue,
            format_id_date=format_id_date,
            format_payment_method=_pay_label,
            printed_at=printed_at_id,
        )

    # Get orders for detail table
    orders = base_query.order_by(Order.created_at.desc()).all()

    return render_template('dashboard/laporan.html',
        date_from=start_date.strftime('%Y-%m-%d'),
        date_to=end_date.strftime('%Y-%m-%d'),
        start_date_obj=start_date,
        end_date_obj=end_date,
        total_revenue=total_revenue,
        order_count=order_count,
        avg_order_value=avg_order_value,
        revenue_per_day=revenue_per_day,
        revenue_by_method=revenue_by_method,
        best_products=best_products,
        daily_revenue=daily_revenue,
        orders=orders,
        format_id_date=format_id_date,
    )


@bp.route('/ulasan/<int:review_id>/delete', methods=['POST'])
@login_required
@admin_required
def ulasan_delete(review_id):
    from app.models import Review
    review = Review.query.get_or_404(review_id)

    # Capture safe info before deletion
    review_id_val = review.id
    product_id_val = review.product_id
    product_name_val = review.product.name if review.product else None
    owner_id_val = review.user_id
    owner_username_val = review.user.username if review.user else None
    rating_val = review.rating

    try:
        db.session.delete(review)
        db.session.commit()
        log_auth_event(
            event='review_deleted',
            user_id=current_user.id,
            username=current_user.username,
            role=current_user.role,
            status='success',
            reason=f'review_id={review_id_val} product_id={product_id_val} '
                   f'owner_id={owner_id_val} rating={rating_val}'
        )
        flash('Ulasan dihapus.', 'success')
    except Exception as e:
        db.session.rollback()
        log_auth_event(
            event='review_delete_failed',
            user_id=current_user.id,
            username=current_user.username,
            role=current_user.role,
            status='failure',
            reason=f'review_id={review_id_val} error={type(e).__name__}'
        )
        flash('Gagal menghapus ulasan.', 'error')

    # Preserve query params
    search = request.args.get('q', '').strip()
    rating_filter = request.args.get('rating', '').strip()
    sort = request.args.get('sort', 'newest').strip()
    page = request.args.get('page', 1, type=int)

    return redirect(url_for('admin.ulasan', q=search, rating=rating_filter, sort=sort, page=page))


@bp.route('/ulasan')
@login_required
@admin_required
def ulasan():
    from app.models import Review, User, Product
    from sqlalchemy import or_, func

    # Query parameters
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    if per_page not in (10, 20, 50, 100):
        per_page = 10
    search = request.args.get('q', '').strip()
    rating_filter = request.args.get('rating', '').strip()
    sort = request.args.get('sort', 'newest').strip()

    # Validate rating filter
    valid_ratings = {'1', '2', '3', '4', '5'}
    if rating_filter not in valid_ratings:
        rating_filter = ''

    # Validate sort
    valid_sorts = {'newest', 'oldest', 'highest', 'lowest'}
    if sort not in valid_sorts:
        sort = 'newest'

    # Base query with joins
    query = Review.query.join(User, Review.user_id == User.id, isouter=True).join(
        Product, Review.product_id == Product.id, isouter=True
    )

    # Search
    if search:
        query = query.filter(
            or_(
                User.fullname.ilike(f'%{search}%'),
                User.username.ilike(f'%{search}%'),
                Product.name.ilike(f'%{search}%'),
                Review.comment.ilike(f'%{search}%'),
            )
        )

    # Rating filter
    if rating_filter:
        query = query.filter(Review.rating == int(rating_filter))

    # Sort
    if sort == 'newest':
        query = query.order_by(Review.created_at.desc())
    elif sort == 'oldest':
        query = query.order_by(Review.created_at.asc())
    elif sort == 'highest':
        query = query.order_by(Review.rating.desc(), Review.created_at.desc())
    elif sort == 'lowest':
        query = query.order_by(Review.rating.asc(), Review.created_at.desc())

    # Pagination
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    reviews = pagination.items

    # Summary stats (from all reviews, not filtered)
    all_reviews = Review.query.all()
    total_reviews = len(all_reviews)
    avg_rating = round(sum(r.rating for r in all_reviews) / total_reviews, 1) if total_reviews > 0 else 0
    five_star = sum(1 for r in all_reviews if r.rating == 5)
    four_star = sum(1 for r in all_reviews if r.rating == 4)

    return render_template('dashboard/ulasan.html',
        reviews=reviews,
        pagination=pagination,
        per_page=per_page,
        search=search,
        rating_filter=rating_filter,
        sort=sort,
        total_reviews=total_reviews,
        avg_rating=avg_rating,
        five_star=five_star,
        four_star=four_star,
    )


@bp.route('/ulasan/<int:review_id>/toggle-featured', methods=['POST'])
@login_required
@admin_required
def ulasan_toggle_featured(review_id):
    from app.models import Review

    review = db.session.get(Review, review_id)
    if not review:
        flash('Ulasan tidak ditemukan.', 'error')
    elif review.rating < 4:
        flash('Hanya ulasan bintang 4 atau 5 yang dapat ditampilkan di Beranda.', 'warning')
    else:
        review.is_featured = not bool(review.is_featured)
        db.session.commit()
        if review.is_featured:
            flash('Ulasan ditampilkan di Testimoni Beranda.', 'success')
        else:
            flash('Ulasan disembunyikan dari Testimoni Beranda.', 'success')

    return redirect(url_for(
        'admin.ulasan',
        q=request.args.get('q', ''),
        rating=request.args.get('rating', ''),
        sort=request.args.get('sort', 'newest'),
        per_page=request.args.get('per_page', 10, type=int),
        page=request.args.get('page', 1, type=int),
    ))


@bp.route('/pengaturan', methods=['GET', 'POST'])
@login_required
@admin_required
def pengaturan():
    from app.settings import (
        DEFAULT_SETTINGS,
        get_settings,
        set_setting,
        is_valid_https_url,
        is_valid_maps_embed_url,
        is_store_open,
        get_int_setting,
    )

    if request.method == 'POST':
        errors = []
        updates = {}

        # Text fields
        text_keys = [
            'store_name', 'whatsapp_number', 'kitchen_address', 'operating_hours',
            'store_closed_message', 'delivery_info',
            'hero_title', 'hero_subtitle', 'footer_description',
            'about_history', 'about_vision', 'about_mission',
        ]
        for key in text_keys:
            updates[key] = request.form.get(key, '').strip()

        if not updates['store_name']:
            errors.append('Nama toko wajib diisi.')

        # Checkbox
        updates['store_is_open'] = '1' if request.form.get('store_is_open') else '0'

        # Non-negative integer rules
        for int_key, label in [
            ('min_lead_days', 'Minimal hari pesan (H-n)'),
            ('min_order_amount', 'Minimal nominal pesanan'),
        ]:
            raw = request.form.get(int_key, '').strip()
            try:
                val = int(raw) if raw != '' else 0
                if val < 0:
                    raise ValueError
                updates[int_key] = str(val)
            except ValueError:
                errors.append(f'{label} harus berupa angka bulat 0 atau lebih.')

        # Google Maps embed URL
        maps_url = request.form.get('google_maps_embed_url', '').strip()
        if maps_url and not is_valid_maps_embed_url(maps_url):
            errors.append(
                'URL Google Maps embed harus diawali https://www.google.com/maps/embed '
                'atau https://maps.google.com/maps?...output=embed.'
            )
        updates['google_maps_embed_url'] = maps_url

        # Social media URLs
        for soc_key, soc_label in [
            ('social_instagram', 'Instagram'),
            ('social_facebook', 'Facebook'),
            ('social_youtube', 'YouTube'),
        ]:
            soc_url = request.form.get(soc_key, '').strip()
            if soc_url and not is_valid_https_url(soc_url):
                errors.append(f'URL {soc_label} harus diawali https://')
            updates[soc_key] = soc_url

        if errors:
            for msg in errors:
                flash(msg, 'error')
            merged = dict(DEFAULT_SETTINGS)
            merged.update(get_settings())
            merged.update(updates)
            return render_template(
                'dashboard/pengaturan.html',
                settings=merged,
                store_open=is_store_open(merged),
                min_lead_days=get_int_setting('min_lead_days', 2, merged),
                min_order_amount=get_int_setting('min_order_amount', 0, merged),
            )

        for key, val in updates.items():
            set_setting(key, val)
        db.session.commit()
        flash('Pengaturan toko berhasil disimpan.', 'success')
        return redirect(url_for('admin.pengaturan'))

    settings = get_settings()
    return render_template(
        'dashboard/pengaturan.html',
        settings=settings,
        store_open=is_store_open(settings),
        min_lead_days=get_int_setting('min_lead_days', 2, settings),
        min_order_amount=get_int_setting('min_order_amount', 0, settings),
    )


# --- Promo Banner CRUD ---
@bp.route('/promo')
@login_required
@admin_required
def promo_list():
    from sqlalchemy import or_
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    if per_page not in (10, 20, 50, 100):
        per_page = 10
    search = request.args.get('q', '').strip()

    query = PromoBanner.query
    if search:
        query = query.filter(
            or_(
                PromoBanner.headline.ilike(f'%{search}%'),
                PromoBanner.subtitle.ilike(f'%{search}%'),
                PromoBanner.badge.ilike(f'%{search}%'),
            )
        )
    pagination = query.order_by(PromoBanner.display_order, PromoBanner.id).paginate(
        page=page, per_page=per_page, error_out=False
    )
    banners = pagination.items
    return render_template('dashboard/promo_list.html',
        banners=banners,
        pagination=pagination,
        search=search,
        per_page=per_page,
    )


@bp.route('/promo/create', methods=['GET', 'POST'])
@login_required
@admin_required
def promo_create():
    products = Product.query.filter_by(is_active=True).order_by(Product.name).all()
    if request.method == 'POST':
        headline = request.form.get('headline', '').strip()
        subtitle = request.form.get('subtitle', '').strip()
        badge = request.form.get('badge', '').strip()
        price = request.form.get('price', type=int)
        unit = request.form.get('unit', '').strip()
        cta_label = request.form.get('cta_label', '').strip() or 'Pesan Sekarang'
        product_id = request.form.get('product_id', type=int)
        cta_url = request.form.get('cta_url', '').strip()
        display_order = request.form.get('display_order', type=int) or 0
        is_active = (request.form.get('is_active') or '').strip().lower() in ('on', 'true', '1', 'yes')
        starts_at = request.form.get('starts_at', '').strip()
        ends_at = request.form.get('ends_at', '').strip()
        image = request.files.get('image')

        errors = []
        if not headline:
            errors.append('Judul wajib diisi.')
        if not image or not image.filename:
            errors.append('Gambar wajib diunggah.')
        if price is not None and price < 0:
            errors.append('Harga tidak valid.')

        # Validate cta_url
        valid_url, url_error = validate_cta_url(cta_url)
        if not valid_url:
            errors.append(url_error)

        # Validate dates
        if starts_at:
            try:
                starts_at = datetime.fromisoformat(starts_at)
            except ValueError:
                errors.append('Format tanggal mulai tidak valid.')
        else:
            starts_at = None

        if ends_at:
            try:
                ends_at = datetime.fromisoformat(ends_at)
            except ValueError:
                errors.append('Format tanggal berakhir tidak valid.')
        else:
            ends_at = None

        if errors:
            for e in errors:
                flash(e, 'error')
        else:
            # Handle image upload
            image_upload_ok = True
            try:
                image_path = save_promo_image(image)
                if not image_path:
                    errors.append('Gambar wajib diunggah.')
                    image_upload_ok = False
            except ValueError as e:
                flash(str(e), 'error')
                image_upload_ok = False

            if image_upload_ok:
                banner = PromoBanner(
                    headline=headline,
                    subtitle=subtitle or None,
                    badge=badge or None,
                    image=image_path,
                    alt_text=request.form.get('alt_text', '').strip() or headline,
                    price=price,
                    unit=unit or None,
                    cta_label=cta_label,
                    product_id=product_id if product_id else None,
                    cta_url=cta_url if cta_url else None,
                    display_order=display_order,
                    is_active=is_active,
                    starts_at=starts_at,
                    ends_at=ends_at,
                )
                db.session.add(banner)
                db.session.commit()
                flash('Banner promo berhasil ditambahkan.', 'success')
                return redirect(url_for('admin.promo_list'))

    return render_template('dashboard/promo_form.html', banner=None, products=products)


@bp.route('/promo/<int:id>/edit', methods=['GET', 'POST'])
@login_required
@admin_required
def promo_edit(id):
    banner = PromoBanner.query.get_or_404(id)
    products = Product.query.filter_by(is_active=True).order_by(Product.name).all()
    if request.method == 'POST':
        headline = request.form.get('headline', '').strip()
        subtitle = request.form.get('subtitle', '').strip()
        badge = request.form.get('badge', '').strip()
        price = request.form.get('price', type=int)
        unit = request.form.get('unit', '').strip()
        cta_label = request.form.get('cta_label', '').strip() or 'Pesan Sekarang'
        product_id = request.form.get('product_id', type=int)
        cta_url = request.form.get('cta_url', '').strip()
        display_order = request.form.get('display_order', type=int) or 0
        is_active = (request.form.get('is_active') or '').strip().lower() in ('on', 'true', '1', 'yes')
        starts_at = request.form.get('starts_at', '').strip()
        ends_at = request.form.get('ends_at', '').strip()
        image = request.files.get('image')

        errors = []
        if not headline:
            errors.append('Judul wajib diisi.')
        if price is not None and price < 0:
            errors.append('Harga tidak valid.')

        # Validate cta_url
        valid_url, url_error = validate_cta_url(cta_url)
        if not valid_url:
            errors.append(url_error)

        # Validate dates
        if starts_at:
            try:
                starts_at = datetime.fromisoformat(starts_at)
            except ValueError:
                errors.append('Format tanggal mulai tidak valid.')
        else:
            starts_at = None

        if ends_at:
            try:
                ends_at = datetime.fromisoformat(ends_at)
            except ValueError:
                errors.append('Format tanggal berakhir tidak valid.')
        else:
            ends_at = None

        if errors:
            for e in errors:
                flash(e, 'error')
        else:
            banner.headline = headline
            banner.subtitle = subtitle or None
            badge = badge or None
            banner.badge = badge
            banner.price = price
            banner.unit = unit or None
            banner.cta_label = cta_label
            banner.product_id = product_id if product_id else None
            banner.cta_url = cta_url if cta_url else None
            banner.display_order = display_order
            banner.is_active = is_active
            banner.starts_at = starts_at
            banner.ends_at = ends_at
            banner.alt_text = request.form.get('alt_text', '').strip() or headline

            # Handle image upload (only if new file provided)
            if image and image.filename:
                try:
                    # Delete old image file if exists
                    if banner.image:
                        old_path = os.path.join(current_app.root_path, banner.image)
                        if os.path.exists(old_path):
                            os.remove(old_path)

                    image_path = save_promo_image(image, banner.id)
                    if image_path:
                        banner.image = image_path
                except ValueError as e:
                    flash(str(e), 'error')

            db.session.commit()
            flash('Banner promo berhasil diperbarui.', 'success')
            return redirect(url_for('admin.promo_list'))
    return render_template('dashboard/promo_form.html', banner=banner, products=products)


@bp.route('/promo/<int:id>/toggle', methods=['POST'])
@login_required
@admin_required
def promo_toggle(id):
    banner = PromoBanner.query.get_or_404(id)
    banner.is_active = not banner.is_active
    db.session.commit()
    flash(f'Banner promo {"diaktifkan" if banner.is_active else "dinonaktifkan"}.', 'success')
    return redirect(url_for('admin.promo_list'))


@bp.route('/promo/<int:id>/delete', methods=['POST'])
@login_required
@admin_required
def promo_delete(id):
    banner = PromoBanner.query.get_or_404(id)
    # Delete image file if exists
    if banner.image:
        image_path = os.path.join(current_app.root_path, banner.image)
        if os.path.exists(image_path):
            os.remove(image_path)
    db.session.delete(banner)
    db.session.commit()
    flash('Banner promo berhasil dihapus.', 'success')
    return redirect(url_for('admin.promo_list'))