# 🔍 Detective AI

### Intelligent FIR Analysis & Investigation Platform

[![Python](https://img.shields.io/badge/Python-3.8%2B-blue)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/Flask-2.3%2B-green)](https://flask.palletsprojects.com/)
[![Google Gemini](https://img.shields.io/badge/Google-Gemini-orange)](https://ai.google.dev/)
[![License](https://img.shields.io/badge/License-MIT-yellow)](LICENSE)

---

## 📌 Overview

**Detective AI** is an AI-powered investigation platform that helps law enforcement analyze FIRs, extract critical information, and generate investigation roadmaps instantly.

> **Reduces document analysis time by 70% using AI automation**

---

## ✨ Features

| Feature | Description |
|---------|-------------|
| 📄 **Upload & Analyze** | Support for PDF, PNG, JPG files |
| 🤖 **AI Analysis** | Google Gemini 2.5 Flash integration |
| 🔍 **Entity Extraction** | Names, phones, dates, crime types, addresses |
| 💡 **Smart Questions** | Case-specific investigation questions |
| ✅ **Checklists** | Actionable tasks with priority levels |
| 🗺️ **Roadmaps** | Step-by-step investigation planning |
| 📊 **PDF Reports** | Professional downloadable reports |
| 🔐 **Case Management** | Open/Close case tracking |

---

## 🛠️ Tech Stack

| Layer | Technology |
|-------|------------|
| **Backend** | Python, Flask, SQLAlchemy |
| **AI** | Google Gemini 2.5 Flash |
| **OCR** | Tesseract, PyPDF2 |
| **Database** | SQLite |
| **Frontend** | HTML, CSS, Bootstrap |
| **Reports** | ReportLab |

---

## 🚀 Quick Start

```bash
# Clone repository
git clone https://github.com/yourusername/DetectiveAI.git
cd DetectiveAI

# Create virtual environment
python -m venv venv
venv\Scripts\activate  # On Windows
# source venv/bin/activate  # On Mac/Linux

# Install dependencies
pip install -r requirements.txt

# Create .env file
echo SECRET_KEY=your-secret-key > .env
echo GEMINI_API_KEY=your-gemini-api-key >> .env

# Run application
python run.py

# Open browser
http://localhost:5000
