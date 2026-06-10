from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3, os, math
from collections import Counter

app = Flask(__name__)
app.secret_key = 'csit314-secret-key'
DB = 'talent.db'

# ---------- DB HELPERS ----------

def get_db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    c = conn.cursor()
    c.executescript('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT NOT NULL  -- 'candidate' or 'employer'
        );

        CREATE TABLE IF NOT EXISTS candidate_profiles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER UNIQUE NOT NULL,
            full_name TEXT,
            phone TEXT,
            education TEXT,
            major TEXT,
            years_experience INTEGER,
            skills TEXT,
            bio TEXT,
            FOREIGN KEY(user_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS job_postings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            job_title TEXT,
            company_name TEXT,
            description TEXT,
            required_education TEXT,
            required_skills TEXT,
            years_experience INTEGER,
            work_mode TEXT,
            location TEXT,
            FOREIGN KEY(user_id) REFERENCES users(id)
        );
    ''')
    conn.commit()
    conn.close()

# ---------- TF-IDF MATCHING ----------

def tokenize(text):
    if not text:
        return []
    return text.lower().replace(',', ' ').replace('.', ' ').split()

def tfidf_score(query_tokens, doc_tokens):
    if not query_tokens or not doc_tokens:
        return 0
    doc_freq = Counter(doc_tokens)
    score = 0
    for token in query_tokens:
        if token in doc_freq:
            tf = doc_freq[token] / len(doc_tokens)
            score += tf
    return score

def recommend_jobs_for_candidate(candidate, all_jobs, k=10):
    query = tokenize(
        f"{candidate['skills']} {candidate['major']} {candidate['education']} {candidate['bio']}"
    )
    scored = []
    for job in all_jobs:
        doc = tokenize(
            f"{job['job_title']} {job['description']} {job['required_skills']} {job['required_education']}"
        )
        s = tfidf_score(query, doc)
        scored.append((s, job))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [j for _, j in scored[:k] if _ > 0] or [j for _, j in scored[:k]]

def recommend_candidates_for_job(job, all_candidates, n=10):
    query = tokenize(
        f"{job['job_title']} {job['description']} {job['required_skills']} {job['required_education']}"
    )
    scored = []
    for c in all_candidates:
        doc = tokenize(
            f"{c['skills']} {c['major']} {c['education']} {c['bio']}"
        )
        s = tfidf_score(query, doc)
        scored.append((s, c))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [c for _, c in scored[:n] if _ > 0] or [c for _, c in scored[:n]]

# ---------- AUTH ROUTES ----------

@app.route('/')
def index():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    if session['role'] == 'candidate':
        return redirect(url_for('candidate_home'))
    return redirect(url_for('employer_home'))

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        email = request.form['email'].strip()
        password = request.form['password']
        role = request.form['role']
        conn = get_db()
        try:
            conn.execute('INSERT INTO users (email, password, role) VALUES (?, ?, ?)',
                         (email, password, role))
            conn.commit()
            flash('Account created! Please log in.', 'success')
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            flash('Email already registered.', 'error')
        finally:
            conn.close()
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email'].strip()
        password = request.form['password']
        conn = get_db()
        user = conn.execute('SELECT * FROM users WHERE email=? AND password=?',
                            (email, password)).fetchone()
        conn.close()
        if user:
            session['user_id'] = user['id']
            session['role'] = user['role']
            session['email'] = user['email']
            return redirect(url_for('index'))
        flash('Invalid email or password.', 'error')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

# ---------- CANDIDATE ROUTES ----------

@app.route('/candidate/home')
def candidate_home():
    if session.get('role') != 'candidate':
        return redirect(url_for('index'))
    keyword = request.args.get('q', '').strip()
    conn = get_db()
    if keyword:
        jobs = conn.execute(
            "SELECT j.*, u.email FROM job_postings j JOIN users u ON j.user_id=u.id "
            "WHERE j.description LIKE ?", (f'%{keyword}%',)
        ).fetchall()
    else:
        jobs = conn.execute(
            "SELECT j.*, u.email FROM job_postings j JOIN users u ON j.user_id=u.id"
        ).fetchall()
    conn.close()
    return render_template('candidate_home.html', jobs=jobs, keyword=keyword)

@app.route('/candidate/profile', methods=['GET', 'POST'])
def candidate_profile():
    if session.get('role') != 'candidate':
        return redirect(url_for('index'))
    conn = get_db()
    if request.method == 'POST':
        data = (
            request.form['full_name'], request.form['phone'],
            request.form['education'], request.form['major'],
            request.form['years_experience'], request.form['skills'],
            request.form['bio'], session['user_id']
        )
        existing = conn.execute('SELECT id FROM candidate_profiles WHERE user_id=?',
                                (session['user_id'],)).fetchone()
        if existing:
            conn.execute('''UPDATE candidate_profiles SET full_name=?, phone=?, education=?,
                major=?, years_experience=?, skills=?, bio=? WHERE user_id=?''', data)
        else:
            conn.execute('''INSERT INTO candidate_profiles
                (full_name, phone, education, major, years_experience, skills, bio, user_id)
                VALUES (?,?,?,?,?,?,?,?)''', data)
        conn.commit()
        flash('Profile saved!', 'success')
    profile = conn.execute('SELECT * FROM candidate_profiles WHERE user_id=?',
                           (session['user_id'],)).fetchone()
    conn.close()
    return render_template('candidate_profile.html', profile=profile)

@app.route('/candidate/recommendations')
def candidate_recommendations():
    if session.get('role') != 'candidate':
        return redirect(url_for('index'))
    conn = get_db()
    profile = conn.execute('SELECT * FROM candidate_profiles WHERE user_id=?',
                           (session['user_id'],)).fetchone()
    all_jobs = conn.execute('SELECT * FROM job_postings').fetchall()
    conn.close()
    if not profile:
        flash('Please complete your profile first.', 'error')
        return redirect(url_for('candidate_profile'))
    recommended = recommend_jobs_for_candidate(profile, all_jobs)
    return render_template('candidate_recommendations.html', jobs=recommended)

# ---------- EMPLOYER ROUTES ----------

@app.route('/employer/home')
def employer_home():
    if session.get('role') != 'employer':
        return redirect(url_for('index'))
    skill_filter = request.args.get('skill', '').strip()
    edu_filter = request.args.get('education', '').strip()
    exp_filter = request.args.get('experience', '').strip()
    search_q = request.args.get('q', '').strip()

    conn = get_db()
    query = "SELECT cp.*, u.email FROM candidate_profiles cp JOIN users u ON cp.user_id=u.id WHERE 1=1"
    params = []
    if skill_filter:
        query += " AND cp.skills LIKE ?"
        params.append(f'%{skill_filter}%')
    if edu_filter:
        query += " AND cp.education LIKE ?"
        params.append(f'%{edu_filter}%')
    if exp_filter:
        query += " AND cp.years_experience >= ?"
        params.append(int(exp_filter))
    if search_q:
        query += " AND (cp.full_name LIKE ? OR cp.skills LIKE ? OR cp.major LIKE ?)"
        params += [f'%{search_q}%', f'%{search_q}%', f'%{search_q}%']
    candidates = conn.execute(query, params).fetchall()
    conn.close()
    return render_template('employer_home.html', candidates=candidates,
                           skill_filter=skill_filter, edu_filter=edu_filter,
                           exp_filter=exp_filter, search_q=search_q)

@app.route('/employer/post-job', methods=['GET', 'POST'])
def post_job():
    if session.get('role') != 'employer':
        return redirect(url_for('index'))
    conn = get_db()
    if request.method == 'POST':
        conn.execute('''INSERT INTO job_postings
            (user_id, job_title, company_name, description, required_education,
             required_skills, years_experience, work_mode, location)
            VALUES (?,?,?,?,?,?,?,?,?)''', (
            session['user_id'], request.form['job_title'], request.form['company_name'],
            request.form['description'], request.form['required_education'],
            request.form['required_skills'], request.form['years_experience'],
            request.form['work_mode'], request.form['location']
        ))
        conn.commit()
        flash('Job posted successfully!', 'success')
        conn.close()
        return redirect(url_for('employer_home'))
    conn.close()
    return render_template('post_job.html')

@app.route('/employer/my-jobs')
def my_jobs():
    if session.get('role') != 'employer':
        return redirect(url_for('index'))
    conn = get_db()
    jobs = conn.execute('SELECT * FROM job_postings WHERE user_id=?',
                        (session['user_id'],)).fetchall()
    conn.close()
    return render_template('my_jobs.html', jobs=jobs)

@app.route('/employer/recommendations/<int:job_id>')
def employer_recommendations(job_id):
    if session.get('role') != 'employer':
        return redirect(url_for('index'))
    conn = get_db()
    job = conn.execute('SELECT * FROM job_postings WHERE id=?', (job_id,)).fetchone()
    all_candidates = conn.execute('SELECT cp.*, u.email FROM candidate_profiles cp JOIN users u ON cp.user_id=u.id').fetchall()
    conn.close()
    if not job:
        flash('Job not found.', 'error')
        return redirect(url_for('my_jobs'))
    recommended = recommend_candidates_for_job(job, all_candidates)
    return render_template('employer_recommendations.html', candidates=recommended, job=job)

if __name__ == '__main__':
    init_db()
    app.run(debug=True)
