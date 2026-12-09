
from datetime import date, timedelta
import calendar
import sqlite3
from secrets import token_hex, compare_digest

from flask import (
    Blueprint, g, request, render_template,
    redirect, url_for, flash, abort, session
)

from database import get_db
from auth import role_required

from constants import (
    ROLE_BAKER,
    ROLE_DELIVERY_STAFF,
    STATUS_CONFIRMED,
    STATUS_IN_PROGRESS,
    STATUS_COMPLETED,
    STATUS_DELIVERED,
    STATUS_LABELS,
)

bp = Blueprint("f04", __name__, url_prefix="/schedule")


# ==================================================
# 1. XỬ LÝ NGÀY VÀ CHẾ ĐỘ XEM
# ==================================================

def get_selected_date(raw=None):
    value = raw or date.today().isoformat()

    try:
        return date.fromisoformat(value)
    except ValueError:
        abort(400, "Ngày giao không hợp lệ.")


def get_view(raw=None):
    view = raw or "week"

    if view not in ("day", "week", "month"):
        abort(400, "Chế độ xem không hợp lệ.")

    return view


def get_date_range(selected_date, view):

    if view == "day":
        start_date = selected_date
        end_date = selected_date

    elif view == "week":
        start_date = selected_date - timedelta(
            days=selected_date.weekday()
        )
        end_date = start_date + timedelta(days=6)

    else:
        start_date = selected_date.replace(day=1)

        last_day = calendar.monthrange(
            selected_date.year,
            selected_date.month
        )[1]

        end_date = selected_date.replace(day=last_day)

    return start_date, end_date


def shift_month(selected_date, amount):

    month_index = (
        selected_date.year * 12
        + selected_date.month - 1
        + amount
    )

    year, month = divmod(month_index, 12)
    month += 1

    last_day = calendar.monthrange(year, month)[1]

    return date(
        year,
        month,
        min(selected_date.day, last_day)
    )


def get_navigation_dates(selected_date, view):

    if view == "day":
        previous = selected_date - timedelta(days=1)
        following = selected_date + timedelta(days=1)

    elif view == "week":
        previous = selected_date - timedelta(days=7)
        following = selected_date + timedelta(days=7)

    else:
        previous = shift_month(selected_date, -1)
        following = shift_month(selected_date, 1)

    return previous.isoformat(), following.isoformat()


# ==================================================
# 2. TRUY XUẤT LỊCH LÀM BÁNH VÀ LỊCH GIAO BÁNH
# ==================================================

def get_schedule(start_date, end_date, role):

    db = get_db()

    if role == ROLE_BAKER:

        sql = """
            SELECT
                o.order_id,
                o.delivery_at,
                o.status,
                o.notes,
                p.product_id,
                p.product_name,
                p.category,
                p.size,
                d.quantity

            FROM orders o

            JOIN order_details d
                ON o.order_id = d.order_id

            JOIN products p
                ON d.product_id = p.product_id

            WHERE DATE(o.delivery_at) BETWEEN ? AND ?
              AND o.status IN (?, ?)

            ORDER BY
                o.delivery_at,
                o.order_id,
                d.detail_id
        """

        params = (
            start_date.isoformat(),
            end_date.isoformat(),
            STATUS_CONFIRMED,
            STATUS_IN_PROGRESS
        )

    elif role == ROLE_DELIVERY_STAFF:

        sql = """
            SELECT
                o.order_id,
                o.delivery_at,
                o.status,
                o.notes,
                c.full_name,
                c.phone,
                c.address,
                p.product_id,
                p.product_name,
                p.category,
                p.size,
                d.quantity

            FROM orders o

            JOIN customers c
                ON o.customer_id = c.customer_id

            JOIN order_details d
                ON o.order_id = d.order_id

            JOIN products p
                ON d.product_id = p.product_id

            WHERE DATE(o.delivery_at) BETWEEN ? AND ?
              AND o.status = ?

            ORDER BY
                o.delivery_at,
                o.order_id,
                d.detail_id
        """

        params = (
            start_date.isoformat(),
            end_date.isoformat(),
            STATUS_COMPLETED
        )

    else:
        abort(403)

    return db.execute(sql, params).fetchall()


# ==================================================
# 3. GỘP CÁC DÒNG BÁNH THÀNH TỪNG ĐƠN
# ==================================================

def group_orders(rows):

    orders = {}

    for row in rows:

        item = dict(row)
        order_id = item["order_id"]

        if order_id not in orders:

            orders[order_id] = {
                "order_id": order_id,
                "delivery_at": item["delivery_at"],
                "delivery_date": item["delivery_at"][:10],
                "delivery_time": item["delivery_at"][11:16],
                "status": item["status"],
                "notes": item["notes"],
                "full_name": item.get("full_name"),
                "phone": item.get("phone"),
                "address": item.get("address"),
                "items": [],
                "total_quantity": 0
            }

        orders[order_id]["items"].append({
            "product_id": item["product_id"],
            "product_name": item["product_name"],
            "category": item["category"],
            "size": item["size"],
            "quantity": item["quantity"]
        })

        orders[order_id]["total_quantity"] += (
            item["quantity"]
        )

    return list(orders.values())


# ==================================================
# 4. TỔNG HỢP SỐ LƯỢNG BÁNH
# ==================================================

def get_summary(rows):

    summary = {}

    for row in rows:

        product_id = row["product_id"]

        if product_id not in summary:

            summary[product_id] = {
                "product_name": row["product_name"],
                "category": row["category"],
                "size": row["size"],
                "quantity": 0
            }

        summary[product_id]["quantity"] += row["quantity"]

    return list(summary.values())


# ==================================================
# 5. TẠO DỮ LIỆU CHO LƯỚI LỊCH
# ==================================================

def build_calendar(start_date, end_date, orders,
                   selected_date, view):

    daily_data = {}

    for order in orders:

        day = order["delivery_date"]

        if day not in daily_data:

            daily_data[day] = {
                "order_count": 0,
                "quantity": 0
            }

        daily_data[day]["order_count"] += 1

        daily_data[day]["quantity"] += (
            order["total_quantity"]
        )

    if view == "month":

        calendar_start = start_date - timedelta(
            days=start_date.weekday()
        )

        calendar_end = end_date + timedelta(
            days=6 - end_date.weekday()
        )

    else:

        calendar_start = start_date
        calendar_end = end_date

    days = []
    current = calendar_start

    while current <= calendar_end:

        day_key = current.isoformat()

        info = daily_data.get(day_key, {
            "order_count": 0,
            "quantity": 0
        })

        days.append({
            "date": day_key,
            "day_number": current.day,
            "display_date": current.strftime("%d/%m"),
            "order_count": info["order_count"],
            "quantity": info["quantity"],
            "is_today": current == date.today(),
            "is_selected": current == selected_date,
            "in_period": start_date <= current <= end_date
        })

        current += timedelta(days=1)

    return days


# ==================================================
# 6. HIỂN THỊ TRANG LỊCH
# ==================================================

@bp.route("", methods=["GET"])
@role_required(ROLE_BAKER, ROLE_DELIVERY_STAFF)
def schedule():

    anchor_date = get_selected_date(
        request.args.get("date")
    )

    view = get_view(
        request.args.get("view")
    )

    start_date, end_date = get_date_range(
        anchor_date, view
    )

    selected_date = get_selected_date(
        request.args.get("selected") or
        anchor_date.isoformat()
    )

    if not start_date <= selected_date <= end_date:
        selected_date = anchor_date

    previous_date, next_date = get_navigation_dates(
        anchor_date, view
    )

    role = g.user["role"]

    rows = get_schedule(
        start_date,
        end_date,
        role
    )

    all_orders = group_orders(rows)

    period_summary = get_summary(rows)

    period_quantity = sum(
        item["quantity"] for item in period_summary
    )

    # Chỉ lấy các đơn thuộc ngày đang được chọn
    selected_orders = [
        order for order in all_orders
        if order["delivery_date"] ==
        selected_date.isoformat()
    ]

    selected_rows = [
        row for row in rows
        if row["delivery_at"][:10] ==
        selected_date.isoformat()
    ]

    selected_summary = get_summary(selected_rows)

    selected_quantity = sum(
        item["quantity"] for item in selected_summary
    )

    calendar_days = build_calendar(
        start_date,
        end_date,
        all_orders,
        selected_date,
        view
    )

    if "f04_csrf_token" not in session:
        session["f04_csrf_token"] = token_hex(32)

    template = (
        "f04/production.html"
        if role == ROLE_BAKER
        else "f04/delivery.html"
    )

    return render_template(
        template,

        view=view,

        anchor_date=anchor_date.isoformat(),

        selected_date=selected_date.isoformat(),

        selected_date_label=selected_date.strftime(
            "%d/%m/%Y"
        ),

        today=date.today().isoformat(),

        start_date=start_date.isoformat(),
        end_date=end_date.isoformat(),

        start_label=start_date.strftime("%d/%m/%Y"),
        end_label=end_date.strftime("%d/%m/%Y"),

        month_label=anchor_date.strftime("%m/%Y"),

        previous_date=previous_date,
        next_date=next_date,

        calendar_days=calendar_days,

        all_orders=all_orders,
        orders=selected_orders,

        period_summary=period_summary,
        summary=selected_summary,

        period_quantity=period_quantity,
        total_quantity=selected_quantity,

        status_labels=STATUS_LABELS,

        csrf_token=session["f04_csrf_token"]
    )


# ==================================================
# 7. CẬP NHẬT TRẠNG THÁI ĐƠN
# ==================================================

@bp.route("/<int:order_id>/status", methods=["POST"])
@role_required(ROLE_BAKER, ROLE_DELIVERY_STAFF)
def update_status(order_id):

    token = request.form.get("csrf_token", "")

    expected_token = session.get("f04_csrf_token", "")

    if (
        not expected_token
        or not compare_digest(token, expected_token)
    ):
        abort(400, "Yêu cầu cập nhật không hợp lệ.")

    role = g.user["role"]

    new_status = request.form.get("status")

    view = get_view(
        request.form.get("view")
    )

    anchor_date = get_selected_date(
        request.form.get("date")
    )

    selected_date = get_selected_date(
        request.form.get("selected") or
        anchor_date.isoformat()
    )

    transitions = {
        (ROLE_BAKER, STATUS_IN_PROGRESS):
            STATUS_CONFIRMED,

        (ROLE_BAKER, STATUS_COMPLETED):
            STATUS_IN_PROGRESS,

        (ROLE_DELIVERY_STAFF, STATUS_DELIVERED):
            STATUS_COMPLETED
    }

    old_status = transitions.get(
        (role, new_status)
    )

    if old_status is None:
        abort(403)

    db = get_db()

    try:

        cursor = db.execute(
            """
            UPDATE orders
            SET status = ?
            WHERE order_id = ?
              AND status = ?
            """,
            (
                new_status,
                order_id,
                old_status
            )
        )

        if cursor.rowcount != 1:

            db.rollback()

            flash(
                "Không thể cập nhật. Đơn không tồn tại "
                "hoặc trạng thái đơn đã thay đổi.",
                "warning"
            )

        else:

            db.commit()

            flash(
                "Cập nhật trạng thái thành công.",
                "success"
            )

    except sqlite3.Error:

        db.rollback()

        flash(
            "Lỗi lưu dữ liệu. "
            "Trạng thái đơn chưa được cập nhật.",
            "danger"
        )

    return redirect(
        url_for(
            "f04.schedule",
            view=view,
            date=anchor_date.isoformat(),
            selected=selected_date.isoformat()
        )
    )
