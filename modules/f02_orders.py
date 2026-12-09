"""F02 tiếp nhận và xác nhận đơn, kiểm tra đầu vào và chống gửi trùng."""
from datetime import datetime, timezone, timedelta
import secrets
import sqlite3
from flask import Blueprint, flash, redirect, render_template, request, session, url_for, abort
from auth import role_required, csrf, check_csrf
from constants import ORDER_STAFF, PENDING, CONFIRMED
from database import get_db

bp = Blueprint('f02', __name__, url_prefix='/orders')
TZ = timezone(timedelta(hours=7))

def catalog():
    db = get_db()
    customers = db.execute('SELECT customer_id,full_name,phone FROM customers ORDER BY full_name').fetchall()
    products = db.execute('SELECT product_id,product_name,size,price FROM products WHERE is_active=1 ORDER BY product_name').fetchall()
    return customers, products

@bp.get('')
@role_required(ORDER_STAFF)
def index():
    return redirect(url_for('f03.index'))

@bp.route('/new', methods=['GET', 'POST'])
@role_required(ORDER_STAFF)
def create():
    customers, products = catalog()
    errors = {}
    data = request.form.to_dict() if request.method == 'POST' else {}
    product_ids = request.form.getlist('product_id') if request.method == 'POST' else ['']
    quantities = request.form.getlist('quantity') if request.method == 'POST' else ['1']
    lines = list(zip(product_ids, quantities)) or [('', '1')]
    if request.method == 'POST':
        check_csrf()
        token = request.form.get('submission_token', '')
        if token != session.get('submission_token') or not token:
            errors['form'] = 'Biểu mẫu đã hết hiệu lực. Kiểm tra danh sách đơn trước khi nhập lại.'
        try:
            customer_id = int(data.get('customer_id', ''))
            if customer_id not in {c['customer_id'] for c in customers}:
                raise ValueError
        except ValueError:
            errors['customer_id'] = 'Chọn khách hàng có trong danh mục.'
        try:
            delivery = datetime.fromisoformat(data.get('delivery_at', ''))
            if delivery.tzinfo is not None or delivery <= datetime.now(TZ).replace(tzinfo=None):
                raise ValueError
        except ValueError:
            errors['delivery_at'] = 'Ngày giờ giao phải hợp lệ và ở tương lai (UTC+7).'
        if not product_ids or len(product_ids) != len(quantities):
            errors['form'] = 'Đơn cần ít nhất một dòng bánh có số lượng.'
        details = {}
        active = {p['product_id'] for p in products}
        for i, (pid, qty) in enumerate(lines):
            try:
                pid = int(pid)
                if pid not in active:
                    raise ValueError
            except ValueError:
                errors[f'product_{i}'] = 'Chọn bánh đang bán trong danh mục.'
            try:
                qty = int(qty)
                if qty < 1 or qty > 1000000:
                    raise ValueError
            except ValueError:
                errors[f'quantity_{i}'] = 'Số lượng phải là số nguyên từ 1 đến 1.000.000.'
            if not errors.get(f'product_{i}') and not errors.get(f'quantity_{i}'):
                details[pid] = details.get(pid, 0) + qty
        if not errors:
            db = get_db()
            try:
                with db:
                    db.execute('BEGIN IMMEDIATE')
                    existing = db.execute('SELECT order_id FROM orders WHERE submission_key=?', (token,)).fetchone()
                    if existing:
                        return redirect(url_for('f02.detail', order_id=existing[0]))
                    # Recheck catalog while holding the writer lock.
                    if any(not db.execute('SELECT 1 FROM products WHERE product_id=? AND is_active=1', (pid,)).fetchone() for pid in details):
                        raise ValueError('Bánh vừa ngừng bán. Chọn lại bánh.')
                    cur = db.execute('INSERT INTO orders(customer_id,delivery_at,status,notes,submission_key) VALUES(?,?,?,?,?)', (customer_id, delivery.strftime('%Y-%m-%d %H:%M:%S'), PENDING, data.get('notes', '').strip() or None, token))
                    order_id = cur.lastrowid
                    db.executemany('INSERT INTO order_details(order_id,product_id,quantity) VALUES(?,?,?)', [(order_id, pid, qty) for pid, qty in details.items()])
                session.pop('submission_token', None)
                flash('Đã lưu đơn chờ xác nhận.', 'success')
                return redirect(url_for('f02.detail', order_id=order_id), code=303)
            except ValueError as exc:
                errors['form'] = str(exc)
            except sqlite3.Error:
                db.rollback()
                errors['form'] = 'Không lưu được đơn. Dữ liệu chưa được ghi, thử lại sau.'
    session.setdefault('submission_token', secrets.token_hex(24))
    return render_template('f02/new.html', customers=customers, products=products, csrf=csrf(), errors=errors, data=data, lines=lines)

@bp.route('/<int:order_id>', methods=['GET', 'POST'])
@role_required(ORDER_STAFF)
def detail(order_id):
    db = get_db()
    if request.method == 'POST':
        check_csrf()
        try:
            with db:
                result = db.execute('UPDATE orders SET status=? WHERE order_id=? AND status=?', (CONFIRMED, order_id, PENDING))
                if result.rowcount != 1:
                    raise ValueError('Đơn không còn ở trạng thái Chờ xác nhận.')
            flash('Đã xác nhận đơn.', 'success')
        except ValueError as exc:
            flash(str(exc), 'danger')
        except sqlite3.Error:
            flash('Không cập nhật được đơn. Thử lại sau.', 'danger')
        return redirect(url_for('f02.detail', order_id=order_id), code=303)
    order = db.execute('SELECT o.*,c.full_name,c.phone FROM orders o JOIN customers c USING(customer_id) WHERE order_id=?', (order_id,)).fetchone()
    if not order:
        abort(404)
    lines = db.execute('SELECT p.product_name,p.size,d.quantity FROM order_details d JOIN products p USING(product_id) WHERE order_id=?', (order_id,)).fetchall()
    return render_template('f02/detail.html', order=order, lines=lines, csrf=csrf())
