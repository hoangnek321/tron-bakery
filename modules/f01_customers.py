"""F01 – Quản lý khách hàng và danh mục bánh.

Người phụ trách: B. Đáp ứng FR01–FR04, UC01, UC02.

Đường dẫn:
    /customers                      danh sách và tìm khách (theo tên hoặc số điện thoại)
    /customers/new                  thêm khách
    /customers/<id>/edit            sửa khách
    /customers/api/search?q=...     trả JSON để form tạo đơn (F02) gợi ý khách
    /products                       danh mục bánh
    /products/new                   thêm bánh
    /products/<id>/edit             sửa bánh
    /products/<id>/toggle-active    ngừng bán / bán lại (POST)

Hàm dùng chung cho F02 (A gọi khi dựng form tạo đơn, FR04):
    list_customers(), get_customer(id), list_active_products(), get_product(id)

Quyền (Bảng 2.4.1b): khách hàng chỉ ORDER_STAFF; danh mục bánh OWNER và ORDER_STAFF.

Đối chiếu ngoại lệ trong Phụ lục 2 (Chương 2 bản đã chốt):
    UC01 E1 Thông tin không hợp lệ      -> validate_customer()
    UC01 E2 Lỗi lưu dữ liệu             -> except sqlite3.Error trong _customer_form()
    UC01 E3 Không tìm thấy khách hàng   -> customers_list.html (khi có từ khóa mà không có kết quả)
    UC01 E4 Số điện thoại đã tồn tại    -> find_customer_by_phone() + UNIQUE(phone)
    UC02 E1 Thông tin không hợp lệ      -> validate_product()
    UC02 E2 Lỗi lưu dữ liệu             -> except sqlite3.Error trong _product_form()
    UC02 E3 Bánh trùng với bánh đã có   -> find_duplicate_product()
    UC02 E4 Bánh không còn kinh doanh   -> product_toggle_active()
"""
import re
import sqlite3

from flask import (Blueprint, abort, flash, jsonify, redirect, render_template,
                   request, url_for)

from auth import role_required, csrf, check_csrf
from constants import ROLE_ORDER_STAFF, ROLE_OWNER
from database import get_db

bp = Blueprint("f01", __name__)

@bp.before_request
def protect_forms():
    if request.method == 'POST':
        check_csrf()

@bp.app_context_processor
def form_tokens():
    return {'form_csrf': csrf}


CUSTOMER_ROLES = (ROLE_ORDER_STAFF,)
PRODUCT_ROLES = (ROLE_OWNER, ROLE_ORDER_STAFF)

MAX_NAME = 100
MAX_ADDRESS = 255
MAX_PRICE = 100_000_000
MSG_SAVE_ERROR = "Lỗi lưu dữ liệu. Dữ liệu chưa được lưu, vui lòng thử lại."


# ------------------------------------------------------------------ chuẩn hóa và kiểm tra dữ liệu
def normalize_phone(raw):
    """Bỏ khoảng trắng, dấu chấm, gạch; đổi +84/84 ở đầu thành 0."""
    phone = re.sub(r"[\s.\-()]", "", raw or "")
    if phone.startswith("+84"):
        phone = "0" + phone[3:]
    elif phone.startswith("84") and len(phone) == 11:
        phone = "0" + phone[2:]
    return phone


def validate_customer(form):
    data = {
        "full_name": " ".join((form.get("full_name") or "").split()),
        "phone": normalize_phone(form.get("phone")),
        "address": " ".join((form.get("address") or "").split()),
    }
    errors = {}
    if not data["full_name"]:
        errors["full_name"] = "Vui lòng nhập họ tên khách hàng."
    elif len(data["full_name"]) > MAX_NAME:
        errors["full_name"] = f"Họ tên tối đa {MAX_NAME} ký tự."
    if not data["phone"]:
        errors["phone"] = "Vui lòng nhập số điện thoại."
    elif not re.fullmatch(r"0\d{9}", data["phone"]):
        errors["phone"] = "Số điện thoại phải gồm 10 chữ số và bắt đầu bằng 0."
    if len(data["address"]) > MAX_ADDRESS:
        errors["address"] = f"Địa chỉ tối đa {MAX_ADDRESS} ký tự."
    return data, errors


def parse_price(raw):
    """Nhận '350000', '350.000', '350,000' hoặc '350 000'. Trả về int hoặc None nếu sai."""
    text = re.sub(r"[\s.,]", "", raw or "")
    if not text.isdigit():
        return None
    return int(text)


def validate_product(form):
    data = {
        "product_name": " ".join((form.get("product_name") or "").split()),
        "category": " ".join((form.get("category") or "").split()),
        "size": " ".join((form.get("size") or "").split()),
        "price_raw": (form.get("price") or "").strip(),
    }
    errors = {}
    if not data["product_name"]:
        errors["product_name"] = "Vui lòng nhập tên bánh."
    elif len(data["product_name"]) > MAX_NAME:
        errors["product_name"] = f"Tên bánh tối đa {MAX_NAME} ký tự."
    if not data["category"]:
        errors["category"] = "Vui lòng nhập hoặc chọn loại bánh."
    price = parse_price(data["price_raw"])
    if not data["price_raw"]:
        errors["price"] = "Vui lòng nhập giá tham khảo."
    elif price is None:
        errors["price"] = "Giá phải là số nguyên không âm (VND)."
    elif price > MAX_PRICE:
        errors["price"] = "Giá vượt quá mức cho phép (100.000.000 đ)."
    data["price"] = price
    return data, errors


def _product_key(name, size):
    """Khóa so trùng: không phân biệt hoa/thường (kể cả chữ có dấu) và khoảng trắng."""
    return (re.sub(r"\s+", "", name or "").casefold(), re.sub(r"\s+", "", size or "").casefold())


# ------------------------------------------------------------------ hàm truy vấn dùng chung (cho F02)
def list_customers():
    return get_db().execute(
        "SELECT customer_id, full_name, phone, address FROM customers ORDER BY full_name"
    ).fetchall()


def get_customer(customer_id):
    return get_db().execute(
        "SELECT customer_id, full_name, phone, address FROM customers WHERE customer_id = ?",
        (customer_id,),
    ).fetchone()


def find_customer_by_phone(phone, exclude_id=None):
    sql = "SELECT customer_id, full_name, phone FROM customers WHERE phone = ?"
    params = [phone]
    if exclude_id is not None:
        sql += " AND customer_id <> ?"
        params.append(exclude_id)
    return get_db().execute(sql, params).fetchone()


def search_customers(keyword):
    """Tìm theo tên (có dấu, không phân biệt hoa/thường) hoặc theo số điện thoại."""
    keyword = (keyword or "").strip()
    rows = list_customers()
    if not keyword:
        return rows
    digits = normalize_phone(keyword)
    key = keyword.casefold()
    return [r for r in rows
            if key in r["full_name"].casefold() or (digits.isdigit() and digits in r["phone"])]


def list_active_products():
    return get_db().execute(
        "SELECT product_id, product_name, category, size, price FROM products "
        "WHERE is_active = 1 ORDER BY category, product_name"
    ).fetchall()


def get_product(product_id):
    return get_db().execute(
        "SELECT product_id, product_name, category, size, price, is_active FROM products WHERE product_id = ?",
        (product_id,),
    ).fetchone()


def find_duplicate_product(name, size, exclude_id=None):
    key = _product_key(name, size)
    for row in get_db().execute("SELECT product_id, product_name, size FROM products").fetchall():
        if row["product_id"] != exclude_id and _product_key(row["product_name"], row["size"]) == key:
            return row
    return None


def list_categories():
    return [r["category"] for r in get_db().execute(
        "SELECT DISTINCT category FROM products ORDER BY category").fetchall()]


# ------------------------------------------------------------------ khách hàng (UC01)
@bp.route("/customers")
@role_required(*CUSTOMER_ROLES)
def customers():
    q = request.args.get("q", "").strip()
    rows = search_customers(q)
    return render_template("f01/customers_list.html", customers=rows, q=q)


@bp.route("/customers/new", methods=("GET", "POST"))
@role_required(*CUSTOMER_ROLES)
def customer_new():
    return _customer_form(None)


@bp.route("/customers/<int:customer_id>/edit", methods=("GET", "POST"))
@role_required(*CUSTOMER_ROLES)
def customer_edit(customer_id):
    customer = get_customer(customer_id)
    if customer is None:
        abort(404)
    return _customer_form(customer)


def _customer_form(customer):
    is_new = customer is None
    data = dict(customer) if customer else {"full_name": "", "phone": "", "address": ""}
    errors, duplicate = {}, None
    if request.method == "POST":
        data, errors = validate_customer(request.form)
        if not errors:
            duplicate = find_customer_by_phone(data["phone"], None if is_new else customer["customer_id"])
            if duplicate:
                errors["phone"] = "Số điện thoại này đã thuộc về một khách hàng đã lưu."
        if not errors:
            db = get_db()
            try:
                if is_new:
                    cur = db.execute(
                        "INSERT INTO customers (full_name, phone, address) VALUES (?, ?, ?)",
                        (data["full_name"], data["phone"], data["address"] or None),
                    )
                    new_id = cur.lastrowid
                else:
                    db.execute(
                        "UPDATE customers SET full_name = ?, phone = ?, address = ? WHERE customer_id = ?",
                        (data["full_name"], data["phone"], data["address"] or None, customer["customer_id"]),
                    )
                db.commit()
            except sqlite3.IntegrityError:
                db.rollback()
                duplicate = find_customer_by_phone(data["phone"])
                errors["phone"] = "Số điện thoại này đã thuộc về một khách hàng đã lưu."
            except sqlite3.Error:
                db.rollback()
                flash(MSG_SAVE_ERROR, "danger")
            else:
                if is_new:
                    flash(f"Đã thêm khách hàng {data['full_name']} (mã KH{new_id:04d}).", "success")
                else:
                    flash(f"Đã cập nhật thông tin khách hàng {data['full_name']}.", "success")
                return redirect(url_for("f01.customers", q=data["phone"]))
        if errors:
            flash("Thông tin chưa hợp lệ, vui lòng kiểm tra các trường được đánh dấu.", "warning")
    return render_template("f01/customer_form.html", data=data, errors=errors,
                           duplicate=duplicate, is_new=is_new, customer=customer)


@bp.route("/customers/api/search")
@role_required(*CUSTOMER_ROLES)
def customers_api_search():
    """JSON cho ô gợi ý khách ở form tạo đơn (F02). Trả tối đa 20 khách."""
    rows = search_customers(request.args.get("q", ""))[:20]
    return jsonify([dict(r) for r in rows])


# ------------------------------------------------------------------ danh mục bánh (UC02)
@bp.route("/products")
@role_required(*PRODUCT_ROLES)
def products():
    show = request.args.get("show", "active")
    sql = "SELECT * FROM products"
    if show == "active":
        sql += " WHERE is_active = 1"
    elif show == "inactive":
        sql += " WHERE is_active = 0"
    rows = get_db().execute(sql + " ORDER BY category, product_name").fetchall()
    return render_template("f01/products_list.html", products=rows, show=show)


@bp.route("/products/new", methods=("GET", "POST"))
@role_required(*PRODUCT_ROLES)
def product_new():
    return _product_form(None)


@bp.route("/products/<int:product_id>/edit", methods=("GET", "POST"))
@role_required(*PRODUCT_ROLES)
def product_edit(product_id):
    product = get_product(product_id)
    if product is None:
        abort(404)
    return _product_form(product)


def _product_form(product):
    is_new = product is None
    if product:
        data = dict(product)
        data["price_raw"] = str(product["price"])
    else:
        data = {"product_name": "", "category": "", "size": "", "price_raw": ""}
    errors, duplicate = {}, None
    if request.method == "POST":
        data, errors = validate_product(request.form)
        if not errors:
            duplicate = find_duplicate_product(data["product_name"], data["size"],
                                               None if is_new else product["product_id"])
            if duplicate:
                errors["product_name"] = "Danh mục đã có bánh cùng tên và kích thước."
        if not errors:
            db = get_db()
            try:
                if is_new:
                    db.execute(
                        "INSERT INTO products (product_name, category, size, price, is_active) VALUES (?, ?, ?, ?, 1)",
                        (data["product_name"], data["category"], data["size"] or None, data["price"]),
                    )
                else:
                    db.execute(
                        "UPDATE products SET product_name = ?, category = ?, size = ?, price = ? WHERE product_id = ?",
                        (data["product_name"], data["category"], data["size"] or None, data["price"],
                         product["product_id"]),
                    )
                db.commit()
            except sqlite3.Error:
                db.rollback()
                flash(MSG_SAVE_ERROR, "danger")
            else:
                verb = "Đã thêm" if is_new else "Đã cập nhật"
                flash(f"{verb} bánh {data['product_name']}.", "success")
                return redirect(url_for("f01.products"))
        if errors:
            flash("Thông tin chưa hợp lệ, vui lòng kiểm tra các trường được đánh dấu.", "warning")
    return render_template("f01/product_form.html", data=data, errors=errors, duplicate=duplicate,
                           is_new=is_new, product=product, categories=list_categories())


@bp.route("/products/<int:product_id>/toggle-active", methods=("POST",))
@role_required(*PRODUCT_ROLES)
def product_toggle_active(product_id):
    """Ngừng bán hoặc bán lại. Không xóa bánh để đơn cũ vẫn hiển thị đúng (UC02 E4)."""
    product = get_product(product_id)
    if product is None:
        abort(404)
    new_state = 0 if product["is_active"] else 1
    db = get_db()
    try:
        db.execute("UPDATE products SET is_active = ? WHERE product_id = ?", (new_state, product_id))
        db.commit()
    except sqlite3.Error:
        db.rollback()
        flash(MSG_SAVE_ERROR, "danger")
    else:
        if new_state:
            flash(f"Đã bán lại {product['product_name']}.", "success")
        else:
            flash(f"Đã ngừng bán {product['product_name']}. Bánh không còn hiện khi tạo đơn mới.", "success")
    return redirect(url_for("f01.products", show=request.form.get("show", "active")))


# ------------------------------------------------------------------ bộ lọc hiển thị
@bp.app_template_filter("vnd")
def format_vnd(value):
    try:
        return f"{int(value):,}".replace(",", ".") + " đ"
    except (TypeError, ValueError):
        return ""


@bp.app_template_filter("customer_code")
def customer_code(value):
    return f"KH{int(value):04d}"


@bp.app_template_filter("product_code")
def product_code(value):
    return f"B{int(value):03d}"
