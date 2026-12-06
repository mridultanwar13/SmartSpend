import os
import sqlite3
import pandas as pd
from PyPDF2 import PdfReader
from flask import Flask, render_template, request, redirect, url_for, flash
from werkzeug.utils import secure_filename
import re
import random
from datetime import datetime

app = Flask(__name__)
app.secret_key = "super_secret_key"
UPLOAD_FOLDER = 'uploads'
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# --- Database Setup ---
def init_db():
    conn = sqlite3.connect('expenses.db')
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT,
            description TEXT,
            category TEXT,
            amount REAL
        )
    ''')
    conn.commit()
    conn.close()

# --- AI Analytics Engine (Simulated for Demo) ---
def generate_ai_insights(transactions, total_spent):
    if not transactions:
        return []
        
    insights = []
    
    # 1. Burn Rate Predictor
    if total_spent > 15000:
        insights.append({
            "type": "warning",
            "title": "Burn Rate Alert",
            "message": f"At your current velocity, you are trending 18% over your monthly student budget. Cut daily expenses by ₹250 to stabilize."
        })
        
    # 2. Roast Mode (Behavioral)
    food_spent = sum(t[3] for t in transactions if t[2] == 'Food')
    if food_spent > 1000:
        insights.append({
            "type": "roast",
            "title": "AI Roast Mode Activated 🔥",
            "message": f"Bhai, ₹{food_spent} on outside food? Your kitchen is literally right there. You could have bought premium API credits instead of all that Zomato."
        })
        
    # 3. Micro-Leak Detector
    misc_transactions = [t for t in transactions if t[2] == 'Miscellaneous']
    if len(misc_transactions) > 5:
        insights.append({
            "type": "insight",
            "title": "Micro-Leak Detected",
            "message": f"Found {len(misc_transactions)} small recurring UPI payments. These 'invisible' ₹20-₹50 charges are draining your Hackathon Sinking Fund."
        })

    # Default if nothing triggers
    if not insights:
         insights.append({
            "type": "success",
            "title": "Spending Optimized",
            "message": "Your financial patterns are stable. No major anomalies detected this week."
        })
         
    return insights

# --- Categorization & Parsing ---
def categorize_transaction(description):
    desc_lower = str(description).lower()
    rules = {
        'food': ['zomato', 'swiggy', 'starbucks', 'cafe', 'restaurant', 'mcdonalds', 'blinkit', 'daalchini', 'bikaner'],
        'subscription': ['netflix', 'spotify', 'amazon prime', 'hotstar', 'apple', 'crunchyroll', 'google play'],
        'transport': ['uber', 'ola', 'irctc', 'metro', 'fuel'],
        'shopping': ['amazon', 'flipkart', 'myntra', 'zara']
    }
    for category, keywords in rules.items():
        if any(keyword in desc_lower for keyword in keywords):
            return category.capitalize()
    return 'Miscellaneous'

def parse_csv(filepath):
    df = pd.read_csv(filepath)
    transactions = []
    for _, row in df.iterrows():
        try:
            date_raw = str(row.get('Date(Value Date)', row.get('Date', 'Unknown')))
            date = date_raw.split('\n')[0].strip() if pd.notna(date_raw) else 'Unknown'
            desc = str(row.get('Particulars', row.get('Description', 'Unknown')))
            
            debit_raw = row.get('Debit(Rs)', 0.0)
            debit_str = str(debit_raw).replace(',', '').strip()
            amount = float(debit_str) if debit_str and debit_str != 'nan' else 0.0
            
            if amount > 0:
                category = categorize_transaction(desc)
                clean_desc = re.sub(r'UPI/\d+/[A-Z]+/', '', desc).split('/')[0]
                clean_desc = clean_desc.replace('COMMUNIC/uti/payment o', 'Utility Payment').replace('LiteTopup', 'Mobile Recharge')
                transactions.append((date, clean_desc, category, amount))
        except Exception:
            continue 
    return transactions

def parse_pdf(filepath):
    transactions = []
    reader = PdfReader(filepath)
    date_pattern = re.compile(r'(\d{2}-[a-zA-Z]{3}-\d{2})')
    
    for page in reader.pages:
        text = page.extract_text()
        if text:
            lines = text.split('\n')
            current_date = None
            
            for line in lines:
                date_match = date_pattern.search(line)
                if date_match:
                    current_date = date_match.group(1)
                
                if current_date and ('UPI/' in line or 'Transfer' in line):
                    amounts = re.findall(r'[\d,]+\.\d{2}', line)
                    if amounts:
                        amount = float(amounts[0].replace(',', ''))
                        desc = line
                        if 'UPI/' in line:
                            try:
                                desc = line.split('UPI/')[1].split('/')[2]
                            except IndexError:
                                desc = "UPI Transfer"
                                
                        category = categorize_transaction(desc)
                        transactions.append((current_date, desc.strip(), category, amount))
                        current_date = None 
                        
    return transactions

# --- Routes ---
@app.route('/')
def index():
    conn = sqlite3.connect('expenses.db')
    c = conn.cursor()
    c.execute("SELECT date, description, category, amount FROM transactions ORDER BY id DESC")
    transactions = c.fetchall()
    
    c.execute("SELECT SUM(amount) FROM transactions")
    total_spent = c.fetchone()[0] or 0.0
    conn.close()
    
    insights = generate_ai_insights(transactions, total_spent)
    
    return render_template('index.html', transactions=transactions, total_spent=total_spent, insights=insights)

@app.route('/upload', methods=['POST'])
def upload_file():
    if 'file' not in request.files:
        flash('No file part')
        return redirect(request.url)
    file = request.files['file']
    if file.filename == '':
        flash('No selected file')
        return redirect(url_for('index'))
    if file:
        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath)
        
        parsed_data = []
        if filename.endswith('.csv'):
            parsed_data = parse_csv(filepath)
        elif filename.endswith('.pdf'):
            parsed_data = parse_pdf(filepath)
            
        if parsed_data:
            conn = sqlite3.connect('expenses.db')
            c = conn.cursor()
            # Clear old data for a fresh demo
            c.execute('DELETE FROM transactions')
            c.executemany('INSERT INTO transactions (date, description, category, amount) VALUES (?, ?, ?, ?)', parsed_data)
            conn.commit()
            conn.close()
            flash(f'Successfully parsed {len(parsed_data)} transactions!')
        else:
            flash('Could not extract any valid transactions. Please check your file format.')
            
        return redirect(url_for('index'))

@app.route('/clear')
def clear_db():
    conn = sqlite3.connect('expenses.db')
    c = conn.cursor()
    c.execute('DELETE FROM transactions')
    conn.commit()
    conn.close()
    return redirect(url_for('index'))

if __name__ == '__main__':
    init_db()
    app.run(debug=True)