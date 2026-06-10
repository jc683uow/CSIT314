from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3, os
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
            role TEXT NOT NULL,
            is_member INTEGER DEFAULT 0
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
            work_experience TEXT,
            preferred_work_mode TEXT,
            preferred_location TEXT,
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
            salary_range TEXT,
            FOREIGN KEY(user_id) REFERENCES users(id)
        );
    ''')
    # Migrate existing DBs — add columns if missing
    for col, definition in [
        ('is_member', 'INTEGER DEFAULT 0'),
    ]:
        try:
            c.execute(f'ALTER TABLE users ADD COLUMN {col} {definition}')
        except Exception:
            pass
    for col, definition in [
        ('work_experience', 'TEXT'),
        ('preferred_work_mode', 'TEXT'),
        ('preferred_location', 'TEXT'),
    ]:
        try:
            c.execute(f'ALTER TABLE candidate_profiles ADD COLUMN {col} {definition}')
        except Exception:
            pass
    for col, definition in [
        ('salary_range', 'TEXT'),
    ]:
        try:
            c.execute(f'ALTER TABLE job_postings ADD COLUMN {col} {definition}')
        except Exception:
            pass
    conn.commit()
    conn.close()

# ---------- FUZZY / SEARCH HELPERS ----------

def fuzzy_match(term, text, threshold=0.6):
    """Simple fuzzy match using character bigrams (similarity ratio)."""
    if not term or not text:
        return False
    term = term.lower()
    text = text.lower()
    if term in text:
        return True
    # Bigram similarity
    def bigrams(s):
        return set(s[i:i+2] for i in range(len(s)-1))
    t_bg = bigrams(term)
    if not t_bg:
        return False
    # Check against each word in text
    for word in text.split():
        w_bg = bigrams(word)
        if not w_bg:
            continue
        intersection = t_bg & w_bg
        similarity = 2 * len(intersection) / (len(t_bg) + len(w_bg))
        if similarity >= threshold:
            return True
    return False

def row_matches_search(row, keywords, filters):
    """
    Returns True if a DB row matches the given keywords (fuzzy) and all filters (exact/partial).
    keywords: list of strings
    filters: dict of {field: value}
    """
    # Build searchable text from all relevant fields
    searchable = ' '.join(str(row[k]) for k in row.keys() if row[k])

    # Keyword matching (fuzzy)
    for kw in keywords:
        if not fuzzy_match(kw, searchable):
            return False

    # Filter matching
    for field, value in filters.items():
        if not value:
            continue
        cell = str(row[field] or '').lower()
        if field == 'years_experience':
            try:
                if int(row[field] or 0) < int(value):
                    return False
            except ValueError:
                pass
        elif value.lower() not in cell:
            return False
    return True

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

def recommend_jobs_for_candidate(candidate, all_jobs, is_member=False):
    k = None if is_member else 10
    query = tokenize(
        f"{candidate['skills']} {candidate['major']} {candidate['education']} "
        f"{candidate['bio']} {candidate['preferred_work_mode']} {candidate['preferred_location']} "
        f"{candidate['work_experience']}"
    )
    scored = []
    for job in all_jobs:
        doc = tokenize(
            f"{job['job_title']} {job['description']} {job['required_skills']} "
            f"{job['required_education']} {job['work_mode']} {job['location']}"
        )
        s = tfidf_score(query, doc)
        scored.append((s, job))
    scored.sort(key=lambda x: x[0], reverse=True)
    results = scored if k is None else scored[:k]
    return [j for _, j in results]

def recommend_candidates_for_job(job, all_candidates, is_member=False):
    n = None if is_member else 10
    query = tokenize(
        f"{job['job_title']} {job['description']} {job['required_skills']} "
        f"{job['required_education']} {job['work_mode']} {job['location']}"
    )
    scored = []
    for c in all_candidates:
        doc = tokenize(
            f"{c['skills']} {c['major']} {c['education']} {c['bio']} "
            f"{c['preferred_work_mode']} {c['preferred_location']} {c['work_experience']}"
        )
        s = tfidf_score(query, doc)
        scored.append((s, c))
    scored.sort(key=lambda x: x[0], reverse=True)
    results = scored if n is None else scored[:n]
    return [c for _, c in results]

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
            session['is_member'] = bool(user['is_member'])
            return redirect(url_for('index'))
        flash('Invalid email or password.', 'error')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.route('/membership', methods=['GET', 'POST'])
def membership():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    if request.method == 'POST':
        conn = get_db()
        conn.execute('UPDATE users SET is_member=1 WHERE id=?', (session['user_id'],))
        conn.commit()
        conn.close()
        session['is_member'] = True
        flash('🎉 Membership activated! You now have unlimited recommendations.', 'success')
        return redirect(url_for('index'))
    return render_template('membership.html')

# ---------- CANDIDATE ROUTES ----------

@app.route('/candidate/home')
def candidate_home():
    if session.get('role') != 'candidate':
        return redirect(url_for('index'))

    keyword_raw = request.args.get('q', '').strip()
    location_filter = request.args.get('location', '').strip()
    work_mode_filter = request.args.get('work_mode', '').strip()
    exp_filter = request.args.get('experience', '').strip()

    keywords = keyword_raw.split() if keyword_raw else []
    filters = {
        'location': location_filter,
        'work_mode': work_mode_filter,
        'years_experience': exp_filter,
    }

    conn = get_db()
    all_jobs = conn.execute(
        "SELECT j.*, u.email FROM job_postings j JOIN users u ON j.user_id=u.id"
    ).fetchall()
    conn.close()

    if keywords or any(filters.values()):
        jobs = [j for j in all_jobs if row_matches_search(j, keywords, filters)]
    else:
        jobs = all_jobs

    return render_template('candidate_home.html', jobs=jobs,
                           keyword=keyword_raw, location_filter=location_filter,
                           work_mode_filter=work_mode_filter, exp_filter=exp_filter)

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
            request.form['work_experience'], request.form['preferred_work_mode'],
            request.form['preferred_location'], request.form['bio'],
            session['user_id']
        )
        existing = conn.execute('SELECT id FROM candidate_profiles WHERE user_id=?',
                                (session['user_id'],)).fetchone()
        if existing:
            conn.execute('''UPDATE candidate_profiles SET full_name=?, phone=?, education=?,
                major=?, years_experience=?, skills=?, work_experience=?,
                preferred_work_mode=?, preferred_location=?, bio=? WHERE user_id=?''', data)
        else:
            conn.execute('''INSERT INTO candidate_profiles
                (full_name, phone, education, major, years_experience, skills,
                 work_experience, preferred_work_mode, preferred_location, bio, user_id)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)''', data)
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
    is_member = session.get('is_member', False)
    recommended = recommend_jobs_for_candidate(profile, all_jobs, is_member=is_member)
    return render_template('candidate_recommendations.html', jobs=recommended, is_member=is_member)

# ---------- EMPLOYER ROUTES ----------

@app.route('/employer/home')
def employer_home():
    if session.get('role') != 'employer':
        return redirect(url_for('index'))

    keyword_raw = request.args.get('q', '').strip()
    skill_filter = request.args.get('skill', '').strip()
    edu_filter = request.args.get('education', '').strip()
    exp_filter = request.args.get('experience', '').strip()
    location_filter = request.args.get('location', '').strip()

    keywords = keyword_raw.split() if keyword_raw else []
    filters = {
        'skills': skill_filter,
        'education': edu_filter,
        'years_experience': exp_filter,
        'preferred_location': location_filter,
    }

    conn = get_db()
    all_candidates = conn.execute(
        "SELECT cp.*, u.email FROM candidate_profiles cp JOIN users u ON cp.user_id=u.id"
    ).fetchall()
    conn.close()

    if keywords or any(filters.values()):
        candidates = [c for c in all_candidates if row_matches_search(c, keywords, filters)]
    else:
        candidates = all_candidates

    return render_template('employer_home.html', candidates=candidates,
                           search_q=keyword_raw, skill_filter=skill_filter,
                           edu_filter=edu_filter, exp_filter=exp_filter,
                           location_filter=location_filter)

@app.route('/employer/post-job', methods=['GET', 'POST'])
def post_job():
    if session.get('role') != 'employer':
        return redirect(url_for('index'))
    conn = get_db()
    if request.method == 'POST':
        conn.execute('''INSERT INTO job_postings
            (user_id, job_title, company_name, description, required_education,
             required_skills, years_experience, work_mode, location, salary_range)
            VALUES (?,?,?,?,?,?,?,?,?,?)''', (
            session['user_id'], request.form['job_title'], request.form['company_name'],
            request.form['description'], request.form['required_education'],
            request.form['required_skills'], request.form['years_experience'],
            request.form['work_mode'], request.form['location'],
            request.form.get('salary_range', '')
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
    all_candidates = conn.execute(
        'SELECT cp.*, u.email FROM candidate_profiles cp JOIN users u ON cp.user_id=u.id'
    ).fetchall()
    conn.close()
    if not job:
        flash('Job not found.', 'error')
        return redirect(url_for('my_jobs'))
    is_member = session.get('is_member', False)
    recommended = recommend_candidates_for_job(job, all_candidates, is_member=is_member)
    return render_template('employer_recommendations.html', candidates=recommended,
                           job=job, is_member=is_member)

if __name__ == '__main__':
    init_db()
    app.run(debug=True)
