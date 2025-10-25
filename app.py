from flask import Flask, render_template, redirect, url_for, request, flash
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from datetime import datetime
import os

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key-change-in-production'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///reading_tracker.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
migrate = Migrate(app, db)

# 数据模型定义
class Book(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    author = db.Column(db.String(100), nullable=False)
    total_pages = db.Column(db.Integer, nullable=False)
    current_page = db.Column(db.Integer, default=0)
    start_date = db.Column(db.DateTime, default=datetime.utcnow)
    finish_date = db.Column(db.DateTime, nullable=True)
    is_finished = db.Column(db.Boolean, default=False)
    progress_updates = db.relationship('ProgressUpdate', backref='book', lazy=True, cascade='all, delete-orphan')
    notes = db.relationship('Note', backref='book', lazy=True, cascade='all, delete-orphan')

class ProgressUpdate(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    book_id = db.Column(db.Integer, db.ForeignKey('book.id'), nullable=False)
    date = db.Column(db.DateTime, default=datetime.utcnow)
    page_number = db.Column(db.Integer, nullable=False)

class Note(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    book_id = db.Column(db.Integer, db.ForeignKey('book.id'), nullable=False)
    date = db.Column(db.DateTime, default=datetime.utcnow)
    content = db.Column(db.Text, nullable=False)
    page_number = db.Column(db.Integer, nullable=True)
    is_quote = db.Column(db.Boolean, default=False)

class ReadingGoal(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    goal_type = db.Column(db.String(50), nullable=False)  # 'daily_pages', 'monthly_pages', 'books_per_year'
    target_value = db.Column(db.Float, nullable=False)
    current_value = db.Column(db.Float, default=0)
    start_date = db.Column(db.DateTime, default=datetime.utcnow)
    end_date = db.Column(db.DateTime, nullable=True)

# 简单表单验证函数
def validate_book_form(title, author, total_pages):
    errors = []
    if not title or title.strip() == '':
        errors.append('书名不能为空')
    if not author or author.strip() == '':
        errors.append('作者不能为空')
    try:
        pages = int(total_pages)
        if pages <= 0:
            errors.append('总页数必须大于0')
    except ValueError:
        errors.append('总页数必须是数字')
    return errors

def validate_progress_form(current_page, total_pages):
    errors = []
    try:
        page = int(current_page)
        if page < 0:
            errors.append('页码不能为负数')
        if page > total_pages:
            errors.append('页码不能超过总页数')
    except ValueError:
        errors.append('页码必须是数字')
    return errors

def validate_note_form(content):
    errors = []
    if not content or content.strip() == '':
        errors.append('笔记内容不能为空')
    return errors

def validate_goal_form(goal_type, target_value):
    errors = []
    if not goal_type:
        errors.append('目标类型不能为空')
    try:
        value = float(target_value)
        if value <= 0:
            errors.append('目标值必须大于0')
    except ValueError:
        errors.append('目标值必须是数字')
    return errors

# 路由定义
@app.route('/')
def index():
    books = Book.query.all()
    return render_template('index.html', books=books)

@app.route('/add_book', methods=['GET', 'POST'])
def add_book():
    if request.method == 'POST':
        title = request.form.get('title')
        author = request.form.get('author')
        total_pages = request.form.get('total_pages')
        
        errors = validate_book_form(title, author, total_pages)
        if errors:
            for error in errors:
                flash(error)
        else:
            book = Book(
                title=title,
                author=author,
                total_pages=int(total_pages)
            )
            db.session.add(book)
            db.session.commit()
            flash('书籍添加成功！')
            return redirect(url_for('index'))
    return render_template('add_book.html')

@app.route('/book/<int:book_id>', methods=['GET', 'POST'])
def book_detail(book_id):
    book = Book.query.get_or_404(book_id)
    
    if request.method == 'POST':
        if 'progress' in request.form:
            current_page = request.form.get('current_page')
            
            errors = validate_progress_form(current_page, book.total_pages)
            if errors:
                for error in errors:
                    flash(error)
            else:
                # 更新书籍当前页码
                book.current_page = int(current_page)
                
                # 记录进度更新
                progress_update = ProgressUpdate(
                    book_id=book_id,
                    page_number=int(current_page)
                )
                db.session.add(progress_update)
                
                # 检查是否完成
                if book.current_page >= book.total_pages:
                    book.is_finished = True
                    book.finish_date = datetime.utcnow()
                
                db.session.commit()
                flash('进度更新成功！')
        
        if 'note' in request.form:
            content = request.form.get('content')
            page_number = request.form.get('page_number')
            is_quote = request.form.get('is_quote', 'false').lower() == 'true'
            
            errors = validate_note_form(content)
            if errors:
                for error in errors:
                    flash(error)
            else:
                note = Note(
                    book_id=book_id,
                    content=content,
                    page_number=int(page_number) if page_number else None,
                    is_quote=is_quote
                )
                db.session.add(note)
                db.session.commit()
                flash('笔记保存成功！')
                return redirect(url_for('book_detail', book_id=book_id))
    
    notes = Note.query.filter_by(book_id=book_id).order_by(Note.date.desc()).all()
    progress_updates = ProgressUpdate.query.filter_by(book_id=book_id).order_by(ProgressUpdate.date).all()
    
    return render_template('book_detail.html', 
                          book=book, 
                          notes=notes,
                          progress_updates=progress_updates)

@app.route('/stats')
def stats():
    # 获取阅读统计数据
    books = Book.query.all()
    finished_books = Book.query.filter_by(is_finished=True).count()
    total_pages = sum(book.total_pages for book in books)
    read_pages = sum(book.current_page for book in books)
    
    # 暂时不生成图表，返回基本统计数据
    image_base64 = None
    
    return render_template('stats.html', 
                          books=books, 
                          finished_books=finished_books, 
                          total_pages=total_pages,
                          read_pages=read_pages,
                          image_base64=image_base64)

@app.route('/goals', methods=['GET', 'POST'])
def goals():
    if request.method == 'POST':
        goal_type = request.form.get('goal_type')
        target_value = request.form.get('target_value')
        
        errors = validate_goal_form(goal_type, target_value)
        if errors:
            for error in errors:
                flash(error)
        else:
            goal = ReadingGoal(
                goal_type=goal_type,
                target_value=float(target_value)
            )
            db.session.add(goal)
            db.session.commit()
            flash('目标设置成功！')
            return redirect(url_for('goals'))
    
    all_goals = ReadingGoal.query.all()
    return render_template('goals.html', goals=all_goals)

@app.route('/delete_book/<int:book_id>')
def delete_book(book_id):
    book = Book.query.get_or_404(book_id)
    db.session.delete(book)
    db.session.commit()
    flash('书籍已删除！')
    return redirect(url_for('index'))

@app.route('/delete_note/<int:note_id>')
def delete_note(note_id):
    note = Note.query.get_or_404(note_id)
    book_id = note.book_id
    db.session.delete(note)
    db.session.commit()
    flash('笔记已删除！')
    return redirect(url_for('book_detail', book_id=book_id))

if __name__ == '__main__':
    # 创建数据库表
    with app.app_context():
        db.create_all()
    app.run(debug=True, port=5001)