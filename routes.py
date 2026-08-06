from flask import Blueprint, render_template, request, redirect, url_for, flash, send_file, current_app
from flask_login import login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from datetime import datetime
import os
import json

from app import db
from models import User, Case, Report
from services import FIRAnalyzer, ReportGenerator

routes_bp = Blueprint('routes', __name__)

# ============ AUTH ROUTES ============
@routes_bp.route('/')
def index():
    return render_template('index.html')

@routes_bp.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('routes.dashboard'))
    
    if request.method == 'POST':
        user = User.query.filter_by(username=request.form.get('username')).first()
        if user and check_password_hash(user.password_hash, request.form.get('password')):
            login_user(user, remember=True)
            flash('Logged in successfully!', 'success')
            return redirect(url_for('routes.dashboard'))
        flash('Invalid credentials', 'danger')
    return render_template('login.html')

@routes_bp.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        full_name = request.form.get('full_name')
        
        if User.query.filter_by(username=username).first():
            flash('Username already exists', 'danger')
            return render_template('register.html')
        
        if User.query.filter_by(email=email).first():
            flash('Email already registered', 'danger')
            return render_template('register.html')
        
        user = User(
            username=username,
            email=email,
            password_hash=generate_password_hash(password),
            full_name=full_name
        )
        db.session.add(user)
        db.session.commit()
        flash('Registration successful! Please login.', 'success')
        return redirect(url_for('routes.login'))
    return render_template('register.html')

@routes_bp.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Logged out successfully.', 'info')
    return redirect(url_for('routes.index'))

# ============ DASHBOARD ============
@routes_bp.route('/dashboard')
@login_required
def dashboard():
    cases = Case.query.filter_by(user_id=current_user.id).order_by(Case.created_at.desc()).limit(5).all()
    stats = {
        'total': Case.query.filter_by(user_id=current_user.id).count(),
        'open': Case.query.filter_by(user_id=current_user.id, status='Open').count(),
        'reports': Report.query.join(Case).filter(Case.user_id == current_user.id).count()
    }
    return render_template('dashboard.html', cases=cases, stats=stats)

# ============ UPLOAD ============
@routes_bp.route('/upload', methods=['GET', 'POST'])
@login_required
def upload():
    if request.method == 'POST':
        if 'file' not in request.files:
            flash('No file selected', 'danger')
            return redirect(request.url)
        
        file = request.files['file']
        if file.filename == '':
            flash('No file selected', 'danger')
            return redirect(request.url)
        
        if not file.filename.lower().endswith(('.pdf', '.png', '.jpg', '.jpeg')):
            flash('File type not allowed. Use PDF, PNG, JPG', 'danger')
            return redirect(request.url)
        
        try:
            filename = secure_filename(f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{file.filename}")
            filepath = os.path.join(current_app.config['UPLOAD_FOLDER'], filename)
            file.save(filepath)
            
            # Create case
            case = Case(
                case_id=f"CAS{datetime.now().strftime('%Y%m%d%H%M%S')}",
                title=request.form.get('title', 'Untitled Case'),
                fir_number=request.form.get('fir_number', ''),
                description=request.form.get('description', ''),
                user_id=current_user.id
            )
            db.session.add(case)
            db.session.flush()
            
            # Analyze
            analyzer = FIRAnalyzer()
            result = analyzer.analyze(filepath, filename)
            
            # Create report
            report = Report(
                report_id=f"RPT{datetime.now().strftime('%Y%m%d%H%M%S')}",
                title=f"Analysis - {case.title}",
                original_file=filename,
                extracted_text=result.get('extracted_text', ''),
                summary=result.get('summary', ''),
                entities=result.get('entities', {}),
                questions=result.get('questions', []),
                checklist=result.get('checklist', []),
                roadmap=result.get('roadmap', {}),
                file_type=filename.rsplit('.', 1)[1].lower(),
                file_size=os.path.getsize(filepath),
                case_id=case.id
            )
            db.session.add(report)
            db.session.commit()
            
            flash('FIR analyzed successfully!', 'success')
            return redirect(url_for('routes.view_report', report_id=report.report_id))
            
        except Exception as e:
            db.session.rollback()
            flash(f'Error: {str(e)}', 'danger')
            return redirect(request.url)
    
    return render_template('upload.html')

# ============ VIEW REPORT ============
@routes_bp.route('/report/<report_id>')
@login_required
def view_report(report_id):
    report = Report.query.filter_by(report_id=report_id).first_or_404()
    if report.case.user_id != current_user.id:
        flash('Access denied', 'danger')
        return redirect(url_for('routes.dashboard'))
    return render_template('result.html', report=report)

# ============ DOWNLOAD REPORT ============
@routes_bp.route('/download/<report_id>')
@login_required
def download_report(report_id):
    report = Report.query.filter_by(report_id=report_id).first_or_404()
    if report.case.user_id != current_user.id:
        flash('Access denied', 'danger')
        return redirect(url_for('routes.dashboard'))
    
    generator = ReportGenerator()
    pdf_path = generator.generate(report)
    if pdf_path and os.path.exists(pdf_path):
        return send_file(pdf_path, as_attachment=True)
    flash('Error generating report', 'danger')
    return redirect(url_for('routes.view_report', report_id=report_id))

# ============ LIST CASES ============
@routes_bp.route('/cases')
@login_required
def list_cases():
    cases = Case.query.filter_by(user_id=current_user.id).order_by(Case.created_at.desc()).all()
    return render_template('cases.html', cases=cases)

# ============ VIEW CASE ============
@routes_bp.route('/case/<case_id>')
@login_required
def view_case(case_id):
    case = Case.query.filter_by(case_id=case_id).first_or_404()
    if case.user_id != current_user.id:
        flash('Access denied', 'danger')
        return redirect(url_for('routes.dashboard'))
    return render_template('case_detail.html', case=case)