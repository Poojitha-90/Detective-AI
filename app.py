from flask import Flask, render_template, request, redirect, url_for, flash, send_file
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from datetime import datetime
import os
import json
import re
import PyPDF2
import pytesseract
from PIL import Image
from pdf2image import convert_from_path
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.units import inch
from dotenv import load_dotenv

load_dotenv()

# ============ APP CONFIG ============
app = Flask(__name__)
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'dev-key')
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///investigation.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
import os

# Get the absolute path of the current directory
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

app.config['UPLOAD_FOLDER'] = os.path.join(BASE_DIR, 'uploads')
app.config['REPORT_FOLDER'] = os.path.join(BASE_DIR, 'reports')
# Create necessary directories
for folder in [app.config['UPLOAD_FOLDER'], app.config['REPORT_FOLDER']]:
    os.makedirs(folder, exist_ok=True)
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024

# Create directories
for folder in ['uploads', 'reports']:
    os.makedirs(folder, exist_ok=True)

# ============ DATABASE ============
db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'

# ============ MODELS ============
class User(UserMixin, db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(100), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    full_name = db.Column(db.String(100))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    cases = db.relationship('Case', backref='officer', lazy=True)

class Case(db.Model):
    __tablename__ = 'cases'
    id = db.Column(db.Integer, primary_key=True)
    case_id = db.Column(db.String(50), unique=True, nullable=False)
    title = db.Column(db.String(200))
    fir_number = db.Column(db.String(50))
    description = db.Column(db.Text)
    status = db.Column(db.String(50), default='Open')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    closed_at = db.Column(db.DateTime, nullable=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    reports = db.relationship('Report', backref='case', lazy=True, cascade='all, delete-orphan')

class Report(db.Model):
    __tablename__ = 'reports'
    id = db.Column(db.Integer, primary_key=True)
    report_id = db.Column(db.String(50), unique=True, nullable=False)
    title = db.Column(db.String(200))
    original_file = db.Column(db.String(200))
    extracted_text = db.Column(db.Text)
    summary = db.Column(db.Text)
    entities = db.Column(db.JSON)
    questions = db.Column(db.JSON)
    checklist = db.Column(db.JSON)
    roadmap = db.Column(db.JSON)
    file_type = db.Column(db.String(50))
    file_size = db.Column(db.Integer)
    analysis_date = db.Column(db.DateTime, default=datetime.utcnow)
    case_id = db.Column(db.Integer, db.ForeignKey('cases.id'))

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# ============ SERVICES ============
class EntityExtractor:
    def extract(self, text):
        entities = {
            'names': self._extract_names(text),
            'phones': self._extract_phones(text),
            'dates': self._extract_dates(text),
            'crime_types': self._extract_crime_types(text),
            'addresses': self._extract_addresses(text),
            'vehicles': self._extract_vehicles(text),
            'amounts': self._extract_amounts(text)
        }
        return entities
    
    def _extract_names(self, text):
        patterns = [
            r'\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)+\b',
            r'\bMr\.\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*\b',
            r'\bMrs\.\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*\b',
            r'\bMs\.\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*\b'
        ]
        names = []
        for pattern in patterns:
            names.extend(re.findall(pattern, text))
        common_words = ['Total', 'Loss', 'Approximately', 'Section', 'Police', 'Station', 'District', 'State']
        names = [n for n in names if n not in common_words]
        return list(set(names))[:8]
    
    def _extract_phones(self, text):
        patterns = [r'\b[6-9]\d{9}\b', r'\b0[6-9]\d{9}\b', r'\b\+91[6-9]\d{9}\b', r'\b91[6-9]\d{9}\b']
        phones = []
        for pattern in patterns:
            phones.extend(re.findall(pattern, text))
        return list(set(phones))[:5]
    
    def _extract_dates(self, text):
        patterns = [
            r'\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b',
            r'\b\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{2,4}\b'
        ]
        dates = []
        for pattern in patterns:
            dates.extend(re.findall(pattern, text, re.IGNORECASE))
        return list(set(dates))[:5]
    
    def _extract_crime_types(self, text):
        crime_keywords = {
            'theft': ['theft', 'stolen', 'stealing', 'burglary', 'break-in'],
            'murder': ['murder', 'homicide', 'killing', 'death'],
            'assault': ['assault', 'attack', 'battery', 'physical'],
            'fraud': ['fraud', 'scam', 'cheating', 'forgery', 'embezzlement'],
            'cyber': ['cyber', 'online', 'digital', 'hacking', 'phishing'],
            'accident': ['accident', 'collision', 'crash', 'hit and run'],
            'kidnapping': ['kidnapping', 'abduction', 'kidnap']
        }
        found = []
        text_lower = text.lower()
        for crime, keywords in crime_keywords.items():
            for keyword in keywords:
                if keyword in text_lower:
                    found.append(crime)
                    break
        return list(set(found))[:5]
    
    def _extract_addresses(self, text):
        patterns = [
            r'\b\d{1,5}\s+(?:[A-Z][a-z]+\s+){1,5}(?:Street|St|Road|Rd|Lane|Ln|Colony|Nagar|Area)\b',
            r'\b(?:Near|Opposite|Behind|Beside)\s+[A-Z][a-z]+\s+[A-Z][a-z]+\b'
        ]
        addresses = []
        for pattern in patterns:
            addresses.extend(re.findall(pattern, text, re.IGNORECASE))
        return list(set(addresses))[:3]
    
    def _extract_vehicles(self, text):
        pattern = r'\b[A-Z]{2}\d{1,2}[A-Z]{1,2}\d{1,4}\b'
        return list(set(re.findall(pattern, text)))[:3]
    
    def _extract_amounts(self, text):
        patterns = [
            r'₹\s*\d+[\d,]*',
            r'Rs\.?\s*\d+[\d,]*',
            r'\d+[\d,]*\s*(?:lakh|crore|thousand|hundred)'
        ]
        amounts = []
        for pattern in patterns:
            amounts.extend(re.findall(pattern, text, re.IGNORECASE))
        return list(set(amounts))[:3]

class QuestionGenerator:
    def generate(self, text, entities):
        questions = [
            {'priority': 'High', 'category': 'Evidence', 'question': 'Has the crime scene been secured and documented?'},
            {'priority': 'High', 'category': 'Witness', 'question': 'Have all witnesses been identified and interviewed?'},
        ]
        
        crime_types = entities.get('crime_types', [])
        crime_text = ' '.join(crime_types).lower() if crime_types else ''
        
        if not crime_text:
            text_lower = text.lower()
            crime_keywords = ['theft', 'burglary', 'accident', 'cyber', 'fraud', 'murder', 'assault', 'kidnapping']
            for keyword in crime_keywords:
                if keyword in text_lower:
                    crime_text = keyword
                    break
        
        print(f"🔍 Detected Crime Type: {crime_text}")
        
        if 'theft' in crime_text or 'burglary' in crime_text:
            questions.extend([
                {'priority': 'High', 'category': 'Evidence', 'question': 'Have all stolen items been cataloged and valued?'},
                {'priority': 'High', 'category': 'Evidence', 'question': 'Has the point of entry been examined for fingerprints?'},
                {'priority': 'High', 'category': 'Suspects', 'question': 'Have nearby CCTV cameras been reviewed for suspects?'},
                {'priority': 'High', 'category': 'Evidence', 'question': 'Has forensic evidence (fingerprints, DNA) been collected?'},
                {'priority': 'Medium', 'category': 'Suspects', 'question': 'Has the vehicle seen at the scene been traced?'}
            ])
        
        if 'accident' in crime_text:
            questions.extend([
                {'priority': 'High', 'category': 'Evidence', 'question': 'Has the vehicle been inspected for damage?'},
                {'priority': 'High', 'category': 'Evidence', 'question': 'Have traffic signals and CCTV been reviewed?'},
                {'priority': 'High', 'category': 'Medical', 'question': 'Have medical reports been obtained for injuries?'},
                {'priority': 'High', 'category': 'Suspects', 'question': 'Has the driver been identified and traced?'},
                {'priority': 'Medium', 'category': 'Evidence', 'question': 'Have nearby shops/hospitals been checked for witnesses?'}
            ])
        
        if 'cyber' in crime_text or 'fraud' in crime_text:
            questions.extend([
                {'priority': 'High', 'category': 'Digital', 'question': 'Have all digital transactions been traced?'},
                {'priority': 'High', 'category': 'Digital', 'question': 'Has the IP address been traced to the suspect?'},
                {'priority': 'High', 'category': 'Digital', 'question': 'Have phone records and call logs been obtained?'},
                {'priority': 'High', 'category': 'Digital', 'question': 'Have financial institutions been notified to freeze accounts?'},
                {'priority': 'Medium', 'category': 'Digital', 'question': 'Has the device been sent for forensic examination?'}
            ])
        
        if 'murder' in crime_text:
            questions.extend([
                {'priority': 'High', 'category': 'Medical', 'question': 'Has a post-mortem been conducted?'},
                {'priority': 'High', 'category': 'Evidence', 'question': 'Has the weapon been recovered?'},
                {'priority': 'High', 'category': 'Witness', 'question': 'Have witnesses been checked for video evidence?'},
                {'priority': 'High', 'category': 'Suspects', 'question': 'Has the motive been identified?'},
                {'priority': 'Medium', 'category': 'Evidence', 'question': 'Have phone records of victim/suspects been obtained?'}
            ])
        
        seen = set()
        unique = []
        for q in questions:
            if q['question'] not in seen:
                seen.add(q['question'])
                unique.append(q)
        return unique[:15]

class ChecklistGenerator:
    def generate(self, text, entities):
        checklist = [
            {'task': 'Secure and preserve the crime scene', 'priority': 'Urgent', 'category': 'Scene'},
            {'task': 'Document all findings with photographs and videos', 'priority': 'High', 'category': 'Documentation'},
            {'task': 'Collect and preserve physical evidence', 'priority': 'High', 'category': 'Evidence'},
            {'task': 'Identify and interview witnesses', 'priority': 'High', 'category': 'Witness'},
        ]
        
        crime_types = entities.get('crime_types', [])
        crime_text = ' '.join(crime_types).lower() if crime_types else ''
        
        if not crime_text:
            text_lower = text.lower()
            crime_keywords = ['theft', 'burglary', 'accident', 'cyber', 'fraud', 'murder', 'assault', 'kidnapping']
            for keyword in crime_keywords:
                if keyword in text_lower:
                    crime_text = keyword
                    break
        
        if 'theft' in crime_text or 'burglary' in crime_text:
            checklist.extend([
                {'task': 'Catalog all stolen items with values', 'priority': 'High', 'category': 'Evidence'},
                {'task': 'Collect fingerprints from entry points', 'priority': 'High', 'category': 'Forensics'},
                {'task': 'Review CCTV footage from nearby buildings', 'priority': 'High', 'category': 'Evidence'},
                {'task': 'Check local pawn shops for stolen items', 'priority': 'Medium', 'category': 'Investigation'},
                {'task': 'Trace any vehicles seen at the scene', 'priority': 'Medium', 'category': 'Investigation'}
            ])
        
        if 'accident' in crime_text:
            checklist.extend([
                {'task': 'Obtain medical reports for injured', 'priority': 'High', 'category': 'Medical'},
                {'task': 'Inspect vehicle for damage assessment', 'priority': 'High', 'category': 'Evidence'},
                {'task': 'Review traffic signal data and CCTV', 'priority': 'High', 'category': 'Evidence'},
                {'task': 'Trace vehicle registration and owner', 'priority': 'High', 'category': 'Investigation'},
                {'task': 'Interview witnesses who saw the accident', 'priority': 'High', 'category': 'Witness'}
            ])
        
        if 'cyber' in crime_text or 'fraud' in crime_text:
            checklist.extend([
                {'task': 'Trace all financial transactions', 'priority': 'High', 'category': 'Digital'},
                {'task': 'Obtain IP address and location data', 'priority': 'High', 'category': 'Digital'},
                {'task': 'Freeze suspicious bank accounts', 'priority': 'High', 'category': 'Banking'},
                {'task': 'Obtain phone records and call logs', 'priority': 'High', 'category': 'Digital'},
                {'task': 'Send device for forensic examination', 'priority': 'Medium', 'category': 'Forensics'},
                {'task': 'Alert financial institutions about fraud', 'priority': 'High', 'category': 'Banking'}
            ])
        
        if 'murder' in crime_text:
            checklist.extend([
                {'task': 'Conduct post-mortem examination', 'priority': 'Urgent', 'category': 'Medical'},
                {'task': 'Search for and recover weapon', 'priority': 'High', 'category': 'Evidence'},
                {'task': 'Check victim\'s phone and social media', 'priority': 'High', 'category': 'Digital'},
                {'task': 'Identify and interview all suspects', 'priority': 'High', 'category': 'Suspects'},
                {'task': 'Collect DNA and forensic evidence', 'priority': 'High', 'category': 'Forensics'},
                {'task': 'Establish timeline of events', 'priority': 'High', 'category': 'Investigation'}
            ])
        
        seen = set()
        unique = []
        for c in checklist:
            if c['task'] not in seen:
                seen.add(c['task'])
                unique.append(c)
        
        priority_order = {'Urgent': 0, 'High': 1, 'Medium': 2, 'Low': 3}
        unique.sort(key=lambda x: priority_order.get(x['priority'], 4))
        return unique[:15]

class RoadmapGenerator:
    def generate(self, text, entities):
        return {
            'phases': [
                {
                    'phase': 'Phase 1: Initial Response',
                    'timeline': 'Day 1-2',
                    'tasks': ['Secure crime scene', 'Initial assessment', 'Assign investigation team'],
                    'status': 'pending'
                },
                {
                    'phase': 'Phase 2: Evidence Collection',
                    'timeline': 'Day 3-7',
                    'tasks': ['Collect physical evidence', 'Gather CCTV footage', 'Record witness statements'],
                    'status': 'pending'
                },
                {
                    'phase': 'Phase 3: Investigation',
                    'timeline': 'Week 2-3',
                    'tasks': ['Analyze collected evidence', 'Interview suspects', 'Conduct forensic analysis'],
                    'status': 'pending'
                },
                {
                    'phase': 'Phase 4: Report & Action',
                    'timeline': 'Week 4',
                    'tasks': ['Compile all findings', 'Prepare investigation report', 'Submit recommendations'],
                    'status': 'pending'
                }
            ]
        }

class PDFReader:
    def extract_text(self, filepath):
        try:
            text = ""
            with open(filepath, 'rb') as f:
                reader = PyPDF2.PdfReader(f)
                for page in reader.pages:
                    text += page.extract_text() + "\n"
            if len(text.strip()) < 50:
                return self._ocr_pdf(filepath)
            return text
        except:
            return self._ocr_pdf(filepath)
    
    def _ocr_pdf(self, filepath):
        try:
            images = convert_from_path(filepath)
            text = ""
            for img in images:
                text += pytesseract.image_to_string(img) + "\n"
            return text
        except:
            return "Could not extract text from PDF."

class OCRService:
    def extract_text(self, filepath):
        try:
            img = Image.open(filepath)
            return pytesseract.image_to_string(img)
        except:
            return "Could not extract text from image."

class ReportGenerator:
    def generate(self, report):
        try:
            filename = f"report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
            filepath = os.path.join(app.config['REPORT_FOLDER'], filename)
            
            doc = SimpleDocTemplate(filepath, pagesize=letter)
            styles = getSampleStyleSheet()
            
            title_style = ParagraphStyle('Title', parent=styles['Heading1'], fontSize=24, textColor=colors.darkblue, alignment=1, spaceAfter=30)
            heading_style = ParagraphStyle('Heading', parent=styles['Heading2'], fontSize=16, textColor=colors.darkblue, spaceAfter=12)
            
            story = []
            
            story.append(Paragraph("Investigation Report", title_style))
            story.append(Paragraph(f"Generated: {datetime.now().strftime('%B %d, %Y %H:%M')}", styles['Normal']))
            story.append(Spacer(1, 0.3*inch))
            
            story.append(Paragraph("Case Details", heading_style))
            story.append(Paragraph(f"Case Title: {report.case.title}", styles['Normal']))
            story.append(Paragraph(f"Case ID: {report.case.case_id}", styles['Normal']))
            story.append(Paragraph(f"FIR Number: {report.case.fir_number or 'N/A'}", styles['Normal']))
            story.append(Paragraph(f"Status: {report.case.status}", styles['Normal']))
            story.append(Paragraph(f"Created: {report.case.created_at.strftime('%Y-%m-%d %H:%M')}", styles['Normal']))
            story.append(Spacer(1, 0.3*inch))
            
            if report.summary:
                story.append(Paragraph("Summary", heading_style))
                story.append(Paragraph(report.summary, styles['Normal']))
                story.append(Spacer(1, 0.3*inch))
            
            if report.entities:
                story.append(Paragraph("Extracted Information", heading_style))
                entities = report.entities if isinstance(report.entities, dict) else json.loads(report.entities)
                entity_names = {'names': 'Names', 'phones': 'Phone Numbers', 'dates': 'Dates', 
                               'crime_types': 'Crime Types', 'addresses': 'Addresses', 
                               'vehicles': 'Vehicles', 'amounts': 'Amounts'}
                for key, label in entity_names.items():
                    if entities.get(key):
                        value = ', '.join(str(v) for v in entities[key][:5])
                        story.append(Paragraph(f"{label}: {value}", styles['Normal']))
                        story.append(Spacer(1, 0.1*inch))
                story.append(Spacer(1, 0.3*inch))
            
            if report.questions:
                story.append(Paragraph("Investigation Questions", heading_style))
                questions = report.questions if isinstance(report.questions, list) else json.loads(report.questions)
                for i, q in enumerate(questions[:15], 1):
                    story.append(Paragraph(f"{i}. [{q.get('priority', 'Medium')}] {q.get('category', 'General')}: {q.get('question', '')}", styles['Normal']))
                    story.append(Spacer(1, 0.1*inch))
                story.append(Spacer(1, 0.3*inch))
            
            if report.checklist:
                story.append(Paragraph("Investigation Checklist", heading_style))
                checklist = report.checklist if isinstance(report.checklist, list) else json.loads(report.checklist)
                for i, c in enumerate(checklist[:15], 1):
                    story.append(Paragraph(f"{i}. [{c.get('priority', 'Medium')}] {c.get('category', 'General')}: {c.get('task', '')}", styles['Normal']))
                    story.append(Spacer(1, 0.1*inch))
                story.append(Spacer(1, 0.3*inch))
            
            if report.roadmap:
                story.append(Paragraph("Investigation Roadmap", heading_style))
                roadmap = report.roadmap if isinstance(report.roadmap, dict) else json.loads(report.roadmap)
                for phase in roadmap.get('phases', []):
                    story.append(Paragraph(f"• {phase.get('phase', 'Phase')} - {phase.get('timeline', 'N/A')}", styles['Normal']))
                    for task in phase.get('tasks', []):
                        story.append(Paragraph(f"  - {task}", styles['Normal']))
                    story.append(Spacer(1, 0.1*inch))
            
            story.append(Spacer(1, 0.5*inch))
            story.append(Paragraph("This is a computer-generated report.", styles['Italic']))
            story.append(Paragraph("Generated by AI Investigation Assistant", styles['Italic']))
            
            doc.build(story)
            return filepath
        except Exception as e:
            print(f"Report error: {e}")
            return None

class FIRAnalyzer:
    def __init__(self):
        self.entity_extractor = EntityExtractor()
        self.question_generator = QuestionGenerator()
        self.checklist_generator = ChecklistGenerator()
        self.roadmap_generator = RoadmapGenerator()
        self.pdf_reader = PDFReader()
        self.ocr = OCRService()
    
    def analyze(self, filepath, filename):
        ext = filename.rsplit('.', 1)[1].lower()
        text = self.pdf_reader.extract_text(filepath) if ext == 'pdf' else self.ocr.extract_text(filepath)
        entities = self.entity_extractor.extract(text)
        questions = self.question_generator.generate(text, entities)
        checklist = self.checklist_generator.generate(text, entities)
        roadmap = self.roadmap_generator.generate(text, entities)
        
        crime_text = ', '.join(entities.get('crime_types', ['Unknown crime']))
        summary = f"Analysis of {filename}. Crime type(s): {crime_text}."
        
        return {
            'extracted_text': text,
            'summary': summary,
            'entities': entities,
            'questions': questions,
            'checklist': checklist,
            'roadmap': roadmap
        }

# ============ ROUTES ============
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        user = User.query.filter_by(username=request.form.get('username')).first()
        if user and check_password_hash(user.password_hash, request.form.get('password')):
            login_user(user, remember=True)
            flash('Logged in successfully!', 'success')
            return redirect(url_for('dashboard'))
        flash('Invalid credentials', 'danger')
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        if User.query.filter_by(username=request.form.get('username')).first():
            flash('Username already exists', 'danger')
            return render_template('register.html')
        
        if User.query.filter_by(email=request.form.get('email')).first():
            flash('Email already registered', 'danger')
            return render_template('register.html')
        
        user = User(
            username=request.form.get('username'),
            email=request.form.get('email'),
            password_hash=generate_password_hash(request.form.get('password')),
            full_name=request.form.get('full_name')
        )
        db.session.add(user)
        db.session.commit()
        flash('Registration successful!', 'success')
        return redirect(url_for('login'))
    return render_template('register.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Logged out.', 'info')
    return redirect(url_for('index'))

@app.route('/dashboard')
@login_required
def dashboard():
    cases = Case.query.filter_by(user_id=current_user.id).order_by(Case.created_at.desc()).limit(5).all()
    stats = {
        'total': Case.query.filter_by(user_id=current_user.id).count(),
        'open': Case.query.filter_by(user_id=current_user.id, status='Open').count(),
        'reports': Report.query.join(Case).filter(Case.user_id == current_user.id).count()
    }
    return render_template('dashboard.html', cases=cases, stats=stats)

@app.route('/upload', methods=['GET', 'POST'])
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
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(filepath)
            
            case = Case(
                case_id=f"CAS{datetime.now().strftime('%Y%m%d%H%M%S')}",
                title=request.form.get('title', 'Untitled Case'),
                fir_number=request.form.get('fir_number', ''),
                description=request.form.get('description', ''),
                user_id=current_user.id
            )
            db.session.add(case)
            db.session.flush()
            
            analyzer = FIRAnalyzer()
            result = analyzer.analyze(filepath, filename)
            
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
            return redirect(url_for('view_report', report_id=report.report_id))
        except Exception as e:
            db.session.rollback()
            flash(f'Error: {str(e)}', 'danger')
            return redirect(request.url)
    
    return render_template('upload.html')

@app.route('/report/<report_id>')
@login_required
def view_report(report_id):
    report = Report.query.filter_by(report_id=report_id).first_or_404()
    if report.case.user_id != current_user.id:
        flash('Access denied', 'danger')
        return redirect(url_for('dashboard'))
    return render_template('result.html', report=report)

@app.route('/download/<report_id>')
@login_required
def download_report(report_id):
    report = Report.query.filter_by(report_id=report_id).first_or_404()
    if report.case.user_id != current_user.id:
        flash('Access denied', 'danger')
        return redirect(url_for('dashboard'))
    
    generator = ReportGenerator()
    pdf_path = generator.generate(report)
    if pdf_path and os.path.exists(pdf_path):
        return send_file(pdf_path, as_attachment=True)
    flash('Error generating report', 'danger')
    return redirect(url_for('view_report', report_id=report_id))

@app.route('/cases')
@login_required
def list_cases():
    cases = Case.query.filter_by(user_id=current_user.id).order_by(Case.created_at.desc()).all()
    return render_template('cases.html', cases=cases)

@app.route('/case/<case_id>')
@login_required
def view_case(case_id):
    case = Case.query.filter_by(case_id=case_id).first_or_404()
    if case.user_id != current_user.id:
        flash('Access denied', 'danger')
        return redirect(url_for('dashboard'))
    return render_template('case_detail.html', case=case)

@app.route('/case/<case_id>/close', methods=['POST'])
@login_required
def close_case(case_id):
    case = Case.query.filter_by(case_id=case_id).first_or_404()
    if case.user_id != current_user.id:
        flash('Access denied', 'danger')
        return redirect(url_for('dashboard'))
    
    case.status = 'Closed'
    case.closed_at = datetime.utcnow()
    db.session.commit()
    flash(f'Case {case.case_id} closed successfully!', 'success')
    return redirect(url_for('view_case', case_id=case.case_id))

@app.route('/case/<case_id>/reopen', methods=['POST'])
@login_required
def reopen_case(case_id):
    case = Case.query.filter_by(case_id=case_id).first_or_404()
    if case.user_id != current_user.id:
        flash('Access denied', 'danger')
        return redirect(url_for('dashboard'))
    
    case.status = 'Open'
    case.closed_at = None
    db.session.commit()
    flash(f'Case {case.case_id} reopened!', 'success')
    return redirect(url_for('view_case', case_id=case.case_id))

# ============ CREATE TABLES ============
with app.app_context():
    import os
    
    db_path = 'investigation.db'
    
    # Force delete old database to ensure clean schema
    if os.path.exists(db_path):
        print("⚠️ Old database detected. Deleting to apply new schema...")
        os.remove(db_path)
        print("✅ Old database removed!")
    
    # Create fresh database with all columns
    db.create_all()
    print("✅ Fresh database created with all columns (updated_at, closed_at)!")
    print("✅ Database ready!")

if __name__ == '__main__':
    import os
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)
