import os
import re
import json
import PyPDF2
import pytesseract
from PIL import Image
from pdf2image import convert_from_path
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.units import inch
from datetime import datetime
import google.generativeai as genai
from dotenv import load_dotenv

load_dotenv()

# ============ GEMINI AI SERVICE ============
class GeminiService:
    def __init__(self):
        self.api_key = os.getenv('GEMINI_API_KEY')
        if self.api_key:
            try:
                genai.configure(api_key=self.api_key)
                self.model = genai.GenerativeModel('gemini-2.5-flash')
                print("✅ Gemini API connected successfully!")
            except Exception as e:
                print(f"⚠️ Gemini API connection failed: {e}")
                self.model = None
        else:
            print("⚠️ GEMINI_API_KEY not set. Using mock mode.")
            self.model = None
    
    def analyze_fir(self, text):
        """Analyze FIR text using Gemini 2.5 Flash"""
        if not self.model:
            return self._mock_analysis(text)
        
        try:
            prompt = f"""
            Analyze the following FIR (First Information Report) and provide:

            1. A clear summary (2-3 paragraphs)
            2. Key people mentioned (names)
            3. Important dates mentioned
            4. Crime types identified (be specific)
            5. Location/address details
            6. 8-10 important investigation questions specific to this case
            7. A priority checklist for investigation (8-10 tasks)
            8. A detailed investigation roadmap with phases

            FIR Text:
            {text[:4000]}

            Format your response as JSON with these keys:
            {{
                "summary": "string",
                "names": ["name1", "name2"],
                "dates": ["date1", "date2"],
                "crime_types": ["crime1", "crime2"],
                "addresses": ["address1", "address2"],
                "questions": [
                    {{"priority": "High/Medium/Low", "category": "string", "question": "string"}}
                ],
                "checklist": [
                    {{"priority": "Urgent/High/Medium/Low", "category": "string", "task": "string"}}
                ],
                "roadmap_phases": [
                    {{
                        "phase": "string",
                        "timeline": "string",
                        "tasks": ["task1", "task2"]
                    }}
                ]
            }}
            """
            
            response = self.model.generate_content(prompt)
            result = self._parse_response(response.text)
            return result
            
        except Exception as e:
            print(f"Gemini API Error: {e}")
            return self._mock_analysis(text)
    
    def _parse_response(self, response_text):
        """Parse Gemini response"""
        try:
            # Try to extract JSON from response
            json_match = re.search(r'\{.*\}', response_text, re.DOTALL)
            if json_match:
                data = json.loads(json_match.group())
                return data
            return self._mock_analysis(response_text)
        except:
            return self._mock_analysis(response_text)
    
    def _mock_analysis(self, text):
        """Mock analysis when API is unavailable"""
        return {
            'summary': "⚠️ Gemini AI is not connected. Using mock analysis. To enable AI, set GEMINI_API_KEY in .env file.",
            'names': [],
            'dates': [],
            'crime_types': [],
            'addresses': [],
            'questions': [],
            'checklist': [],
            'roadmap_phases': []
        }

# ============ ENTITY EXTRACTOR ============
class EntityExtractor:
    def extract(self, text):
        """Extract entities from text using regex patterns"""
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
            matches = re.findall(pattern, text)
            names.extend(matches)
        # Remove duplicates and filter out common words
        common_words = ['Total', 'Loss', 'Approximately', 'Section', 'Police', 'Station', 'District', 'State']
        names = [n for n in names if n not in common_words]
        return list(set(names))[:8]
    
    def _extract_phones(self, text):
        patterns = [
            r'\b[6-9]\d{9}\b',
            r'\b0[6-9]\d{9}\b',
            r'\b\+91[6-9]\d{9}\b',
            r'\b91[6-9]\d{9}\b'
        ]
        phones = []
        for pattern in patterns:
            matches = re.findall(pattern, text)
            phones.extend(matches)
        return list(set(phones))[:5]
    
    def _extract_dates(self, text):
        patterns = [
            r'\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b',
            r'\b\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{2,4}\b',
            r'\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{1,2},?\s+\d{4}\b'
        ]
        dates = []
        for pattern in patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            dates.extend(matches)
        return list(set(dates))[:5]
    
    def _extract_crime_types(self, text):
        crime_keywords = {
            'theft': ['theft', 'stolen', 'stealing', 'burglary', 'break-in'],
            'robbery': ['robbery', 'robbed', 'mugging'],
            'murder': ['murder', 'homicide', 'killing', 'death'],
            'assault': ['assault', 'attack', 'battery', 'physical'],
            'fraud': ['fraud', 'scam', 'cheating', 'forgery', 'embezzlement'],
            'cyber': ['cyber', 'online', 'digital', 'hacking', 'phishing'],
            'accident': ['accident', 'collision', 'crash', 'hit and run'],
            'burglary': ['burglary', 'break-in', 'breaking'],
            'kidnapping': ['kidnapping', 'abduction', 'kidnap'],
            'dacoity': ['dacoity', 'robbery', 'gang'],
            'rape': ['rape', 'sexual assault'],
            'arson': ['arson', 'fire', 'burning']
        }
        
        found_crimes = []
        text_lower = text.lower()
        for crime, keywords in crime_keywords.items():
            for keyword in keywords:
                if keyword in text_lower:
                    found_crimes.append(crime)
                    break
        
        return list(set(found_crimes))[:5]
    
    def _extract_addresses(self, text):
        patterns = [
            r'\b\d{1,5}\s+(?:[A-Z][a-z]+\s+){1,5}(?:Street|St|Road|Rd|Lane|Ln|Avenue|Ave|Colony|Nagar|Area)\b',
            r'\b(?:Near|Opposite|Behind|Beside)\s+[A-Z][a-z]+\s+[A-Z][a-z]+\b',
            r'\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*\s+(?:Colony|Nagar|Layout)\s*[,]?\s*[A-Z][a-z]+\b'
        ]
        addresses = []
        for pattern in patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            addresses.extend(matches)
        return list(set(addresses))[:3]
    
    def _extract_vehicles(self, text):
        patterns = [
            r'\b[A-Z]{2}\d{1,2}[A-Z]{1,2}\d{1,4}\b',
            r'\b[A-Z]{2}\s+\d{1,2}\s+[A-Z]{1,2}\s+\d{1,4}\b',
            r'\b(?:car|vehicle|truck|bike|auto)\s+[A-Z]{2}\d{1,2}[A-Z]{1,2}\d{1,4}\b'
        ]
        vehicles = []
        for pattern in patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            vehicles.extend(matches)
        return list(set(vehicles))[:3]
    
    def _extract_amounts(self, text):
        patterns = [
            r'₹\s*\d+[\d,]*',
            r'Rs\.?\s*\d+[\d,]*',
            r'\d+[\d,]*\s*(?:lakh|crore|thousand|hundred)',
            r'\d+[\d,]*\s*(?:lakhs|crores|thousands|hundreds)'
        ]
        amounts = []
        for pattern in patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            amounts.extend(matches)
        return list(set(amounts))[:3]

# ============ DYNAMIC QUESTION GENERATOR ============
class QuestionGenerator:
    def generate(self, text, entities, ai_questions=None):
        """Generate investigation questions based on case type"""
        questions = []
        
        # Add AI-generated questions if available
        if ai_questions and len(ai_questions) > 0:
            questions.extend(ai_questions)
        
        # Always include these base questions
        base_questions = [
            {'priority': 'High', 'category': 'Evidence', 'question': 'Has the crime scene been secured and documented?'},
            {'priority': 'High', 'category': 'Witness', 'question': 'Have all witnesses been identified and interviewed?'},
        ]
        
        # Add base questions if not already present
        for bq in base_questions:
            if not any(q.get('question') == bq['question'] for q in questions):
                questions.append(bq)
        
        # Generate case-specific questions based on crime types
        crime_types = entities.get('crime_types', [])
        crime_text = ' '.join(crime_types).lower()
        
        # Theft/Burglary questions
        if 'theft' in crime_text or 'burglary' in crime_text:
            theft_questions = [
                {'priority': 'High', 'category': 'Evidence', 'question': 'Have all stolen items been cataloged and valued?'},
                {'priority': 'High', 'category': 'Evidence', 'question': 'Has the point of entry been examined for fingerprints?'},
                {'priority': 'High', 'category': 'Suspects', 'question': 'Have nearby CCTV cameras been reviewed for suspects?'},
                {'priority': 'High', 'category': 'Evidence', 'question': 'Has forensic evidence (fingerprints, DNA) been collected?'},
                {'priority': 'Medium', 'category': 'Suspects', 'question': 'Has the vehicle seen at the scene been traced?'}
            ]
            for q in theft_questions:
                if not any(question.get('question') == q['question'] for question in questions):
                    questions.append(q)
        
        # Accident/Hit and Run questions
        if 'accident' in crime_text or 'hit and run' in crime_text:
            accident_questions = [
                {'priority': 'High', 'category': 'Evidence', 'question': 'Has the vehicle been inspected for damage?'},
                {'priority': 'High', 'category': 'Evidence', 'question': 'Have traffic signals and CCTV been reviewed?'},
                {'priority': 'High', 'category': 'Medical', 'question': 'Have medical reports been obtained for injuries?'},
                {'priority': 'High', 'category': 'Suspects', 'question': 'Has the driver been identified and traced?'},
                {'priority': 'Medium', 'category': 'Evidence', 'question': 'Have nearby shops/hospitals been checked for witnesses?'}
            ]
            for q in accident_questions:
                if not any(question.get('question') == q['question'] for question in questions):
                    questions.append(q)
        
        # Cyber Crime questions
        if 'cyber' in crime_text or 'fraud' in crime_text:
            cyber_questions = [
                {'priority': 'High', 'category': 'Digital', 'question': 'Have all digital transactions been traced?'},
                {'priority': 'High', 'category': 'Digital', 'question': 'Has the IP address been traced to the suspect?'},
                {'priority': 'High', 'category': 'Digital', 'question': 'Have phone records and call logs been obtained?'},
                {'priority': 'High', 'category': 'Digital', 'question': 'Have financial institutions been notified to freeze accounts?'},
                {'priority': 'Medium', 'category': 'Digital', 'question': 'Has the device been sent for forensic examination?'}
            ]
            for q in cyber_questions:
                if not any(question.get('question') == q['question'] for question in questions):
                    questions.append(q)
        
        # Murder/Assault questions
        if 'murder' in crime_text or 'assault' in crime_text:
            murder_questions = [
                {'priority': 'High', 'category': 'Medical', 'question': 'Has a post-mortem been conducted?'},
                {'priority': 'High', 'category': 'Evidence', 'question': 'Has the weapon been recovered?'},
                {'priority': 'High', 'category': 'Witness', 'question': 'Have witnesses been checked for video evidence?'},
                {'priority': 'High', 'category': 'Suspects', 'question': 'Has the motive been identified?'},
                {'priority': 'Medium', 'category': 'Evidence', 'question': 'Have phone records of victim/suspects been obtained?'}
            ]
            for q in murder_questions:
                if not any(question.get('question') == q['question'] for question in questions):
                    questions.append(q)
        
        # Kidnapping questions
        if 'kidnapping' in crime_text or 'abduction' in crime_text:
            kidnapping_questions = [
                {'priority': 'High', 'category': 'Evidence', 'question': 'Has the missing person report been filed?'},
                {'priority': 'High', 'category': 'Evidence', 'question': 'Have all possible locations been searched?'},
                {'priority': 'High', 'category': 'Digital', 'question': 'Have phone records and location data been obtained?'},
                {'priority': 'High', 'category': 'Witness', 'question': 'Have family and friends been interviewed?'},
                {'priority': 'Medium', 'category': 'Media', 'question': 'Has media been alerted for public assistance?'}
            ]
            for q in kidnapping_questions:
                if not any(question.get('question') == q['question'] for question in questions):
                    questions.append(q)
        
        # Add questions based on named entities
        if entities.get('names'):
            for name in entities['names'][:3]:
                questions.append({
                    'priority': 'High',
                    'category': 'Witness',
                    'question': f'Has {name} provided a detailed statement about the incident?'
                })
        
        # Add questions based on addresses
        if entities.get('addresses'):
            for addr in entities['addresses'][:2]:
                questions.append({
                    'priority': 'Medium',
                    'category': 'Location',
                    'question': f'Has the location "{addr}" been thoroughly investigated?'
                })
        
        # Add questions based on vehicles
        if entities.get('vehicles'):
            for vehicle in entities['vehicles'][:2]:
                questions.append({
                    'priority': 'Medium',
                    'category': 'Evidence',
                    'question': f'Has the vehicle "{vehicle}" been traced and examined?'
                })
        
        # Remove duplicates based on question text
        seen = set()
        unique_questions = []
        for q in questions:
            if q['question'] not in seen:
                seen.add(q['question'])
                unique_questions.append(q)
        
        return unique_questions[:15]  # Limit to 15 questions

# ============ DYNAMIC CHECKLIST GENERATOR ============
class ChecklistGenerator:
    def generate(self, text, entities, ai_checklist=None):
        """Generate investigation checklist based on case type"""
        checklist = []
        
        # Add AI-generated checklist if available
        if ai_checklist and len(ai_checklist) > 0:
            checklist.extend(ai_checklist)
        
        # Always include these base tasks
        base_tasks = [
            {'task': 'Secure and preserve the crime scene', 'priority': 'Urgent', 'category': 'Scene'},
            {'task': 'Document all findings with photographs and videos', 'priority': 'High', 'category': 'Documentation'},
            {'task': 'Collect and preserve physical evidence', 'priority': 'High', 'category': 'Evidence'},
            {'task': 'Identify and interview witnesses', 'priority': 'High', 'category': 'Witness'},
        ]
        
        # Add base tasks if not already present
        for bt in base_tasks:
            if not any(c.get('task') == bt['task'] for c in checklist):
                checklist.append(bt)
        
        # Generate case-specific checklist based on crime types
        crime_types = entities.get('crime_types', [])
        crime_text = ' '.join(crime_types).lower()
        
        # Theft/Burglary checklist
        if 'theft' in crime_text or 'burglary' in crime_text:
            theft_tasks = [
                {'task': 'Catalog all stolen items with values', 'priority': 'High', 'category': 'Evidence'},
                {'task': 'Collect fingerprints from entry points', 'priority': 'High', 'category': 'Forensics'},
                {'task': 'Review CCTV footage from nearby buildings', 'priority': 'High', 'category': 'Evidence'},
                {'task': 'Check local pawn shops for stolen items', 'priority': 'Medium', 'category': 'Investigation'},
                {'task': 'Trace any vehicles seen at the scene', 'priority': 'Medium', 'category': 'Investigation'}
            ]
            for task in theft_tasks:
                if not any(c.get('task') == task['task'] for c in checklist):
                    checklist.append(task)
        
        # Accident checklist
        if 'accident' in crime_text:
            accident_tasks = [
                {'task': 'Obtain medical reports for injured', 'priority': 'High', 'category': 'Medical'},
                {'task': 'Inspect vehicle for damage assessment', 'priority': 'High', 'category': 'Evidence'},
                {'task': 'Review traffic signal data and CCTV', 'priority': 'High', 'category': 'Evidence'},
                {'task': 'Trace vehicle registration and owner', 'priority': 'High', 'category': 'Investigation'},
                {'task': 'Interview witnesses who saw the accident', 'priority': 'High', 'category': 'Witness'}
            ]
            for task in accident_tasks:
                if not any(c.get('task') == task['task'] for c in checklist):
                    checklist.append(task)
        
        # Cyber Crime checklist
        if 'cyber' in crime_text or 'fraud' in crime_text:
            cyber_tasks = [
                {'task': 'Trace all financial transactions', 'priority': 'High', 'category': 'Digital'},
                {'task': 'Obtain IP address and location data', 'priority': 'High', 'category': 'Digital'},
                {'task': 'Freeze suspicious bank accounts', 'priority': 'High', 'category': 'Banking'},
                {'task': 'Obtain phone records and call logs', 'priority': 'High', 'category': 'Digital'},
                {'task': 'Send device for forensic examination', 'priority': 'Medium', 'category': 'Forensics'},
                {'task': 'Alert financial institutions about fraud', 'priority': 'High', 'category': 'Banking'}
            ]
            for task in cyber_tasks:
                if not any(c.get('task') == task['task'] for c in checklist):
                    checklist.append(task)
        
        # Murder checklist
        if 'murder' in crime_text:
            murder_tasks = [
                {'task': 'Conduct post-mortem examination', 'priority': 'Urgent', 'category': 'Medical'},
                {'task': 'Search for and recover weapon', 'priority': 'High', 'category': 'Evidence'},
                {'task': 'Check victim\'s phone and social media', 'priority': 'High', 'category': 'Digital'},
                {'task': 'Identify and interview all suspects', 'priority': 'High', 'category': 'Suspects'},
                {'task': 'Collect DNA and forensic evidence', 'priority': 'High', 'category': 'Forensics'},
                {'task': 'Establish timeline of events', 'priority': 'High', 'category': 'Investigation'}
            ]
            for task in murder_tasks:
                if not any(c.get('task') == task['task'] for c in checklist):
                    checklist.append(task)
        
        # Remove duplicates
        seen = set()
        unique_checklist = []
        for c in checklist:
            if c['task'] not in seen:
                seen.add(c['task'])
                unique_checklist.append(c)
        
        # Sort by priority
        priority_order = {'Urgent': 0, 'High': 1, 'Medium': 2, 'Low': 3}
        unique_checklist.sort(key=lambda x: priority_order.get(x['priority'], 4))
        
        return unique_checklist[:15]

# ============ DYNAMIC ROADMAP GENERATOR ============
class RoadmapGenerator:
    def generate(self, text, entities, ai_phases=None):
        """Generate investigation roadmap based on case type"""
        roadmap = {'phases': []}
        
        # Use AI-generated phases if available
        if ai_phases and len(ai_phases) > 0:
            roadmap['phases'] = ai_phases
        else:
            # Default roadmap
            roadmap['phases'] = [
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
        
        # Enhance roadmap based on crime types
        crime_types = entities.get('crime_types', [])
        crime_text = ' '.join(crime_types).lower()
        
        # Customize phases based on crime type
        for phase in roadmap['phases']:
            if 'theft' in crime_text or 'burglary' in crime_text:
                if 'Evidence Collection' in phase['phase']:
                    phase['tasks'].append('Catalog stolen items')
                    phase['tasks'].append('Check local pawn shops')
                if 'Investigation' in phase['phase']:
                    phase['tasks'].append('Trace stolen items')
                    phase['tasks'].append('Analyze CCTV footage')
            
            if 'cyber' in crime_text or 'fraud' in crime_text:
                if 'Initial Response' in phase['phase']:
                    phase['tasks'].append('Freeze bank accounts')
                    phase['tasks'].append('Trace digital transactions')
                if 'Investigation' in phase['phase']:
                    phase['tasks'].append('Analyze digital evidence')
                    phase['tasks'].append('Trace IP addresses')
            
            if 'accident' in crime_text:
                if 'Initial Response' in phase['phase']:
                    phase['tasks'].append('Provide medical assistance')
                    phase['tasks'].append('Inspect vehicles')
                if 'Investigation' in phase['phase']:
                    phase['tasks'].append('Analyze accident reconstruction')
                    phase['tasks'].append('Check driver\'s license and insurance')
            
            if 'murder' in crime_text:
                if 'Initial Response' in phase['phase']:
                    phase['tasks'].append('Secure homicide scene')
                    phase['tasks'].append('Notify forensic team')
                if 'Evidence Collection' in phase['phase']:
                    phase['tasks'].append('Collect DNA evidence')
                    phase['tasks'].append('Search for murder weapon')
        
        return roadmap

# ============ PDF READER ============
class PDFReader:
    def extract_text(self, filepath):
        """Extract text from PDF with OCR fallback"""
        try:
            # Try direct text extraction
            text = ""
            with open(filepath, 'rb') as f:
                reader = PyPDF2.PdfReader(f)
                for page in reader.pages:
                    page_text = page.extract_text()
                    if page_text:
                        text += page_text + "\n"
            
            # If no text found, try OCR
            if len(text.strip()) < 50:
                return self._ocr_pdf(filepath)
            return text
        except Exception as e:
            print(f"PDF Error: {e}")
            return self._ocr_pdf(filepath)
    
    def _ocr_pdf(self, filepath):
        """OCR a scanned PDF"""
        try:
            images = convert_from_path(filepath)
            text = ""
            for img in images:
                text += pytesseract.image_to_string(img) + "\n"
            return text
        except Exception as e:
            print(f"OCR Error: {e}")
            return "Could not extract text from PDF."

# ============ OCR SERVICE ============
class OCRService:
    def extract_text(self, filepath):
        """Extract text from image using OCR"""
        try:
            img = Image.open(filepath)
            text = pytesseract.image_to_string(img)
            return text
        except Exception as e:
            print(f"OCR Error: {e}")
            return "Could not extract text from image."

# ============ REPORT GENERATOR ============
class ReportGenerator:
    def generate(self, report):
        """Generate PDF report"""
        try:
            filename = f"report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
            filepath = os.path.join('reports', filename)
            
            doc = SimpleDocTemplate(filepath, pagesize=letter)
            styles = getSampleStyleSheet()
            
            # Custom styles
            title_style = ParagraphStyle(
                'Title', 
                parent=styles['Heading1'], 
                fontSize=24, 
                textColor=colors.darkblue, 
                alignment=1, 
                spaceAfter=30
            )
            heading_style = ParagraphStyle(
                'Heading', 
                parent=styles['Heading2'], 
                fontSize=16, 
                textColor=colors.darkblue, 
                spaceAfter=12
            )
            subheading_style = ParagraphStyle(
                'SubHeading', 
                parent=styles['Heading3'], 
                fontSize=14, 
                textColor=colors.darkgreen, 
                spaceAfter=10
            )
            
            story = []
            
            # Title
            story.append(Paragraph("Investigation Report", title_style))
            story.append(Paragraph(f"Generated: {datetime.now().strftime('%B %d, %Y %H:%M')}", styles['Normal']))
            story.append(Spacer(1, 0.5*inch))
            
            # Summary
            if report.summary:
                story.append(Paragraph("Case Summary", heading_style))
                story.append(Paragraph(report.summary, styles['Normal']))
                story.append(Spacer(1, 0.3*inch))
            
            # Entities
            if report.entities:
                story.append(Paragraph("Extracted Information", heading_style))
                entities = report.entities if isinstance(report.entities, dict) else json.loads(report.entities)
                for key, values in entities.items():
                    if values:
                        story.append(Paragraph(f"{key.title()}: {', '.join(str(v) for v in values[:5])}", styles['Normal']))
                story.append(Spacer(1, 0.3*inch))
            
            # Questions
            if report.questions:
                story.append(Paragraph("Investigation Questions", heading_style))
                questions = report.questions if isinstance(report.questions, list) else json.loads(report.questions)
                for q in questions[:10]:
                    story.append(Paragraph(f"• {q.get('question', '')} - {q.get('priority', 'Medium')} Priority", styles['Normal']))
                story.append(Spacer(1, 0.3*inch))
            
            # Checklist
            if report.checklist:
                story.append(Paragraph("Investigation Checklist", heading_style))
                checklist = report.checklist if isinstance(report.checklist, list) else json.loads(report.checklist)
                for c in checklist[:10]:
                    story.append(Paragraph(f"• {c.get('task', '')} - {c.get('priority', 'Medium')} Priority", styles['Normal']))
                story.append(Spacer(1, 0.3*inch))
            
            # Build PDF
            doc.build(story)
            return filepath
            
        except Exception as e:
            print(f"Report generation error: {e}")
            return None

# ============ FIR ANALYZER (MAIN) ============
class FIRAnalyzer:
    def __init__(self):
        self.gemini = GeminiService()
        self.entity_extractor = EntityExtractor()
        self.question_generator = QuestionGenerator()
        self.checklist_generator = ChecklistGenerator()
        self.roadmap_generator = RoadmapGenerator()
        self.pdf_reader = PDFReader()
        self.ocr = OCRService()
    
    def analyze(self, filepath, filename):
        """Full analysis pipeline"""
        try:
            # Extract text
            ext = filename.rsplit('.', 1)[1].lower()
            if ext == 'pdf':
                text = self.pdf_reader.extract_text(filepath)
            else:
                text = self.ocr.extract_text(filepath)
            
            # Get AI analysis from Gemini
            ai_result = self.gemini.analyze_fir(text)
            
            # Extract entities using regex
            entities = self.entity_extractor.extract(text)
            
            # Merge AI entities with regex entities
            if ai_result.get('names'):
                entities['names'] = list(set(entities.get('names', []) + ai_result.get('names', [])))[:8]
            if ai_result.get('dates'):
                entities['dates'] = list(set(entities.get('dates', []) + ai_result.get('dates', [])))[:5]
            if ai_result.get('crime_types'):
                entities['crime_types'] = list(set(entities.get('crime_types', []) + ai_result.get('crime_types', [])))[:5]
            if ai_result.get('addresses'):
                entities['addresses'] = list(set(entities.get('addresses', []) + ai_result.get('addresses', [])))[:3]
            
            # Generate dynamic questions
            questions = self.question_generator.generate(
                text, 
                entities, 
                ai_result.get('questions', [])
            )
            
            # Generate dynamic checklist
            checklist = self.checklist_generator.generate(
                text, 
                entities, 
                ai_result.get('checklist', [])
            )
            
            # Generate roadmap
            roadmap = self.roadmap_generator.generate(
                text, 
                entities, 
                ai_result.get('roadmap_phases', [])
            )
            
            # Generate summary
            summary = ai_result.get('summary', '')
            if not summary:
                crime_text = ', '.join(entities.get('crime_types', ['Unknown crime']))
                summary = f"Analysis of {filename}. Crime type(s): {crime_text}. Please review the extracted information for details."
            
            return {
                'extracted_text': text,
                'summary': summary,
                'entities': entities,
                'questions': questions,
                'checklist': checklist,
                'roadmap': roadmap
            }
            
        except Exception as e:
            print(f"Analysis error: {e}")
            return {
                'extracted_text': "Error processing file",
                'summary': f"Error: {str(e)}",
                'entities': {},
                'questions': [],
                'checklist': [],
                'roadmap': {'phases': []}
            }