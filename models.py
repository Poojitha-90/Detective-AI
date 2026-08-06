from app import db
from flask_login import UserMixin
from datetime import datetime
import uuid

class User(UserMixin, db.Model):
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(100), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    full_name = db.Column(db.String(100))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    cases = db.relationship('Case', backref='officer', lazy=True)
    
    def get_id(self):
        return str(self.id)

class Case(db.Model):
    __tablename__ = 'cases'
    
    id = db.Column(db.Integer, primary_key=True)
    case_id = db.Column(db.String(50), unique=True, nullable=False, default=lambda: str(uuid.uuid4())[:8])
    title = db.Column(db.String(200))
    fir_number = db.Column(db.String(50))
    description = db.Column(db.Text)
    status = db.Column(db.String(50), default='Open')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Foreign Keys
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    
    # Relationships
    reports = db.relationship('Report', backref='case', lazy=True, cascade='all, delete-orphan')

class Report(db.Model):
    __tablename__ = 'reports'
    
    id = db.Column(db.Integer, primary_key=True)
    report_id = db.Column(db.String(50), unique=True, nullable=False, default=lambda: str(uuid.uuid4())[:8])
    title = db.Column(db.String(200))
    
    # Content
    original_file = db.Column(db.String(200))
    extracted_text = db.Column(db.Text)
    summary = db.Column(db.Text)
    
    # Analysis
    entities = db.Column(db.JSON)
    questions = db.Column(db.JSON)
    checklist = db.Column(db.JSON)
    roadmap = db.Column(db.JSON)
    
    # Metadata
    file_type = db.Column(db.String(50))
    file_size = db.Column(db.Integer)
    analysis_date = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Foreign Keys
    case_id = db.Column(db.Integer, db.ForeignKey('cases.id'))