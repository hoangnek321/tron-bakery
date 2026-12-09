import hmac
import secrets
import sqlite3

from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for

from constants import EDITABLE_STATUSES, ORDER_STAFF, STATUS_LABELS
from auth import csrf as confirmation_csrf
from database import get_db
from modules.f03_service import OrderError, cancel_order, edit_order, get_history, get_order, revision


f03_bp = Blueprint("f03", __name__, url_prefix="/order-management")


@f03_bp.before_request
def require_order_staff():
    user_id = session.get("user_id")
    if user_id is None:
        return redirect("/login")
    actor = get_db().execute("SELECT role FROM users WHERE user_id = ? AND is_active = 1 AND must_change_password = 0", (user_id,)).fetchone()
    if actor is None or actor["role"] != ORDER_STAFF:
        abort(403)
    if request.method == "POST":
        token = session.get("f03_csrf")
        if not token or not hmac.compare_digest(token, request.form.get("csrf", "")):
            abort(400, "Biểu mẫu đã hết hiệu lực. Vui lòng tải lại trang.")


@f03_bp.get("")
def index():
    orders = get_db().execute("""
        SELECT order_id, full_name, delivery_at, status
        FROM orders JOIN customers USING (customer_id)
        ORDER BY order_id DESC
    """).fetchall()
    return render_template("f03/orders.html", orders=orders, labels=STATUS_LABELS, confirmation_csrf=confirmation_csrf())


@f03_bp.route("/<int:order_id>", methods=["GET", "POST"])
def detail(order_id):
    db = get_db()
    try:
        order = get_order(db, order_id)
    except LookupError:
        abort(404)

    if request.method == "POST":
        return _apply_update(db, order)

    return _render_detail(db, order)

def _render_detail(db, order, preserve_input=False, field_errors=None):
    order_id = order["order_id"]
    csrf = session.setdefault("f03_csrf", secrets.token_hex(32))
    return render_template(
        "f03/detail.html",
        order=order,
        history=get_history(db, order_id),
        products=db.execute("SELECT * FROM products ORDER BY product_name, size").fetchall(),
        editable=order["status"] in EDITABLE_STATUSES,
        labels=STATUS_LABELS,
        csrf=csrf,
        confirmation_csrf=confirmation_csrf(),
        revision=revision(order),
        preserve_input=preserve_input,
        field_errors=field_errors or {},
    )


def _apply_update(db, order):
    user_id = session["user_id"]
    order_id = order["order_id"]
    expected = request.form.get("revision", "")
    action = request.form.get("action")
    try:
        if action == "cancel":
            cancel_order(db, order_id, user_id, expected)
            flash("Đã hủy đơn và lưu lịch sử.", "success")
        elif action == "edit":
            changes = {}
            for row in order["details"]:
                detail_id = row["detail_id"]
                try:
                    product_id = int(request.form.get(f"product_{detail_id}", ""))
                    quantity = int(request.form.get(f"quantity_{detail_id}", ""))
                except ValueError:
                    raise OrderError("Vui lòng chọn bánh và nhập số lượng nguyên dương.") from None
                changes[detail_id] = product_id, quantity
            updated = edit_order(
                db, order_id, user_id, expected,
                request.form.get("delivery_at"), request.form.get("notes", ""), changes,
            )
            if updated is None:
                flash("Đơn chưa có thay đổi.", "info")
            elif updated["status"] != order["status"]:
                flash("Đã lưu. Đơn chuyển về Chờ xác nhận.", "success")
            else:
                flash("Đã lưu thay đổi và lịch sử.", "success")
        else:
            abort(400)
    except OrderError as exc:
        message = str(exc)
        flash(message, "danger")
        latest = get_order(db, order_id)
        conflict = "đã thay đổi" in message
        key = 'delivery_at' if 'Ngày giờ' in message else 'lines'
        return _render_detail(db, latest, preserve_input=not conflict, field_errors={key: message})
    except LookupError:
        abort(404)
    except sqlite3.Error:
        flash("Lưu thất bại. Vui lòng thử lại.", "danger")
        return _render_detail(db, get_order(db, order_id), preserve_input=True)
    return redirect(url_for("f03.detail", order_id=order_id), code=303)
