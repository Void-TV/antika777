# -*- coding: utf-8 -*-

# ==============================================================================
# --- 1. GEREKLİ KÜTÜPHANELERİN İÇE AKTARILMASI ---
# ==============================================================================
import os
import uuid
import random
import re
from datetime import datetime, timedelta
from sqlalchemy import func
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from flask import Flask, render_template, redirect, url_for, request, flash, abort
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from flask_wtf import FlaskForm
from flask_wtf.file import FileField, FileAllowed
from wtforms import (StringField, PasswordField, SubmitField, FloatField, 
                     TextAreaField, IntegerField, SelectField, MultipleFileField, 
                     ValidationError, RadioField)
from wtforms.validators import DataRequired, Length, NumberRange, Optional, EqualTo
from flask_mail import Mail, Message as MailMessage
from itsdangerous import URLSafeTimedSerializer, SignatureExpired


# ==============================================================================
# --- 2. UYGULama KURULUMU ve YAPILANDIRMA ---
# ==============================================================================

# --- Temel Uygulama Yapılandırması ---
app = Flask(__name__)
app.config['SECRET_KEY'] = 'cok-gizli-bir-anahtar-buraya-gelecek'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///site.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# --- Dosya Yükleme Ayarları ---
app.config['PRODUCT_MEDIA_FOLDER'] = os.path.join('static', 'product_media')
app.config['MAX_CONTENT_LENGTH'] = 20 * 1024 * 1024 # 20 MB
app.config['ALLOWED_EXTENSIONS'] = {'png', 'jpg', 'jpeg', 'gif', 'mp4', 'mov', 'avi'}

# --- E-posta Ayarları ---
app.config['MAIL_SERVER'] = 'smtp.googlemail.com'
app.config['MAIL_PORT'] = 587
app.config['MAIL_USE_TLS'] = True
app.config['MAIL_USERNAME'] = 'antika777bussines@gmail.com'
app.config['MAIL_PASSWORD'] = 'jxiwvslcdmsislip'
app.config['MAIL_DEFAULT_SENDER'] = ('Antika777', 'antika777bussines@gmail.com')


# --- Eklenti Başlatmaları ---
db = SQLAlchemy(app)
mail = Mail(app)
login_manager = LoginManager(app)
s = URLSafeTimedSerializer(app.config['SECRET_KEY'])

# --- Login Manager Yapılandırması ---
login_manager.login_view = 'giris_yap'
login_manager.login_message = "Bu sayfayı görüntülemek için lütfen giriş yapın."
login_manager.login_message_category = "info"

# --- Gerekli Klasörlerin Oluşturulması ---
if not os.path.exists(app.config['PRODUCT_MEDIA_FOLDER']):
    os.makedirs(app.config['PRODUCT_MEDIA_FOLDER'])


# ==============================================================================
# --- 3. YARDIMCI FONKSİYONLAR ve SABİTLER ---
# ==============================================================================

PUBLICATION_CHANNELS = ['Nadide ve Özel', 'Borsa', 'Gezgin Bulucu S.Y.H', 'Sergi Meydanı', 'Takas']
URL_TO_CATEGORY = {"nadideveozel": "Nadide ve Özel", "borsa": "Borsa", "gezginbulucusyh": "Gezgin Bulucu S.Y.H", "sergimeydani": "Sergi Meydanı", "takas": "Takas"}
CATEGORY_TO_URL = {v: k for k, v in URL_TO_CATEGORY.items()}

def allowed_file(filename):
    """Yüklenen bir dosyanın uzantısının izinli olup olmadığını kontrol eder."""
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in app.config['ALLOWED_EXTENSIONS']

class MyEmail:
    """email-validator paketine ihtiyaç duymadan basit e-posta formatı kontrolü sağlar."""
    def __init__(self, message=None):
        if not message:
            message = 'Lütfen geçerli bir e-posta adresi girin.'
        self.message = message

    def __call__(self, form, field):
        if not re.match(r'[^@]+@[^@]+\.[^@]+', field.data):
            raise ValidationError(self.message)


# ==============================================================================
# --- 4. VERİTABANI MODELLERİ (SQLALCHEMY) ---
# ==============================================================================

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(128), nullable=False)
    name = db.Column(db.String(50), nullable=False, default='Yeni')
    surname = db.Column(db.String(50), nullable=False, default='Kullanıcı')
    phone = db.Column(db.String(20), nullable=True)
    address = db.Column(db.Text, nullable=True)
    anon_id = db.Column(db.String(4), unique=True)
    is_admin = db.Column(db.Boolean, default=False)
    is_confirmed = db.Column(db.Boolean, nullable=False, default=False)
    confirmed_on = db.Column(db.DateTime, nullable=True)
    username = db.Column(db.String(40), unique=True, nullable=True)
    
    products = db.relationship('Product', backref='seller', lazy=True, foreign_keys='Product.seller_id')
    orders = db.relationship('Order', backref='buyer', lazy=True)
    tickets = db.relationship('Ticket', foreign_keys='Ticket.user_id', backref='user', lazy=True)
    sent_trades = db.relationship('Trade', foreign_keys='Trade.offerer_id', backref='offerer', lazy='dynamic')
    received_trades = db.relationship('Trade', foreign_keys='Trade.receiver_id', backref='receiver', lazy='dynamic')
    reviews_given = db.relationship('Review', foreign_keys='Review.reviewer_id', backref='reviewer', lazy='dynamic')
    reviews_received = db.relationship('Review', foreign_keys='Review.seller_id', backref='seller', lazy='dynamic')
    favorites = db.relationship('Favorite', backref='user', lazy='dynamic', cascade="all, delete-orphan")

    @property
    def seller_rating(self):
        avg = db.session.query(func.avg(Review.rating)).filter(Review.seller_id == self.id).scalar()
        return round(avg, 2) if avg else 0

class ProductMedia(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    filename = db.Column(db.String(100), nullable=False)
    is_thumbnail = db.Column(db.Boolean, default=False, nullable=False)
    media_type = db.Column(db.String(10), default='image')

class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)
    price = db.Column(db.Float, nullable=False)
    stock = db.Column(db.Integer, nullable=False, default=1)
    seller_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    status = db.Column(db.String(20), default='Talep İletildi')
    publication_channel = db.Column(db.String(50), nullable=False)
    is_promoted = db.Column(db.Boolean, default=False)
    promotion_expires_on = db.Column(db.DateTime, nullable=True)
    media = db.relationship('ProductMedia', backref='product', lazy='dynamic', cascade="all, delete-orphan")
    auction = db.relationship('Auction', backref='product', uselist=False)
    reviews = db.relationship('Review', backref='product', lazy='dynamic', cascade="all, delete-orphan")
    
    @property
    def thumbnail(self):
        thumbnail_media = self.media.filter_by(is_thumbnail=True).first()
        return thumbnail_media.filename if thumbnail_media else (self.media.first().filename if self.media.first() else None)
    
    @property
    def average_rating(self):
        avg = db.session.query(func.avg(Review.rating)).filter(Review.product_id == self.id).scalar()
        return round(avg, 2) if avg else 0

class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    buyer_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    offer_price = db.Column(db.Float)
    quantity = db.Column(db.Integer, nullable=False, default=1)
    status = db.Column(db.String(30), default='İletildi')
    product_info = db.relationship('Product', backref='orders')

class Auction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False, unique=True)
    start_time = db.Column(db.DateTime, nullable=True)
    duration_minutes = db.Column(db.Integer, nullable=False)
    current_bid = db.Column(db.Float, default=0)
    highest_bidder_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    status = db.Column(db.String(20), default='Talep Edildi')

class Bid(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    auction_id = db.Column(db.Integer, db.ForeignKey('auction.id'), nullable=False)
    bidder_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    bid_amount = db.Column(db.Float, nullable=False)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    auction = db.relationship('Auction', backref='bids', lazy=True)
    bidder = db.relationship('User', backref='bids', lazy=True)

class Report(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    reporter_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    reported_user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    reported_product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=True)
    reason = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), default='Açık')
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    reporter = db.relationship('User', foreign_keys=[reporter_id])
    reported_user = db.relationship('User', foreign_keys=[reported_user_id])
    reported_product = db.relationship('Product', foreign_keys=[reported_product_id])

class Message(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    ticket_id = db.Column(db.Integer, db.ForeignKey('ticket.id'), nullable=False)
    sender_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    content = db.Column(db.Text, nullable=False)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)

class Ticket(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    subject = db.Column(db.String(100), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    status = db.Column(db.String(20), default='Açık')
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    messages = db.relationship('Message', backref='ticket', lazy='dynamic', cascade="all, delete-orphan")

class Trade(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    offerer_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    offered_product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    receiver_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    target_product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    status = db.Column(db.String(20), default='Beklemede')
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    offered_product = db.relationship('Product', foreign_keys=[offered_product_id])
    target_product = db.relationship('Product', foreign_keys=[target_product_id])

class Review(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    reviewer_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    seller_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    rating = db.Column(db.Integer, nullable=False)
    comment = db.Column(db.Text)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)

class Favorite(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    product = db.relationship('Product')

class Article(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(150), nullable=False)
    slug = db.Column(db.String(150), unique=True, nullable=False)
    category = db.Column(db.String(50), nullable=False)
    content = db.Column(db.Text, nullable=False)

# ==============================================================================
# --- 5. FORMLAR (FLASK-WTF) ---
# ==============================================================================

class RegistrationForm(FlaskForm):
    email = StringField('E-posta Adresi', validators=[DataRequired(), MyEmail()])
    password = PasswordField('Şifre', validators=[DataRequired(), Length(min=6)])
    confirm_password = PasswordField('Şifre Tekrar', validators=[DataRequired(), EqualTo('password', message='Şifreler uyuşmuyor.')])
    submit = SubmitField('Kayıt Ol')

class LoginForm(FlaskForm):
    email = StringField('E-posta Adresi', validators=[DataRequired(), MyEmail()])
    password = PasswordField('Şifre', validators=[DataRequired()])
    submit = SubmitField('Giriş Yap')

class UpdateAccountForm(FlaskForm):
    name = StringField('İsim', validators=[DataRequired()])
    surname = StringField('Soyisim', validators=[DataRequired()])
    email = StringField('E-posta', validators=[DataRequired(), MyEmail()])
    phone = StringField('Telefon')
    address = TextAreaField('Adres')
    submit = SubmitField('Bilgileri Kaydet')

class ForgotPasswordForm(FlaskForm):
    email = StringField('E-posta Adresi', validators=[DataRequired(), MyEmail()])
    submit = SubmitField('Sıfırlama Linki Gönder')

class ResetPasswordForm(FlaskForm):
    password = PasswordField('Yeni Şifre', validators=[DataRequired(), Length(min=6)])
    confirm_password = PasswordField('Yeni Şifre Tekrar', validators=[DataRequired(), EqualTo('password')])
    submit = SubmitField('Şifreyi Güncelle')

class ProductForm(FlaskForm):
    name = StringField('Ürün Adı', validators=[DataRequired()])
    description = TextAreaField('Açıklama')
    price = FloatField('Fiyat', validators=[DataRequired(), NumberRange(min=0.01)])
    stock = IntegerField('Ürün Adedi', validators=[DataRequired(), NumberRange(min=1)], default=1)
    publication_channel = SelectField('Yayınlama Alanı', choices=[(ch, ch) for ch in PUBLICATION_CHANNELS], validators=[DataRequired()])
    thumbnail_image = FileField('Ana Görsel (Listelemelerde Görünür)', validators=[FileAllowed(['jpg', 'jpeg', 'png'], 'Sadece resim dosyaları!')])
    other_media = MultipleFileField('Diğer Görseller ve Videolar (En Fazla 20 Adet)', validators=[Optional()])
    submit = SubmitField('Ürünü Kaydet')

class OfferForm(FlaskForm):
    offer_price = FloatField('Teklifiniz (Adet Başına)', validators=[DataRequired(), NumberRange(min=0.01)])
    quantity = IntegerField('Adet', validators=[DataRequired(), NumberRange(min=1)], default=1)
    submit = SubmitField('Teklif Ver')

class AuctionForm(FlaskForm):
    duration_minutes = IntegerField('Süre (dakika)', validators=[DataRequired(), NumberRange(min=1)])
    submit = SubmitField('Mezat Başlat')

class BidForm(FlaskForm):
    bid_amount = FloatField('Teklif Miktarı', validators=[DataRequired(), NumberRange(min=0.01)])
    submit = SubmitField('Teklif Ver')

class ReportForm(FlaskForm):
    reason = TextAreaField('Şikayet Nedeni', validators=[DataRequired(), Length(min=10)])
    submit = SubmitField('Şikayeti Gönder')

class TicketForm(FlaskForm):
    subject = StringField('Konu', validators=[DataRequired(), Length(min=5, max=100)])
    content = TextAreaField('Mesajınız', validators=[DataRequired()])
    submit = SubmitField('Destek Bileti Oluştur')

class ReplyForm(FlaskForm):
    content = TextAreaField('Cevabınız', validators=[DataRequired()])
    submit = SubmitField('Gönder')

class ReviewForm(FlaskForm):
    rating = RadioField('Puanınız', choices=[(i, str(i)) for i in range(5, 0, -1)], validators=[DataRequired()])
    comment = TextAreaField('Yorumunuz', validators=[DataRequired(), Length(min=10)])
    submit = SubmitField('Yorumu Gönder')

# ==============================================================================
# --- 6. ROTALAR (FLASK ROUTES) ---
# ==============================================================================

# ------------------------------------------------------------------------------
# --- 6.1. Genel ve Yardımcı Rotalar ---
# ------------------------------------------------------------------------------
@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))

@app.context_processor
def inject_global_vars():
    """Tüm şablonlara genel değişkenler gönderir."""
    promoted_products = []
    if current_user.is_authenticated and current_user.is_confirmed:
        promoted_products = Product.query.filter(
            Product.is_promoted == True,
            Product.promotion_expires_on > datetime.utcnow()
        ).order_by(db.func.random()).limit(3).all()
    
    global_max_price = db.session.query(func.max(Product.price)).scalar() or 10000
    
    return dict(
        promoted_products=promoted_products, 
        app_config=app.config, 
        category_to_url=CATEGORY_TO_URL, 
        publication_channels=PUBLICATION_CHANNELS,
        global_max_price=global_max_price
    )

@app.before_request
def check_confirmation():
    """Giriş yapmış ama hesabını doğrulamamış kullanıcıların erişimini kısıtlar."""
    if current_user.is_authenticated and not current_user.is_confirmed:
        allowed_endpoints = ['static', 'cikis_yap', 'onay_tekrar_gonder', 'anasayfa', 'onay']
        if request.endpoint not in allowed_endpoints:
            return redirect(url_for('anasayfa'))

@app.route('/')
def anasayfa():
    if not current_user.is_authenticated:
        return redirect(url_for('giris_yap'))
    current_auction = Auction.query.filter_by(status='Aktif').first()
    return render_template('buyuk_mezatlar.html', auction=current_auction, timedelta=timedelta, datetime=datetime)

# ------------------------------------------------------------------------------
# --- 6.2. Kullanıcı Giriş, Kayıt ve Yetkilendirme Rotaları ---
# ------------------------------------------------------------------------------
@app.route('/kayit-ol', methods=['GET', 'POST'])
def kayit_ol():
    if current_user.is_authenticated:
        return redirect(url_for('anasayfa'))
    form = RegistrationForm()
    if form.validate_on_submit():
        if User.query.filter_by(email=form.email.data).first():
            flash('Bu e-posta adresi zaten kullanımda.', 'danger')
            return redirect(url_for('kayit_ol'))

        anon_id = str(random.randint(1000, 9999))
        while User.query.filter_by(anon_id=anon_id).first():
            anon_id = str(random.randint(1000, 9999))
        
        hashed_password = generate_password_hash(form.password.data)
        user = User(
            email=form.email.data,
            password=hashed_password,
            anon_id=anon_id,
            username=str(uuid.uuid4()),
            is_confirmed=False
        )
        db.session.add(user)
        db.session.commit()

        if not app.config.get('MAIL_PASSWORD'):
            print("UYARI: MAIL_PASSWORD yapılandırılmamış. E-posta gönderilemiyor.")
            flash('Kayıt başarılı! Hesabınızın admin tarafından onaylanması bekleniyor.', 'info')
            return redirect(url_for('giris_yap'))

        token = s.dumps(user.email, salt='email-confirm-salt')
        confirm_url = url_for('onay', token=token, _external=True)
        html = render_template('activate.html', confirm_url=confirm_url)

        try:
            msg = MailMessage("Antika777 - Hesabınızı Doğrulayın", recipients=[user.email], html=html)
            mail.send(msg)
            return redirect(url_for('giris_yap', registered='success'))
        except Exception as e:
            db.session.delete(user)
            db.session.commit()
            flash(f'E-posta gönderilirken bir hata oluştu. Lütfen daha sonra tekrar deneyin.', 'danger')
            print(f"E-POSTA HATASI: {e}")
            return redirect(url_for('kayit_ol'))

    return render_template('register.html', form=form)

@app.route('/giris-yap', methods=['GET', 'POST'])
def giris_yap():
    if current_user.is_authenticated:
        return redirect(url_for('anasayfa'))
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data).first()
        if user and check_password_hash(user.password, form.password.data):
            login_user(user, remember=True)
            next_page = request.args.get('next')
            flash(f'Hoşgeldin, Kullanıcı {user.anon_id}!', 'success')
            return redirect(next_page) if next_page else redirect(url_for('anasayfa'))
        else:
            flash('Giriş başarısız. E-posta veya şifre hatalı.', 'danger')
    return render_template('login.html', form=form)

@app.route('/cikis-yap')
@login_required
def cikis_yap():
    logout_user()
    flash('Başarıyla çıkış yaptınız.', 'info')
    return redirect(url_for('giris_yap'))

@app.route('/onay/<token>')
def onay(token):
    try:
        email = s.loads(token, salt='email-confirm-salt', max_age=3600)
    except SignatureExpired:
        flash('Doğrulama linkinin süresi dolmuş. Lütfen yeni bir link talep edin.', 'danger')
        return redirect(url_for('giris_yap'))
    except:
        flash('Doğrulama linki geçersiz.', 'danger')
        return redirect(url_for('kayit_ol'))

    user = User.query.filter_by(email=email).first_or_404()
    if user.is_confirmed:
        flash('Hesabınız zaten doğrulanmış. Lütfen giriş yapın.', 'info')
    else:
        user.is_confirmed = True
        user.confirmed_on = datetime.utcnow()
        db.session.commit()
        print(f"BAŞARILI: Kullanıcı {user.email} hesabı doğrulandı ve veritabanına kaydedildi.")
        flash('Hesabınız başarıyla doğrulandı! Şimdi giriş yapabilirsiniz.', 'success')
    return redirect(url_for('giris_yap'))

@app.route('/onay-tekrar-gonder')
@login_required
def onay_tekrar_gonder():
    if current_user.is_confirmed:
        return redirect(url_for('anasayfa'))
        
    token = s.dumps(current_user.email, salt='email-confirm-salt')
    confirm_url = url_for('onay', token=token, _external=True)
    html = render_template('activate.html', confirm_url=confirm_url)
    try:
        msg = MailMessage("Antika777 - Yeni Doğrulama Linki", recipients=[current_user.email], html=html)
        mail.send(msg)
        flash('Yeni bir doğrulama e-postası gönderildi.', 'success')
    except Exception as e:
        flash(f'E-posta gönderilemedi. Lütfen yönetici ile iletişime geçin.', 'danger')
        print(f"E-POSTA HATASI (TEKRAR GÖNDER): {e}")
    return redirect(url_for('anasayfa'))

@app.route('/sifremi-unuttum', methods=['GET', 'POST'])
def sifremi_unuttum():
    form = ForgotPasswordForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data).first()
        if user:
            token = s.dumps(user.email, salt='password-reset-salt')
            reset_url = url_for('sifre_sifirla', token=token, _external=True)
            html = render_template('reset_password_email.html', reset_url=reset_url)
            msg = MailMessage("Antika777 - Şifre Sıfırlama", recipients=[user.email], html=html)
            mail.send(msg)
        flash('Eğer e-posta adresiniz sistemimizde kayıtlıysa, şifre sıfırlama linki gönderilmiştir.', 'info')
        return redirect(url_for('giris_yap'))
    return render_template('forgot_password.html', form=form)

@app.route('/sifre-sifirla/<token>', methods=['GET', 'POST'])
def sifre_sifirla(token):
    try:
        email = s.loads(token, salt='password-reset-salt', max_age=1800)
    except:
        flash('Şifre sıfırlama linki geçersiz veya süresi dolmuş.', 'danger')
        return redirect(url_for('sifremi_unuttum'))

    form = ResetPasswordForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=email).first()
        if user:
            user.password = generate_password_hash(form.password.data)
            db.session.commit()
            flash('Şifreniz başarıyla güncellendi. Şimdi giriş yapabilirsiniz.', 'success')
            return redirect(url_for('giris_yap'))
    return render_template('reset_password.html', form=form, token=token)

# ------------------------------------------------------------------------------
# --- 6.3. Kullanıcı Panel Rotaları (Kokpit, Mağazam, Profil) ---
# ------------------------------------------------------------------------------
@app.route('/magazam')
@login_required
def kontrol_paneli():
    products = Product.query.filter_by(seller_id=current_user.id).order_by(Product.id.desc()).all()
    return render_template('dashboard.html', products=products)

@app.route('/hesabim')
@login_required
def hesabim():
    gelen_fiyat_teklifleri = Order.query.join(Product).filter(Product.seller_id == current_user.id, Order.status == 'İletildi').all()
    gelen_takas_teklifleri = Trade.query.filter_by(receiver_id=current_user.id, status='Beklemede').all()
    return render_template('kokpit.html', 
                           gelen_fiyat_teklifleri=gelen_fiyat_teklifleri, 
                           gelen_takas_teklifleri=gelen_takas_teklifleri)

@app.route('/hesap-ayarlari', methods=['GET', 'POST'])
@login_required
def hesap_ayarlari():
    form = UpdateAccountForm(obj=current_user)
    if form.validate_on_submit():
        if form.email.data != current_user.email and User.query.filter_by(email=form.email.data).first():
            flash('Bu e-posta adresi zaten kullanımda.', 'danger')
            return redirect(url_for('hesap_ayarlari'))
            
        current_user.name = form.name.data
        current_user.surname = form.surname.data
        current_user.email = form.email.data
        current_user.phone = form.phone.data
        current_user.address = form.address.data
        db.session.commit()
        flash('Hesap bilgileriniz başarıyla güncellendi.', 'success')
        return redirect(url_for('hesap_ayarlari'))
    return render_template('edit_profile.html', form=form)

@app.route('/magaza/<string:anon_id>')
@login_required
def magaza(anon_id):
    seller = User.query.filter_by(anon_id=anon_id).first_or_404()
    products = Product.query.filter_by(seller_id=seller.id, status='Onaylandı').order_by(Product.id.desc()).all()
    return render_template('store.html', seller=seller, products=products)

@app.route('/favorilerim')
@login_required
def favorilerim():
    return render_template('favorites.html')

# ------------------------------------------------------------------------------
# --- 6.4. Ürün, Teklif ve Takas Rotaları ---
# ------------------------------------------------------------------------------
@app.route('/urun-ekle', methods=['GET', 'POST'])
@login_required
def urun_ekle():
    form = ProductForm()
    if form.validate_on_submit():
        product = Product(name=form.name.data, description=form.description.data, price=form.price.data, stock=form.stock.data, seller_id=current_user.id, status='Talep İletildi', publication_channel=form.publication_channel.data)
        db.session.add(product)
        db.session.commit()
        
        files_to_process = []
        if form.thumbnail_image.data:
            files_to_process.append((form.thumbnail_image.data, True))
        
        for file in form.other_media.data:
            files_to_process.append((file, False))
        
        for i, (file, is_thumb) in enumerate(files_to_process):
            if file and allowed_file(file.filename):
                filename = secure_filename(f"{uuid.uuid4()}_{file.filename}")
                file.save(os.path.join(app.config['PRODUCT_MEDIA_FOLDER'], filename))
                media_type = 'video' if filename.rsplit('.', 1)[1].lower() in ['mp4', 'mov', 'avi'] else 'image'
                new_media = ProductMedia(product_id=product.id, filename=filename, is_thumbnail=(i==0), media_type=media_type)
                db.session.add(new_media)
        
        db.session.commit()
        flash('Ürününüz eklendi ve admin onayına gönderildi.', 'success')
        return redirect(url_for('kontrol_paneli'))
    return render_template('add_product.html', form=form)

@app.route('/urun-duzenle/<int:urun_id>', methods=['GET', 'POST'])
@login_required
def urun_duzenle(urun_id):
    product = Product.query.get_or_404(urun_id)
    if product.seller_id != current_user.id:
        abort(403)
    form = ProductForm(obj=product)
    form.thumbnail_image.validators = [FileAllowed(['jpg', 'jpeg', 'png'], 'Sadece resim dosyaları!'), Optional()]

    if form.validate_on_submit():
        product.name = form.name.data
        product.description = form.description.data
        product.price = form.price.data
        product.stock = form.stock.data
        product.publication_channel = form.publication_channel.data
        product.status = 'Talep İletildi'
        db.session.commit()
        flash('Ürününüz güncellendi ve tekrar onaya gönderildi.', 'success')
        return redirect(url_for('kontrol_paneli'))
    return render_template('edit_product.html', form=form, product=product)

@app.route('/urun/<int:urun_id>', methods=['GET', 'POST'])
@login_required
def urun_detaylari(urun_id):
    product = Product.query.filter(Product.id == urun_id, Product.status.in_(['Onaylandı', 'Tükendi'])).first_or_404()
    is_seller = (product.seller_id == current_user.id)
    offer_form = OfferForm()
    review_form = ReviewForm()
    
    existing_order = Order.query.filter(Order.product_id == product.id, Order.buyer_id == current_user.id, Order.status.in_(['İletildi', 'Satıcı Onayladı'])).first()
    can_review = Order.query.filter_by(product_id=product.id, buyer_id=current_user.id, status='Onaylandı').first() is not None
    is_favorited = Favorite.query.filter_by(user_id=current_user.id, product_id=product.id).first() is not None
    
    if review_form.validate_on_submit() and can_review:
        existing_review = Review.query.filter_by(product_id=product.id, reviewer_id=current_user.id).first()
        if not existing_review:
            new_review = Review(
                product_id=product.id,
                reviewer_id=current_user.id,
                seller_id=product.seller_id,
                rating=review_form.rating.data,
                comment=review_form.comment.data
            )
            db.session.add(new_review)
            db.session.commit()
            flash('Değerlendirmeniz için teşekkür ederiz!', 'success')
            return redirect(url_for('urun_detaylari', urun_id=urun_id))

    if offer_form.validate_on_submit() and not is_seller and not existing_order and product.stock > 0:
        if offer_form.quantity.data > product.stock:
            flash(f'Stokta yeterli ürün yok. En fazla {product.stock} adet teklif verebilirsiniz.', 'danger')
            return redirect(url_for('urun_detaylari', urun_id=urun_id))
        order = Order(product_id=product.id, buyer_id=current_user.id, offer_price=offer_form.offer_price.data, quantity=offer_form.quantity.data, status='İletildi')
        db.session.add(order)
        db.session.commit()
        flash('Teklifiniz satıcıya iletildi!', 'success')
        return redirect(url_for('urun_detaylari', urun_id=urun_id))

    recommendations = Product.query.filter(Product.id != product.id, Product.publication_channel == product.publication_channel, Product.status == 'Onaylandı').limit(4).all()
    
    return render_template('product.html', product=product, offer_form=offer_form, review_form=review_form, is_seller=is_seller, existing_order=existing_order, can_review=can_review, is_favorited=is_favorited, recommendations=recommendations)

@app.route('/urunu-sil/<int:urun_id>', methods=['POST'])
@login_required
def urunu_sil(urun_id):
    product = Product.query.get_or_404(urun_id)
    if product.seller_id != current_user.id and not current_user.is_admin:
        abort(403)
    
    # İlişkili kayıtları sil
    Order.query.filter_by(product_id=product.id).delete()
    Auction.query.filter_by(product_id=product.id).delete()
    Trade.query.filter((Trade.offered_product_id == urun_id) | (Trade.target_product_id == urun_id)).delete()
    Report.query.filter_by(reported_product_id=product.id).delete()
    Review.query.filter_by(product_id=product.id).delete()
    Favorite.query.filter_by(product_id=product.id).delete()
    
    db.session.delete(product)
    db.session.commit()
    flash('Ürün başarıyla silindi.', 'success')
    return redirect(request.referrer or url_for('kontrol_paneli'))

@app.route('/teklifi-onayla/<int:siparis_id>')
@login_required
def teklifi_onayla(siparis_id):
    order = Order.query.get_or_404(siparis_id)
    if order.product_info.seller_id != current_user.id: abort(403)
    order.status = 'Satıcı Onayladı'
    db.session.commit()
    flash('Teklif onaylandı ve adminin son onayına gönderildi.', 'success')
    return redirect(url_for('hesabim'))

@app.route('/teklifi-reddet/<int:siparis_id>')
@login_required
def teklifi_reddet(siparis_id):
    order = Order.query.get_or_404(siparis_id)
    if order.product_info.seller_id != current_user.id: abort(403)
    order.status = 'Satıcı Reddetti'
    db.session.commit()
    flash('Teklif reddedildi.', 'danger')
    return redirect(url_for('hesabim'))

@app.route('/takas-teklif-et/<int:hedef_urun_id>', methods=['GET', 'POST'])
@login_required
def takas_teklif_et(hedef_urun_id):
    target_product = Product.query.get_or_404(hedef_urun_id)
    if target_product.seller_id == current_user.id:
        flash('Kendi ürününüze takas teklif edemezsiniz.', 'danger')
        return redirect(url_for('urun_detaylari', urun_id=hedef_urun_id))
    user_products = Product.query.filter_by(seller_id=current_user.id, status='Onaylandı', publication_channel='Takas').all()
    if request.method == 'POST':
        offered_product_id = request.form.get('offered_product_id')
        if not offered_product_id:
            flash('Lütfen teklif etmek için bir ürün seçin.', 'danger')
            return redirect(url_for('takas_teklif_et', hedef_urun_id=hedef_urun_id))
        trade_offer = Trade(offerer_id=current_user.id, offered_product_id=offered_product_id, receiver_id=target_product.seller_id, target_product_id=hedef_urun_id, status='Beklemede')
        db.session.add(trade_offer)
        db.session.commit()
        flash('Takas teklifiniz başarıyla gönderildi.', 'success')
        return redirect(url_for('urun_detaylari', urun_id=hedef_urun_id))
    return render_template('make_trade_offer.html', target_product=target_product, user_products=user_products)

@app.route('/takas-onayla/<int:takas_id>')
@login_required
def takas_onayla(takas_id):
    trade = Trade.query.get_or_404(takas_id)
    if trade.receiver_id != current_user.id: abort(403)
    offered_product, target_product = trade.offered_product, trade.target_product
    original_offerer_id, original_target_owner_id = offered_product.seller_id, target_product.seller_id
    offered_product.seller_id, target_product.seller_id = original_target_owner_id, original_offerer_id
    trade.status = 'Onaylandı'
    Trade.query.filter(
        (Trade.offered_product_id == offered_product.id) | (Trade.target_product_id == offered_product.id) |
        (Trade.offered_product_id == target_product.id) | (Trade.target_product_id == target_product.id),
        Trade.id != takas_id
    ).update({'status': 'İptal Edildi'})
    db.session.commit()
    flash('Takas başarıyla onaylandı!', 'success')
    return redirect(url_for('hesabim'))

@app.route('/takas-reddet/<int:takas_id>')
@login_required
def takas_reddet(takas_id):
    trade = Trade.query.get_or_404(takas_id)
    if trade.receiver_id != current_user.id: abort(403)
    trade.status = 'Reddedildi'
    db.session.commit()
    flash('Takas teklifi reddedildi.', 'info')
    return redirect(url_for('hesabim'))

# ------------------------------------------------------------------------------
# --- 6.5. Diğer Rotalar (Mezat, Şikayet, Arama, İletişim, Favori) ---
# ------------------------------------------------------------------------------
@app.route('/favori-ekle/<int:urun_id>', methods=['POST'])
@login_required
def favori_ekle(urun_id):
    favorite = Favorite.query.filter_by(user_id=current_user.id, product_id=urun_id).first()
    if not favorite:
        new_favorite = Favorite(user_id=current_user.id, product_id=urun_id)
        db.session.add(new_favorite)
        db.session.commit()
    return redirect(request.referrer or url_for('anasayfa'))

@app.route('/favori-kaldir/<int:urun_id>', methods=['POST'])
@login_required
def favori_kaldir(urun_id):
    favorite = Favorite.query.filter_by(user_id=current_user.id, product_id=urun_id).first()
    if favorite:
        db.session.delete(favorite)
        db.session.commit()
    return redirect(request.referrer or url_for('anasayfa'))

@app.route('/urun-one-cikar/<int:urun_id>', methods=['POST'])
@login_required
def promote_product(urun_id):
    product = db.session.get(Product, urun_id)
    if not product or product.seller_id != current_user.id: abort(403)
    duration = int(request.form.get('duration_days', 7))
    product.is_promoted = True
    product.promotion_expires_on = datetime.utcnow() + timedelta(days=duration)
    db.session.commit()
    flash(f'"{product.name}" ürünü {duration} gün boyunca öne çıkarıldı.', 'success')
    return redirect(url_for('kontrol_paneli'))

@app.route('/mezat-baslat/<int:urun_id>', methods=['POST'])
@login_required
def mezat_baslat(urun_id):
    product = db.session.get(Product, urun_id)
    if not product or product.seller_id != current_user.id or product.auction: abort(403)
    duration_days = int(request.form.get('duration_days', 1))
    duration_minutes = duration_days * 24 * 60
    new_auction = Auction(product_id=product.id, start_time=datetime.utcnow(), duration_minutes=duration_minutes, current_bid=product.price, status='Aktif')
    db.session.add(new_auction)
    db.session.commit()
    flash(f'"{product.name}" ürünü için mezat başarıyla başlatıldı.', 'success')
    return redirect(url_for('kontrol_paneli'))

@app.route('/sikayet-et/<string:report_type>/<int:item_id>', methods=['GET', 'POST'])
@login_required
def report_item(report_type, item_id):
    form = ReportForm()
    item = None
    if report_type == 'product': item = db.session.get(Product, item_id)
    elif report_type == 'user': item = db.session.get(User, item_id)
    
    if not item: abort(404)
        
    if form.validate_on_submit():
        reported_user_id = item.seller_id if report_type == 'product' else item.id
        reported_product_id = item.id if report_type == 'product' else None
        report = Report(reporter_id=current_user.id, reported_user_id=reported_user_id, reported_product_id=reported_product_id, reason=form.reason.data)
        db.session.add(report)
        db.session.commit()
        flash('Şikayetiniz başarıyla adminlere iletildi.', 'success')
        return redirect(url_for('anasayfa'))
    return render_template('report_form.html', form=form, item=item, report_type=report_type)

@app.route('/arama')
@login_required
def arama():
    query_term = request.args.get('q', '')
    channel_filter = request.args.get('kanal', '')
    sort_by = request.args.get('sort_by', 'newest')
    min_price = request.args.get('min_price', type=float)
    max_price = request.args.get('max_price', type=float)

    products_query = Product.query.filter(Product.status == 'Onaylandı')

    if query_term: 
        products_query = products_query.filter(Product.name.contains(query_term))
    if channel_filter: 
        products_query = products_query.filter(Product.publication_channel == channel_filter)
    if min_price is not None:
        products_query = products_query.filter(Product.price >= min_price)
    if max_price is not None:
        products_query = products_query.filter(Product.price <= max_price)

    if sort_by == 'price_asc':
        products_query = products_query.order_by(Product.price.asc())
    elif sort_by == 'price_desc':
        products_query = products_query.order_by(Product.price.desc())
    else: # newest
        products_query = products_query.order_by(Product.id.desc())

    products = products_query.all()
    
    return render_template('search_results.html', 
                           products=products, 
                           query=query_term, 
                           current_channel=channel_filter,
                           sort_by=sort_by,
                           min_price=min_price,
                           max_price=max_price)

@app.route('/iletisim', methods=['GET', 'POST'])
@login_required
def iletisim():
    form = TicketForm()
    if form.validate_on_submit():
        new_ticket = Ticket(subject=form.subject.data, user_id=current_user.id)
        db.session.add(new_ticket)
        db.session.commit()
        first_message = Message(ticket_id=new_ticket.id, sender_id=current_user.id, content=form.content.data)
        db.session.add(first_message)
        db.session.commit()
        flash('Destek biletiniz oluşturuldu.', 'success')
        return redirect(url_for('iletisim'))
    tickets = Ticket.query.filter_by(user_id=current_user.id).order_by(Ticket.timestamp.desc()).all()
    return render_template('support.html', form=form, tickets=tickets)

@app.route('/destek-bileti/<int:bilet_id>', methods=['GET', 'POST'])
@login_required
def destek_bileti_goster(bilet_id):
    ticket = db.session.get(Ticket, bilet_id)
    if not ticket or (ticket.user_id != current_user.id and not current_user.is_admin): abort(403)
    
    form = ReplyForm()
    if form.validate_on_submit():
        reply = Message(ticket_id=ticket.id, sender_id=current_user.id, content=form.content.data)
        db.session.add(reply)
        db.session.commit()
        return redirect(url_for('destek_bileti_goster', bilet_id=bilet_id))
    messages = ticket.messages.order_by(Message.timestamp.asc()).all()
    return render_template('view_ticket.html', ticket=ticket, messages=messages, form=form)

@app.route('/<string:kategori_url>')
@login_required
def kategori_goster(kategori_url):
    kategori_adi = URL_TO_CATEGORY.get(kategori_url)
    if not kategori_adi: abort(404)
    
    sort_by = request.args.get('sort_by', 'newest')
    min_price = request.args.get('min_price', type=float)
    max_price = request.args.get('max_price', type=float)

    products_query = Product.query.filter_by(publication_channel=kategori_adi, status='Onaylandı')
    
    if min_price is not None:
        products_query = products_query.filter(Product.price >= min_price)
    if max_price is not None:
        products_query = products_query.filter(Product.price <= max_price)

    if sort_by == 'price_asc':
        products_query = products_query.order_by(Product.price.asc())
    elif sort_by == 'price_desc':
        products_query = products_query.order_by(Product.price.desc())
    else: # newest
        products_query = products_query.order_by(Product.id.desc())
        
    products = products_query.all()
    
    return render_template('product_grid.html', 
                           products=products, 
                           channel_title=kategori_adi,
                           sort_by=sort_by,
                           min_price=min_price,
                           max_price=max_price)

# ------------------------------------------------------------------------------
# --- 6.6. Bilgi Bankası Rotaları ---
# ------------------------------------------------------------------------------
@app.route('/bilgi')
@login_required
def bilgi():
    return render_template('bilgi.html')

@app.route('/bilgi-bankasi')
@login_required
def bilgi_bankasi():
    articles = Article.query.all()
    return render_template('bilgi_bankasi.html', articles=articles)

@app.route('/bilgi-bankasi/<slug>')
@login_required
def bilgi_makale(slug):
    article = Article.query.filter_by(slug=slug).first_or_404()
    return render_template('makale.html', article=article)

# ------------------------------------------------------------------------------
# --- 6.7. Admin Rotaları ---
# ------------------------------------------------------------------------------
@app.route('/admin')
@login_required
def admin_paneli():
    if not current_user.is_admin: abort(403)
    pending_products = Product.query.filter_by(status='Talep İletildi').all()
    final_approval_orders = Order.query.filter_by(status='Satıcı Onayladı').all()
    auction_won_orders = Order.query.filter_by(status='Mezat Kazanıldı').all()
    reports = Report.query.filter_by(status='Açık').order_by(Report.timestamp.desc()).all()
    return render_template('admin.html', 
                           products=pending_products, 
                           final_orders=final_approval_orders, 
                           auction_won_orders=auction_won_orders, 
                           reports=reports)

@app.route('/admin/urunu-onayla/<int:urun_id>')
@login_required
def urunu_onayla(urun_id):
    if not current_user.is_admin: abort(403)
    product = db.session.get(Product, urun_id)
    if product:
        product.status = 'Onaylandı'
        db.session.commit()
    return redirect(url_for('admin_paneli'))

@app.route('/admin/urunu-reddet/<int:urun_id>')
@login_required
def urunu_reddet(urun_id):
    if not current_user.is_admin: abort(403)
    product = db.session.get(Product, urun_id)
    if product:
        product.status = 'Reddedildi'
        db.session.commit()
    return redirect(url_for('admin_paneli'))

@app.route('/admin/satisi-onayla/<int:siparis_id>')
@login_required
def satisi_onayla(siparis_id):
    if not current_user.is_admin: abort(403)
    order = db.session.get(Order, siparis_id)
    if not order: return redirect(url_for('admin_paneli'))

    product = order.product_info
    if product.stock < order.quantity:
        flash(f'Sipariş onaylanamadı: Stok yetersiz.', 'danger')
        order.status = 'Reddedildi'
    else:
        order.status = 'Onaylandı'
        product.stock -= order.quantity
        if product.stock <= 0:
            product.status = 'Tükendi'
        flash(f'Satış başarıyla onaylandı ve stok güncellendi.', 'success')
    db.session.commit()
    return redirect(url_for('admin_paneli'))


# ==============================================================================
# --- 7. UYGULAMAYI BAŞLATMA ---
# ==============================================================================

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        # Veritabanında admin kullanıcısı yoksa oluştur
        if not User.query.filter_by(is_admin=True).first():
            admin_user = User(
                email='veyseltanriver944@gmail.com',
                password=generate_password_hash('admin'),
                anon_id='0000',
                is_admin=True,
                is_confirmed=True,
                name='Admin',
                surname='User',
                username='admin'
            )
            db.session.add(admin_user)
            db.session.commit()
            print("Varsayılan Admin kullanıcısı oluşturuldu: email='admin@site.com', şifre='admin'")
    app.run(debug=True)

