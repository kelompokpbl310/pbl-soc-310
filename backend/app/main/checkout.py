"""Checkout routes for main blueprint."""

import os
import re
import secrets
from datetime import date, timedelta

import midtransclient
from flask import render_template, url_for, request, redirect, flash, current_app, jsonify
from flask_login import login_required, current_user
from sqlalchemy.exc import IntegrityError

from app import db
from app.coupons import normalize_coupon_code, calculate_discount
from app.main import bp
from app.main.helpers import build_cart_summary
from app.models import Product, Order, OrderItem, CartItem, CouponUsage, CouponClaim
from app.security_logging import log_auth_event


ID_MONTHS = [
    'Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni',
    'Juli', 'Agustus', 'September', 'Oktober', 'November', 'Desember'
]

# Katalog metadata kupon untuk tampilan dropdown & estimasi real-time di checkout.html
# Perhitungan final tetap menggunakan app.coupons.calculate_discount di sisi server.
COUPON_UI_CATALOG = [
    {
        'code': 'MBEEK-PBL310',
        'storage_prefix': 'goat_egg_claimed_',
        'label': 'Diskon Kambing Produk',
        'type': 'fixed',
        'value': 10000,
        'max_discount': None,
        'min_subtotal': 50000,
    },
    {
        'code': 'BATAM-HIDDEN',
        'storage_prefix': 'home_egg_claimed_',
        'label': 'Diskon Rahasia Beranda',
        'type': 'fixed',
        'value': 15000,
        'max_discount': None,
        'min_subtotal': 75000,
    },
    {
        'code': 'TEAM-PBL310',
        'storage_prefix': 'about_egg_claimed_',
        'label': 'Diskon Tim PBL-310 (10%)',
        'type': 'percent',
        'value': 10,
        'max_discount': 50000,
        'min_subtotal': 100000,
    },
    {
        'code': 'TORPEDO40K',
        'storage_prefix': 'torpedo_egg_claimed_',
        'label': 'Diskon Torpedo Produk',
        'type': 'fixed',
        'value': 40000,
        'max_discount': None,
        'min_subtotal': 0,
    },
]

EASTER_EGG_MAP = {
    'goat': 'MBEEK-PBL310',
    'home': 'BATAM-HIDDEN',
    'about': 'TEAM-PBL310',
    'torpedo': 'TORPEDO40K',
}


def _get_coupon_ui_context(user_id):
    used_codes = [
        row.code
        for row in CouponUsage.query.filter_by(user_id=user_id).all()
    ]
    return COUPON_UI_CATALOG, used_codes


@bp.route('/api/easter-egg/claim', methods=['POST'])
@login_required
def claim_easter_egg():
    payload = request.get_json(silent=True) or {}
    egg_key = (payload.get('egg') or '').strip().lower()
    code = EASTER_EGG_MAP.get(egg_key)
    if not code:
        return jsonify({'ok': False, 'error': 'Easter egg tidak ditemukan.'}), 404

    existing = CouponClaim.query.filter_by(user_id=current_user.id, code=code).first()
    if existing:
        return jsonify({
            'ok': True,
            'already_claimed': True,
            'code': code,
        })

    claim = CouponClaim(user_id=current_user.id, code=code)
    db.session.add(claim)
    db.session.commit()

    return jsonify({
        'ok': True,
        'already_claimed': False,
        'code': code,
    })


def _get_snap_client():
    """Build a Midtrans Snap client from environment settings."""
    server_key = os.getenv('MIDTRANS_SERVER_KEY', '')
    client_key = os.getenv('MIDTRANS_CLIENT_KEY', '')
    if not server_key or not client_key:
        raise RuntimeError('MIDTRANS_SERVER_KEY or MIDTRANS_CLIENT_KEY is not set')
    return midtransclient.Snap(
        is_production=os.getenv('MIDTRANS_IS_PRODUCTION', 'false').lower() == 'true',
        server_key=server_key,
        client_key=client_key,
    )


def _build_item_details(order):
    """Build Midtrans item_details from saved OrderItem snapshots."""
    items = [
        {
            'id': str(item.product_id),
            'price': int(item.unit_price),
            'quantity': int(item.quantity),
            'name': item.product_name[:50],
        }
        for item in order.items
    ]
    if order.discount_amount and order.discount_amount > 0:
        label = order.discount_code or 'PROMO'
        items.append({
            'id': f'DISC-{label}'[:50],
            'price': -int(order.discount_amount),
            'quantity': 1,
            'name': f'Diskon {label}'[:50],
        })
    return items


def _request_snap_token(order, phone):
    """Request a Snap token for an order. Raises on failure."""
    item_details = _build_item_details(order)
    gross_amount = int(order.total_price)

    items_total = sum(i['price'] * i['quantity'] for i in item_details)
    if items_total != gross_amount:
        raise ValueError(
            f'Item total {items_total} does not match gross_amount {gross_amount}'
        )

    transaction = {
        'transaction_details': {
            'order_id': order.midtrans_order_id,
            'gross_amount': gross_amount,
        },
        'item_details': item_details,
        'customer_details': {
            'first_name': (current_user.fullname or current_user.username)[:50],
            'email': current_user.email,
            'phone': phone,
        },
    }
    response = _get_snap_client().create_transaction(transaction)
    token = response.get('token')
    if not token:
        raise RuntimeError('Midtrans response did not contain a token')
    return token


@bp.route('/checkout', methods=['GET', 'POST'])
@login_required
def checkout():
    cart_items, cart_subtotal, cart_total = build_cart_summary(current_user.id)

    if not cart_items:
        flash('Keranjang Anda kosong. Silakan tambahkan produk terlebih dahulu.', 'warning')
        return redirect(url_for('main.cart'))

    # Load dynamic store rules from settings
    from app.settings import get_settings, is_store_open, get_int_setting
    settings = get_settings()
    store_open = is_store_open(settings)
    store_closed_message = settings.get('store_closed_message', '')
    min_lead_days = get_int_setting('min_lead_days', 2, settings)
    min_order_amount = get_int_setting('min_order_amount', 0, settings)
    delivery_info = settings.get('delivery_info', '')
    checkout_ctx = dict(
        cart_items=cart_items,
        cart_subtotal=cart_subtotal,
        cart_total=cart_total,
        user=current_user,
        today=date.today(),
        timedelta=timedelta,
        store_open=store_open,
        store_closed_message=store_closed_message,
        min_lead_days=min_lead_days,
        min_order_amount=min_order_amount,
        delivery_info=delivery_info,
    )

    # Quantity must not exceed stock, including out-of-stock products (stock 0)
    exceeded_products = [
        item['name'] for item in cart_items if item['quantity'] > item['stock']
    ]
    if exceeded_products:
        flash(
            f'Stok tidak mencukupi untuk: {", ".join(exceeded_products)}. '
            'Silakan sesuaikan jumlah di keranjang.',
            'error',
        )
        return redirect(url_for('main.cart'))

    coupon_catalog, used_coupon_codes = _get_coupon_ui_context(current_user.id)
    checkout_ctx['coupon_catalog'] = coupon_catalog
    checkout_ctx['used_coupon_codes'] = used_coupon_codes

    if request.method == 'GET':
        if not store_open:
            flash(store_closed_message or 'Toko sedang tutup sementara.', 'warning')
        return render_template('checkout.html', **checkout_ctx)

    # Block POST orders when store is closed
    if not store_open:
        flash(store_closed_message or 'Toko sedang tutup sementara dan belum menerima pesanan baru.', 'error')
        return render_template('checkout.html', **checkout_ctx), 400

    # Enforce minimum order amount when configured (> 0)
    if min_order_amount > 0 and cart_total < min_order_amount:
        formatted_min = 'Rp ' + f'{min_order_amount:,}'.replace(',', '.')
        flash(f'Minimal nominal pesanan adalah {formatted_min}.', 'error')
        return render_template('checkout.html', **checkout_ctx), 400

    # POST - validate form
    recipient_name = request.form.get('recipient_name', '').strip()
    phone = request.form.get('phone', '').strip()
    address = request.form.get('address', '').strip()
    city = request.form.get('city', '').strip()
    delivery_date_str = request.form.get('delivery_date', '').strip()
    delivery_time = request.form.get('delivery_time', '').strip()
    notes = request.form.get('notes', '').strip()
    discount_code = normalize_coupon_code(request.form.get('discount_code'))
    payment_method = 'midtrans'  # Only payment method for new orders
    delivery_date = None

    errors = {}

    if not recipient_name:
        errors['recipient_name'] = 'Nama penerima wajib diisi.'

    if not phone:
        errors['phone'] = 'Nomor telepon wajib diisi.'
    else:
        phone_normalized = re.sub(r'[\s\-\(\)\+]', '', phone)
        if not phone_normalized.isdigit() or not (10 <= len(phone_normalized) <= 15):
            errors['phone'] = 'Format nomor telepon tidak valid (10-15 digit).'
        else:
            phone = phone_normalized

    if not address:
        errors['address'] = 'Alamat lengkap wajib diisi.'

    if not city:
        errors['city'] = 'Kota wajib diisi.'

    if not delivery_date_str:
        errors['delivery_date'] = 'Tanggal pengiriman wajib diisi.'
    else:
        try:
            delivery_date = date.fromisoformat(delivery_date_str)
            min_date = date.today() + timedelta(days=min_lead_days)
            if delivery_date < min_date:
                errors['delivery_date'] = (
                    f'Tanggal pengiriman minimal {min_date.day} '
                    f'{ID_MONTHS[min_date.month - 1]} {min_date.year} '
                    f'(lead time {min_lead_days} hari).'
                )
        except ValueError:
            errors['delivery_date'] = 'Format tanggal tidak valid.'

    if discount_code:
        has_claimed = CouponClaim.query.filter_by(
            user_id=current_user.id,
            code=discount_code,
        ).first()
        already_used = CouponUsage.query.filter_by(
            user_id=current_user.id,
            code=discount_code,
        ).first()
        if not has_claimed:
            errors['discount_code'] = 'Kamu belum mengklaim kupon ini.'
        elif already_used:
            errors['discount_code'] = 'Kode diskon ini sudah pernah digunakan oleh akun Anda.'
        else:
            try:
                calculate_discount(discount_code, cart_subtotal)
            except ValueError as exc:
                errors['discount_code'] = str(exc)

    if errors:
        return render_template(
            'checkout.html',
            errors=errors,
            form_data=request.form,
            **checkout_ctx,
        ), 400

    # Create the order in one transaction
    try:
        product_ids = [item['product_id'] for item in cart_items]
        products = Product.query.filter(Product.id.in_(product_ids)).with_for_update().all()
        product_map = {p.id: p for p in products}

        for item in cart_items:
            product = product_map.get(item['product_id'])
            if not product or not product.is_active:
                raise ValueError(f'Produk {item["name"]} tidak tersedia.')
            if product.stock < item['quantity']:
                raise ValueError(
                    f'Stok {item["name"]} tidak mencukupi (tersedia: {product.stock}).'
                )

        today_str = date.today().strftime('%Y%m%d')
        prefix = f'CB-{today_str}-'
        last_order = (Order.query
                      .filter(Order.order_code.like(f'{prefix}%'))
                      .order_by(Order.id.desc())
                      .first())
        next_num = int(last_order.order_code.split('-')[-1]) + 1 if last_order else 1
        order_code = f'{prefix}{next_num:04d}'

        # Compute subtotal and discount on the server from locked product prices
        order_subtotal = sum(
            product_map[item['product_id']].price * item['quantity']
            for item in cart_items
        )
        applied_code = None
        discount_amount = 0
        order_total = order_subtotal

        if discount_code:
            spec, discount_amount, order_total = calculate_discount(
                discount_code, order_subtotal
            )
            applied_code = spec.code

        order = Order(
            user_id=current_user.id,
            recipient_name=recipient_name,
            phone=phone,
            address=address,
            city=city,
            delivery_date=delivery_date,
            delivery_time=delivery_time or None,
            notes=notes or None,
            payment_method=payment_method,
            order_code=order_code,
            status=Order.STATUS_PENDING_PAYMENT,
            subtotal_price=order_subtotal,
            discount_code=applied_code,
            discount_amount=discount_amount,
            total_price=order_total,
            midtrans_order_id=f'{order_code}-{secrets.token_hex(4)}'[:50],
        )
        db.session.add(order)
        db.session.flush()

        if applied_code:
            db.session.add(CouponUsage(
                user_id=current_user.id,
                order_id=order.id,
                code=applied_code,
                discount_amount=discount_amount,
            ))

        for item in cart_items:
            product = product_map[item['product_id']]
            db.session.add(OrderItem(
                order_id=order.id,
                product_id=product.id,
                product_name=product.name,   # Snapshot
                unit_price=product.price,    # Snapshot
                quantity=item['quantity'],
                subtotal=product.price * item['quantity'],
                cut_selections=item.get('cut_selections'),
            ))
            product.stock -= item['quantity']

        CartItem.query.filter_by(user_id=current_user.id).delete()
        db.session.commit()

    except IntegrityError:
        db.session.rollback()
        flash('Kode diskon tersebut sudah pernah digunakan oleh akun Anda.', 'error')
        return redirect(url_for('main.checkout'))
    except ValueError as e:
        db.session.rollback()
        flash(str(e), 'error')
        return redirect(url_for('main.cart'))
    except Exception as e:
        db.session.rollback()
        current_app.logger.exception('Checkout failed')
        log_auth_event(
            event='order_created',
            user_id=current_user.id,
            username=current_user.username,
            role=current_user.role,
            status='failure',
            reason=type(e).__name__,
        )
        flash('Terjadi kesalahan saat memproses pesanan. Silakan coba lagi.', 'error')
        return redirect(url_for('main.cart'))

    log_auth_event(
        event='order_created',
        user_id=current_user.id,
        username=current_user.username,
        role=current_user.role,
        status='success',
        reason=f'Order {order.order_code} created, total={order.total_price}, '
               f'discount={order.discount_code or "none"}(-Rp{order.discount_amount}), '
               f'midtrans={order.midtrans_order_id}',
    )

    # The order is saved. A Snap token failure must not undo it.
    try:
        order.snap_token = _request_snap_token(order, phone)
        db.session.commit()
    except Exception:
        db.session.rollback()
        current_app.logger.exception(
            'Midtrans snap token error for order %s', order.order_code
        )
        flash('Pesanan dibuat, tetapi pembayaran belum siap. '
              'Silakan coba lagi dari halaman pesanan.', 'warning')
        return redirect(url_for('main.order_detail', order_code=order.order_code))

    flash('Pesanan berhasil dibuat! Silakan lanjutkan pembayaran.', 'success')
    return redirect(url_for('main.order_detail', order_code=order.order_code))
