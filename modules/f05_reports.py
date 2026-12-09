"""F05: filtered read-only order search and five consistent counters."""
from datetime import datetime, timedelta, timezone
from flask import Blueprint, abort, render_template, request
from auth import role_required
from constants import OWNER, ORDER_STAFF, STATUS_LABELS
from database import get_db

bp=Blueprint('f05',__name__,url_prefix='/reports')
TZ=timezone(timedelta(hours=7))

@bp.route('/')
@role_required(OWNER,ORDER_STAFF)
def index():
    args=request.args
    clauses=[]
    params=[]
    q=args.get('order_id','').strip()
    if q:
        if not q.isdecimal(): abort(400,'Mã đơn không hợp lệ.')
        clauses.append('o.order_id=?');params.append(int(q))
    start=args.get('from','').strip()
    end=args.get('to','').strip()
    try:
        if start:
            if len(start) > 19 or datetime.fromisoformat(start).tzinfo is not None:
                raise ValueError
            clauses.append('o.delivery_at >= ?');params.append(datetime.fromisoformat(start).strftime('%Y-%m-%d %H:%M:%S'))
        if end:
            if len(end) > 19 or datetime.fromisoformat(end).tzinfo is not None:
                raise ValueError
            clauses.append('o.delivery_at <= ?');params.append(datetime.fromisoformat(end).strftime('%Y-%m-%d %H:%M:%S'))
        if start and end and start>end: raise ValueError
    except ValueError:
        abort(400,'Khoảng thời gian không hợp lệ.')
    status=args.get('status','').strip()
    if status:
        if status not in STATUS_LABELS: abort(400,'Trạng thái không hợp lệ.')
        clauses.append('o.status=?');params.append(status)
    where=' WHERE '+' AND '.join(clauses) if clauses else ''
    db=get_db()
    base=' FROM orders o JOIN customers c ON c.customer_id=o.customer_id'+where
    rows=db.execute('SELECT o.order_id,o.delivery_at,o.status,o.notes,c.full_name,c.phone'+base+' ORDER BY o.delivery_at DESC,o.order_id DESC',params).fetchall()
    now=datetime.now(TZ).replace(tzinfo=None)
    horizon=now+timedelta(hours=24)
    stats={'total':len(rows),'pending':0,'due_soon':0,'completed':0,'delivered':0}
    for row in rows:
        s=row['status']
        stats['pending']+=s=='PENDING'
        stats['completed']+=s=='COMPLETED'
        stats['delivered']+=s=='DELIVERED'
        stats['due_soon']+=s in ('CONFIRMED','IN_PROGRESS','COMPLETED') and now<=datetime.fromisoformat(row['delivery_at'])<=horizon
    return render_template('f05/index.html',orders=rows,stats=stats,status_labels=STATUS_LABELS,filters=args)

@bp.route('/<int:order_id>')
@role_required(OWNER,ORDER_STAFF)
def detail(order_id):
    db=get_db()
    order=db.execute('SELECT o.*,c.full_name,c.phone,c.address FROM orders o JOIN customers c USING(customer_id) WHERE order_id=?',(order_id,)).fetchone()
    if not order:abort(404)
    lines=db.execute('SELECT p.product_name,p.size,d.quantity FROM order_details d JOIN products p USING(product_id) WHERE d.order_id=?',(order_id,)).fetchall()
    return render_template('f05/detail.html',order=order,lines=lines)
