"""Cart routes for main blueprint."""

from flask import render_template, url_for, request, redirect, flash, jsonify
from flask_login import login_required, current_user
from app.main import bp
from app import db
from app.models import Product, CartItem
from app.main.helpers import build_cart_summary
from app.security_utils import is_safe_url


def _safe_referrer(fallback):
    """Return the referrer only when it points back at this host."""
    referrer = request.referrer
    return referrer if is_safe_url(referrer) else fallback


@bp.route('/keranjang')
@login_required
def cart():
    """Display cart page with items from database."""
    from app.constants import GOAT_CUTS
    cart_items, cart_subtotal, cart_total = build_cart_summary(current_user.id)

    return render_template('cart.html',
                           cart_items=cart_items,
                           cart_subtotal=cart_subtotal,
                           cart_total=cart_total,
                           goat_cuts=GOAT_CUTS)


@bp.route('/keranjang/tambah', methods=['POST'])
@login_required
def cart_add():
    """Add product to cart (from detail page or product listing). POST only."""
    product_id = request.form.get('product_id', type=int)
    quantity = request.form.get('quantity', 1, type=int)

    if quantity is None or quantity < 1:
        quantity = 1

    is_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest' or request.accept_mimetypes.accept_json

    if not product_id:
        if is_ajax:
            return jsonify({'success': False, 'message': 'Produk tidak valid.'}), 400
        flash('Produk tidak valid.', 'error')
        return redirect(_safe_referrer(url_for('main.produk')))

    product = db.session.get(Product, product_id)
    if not product or not product.is_active:
        if is_ajax:
            return jsonify({'success': False, 'message': 'Produk tidak ditemukan.'}), 404
        flash('Produk tidak ditemukan.', 'error')
        return redirect(_safe_referrer(url_for('main.produk')))

    # Stock 0 means not purchasable
    if product.stock <= 0:
        if is_ajax:
            return jsonify({'success': False, 'message': 'Produk ini sedang habis stok.'}), 409
        flash('Produk ini sedang habis stok.', 'error')
        return redirect(_safe_referrer(url_for('main.detail_produk', id=product_id)))

    if quantity > product.stock:
        if is_ajax:
            return jsonify({'success': False, 'message': f'Stok tersedia hanya {product.stock}.'}), 409
        flash(f'Stok tersedia hanya {product.stock}.', 'error')
        return redirect(_safe_referrer(url_for('main.detail_produk', id=product_id)))

    # Validate whole-goat cut selections when applicable
    cut_selections_json = None
    if product.is_whole_goat:
        from app.constants import validate_cut_selections
        raw_cuts = (request.form.get('cut_selections') or '').strip()
        if not raw_cuts:
            msg = 'Silakan pilih olahan bagian kambing terlebih dahulu.'
            detail_url = url_for('main.detail_produk', id=product_id)
            if is_ajax:
                return jsonify({'success': False, 'message': msg, 'redirect': detail_url}), 400
            flash(msg, 'warning')
            return redirect(detail_url)
        cut_selections_json, cut_err = validate_cut_selections(raw_cuts)
        if cut_err:
            detail_url = url_for('main.detail_produk', id=product_id)
            if is_ajax:
                return jsonify({'success': False, 'message': cut_err, 'redirect': detail_url}), 400
            flash(cut_err, 'error')
            return redirect(detail_url)

    # Find or create CartItem for current user
    cart_item = CartItem.query.filter_by(user_id=current_user.id, product_id=product_id).first()

    if cart_item:
        new_qty = cart_item.quantity + quantity
        cart_item.quantity = min(new_qty, product.stock)
        if product.is_whole_goat:
            cart_item.cut_selections = cut_selections_json
    else:
        cart_item = CartItem(
            user_id=current_user.id,
            product_id=product_id,
            quantity=min(quantity, product.stock),
            cut_selections=cut_selections_json,
        )
        db.session.add(cart_item)

    db.session.commit()

    # Count total quantity in cart for badge
    cart_items_db = CartItem.query.filter_by(user_id=current_user.id).all()
    cart_count = sum(item.quantity for item in cart_items_db)

    # AJAX request: return JSON
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest' or request.accept_mimetypes.accept_json:
        return jsonify({
            'success': True,
            'message': 'Produk ditambahkan ke keranjang.',
            'cart_count': cart_count,
            'product_id': product_id,
            'quantity_added': quantity,
        }), 200

    flash('Produk ditambahkan ke keranjang.', 'success')
    return redirect(url_for('main.cart'))


@bp.route('/cart/item/<int:item_id>/cuts', methods=['POST'])
@login_required
def cart_update_cuts(item_id):
    """Update cut selections for an existing whole-goat item in the user's cart."""
    from app.constants import GOAT_CUTS, validate_cut_selections

    cart_item = CartItem.query.filter_by(id=item_id, user_id=current_user.id).first()
    if not cart_item or not cart_item.product or not cart_item.product.is_whole_goat:
        flash('Item keranjang tidak ditemukan.', 'error')
        return redirect(url_for('main.cart'))

    selections = {
        cut['key']: request.form.get(f'cut_{cut["key"]}', '').strip()
        for cut in GOAT_CUTS
    }
    normalized_json, err = validate_cut_selections(selections)
    if err:
        flash(err, 'error')
        return redirect(url_for('main.cart'))

    cart_item.cut_selections = normalized_json
    db.session.commit()
    flash('Pilihan olahan bagian kambing berhasil diperbarui.', 'success')
    return redirect(url_for('main.cart'))


@bp.route('/keranjang/update', methods=['POST'])
@login_required
def cart_update():
    """Update cart quantities, remove items, or clear cart."""
    is_autosave = request.form.get('update') == '1'

    # Explicit clear action (clear button)
    if request.form.get('clear') == '1':
        CartItem.query.filter_by(user_id=current_user.id).delete()
        db.session.commit()
        flash('Keranjang dikosongkan.', 'success')
        if is_autosave:
            return jsonify(ok=True, cart_count=0, cart_subtotal=0, cart_total=0)
        return redirect(url_for('main.cart'))

    # Explicit remove action (trash button)
    remove_id = request.form.get('remove')
    if remove_id:
        try:
            product_id = int(remove_id)
            cart_item = CartItem.query.filter_by(user_id=current_user.id, product_id=product_id).first()
            if cart_item:
                name = cart_item.product.name if cart_item.product else 'Produk'
                db.session.delete(cart_item)
                db.session.commit()
                flash(f'{name} dihapus dari keranjang.', 'success')
        except (ValueError, TypeError):
            pass
        if is_autosave:
            cart_count = CartItem.query.filter_by(user_id=current_user.id).count()
            return jsonify(ok=True, cart_count=cart_count)
        return redirect(url_for('main.cart'))

    # Normal quantity update (autosave or explicit form submit)
    updated = False
    for key, qty_str in request.form.items():
        if key.startswith('quantities[') and key.endswith(']'):
            try:
                pid = int(key[11:-1])  # Extract product_id from 'quantities[ID]'
                qty = int(qty_str)
                if qty > 0:
                    product = db.session.get(Product, pid)
                    if product:
                        max_qty = product.stock if product.stock > 0 else 0
                        if max_qty <= 0:
                            continue
                        qty = min(qty, max_qty)
                        cart_item = CartItem.query.filter_by(user_id=current_user.id, product_id=pid).first()
                        if cart_item:
                            cart_item.quantity = qty
                            updated = True
            except (ValueError, TypeError):
                pass

    if updated:
        db.session.commit()
        # Only flash for explicit form submissions, not autosave
        if not is_autosave:
            flash('Keranjang diperbarui.', 'success')

    # Recalculate totals for response
    cart_items_db = CartItem.query.filter_by(user_id=current_user.id).join(Product).all()
    cart_count = len(cart_items_db)
    cart_subtotal = sum(item.quantity * item.product.price for item in cart_items_db)
    cart_total = cart_subtotal  # shipping is free

    if is_autosave:
        return jsonify(ok=True, cart_count=cart_count, cart_subtotal=cart_subtotal, cart_total=cart_total)

    return redirect(url_for('main.cart'))


@bp.route('/keranjang/hapus/<int:product_id>', methods=['POST'])
@login_required
def cart_remove(product_id):
    """Remove single item from cart."""
    cart_item = CartItem.query.filter_by(user_id=current_user.id, product_id=product_id).first()

    if cart_item:
        name = cart_item.product.name if cart_item.product else 'Produk'
        db.session.delete(cart_item)
        db.session.commit()
        flash(f'{name} dihapus dari keranjang.', 'success')

    return redirect(url_for('main.cart'))