# TalentMatch — Intelligent Talent Matching Platform

A web-based recruitment platform built with Python (Flask) and SQLite.  
Supports two-way matching between **Candidates** (job seekers) and **Employers**.

---

## Features

### Candidate
- Register and create a profile (name, contact, education, major, experience, skills)
- Browse **all** job postings on the home page
- **Keyword search** jobs by description
- Get **Top-10 recommended jobs** based on profile (TF-IDF matching)

### Employer
- Register and create **multiple** job postings
- Browse **all** candidate profiles
- **Filter candidates** by skill, education, and minimum years of experience
- **Search candidates** by name, skill, or major
- Get **Top-10 recommended candidates** per job posting (TF-IDF matching)

---

## Setup & Run (Local)

### Requirements
- Python 3.8 or higher
- pip

### Steps

```bash
# 1. Clone the repository
git clone <your-repo-url>
cd talentmatch

# 2. (Optional but recommended) Create a virtual environment
python -m venv venv
source venv/bin/activate        # Mac/Linux
venv\Scripts\activate           # Windows

# 3. Install dependencies
pip install -r requirements.txt

# 4. Run the app
python app.py
```

### 5. Open in browser
Go to: **http://127.0.0.1:5000**

The SQLite database (`talent.db`) is created automatically on first run. No setup needed.

---

## Demo Walkthrough

### As a Candidate:
1. Click **Register** → choose "Job Seeker"
2. Log in → click **My Profile** → fill in your details and save
3. Click **Jobs** to browse all postings and use keyword search
4. Click **Recommendations** to see your Top-10 matched jobs

### As an Employer:
1. Click **Register** → choose "Employer / Company"
2. Log in → click **Post Job** → fill in job details and publish
3. Click **Candidates** to browse profiles, use filters and search
4. Click **My Jobs** → click "View Top 10 Recommended Candidates" on any posting

---

## Tech Stack

| Layer      | Technology                        |
|------------|-----------------------------------|
| Frontend   | HTML, CSS (Jinja2 templates)      |
| Backend    | Python 3, Flask                   |
| Database   | SQLite (file-based, no setup)     |
| Matching   | TF-IDF algorithm (custom, no ML libraries needed) |
| Version Control | GitHub                       |

---

## Project Structure

```
talentmatch/
├── app.py                  # Main Flask application + routing + TF-IDF logic
├── requirements.txt        # Python dependencies
├── talent.db               # SQLite database (auto-created on first run)
└── templates/
    ├── base.html                       # Shared layout and navigation
    ├── login.html                      # Login page
    ├── register.html                   # Registration page
    ├── candidate_home.html             # Browse + search jobs
    ├── candidate_profile.html          # Candidate profile form
    ├── candidate_recommendations.html  # Top-10 job recommendations
    ├── employer_home.html              # Browse + filter candidates
    ├── post_job.html                   # Post a new job
    ├── my_jobs.html                    # Employer's job listings
    └── employer_recommendations.html  # Top-10 candidate recommendations
```
