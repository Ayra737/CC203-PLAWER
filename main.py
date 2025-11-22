from flask import Flask, render_template, request, redirect, session, url_for, flash, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import func
from datetime import datetime
import os
import secrets

app = Flask(__name__, static_folder='.', static_url_path='/static')
app.secret_key = "flora_bliss_flower_shop_secret"

basedir = os.path.abspath(os.path.dirname(__file__))
instance_folder = os.path.join(basedir, 'instance')
os.makedirs(instance_folder, exist_ok=True)

db_path = os.path.join(instance_folder, 'flora_bliss_flower_shop.db')
app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{db_path}"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(150), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    is_admin = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    product_code = db.Column(db.String(50), unique=True, nullable=False)
    name = db.Column(db.String(150), nullable=False)
    category = db.Column(db.String(100), nullable=False)
    price = db.Column(db.Float, nullable=False)
    stock_quantity = db.Column(db.Integer, default=0, nullable=False)
    description = db.Column(db.Text, nullable=True)
    status = db.Column(db.String(50), default="Available", nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    orders = db.relationship('Order', backref='product', lazy=True, cascade='all, delete-orphan')

    def ordered_quantity(self):
        return sum(order.quantity for order in self.orders if order.status == 'Confirmed')

    def remaining_stock(self):
        return self.stock_quantity - self.ordered_quantity()


class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    customer_name = db.Column(db.String(150), nullable=False)
    email = db.Column(db.String(255), nullable=False)
    phone = db.Column(db.String(30), nullable=False)
    quantity = db.Column(db.Integer, default=1, nullable=False)
    total_price = db.Column(db.Float, nullable=False)
    order_reference = db.Column(db.String(50), unique=True, nullable=False)
    delivery_date = db.Column(db.DateTime, nullable=True)
    status = db.Column(db.String(50), default="Confirmed", nullable=False)
    special_requests = db.Column(db.Text, nullable=True)
    ordered_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)


def safe_int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def safe_float(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


@app.route('/')
def index():
    if 'username' in session:
        return redirect(url_for('dashboard'))
    return render_template('Homepage.html')


@app.route('/loginpage')
def loginpage():
    return render_template('Loginpage.html')


@app.route('/about')
def aboutpage():
    return render_template('Aboutpage.html')


@app.route('/registerpage')
def registerpage():
    return render_template('Register.html')


@app.route('/dashboard')
def dashboard():
    if 'username' not in session:
        return redirect(url_for('index'))

    current_user = User.query.filter_by(username=session['username']).first()
    if not current_user:
        flash('User not found. Please log in again.', 'error')
        return redirect(url_for('loginpage'))

    total_products = Product.query.count()
    total_orders = Order.query.count()
    confirmed_orders = Order.query.filter_by(status='Confirmed').count()
    total_revenue = db.session.query(func.sum(Order.total_price)).filter(Order.status == 'Confirmed').scalar() or 0
    avg_product_price = db.session.query(func.avg(Product.price)).scalar() or 0
    total_stock = db.session.query(func.sum(Product.stock_quantity)).scalar() or 0

    recent_products = Product.query.order_by(Product.created_at.desc()).limit(10).all()
    recent_orders = Order.query.order_by(Order.ordered_at.desc()).limit(10).all()

    return render_template(
        'Dashboard.html',
        username=current_user.username,
        is_admin=current_user.is_admin,
        total_products=total_products,
        total_orders=total_orders,
        confirmed_orders=confirmed_orders,
        total_revenue=total_revenue,
        avg_product_price=avg_product_price,
        total_stock=total_stock,
        recent_products=recent_products,
        recent_orders=recent_orders
    )


@app.route('/login', methods=['POST'])
def login():
    try:
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()

        if not username or not password:
            flash('Username and password are required.', 'error')
            return redirect(url_for('loginpage'))

        user = User.query.filter_by(username=username).first()

        if user and user.check_password(password):
            session['username'] = username
            flash('Welcome back! Flora Bliss Flower Shop is ready.', 'success')
            return redirect(url_for('dashboard'))

        flash('Invalid username or password. Please try again.', 'error')
        return redirect(url_for('loginpage'))
    except Exception as exc:
        flash('An error occurred during login. Please try again.', 'error')
        print(f"Login error: {exc}")
        return redirect(url_for('loginpage'))


@app.route('/register', methods=['POST'])
def register():
    try:
        username = request.form.get('new_username', '').strip()
        password = request.form.get('new_password', '').strip()

        if not username or not password:
            flash('Username and password are required.', 'error')
            return redirect(url_for('registerpage'))

        user = User.query.filter_by(username=username).first()
        if user:
            flash('Username already exists. Please choose a different username.', 'error')
            return redirect(url_for('registerpage'))

        is_first_user = User.query.first() is None
        new_user = User(username=username, is_admin=is_first_user)
        new_user.set_password(password)
        db.session.add(new_user)
        db.session.commit()

        session['username'] = username
        flash('Account created successfully! Welcome to Flora Bliss Flower Shop.', 'success')
        return redirect(url_for('dashboard'))
    except Exception as exc:
        db.session.rollback()
        flash('An error occurred during registration. Please try again.', 'error')
        print(f"Registration error: {exc}")
        return redirect(url_for('registerpage'))


@app.route('/logout')
def logout():
    session.pop('username', None)
    flash('You have been logged out.', 'info')
    return redirect(url_for('index'))


@app.route('/product/create', methods=['POST'])
def create_product():
    if 'username' not in session:
        return redirect(url_for('index'))

    try:
        product_code = request.form.get('product_code', '').strip()
        name = request.form.get('name', '').strip()
        category = request.form.get('category', '').strip()
        price = safe_float(request.form.get('price', 0))
        stock_quantity = safe_int(request.form.get('stock_quantity', 0), 0)
        description = request.form.get('description', '').strip()
        status = request.form.get('status', 'Available').strip() or 'Available'

        if not product_code or not name or not category:
            flash('Product code, name, and category are required.', 'error')
            return redirect(url_for('dashboard'))

        if price <= 0:
            flash('Price must be greater than 0.', 'error')
            return redirect(url_for('dashboard'))

        existing = Product.query.filter_by(product_code=product_code).first()
        if existing:
            flash('A product with this product code already exists.', 'error')
            return redirect(url_for('dashboard'))

        new_product = Product(
            product_code=product_code,
            name=name,
            category=category,
            price=price,
            stock_quantity=stock_quantity,
            description=description if description else None,
            status=status
        )
        db.session.add(new_product)
        db.session.commit()
        flash('Product added successfully!', 'success')
    except Exception as exc:
        db.session.rollback()
        flash('An error occurred while saving the product record.', 'error')
        print(f"Product creation error: {exc}")
    return redirect(url_for('dashboard'))


@app.route('/product/<int:product_id>/edit', methods=['POST'])
def edit_product(product_id):
    if 'username' not in session:
        return redirect(url_for('index'))

    try:
        product = Product.query.get_or_404(product_id)

        product_code = request.form.get('product_code', '').strip()
        name = request.form.get('name', '').strip()
        category = request.form.get('category', '').strip()
        price = request.form.get('price', '').strip()
        stock_quantity = request.form.get('stock_quantity', '').strip()
        description = request.form.get('description', '').strip()
        status = request.form.get('status', '').strip()

        if product_code and product_code != product.product_code:
            existing = Product.query.filter_by(product_code=product_code).first()
            if existing:
                flash('Another product already uses this product code.', 'error')
                return redirect(url_for('dashboard'))
            product.product_code = product_code
        if name:
            product.name = name
        if category:
            product.category = category
        if price:
            product.price = safe_float(price, product.price)
        if stock_quantity:
            product.stock_quantity = safe_int(stock_quantity, product.stock_quantity)
        if description is not None:
            product.description = description if description else None
        if status:
            product.status = status

        db.session.commit()
        flash('Product updated successfully!', 'success')
    except Exception as exc:
        db.session.rollback()
        flash('An error occurred while updating the product.', 'error')
        print(f"Product update error: {exc}")
    return redirect(url_for('dashboard'))


@app.route('/product/<int:product_id>/delete', methods=['POST'])
def delete_product(product_id):
    if 'username' not in session:
        return redirect(url_for('index'))

    try:
        product = Product.query.get_or_404(product_id)
        db.session.delete(product)
        db.session.commit()
        flash('Product removed successfully.', 'info')
    except Exception as exc:
        db.session.rollback()
        flash('An error occurred while deleting the product.', 'error')
        print(f"Product deletion error: {exc}")
    return redirect(url_for('dashboard'))


@app.route('/order/create', methods=['POST'])
def create_order():
    if 'username' not in session:
        return redirect(url_for('index'))

    try:
        product_id = safe_int(request.form.get('product_id'))
        customer_name = request.form.get('customer_name', '').strip()
        email = request.form.get('email', '').strip()
        phone = request.form.get('phone', '').strip()
        quantity = safe_int(request.form.get('quantity', 1), 1)
        delivery_date_str = request.form.get('delivery_date', '').strip()
        special_requests = request.form.get('special_requests', '').strip()

        if not product_id or not customer_name or not email or not phone:
            flash('Product, customer name, email, and phone are required.', 'error')
            return redirect(url_for('dashboard'))

        product = Product.query.get_or_404(product_id)

        if quantity <= 0:
            flash('Quantity must be at least 1.', 'error')
            return redirect(url_for('dashboard'))

        if product.remaining_stock() < quantity:
            flash(f'Not enough stock available. Only {product.remaining_stock()} items remaining.', 'error')
            return redirect(url_for('dashboard'))

        order_reference = f"ORD{secrets.token_hex(4).upper()}"
        while Order.query.filter_by(order_reference=order_reference).first():
            order_reference = f"ORD{secrets.token_hex(4).upper()}"

        total_price = product.price * quantity

        delivery_date = None
        if delivery_date_str:
            try:
                delivery_date = datetime.strptime(delivery_date_str, '%Y-%m-%dT%H:%M')
            except ValueError:
                pass

        order = Order(
            product_id=product.id,
            customer_name=customer_name,
            email=email,
            phone=phone,
            quantity=quantity,
            total_price=total_price,
            order_reference=order_reference,
            delivery_date=delivery_date,
            status='Confirmed',
            special_requests=special_requests if special_requests else None
        )
        db.session.add(order)
        db.session.commit()
        flash(f'Order confirmed! Reference: {order_reference}', 'success')
    except Exception as exc:
        db.session.rollback()
        flash('An error occurred while creating the order.', 'error')
        print(f"Order creation error: {exc}")
    return redirect(url_for('dashboard'))


@app.route('/order/<int:order_id>/delete', methods=['POST'])
def delete_order(order_id):
    if 'username' not in session:
        return redirect(url_for('index'))

    try:
        order = Order.query.get_or_404(order_id)
        db.session.delete(order)
        db.session.commit()
        flash('Order cancelled successfully.', 'info')
    except Exception as exc:
        db.session.rollback()
        flash('Unable to cancel order at this time.', 'error')
        print(f"Order deletion error: {exc}")
    return redirect(url_for('dashboard'))


@app.route('/reports')
def reports():
    if 'username' not in session:
        return redirect(url_for('index'))

    try:
        products = Product.query.order_by(Product.created_at.desc()).all()
        orders = Order.query.order_by(Order.ordered_at.desc()).all()

        category_summary = db.session.query(
            Product.category.label('category'),
            func.count(Product.id).label('product_count'),
            func.sum(Order.quantity).label('ordered_quantity'),
            func.coalesce(func.sum(Order.total_price), 0).label('revenue')
        ).outerjoin(Order, (Order.product_id == Product.id) & (Order.status == 'Confirmed')).group_by(
            Product.category).order_by(Product.category.asc()).all()

        total_revenue = db.session.query(func.sum(Order.total_price)).filter(Order.status == 'Confirmed').scalar() or 0
        total_orders = Order.query.filter_by(status='Confirmed').count()

        return render_template(
            'Reports.html',
            products=products,
            orders=orders,
            category_summary=category_summary,
            total_revenue=total_revenue,
            total_orders=total_orders
        )
    except Exception as exc:
        flash('An error occurred while loading the reports.', 'error')
        print(f"Reports error: {exc}")
        return redirect(url_for('dashboard'))


@app.route('/change_password', methods=['POST'])
def change_password():
    if 'username' not in session:
        return redirect(url_for('index'))

    current_user = User.query.filter_by(username=session['username']).first()
    current_password = request.form.get('current_password', '')
    new_password = request.form.get('new_password', '')

    if not current_user or not current_user.check_password(current_password):
        flash('Incorrect current password.', 'error')
        return redirect(url_for('dashboard'))

    if not new_password:
        flash('New password cannot be empty.', 'error')
        return redirect(url_for('dashboard'))

    current_user.set_password(new_password)
    db.session.commit()
    flash('Password updated successfully.', 'success')
    return redirect(url_for('dashboard'))


@app.route('/api/products')
def api_products():
    if 'username' not in session:
        return jsonify([])

    products = Product.query.order_by(Product.created_at.desc()).all()
    return jsonify([
        {
            'id': product.id,
            'product_code': product.product_code,
            'name': product.name,
            'category': product.category,
            'price': product.price,
            'stock_quantity': product.stock_quantity,
            'remaining_stock': product.remaining_stock()
        }
        for product in products
    ])


@app.route('/api/orders')
def api_orders():
    if 'username' not in session:
        return jsonify([])

    orders = Order.query.order_by(Order.ordered_at.desc()).all()
    return jsonify([
        {
            'id': order.id,
            'product': order.product.name,
            'customer_name': order.customer_name,
            'total_price': order.total_price,
            'ordered_at': order.ordered_at.isoformat(),
            'order_reference': order.order_reference,
            'status': order.status
        }
        for order in orders
    ])


def init_db():
    with app.app_context():
        try:
            db.create_all()
            if os.path.exists(db_path):
                file_size = os.path.getsize(db_path)
                print("Database initialized successfully!")
                print(f"Location: {db_path}")
                print(f"Size: {file_size} bytes")
                print("Tables: User, Product, Order")
            else:
                print(f"Warning: Database file not found at {db_path}")
        except Exception as exc:
            print(f"Error initializing database: {exc}")


if __name__ == '__main__':
    init_db()
    app.run(debug=True)