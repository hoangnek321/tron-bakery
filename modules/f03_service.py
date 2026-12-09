from datetime import datetime
import hashlib
import json
import re

from constants import CANCELLED, DATETIME_FORMAT, EDITABLE_STATUSES, ORDER_STAFF, PENDING


class OrderError(ValueError):
    """A user-visible error when an F03 operation cannot be completed."""


def get_order(db, order_id):
    order = db.execute("""
        SELECT orders.*, customers.full_name AS customer_name
        FROM orders JOIN customers USING (customer_id)
        WHERE order_id = ?
    """, (order_id,)).fetchone()
    if order is None:
        raise LookupError(order_id)
    details = db.execute("""
        SELECT detail_id, product_id, product_name, size, quantity
        FROM order_details JOIN products USING (product_id)
        WHERE order_id = ? ORDER BY detail_id
    """, (order_id,))
    return dict(order, details=[dict(row) for row in details])


def get_history(db, order_id):
    rows = db.execute("""
        SELECT order_history.*, users.full_name AS actor_name
        FROM order_history JOIN users USING (user_id)
        WHERE order_id = ? ORDER BY changed_at DESC, history_id DESC
    """, (order_id,))
    return [
        dict(row, before=json.loads(row["old_value"]), after=json.loads(row["new_value"]))
        for row in rows
    ]


def _snapshot(order):
    return {key: order[key] for key in ("status", "delivery_at", "notes", "details")}


def revision(order):
    snapshot = json.dumps(_snapshot(order), sort_keys=True).encode()
    return hashlib.sha256(snapshot).hexdigest()


def _check_access(db, order, user_id, expected_revision):
    actor = db.execute("SELECT role FROM users WHERE user_id = ? AND is_active = 1 AND must_change_password = 0", (user_id,)).fetchone()
    if actor is None or actor["role"] != ORDER_STAFF:
        raise OrderError("Tài khoản không có quyền sửa hoặc hủy đơn.")
    if expected_revision != revision(order):
        raise OrderError("Đơn đã thay đổi. Vui lòng kiểm tra thông tin mới nhất.")
    if order["status"] not in EDITABLE_STATUSES:
        raise OrderError("Chỉ sửa hoặc hủy đơn đang chờ xác nhận hoặc đã xác nhận.")


def _write_history(db, before, user_id, action):
    order_id = before["order_id"]
    after = get_order(db, order_id)
    db.execute("""
        INSERT INTO order_history (order_id, user_id, old_value, new_value, action)
        VALUES (?, ?, ?, ?, ?)
    """, (
        order_id, user_id,
        json.dumps(_snapshot(before), ensure_ascii=False),
        json.dumps(_snapshot(after), ensure_ascii=False),
        action,
    ))
    return after


def edit_order(db, order_id, user_id, expected_revision, delivery_at, notes, changes):
    """Update existing lines. changes maps detail_id to (product_id, quantity)."""
    try:
        if not delivery_at or not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}(:[0-9]{2})?",
            delivery_at,
        ):
            raise ValueError
        delivery_at = datetime.fromisoformat(delivery_at).strftime(DATETIME_FORMAT)
    except (TypeError, ValueError):
        raise OrderError("Ngày giờ giao không hợp lệ.") from None

    with db:
        # Serialize read/check/write with other SQLite writers.
        db.execute("BEGIN IMMEDIATE")
        before = get_order(db, order_id)
        _check_access(db, before, user_id, expected_revision)
        current = {
            row["detail_id"]: (row["product_id"], row["quantity"])
            for row in before["details"]
        }
        if not current or changes.keys() != current.keys():
            raise OrderError("Đơn phải có ít nhất một dòng bánh hợp lệ.")
        active_product_ids = {
            row[0] for row in db.execute("SELECT product_id FROM products WHERE is_active = 1")
        }
        for detail_id, (product_id, quantity) in changes.items():
            if product_id != current[detail_id][0] and product_id not in active_product_ids:
                raise OrderError("Vui lòng chọn bánh đang bán.")
            if type(quantity) is not int or not 1 <= quantity <= 2**63 - 1:
                raise OrderError("Số lượng phải là số nguyên dương hợp lệ.")

        notes = notes.strip() or None
        important = delivery_at != before["delivery_at"] or changes != current
        if not important and notes == (before["notes"] or None):
            return None

        status = PENDING if important else before["status"]
        db.execute("""
            UPDATE orders SET delivery_at = ?, notes = ?, status = ? WHERE order_id = ?
        """, (delivery_at, notes, status, order_id))
        db.executemany("""
            UPDATE order_details SET product_id = ?, quantity = ?
            WHERE detail_id = ? AND order_id = ?
        """, [
            (product_id, quantity, detail_id, order_id)
            for detail_id, (product_id, quantity) in changes.items()
            if changes[detail_id] != current[detail_id]
        ])
        return _write_history(db, before, user_id, "EDIT")


def cancel_order(db, order_id, user_id, expected_revision):
    with db:
        db.execute("BEGIN IMMEDIATE")
        before = get_order(db, order_id)
        _check_access(db, before, user_id, expected_revision)
        db.execute("UPDATE orders SET status = ? WHERE order_id = ?", (CANCELLED, order_id))
        return _write_history(db, before, user_id, "CANCEL")
