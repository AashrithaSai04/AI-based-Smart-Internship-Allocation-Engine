import ast
import hashlib
import json
import os
import secrets
import sqlite3
import pandas as pd
import numpy as np
import pickle
import re
import string
import nltk
from datetime import datetime, timedelta
from pypdf import PdfReader
from docx import Document
from flask import Flask, request, jsonify, session, make_response
from flask_cors import CORS
from werkzeug.utils import secure_filename
from werkzeug.security import check_password_hash, generate_password_hash
from functools import wraps
from nltk.corpus import stopwords
from nltk.stem import WordNetLemmatizer
try:
    from sentence_transformers import SentenceTransformer
except ImportError:
    SentenceTransformer = None
from sklearn.metrics.pairwise import cosine_similarity

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE_PATH = os.getenv('DATABASE_PATH', os.path.join(BASE_DIR, 'users.sqlite3'))
SESSION_SECRET = os.getenv('FLASK_SECRET_KEY')
if not SESSION_SECRET:
    SESSION_SECRET = secrets.token_hex(32)

internships_file_path = os.path.join(BASE_DIR, 'internships_updated.csv')
DEFAULT_INTERNSHIP_CAPACITY = 1
internships_df_loaded = None

# Download NLTK resources if not already present
try:
    nltk.data.find('corpora/stopwords')
    nltk.data.find('corpora/wordnet')
    nltk.data.find('corpora/omw-1.4')
except LookupError:
    nltk.download('stopwords')
    nltk.download('wordnet')
    nltk.download('omw-1.4')

lemmatizer = WordNetLemmatizer()
stop_words = set(stopwords.words('english'))


def preprocess_text(text):
    if not isinstance(text, str):
        return ""
    text = text.lower()
    text = re.sub(r'http\S+|www\S+|https\S+|[^\s]+@[^\s]+', '', text, flags=re.MULTILINE)
    text = re.sub(r'\d+', '', text)
    text = text.translate(str.maketrans('', '', string.punctuation))
    text = re.sub(' +', ' ', text).strip()
    tokens = text.split()
    cleaned_tokens = [
        lemmatizer.lemmatize(word) for word in tokens
        if word not in stop_words and len(word) > 1
    ]
    return ' '.join(cleaned_tokens)


def get_db_connection():
    connection = sqlite3.connect(DATABASE_PATH)
    connection.execute('PRAGMA foreign_keys = ON')
    connection.row_factory = sqlite3.Row
    return connection


def _internship_import_key(row, occurrence):
    values = [None if pd.isna(row.get(column)) else str(row.get(column)) for column in row.index]
    payload = json.dumps([values, occurrence], ensure_ascii=False, separators=(',', ':'))
    return hashlib.sha256(payload.encode('utf-8')).hexdigest()


def _database_value(value):
    return None if pd.isna(value) else value


def import_internships_from_csv(connection):
    """Insert CSV internships once while preserving existing database state."""
    if not os.path.exists(internships_file_path):
        raise FileNotFoundError(f"The internship CSV was not found: {internships_file_path}")

    internships_csv = pd.read_csv(internships_file_path)
    occurrences = {}
    records = []
    for _, row in internships_csv.iterrows():
        source_id = str(row.get('Internship Id', '')).strip()
        occurrences[source_id] = occurrences.get(source_id, 0) + 1
        records.append((
            _internship_import_key(row, occurrences[source_id]),
            source_id,
            _database_value(row.get('Role')),
            _database_value(row.get('Company Name')),
            _database_value(row.get('Location')),
            _database_value(row.get('Duration')),
            _database_value(row.get('Stipend')),
            _database_value(row.get('Intern Type')),
            _database_value(row.get('Skills')),
            _database_value(row.get('Perks')),
            _database_value(row.get('Hiring Since')),
            _database_value(row.get('Opportunity Date')),
            _database_value(row.get('Opening')),
            _database_value(row.get('Hired Candidate')),
            _database_value(row.get('Number of Applications')),
            _database_value(row.get('Website Link')),
            _database_value(row.get('Sector')),
            _database_value(row.get('AA_Preference')),
            _database_value(row.get('cleaned_description')),
            DEFAULT_INTERNSHIP_CAPACITY,
            0,
        ))

    connection.executemany(
        '''
        INSERT OR IGNORE INTO internships (
            import_key, source_internship_id, role, company_name, location,
            duration, stipend, intern_type, skills, perks, hiring_since,
            opportunity_date, opening, hired_candidate, number_of_applications,
            website_link, sector, aa_preference, cleaned_description,
            capacity, allocated_spots
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''',
        records,
    )


def load_internships_from_database():
    global internships_df_loaded
    with get_db_connection() as connection:
        internships_df_loaded = pd.read_sql_query(
            '''
            SELECT
                id AS Internship_Index,
                source_internship_id AS "Internship Id",
                role AS Role,
                company_name AS "Company Name",
                location AS Location,
                duration AS Duration,
                stipend AS Stipend,
                intern_type AS "Intern Type",
                skills AS Skills,
                perks AS Perks,
                hiring_since AS "Hiring Since",
                opportunity_date AS "Opportunity Date",
                opening AS Opening,
                hired_candidate AS "Hired Candidate",
                number_of_applications AS "Number of Applications",
                website_link AS "Website Link",
                sector AS Sector,
                aa_preference AS AA_Preference,
                cleaned_description,
                capacity AS Capacity,
                allocated_spots AS Allocated_Spots
            FROM internships
            ORDER BY id
            ''',
            connection,
        )
    return internships_df_loaded


def get_internship_by_id(internship_id):
    if internships_df_loaded is None:
        return None
    matches = internships_df_loaded[internships_df_loaded['Internship_Index'] == int(internship_id)]
    return matches.iloc[0] if not matches.empty else None


def serialize_application(application):
    return {
        'id': application['id'],
        'application_id': application['id'],
        'student_id': application['student_id'],
        'student_name': application['student_name'],
        'student_email': application['student_email'],
        'resume_text': application['resume_text'],
        'internship_id': application['internship_id'],
        'internship_title': application['internship_title'],
        'company': application['company'],
        'location': application['location'],
        'social_category': application['social_category'],
        'past_participation': application['past_participation'],
        'submitted_at': application['submitted_at'],
        'status': application['status'],
    }


def get_persisted_applications(internship_id=None, status=None):
    query = '''
        SELECT
            applications.id,
            applications.student_id,
            applications.internship_id,
            applications.resume_text,
            applications.location,
            applications.social_category,
            applications.past_participation,
            applications.submitted_at,
            applications.status,
            applications.internship_title,
            applications.company,
            users.name AS student_name,
            users.email AS student_email
        FROM applications
        JOIN users ON users.id = applications.student_id
    '''
    parameters = ()
    filters = []
    if internship_id is not None:
        filters.append('applications.internship_id = ?')
        parameters = (int(internship_id),)
    if status is not None:
        filters.append('applications.status = ?')
        parameters += (status,)
    if filters:
        query += ' WHERE ' + ' AND '.join(filters)
    query += ' ORDER BY applications.id'

    with get_db_connection() as connection:
        rows = connection.execute(query, parameters).fetchall()
    return [serialize_application(row) for row in rows]


def initialize_database():
    with get_db_connection() as connection:
        connection.execute('PRAGMA foreign_keys = ON')
        connection.execute(
            '''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK (role IN ('student', 'admin')),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            '''
        )
        connection.execute(
            '''
            CREATE TABLE IF NOT EXISTS internships (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                import_key TEXT NOT NULL UNIQUE,
                source_internship_id TEXT NOT NULL,
                role TEXT,
                company_name TEXT,
                location TEXT,
                duration TEXT,
                stipend TEXT,
                intern_type TEXT,
                skills TEXT,
                perks TEXT,
                hiring_since TEXT,
                opportunity_date TEXT,
                opening TEXT,
                hired_candidate TEXT,
                number_of_applications TEXT,
                website_link TEXT,
                sector TEXT,
                aa_preference TEXT,
                cleaned_description TEXT,
                capacity INTEGER NOT NULL CHECK (capacity >= 0),
                allocated_spots INTEGER NOT NULL DEFAULT 0
                    CHECK (allocated_spots >= 0 AND allocated_spots <= capacity)
            )
            '''
        )
        connection.execute(
            '''
            CREATE TABLE IF NOT EXISTS applications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL,
                internship_id INTEGER NOT NULL,
                resume_text TEXT,
                location TEXT,
                social_category TEXT,
                past_participation INTEGER NOT NULL DEFAULT 0,
                submitted_at TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                internship_title TEXT NOT NULL,
                company TEXT,
                FOREIGN KEY (student_id) REFERENCES users (id) ON DELETE CASCADE,
                FOREIGN KEY (internship_id) REFERENCES internships (id) ON DELETE CASCADE,
                UNIQUE (student_id, internship_id)
            )
            '''
        )
        connection.execute(
            '''
            CREATE TABLE IF NOT EXISTS deadlines (
                internship_id INTEGER PRIMARY KEY,
                deadline TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (internship_id) REFERENCES internships (id) ON DELETE CASCADE
            )
            '''
        )
        import_internships_from_csv(connection)
    load_internships_from_database()


def serialize_user(user):
    return {
        'id': user['id'],
        'name': user['name'],
        'email': user['email'],
        'role': user['role'],
        'created_at': user['created_at'],
    }


def serialize_internship(internship):
    return {
        'id': internship['id'],
        'Internship_Index': internship['id'],
        'source_internship_id': internship['source_internship_id'],
        'title': internship['role'],
        'role': internship['role'],
        'Role': internship['role'],
        'company': internship['company_name'],
        'company_name': internship['company_name'],
        'Company Name': internship['company_name'],
        'location': internship['location'],
        'Location': internship['location'],
        'duration': internship['duration'],
        'stipend': internship['stipend'],
        'intern_type': internship['intern_type'],
        'skills': parse_list_field(internship['skills']),
        'Skills': internship['skills'],
        'perks': parse_list_field(internship['perks']),
        'Perks': internship['perks'],
        'hiring_since': internship['hiring_since'],
        'opportunity_date': internship['opportunity_date'],
        'opening': internship['opening'],
        'hired_candidate': internship['hired_candidate'],
        'number_of_applications': internship['number_of_applications'],
        'website_link': internship['website_link'],
        'sector': internship['sector'],
        'aa_preference': internship['aa_preference'],
        'capacity': internship['capacity'],
        'allocated_spots': internship['allocated_spots'],
        'available_spots': internship['capacity'] - internship['allocated_spots'],
    }


def current_user():
    user_id = session.get('user_id')
    if user_id is None:
        return None

    with get_db_connection() as connection:
        return connection.execute(
            'SELECT id, name, email, role, created_at FROM users WHERE id = ?',
            (user_id,),
        ).fetchone()


def login_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if current_user() is None:
            return jsonify({'error': 'Authentication required'}), 401
        return view(*args, **kwargs)

    return wrapped_view


def role_required(*roles):
    def decorator(view):
        @wraps(view)
        def wrapped_view(*args, **kwargs):
            user = current_user()
            if user is None:
                return jsonify({'error': 'Authentication required'}), 401
            if user['role'] not in roles:
                return jsonify({'error': 'Forbidden'}), 403
            return view(*args, **kwargs)

        return wrapped_view

    return decorator


def csrf_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        csrf_cookie = request.cookies.get('csrf_token')
        csrf_header = request.headers.get('X-CSRF-Token')
        if not csrf_cookie or not csrf_header or not secrets.compare_digest(csrf_cookie, csrf_header):
            return jsonify({'error': 'CSRF validation failed'}), 403
        return view(*args, **kwargs)

    return wrapped_view

def calculate_final_score(skills_score, resume_location, internship_location, resume_social_cat, internship_aa_preference, past_participation,
                          w_skills=0.7, w_location=0.1, w_social_cat=0.1, w_past_part=0.1):
    location_score = 0
    if isinstance(resume_location, str) and isinstance(internship_location, str):
        if resume_location.strip().lower() == internship_location.strip().lower():
            location_score = 1.0
        else:
            location_score = 0.5
    else:
        location_score = 0.5

    social_cat_score = 0
    if isinstance(resume_social_cat, str) and isinstance(internship_aa_preference, str):
        if resume_social_cat.strip().lower() == internship_aa_preference.strip().lower():
            social_cat_score = 1.0
        elif internship_aa_preference.strip().lower() == 'general':
             social_cat_score = 0.7
        else:
             social_cat_score = 0.3
    else:
        social_cat_score = 0.5

    past_part_score = 1.0 if not past_participation else 0.8

    final_score = (w_skills * skills_score) + (w_location * location_score) + \
                  (w_social_cat * social_cat_score) + (w_past_part * past_part_score)

    return final_score


resumes_df_loaded = None
resume_embeddings = None
internship_embeddings = None
rag_internship_embeddings = None
similarity_matrix = None
model = None
matching_data_ready = False
matching_data_error = None

def load_data_and_model():
    global resumes_df_loaded, internships_df_loaded, resume_embeddings, internship_embeddings
    global rag_internship_embeddings, similarity_matrix, model
    global matching_data_ready, matching_data_error

    resumes_file_path = os.path.join(BASE_DIR, 'resumes_updated.csv')
    matching_data_ready = False
    matching_data_error = None
    resumes_df_loaded = None
    resume_embeddings = None
    internship_embeddings = None
    rag_internship_embeddings = None
    similarity_matrix = None
    model = None
    try:
        if SentenceTransformer is None:
            raise RuntimeError("sentence-transformers is required for matching endpoints")
        resumes_df_loaded = pd.read_csv(resumes_file_path)

        resumes_df_loaded['cleaned_resume'] = resumes_df_loaded['Resume'].astype(str).fillna('').apply(preprocess_text)

        global internships_df_loaded

        # Internship rows and allocation state are loaded from SQLite at startup.
        internships_df_loaded['cleaned_description'] = internships_df_loaded['Role'].astype(str).fillna('').apply(preprocess_text)

        model = SentenceTransformer('all-MiniLM-L6-v2')
        internship_embeddings = model.encode(internships_df_loaded['cleaned_description'].tolist(), convert_to_tensor=True).cpu().numpy()

        rag_context_texts = []
        for _, row in internships_df_loaded.iterrows():
            fields = [
                row.get('Role', ''),
                row.get('Company Name', ''),
                row.get('Location', ''),
                row.get('Duration', ''),
                row.get('Stipend', ''),
                row.get('Intern Type', ''),
                row.get('Skills', ''),
                row.get('Perks', ''),
                row.get('Sector', ''),
                row.get('AA_Preference', ''),
                row.get('cleaned_description', ''),
            ]
            combined_text = ' '.join(str(field) for field in fields if pd.notna(field) and str(field).strip())
            rag_context_texts.append(preprocess_text(combined_text))

        rag_internship_embeddings = model.encode(rag_context_texts, convert_to_tensor=True).cpu().numpy()
        resume_embeddings = model.encode(resumes_df_loaded['cleaned_resume'].tolist(), convert_to_tensor=True).cpu().numpy()
        similarity_matrix = cosine_similarity(resume_embeddings, internship_embeddings)
        matching_data_ready = True

    except FileNotFoundError:
        matching_data_error = f"Required resume dataset was not found: {resumes_file_path}"
        print(f"Error: {matching_data_error}")
    except Exception as e:
        matching_data_error = f"Matching data could not be loaded: {e}"
        print(f"Error: {matching_data_error}")


def matching_data_unavailable_response():
    if matching_data_ready:
        return None

    load_data_and_model()
    if matching_data_ready:
        return None

    return jsonify({
        'error': 'Matching data is unavailable',
        'message': matching_data_error or 'The resume dataset and matching model are not ready.',
    }), 503


def matching_data_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        unavailable_response = matching_data_unavailable_response()
        if unavailable_response is not None:
            return unavailable_response
        return view(*args, **kwargs)

    return wrapped_view

# Load data and model
if os.getenv('SKIP_MODEL_LOAD') != '1':
    load_data_and_model()


def parse_list_field(value):
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return []

    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]

    if not isinstance(value, str):
        text_value = str(value).strip()
        return [text_value] if text_value else []

    text_value = value.strip()
    if not text_value:
        return []

    try:
        parsed_value = ast.literal_eval(text_value)
        if isinstance(parsed_value, list):
            return [str(item).strip() for item in parsed_value if str(item).strip()]
    except (ValueError, SyntaxError):
        pass

    cleaned_value = text_value.strip('[]()')
    parts = re.split(r"[;,/|]", cleaned_value)
    return [part.strip().strip("'\"") for part in parts if part.strip().strip("'\"")]


def to_json_safe(value):
    """Convert NumPy and pandas values into values supported by JSON."""
    if isinstance(value, dict):
        return {key: to_json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_json_safe(item) for item in value]
    if isinstance(value, np.ndarray):
        return [to_json_safe(item) for item in value.tolist()]
    if isinstance(value, np.generic):
        return value.item()
    if pd.isna(value):
        return None
    return value


def detect_chat_intent(message):
    message_lower = (message or '').lower()
    if any(keyword in message_lower for keyword in ['compare', 'difference', 'versus', 'vs', 'between the top two']):
        return 'compare'
    if any(keyword in message_lower for keyword in ['missing', 'gap', 'learn', 'improve', 'lacking', 'missing skills']):
        return 'gap'
    if any(keyword in message_lower for keyword in ['why', 'ranked', 'ranking', 'explain', 'because']):
        return 'explain'
    if any(keyword in message_lower for keyword in ['status', 'application status', 'my applications', 'applied']):
        return 'status'
    return 'recommend'


def summarize_internship_match(row, resume_text=''):
    required_skills = parse_list_field(row.get('Skills', ''))
    resume_lower = (resume_text or '').lower()
    matched_skills = [skill for skill in required_skills if skill.lower() in resume_lower]
    missing_skills = [skill for skill in required_skills if skill not in matched_skills]

    return {
        'role': row.get('Role') or row.get('title') or 'Internship',
        'company': row.get('Company Name') or row.get('Company') or row.get('company') or '',
        'location': row.get('Location') or row.get('location') or '',
        'stipend': row.get('Stipend') or row.get('stipend') or 'Not specified',
        'sector': row.get('Sector') or row.get('sector') or '',
        'match_score': round(float(row.get('Final_Score', 0)) * 100, 1),
        'matched_skills': matched_skills[:6],
        'missing_skills': missing_skills[:6],
    }


def get_student_recommendations(resume_text, resume_location='Unknown', social_category='General', past_participation=0, top_n=5):
    global internships_df_loaded, rag_internship_embeddings, model

    if internships_df_loaded is None or model is None or rag_internship_embeddings is None:
        load_data_and_model()

    if internships_df_loaded is None:
        return pd.DataFrame()

    cleaned_resume = preprocess_text(resume_text)
    if cleaned_resume and model is not None and rag_internship_embeddings is not None:
        resume_embedding = model.encode([cleaned_resume], convert_to_tensor=True).cpu().numpy()
        similarities = cosine_similarity(resume_embedding, rag_internship_embeddings)[0]
    else:
        similarities = np.zeros(len(internships_df_loaded))

    combined_scores = internships_df_loaded.copy()
    combined_scores['RAG_Score'] = similarities

    combined_scores['Final_Score'] = combined_scores.apply(
        lambda row: calculate_final_score(
            skills_score=row['RAG_Score'],
            resume_location=resume_location,
            internship_location=row['Location'],
            resume_social_cat=social_category,
            internship_aa_preference=row['AA_Preference'],
            past_participation=(past_participation > 0)
        ), axis=1
    )

    available_internships = combined_scores[combined_scores['Allocated_Spots'] < combined_scores['Capacity']].copy()
    top_matches = available_internships.sort_values(by=['Final_Score', 'RAG_Score'], ascending=False).head(top_n)
    return top_matches


def build_chat_answer(intent, message, resume_text, resume_location, social_category, past_participation, student_name='', student_email='', applications=None):
    top_matches = get_student_recommendations(
        resume_text=resume_text,
        resume_location=resume_location,
        social_category=social_category,
        past_participation=past_participation,
        top_n=5,
    )

    if top_matches.empty:
        return {
            'answer': 'I could not load internship data right now. Please try again after the backend finishes loading.',
            'sources': [],
        }

    first_summary = summarize_internship_match(top_matches.iloc[0], resume_text)
    sources = [summarize_internship_match(row, resume_text) for _, row in top_matches.iterrows()]

    tracked_applications = applications or []
    if not tracked_applications and (student_name or student_email):
        tracked_applications = [
            app for app in get_persisted_applications()
            if (
                (student_name and str(app.get('student_name', '')).strip().lower() == student_name.strip().lower())
                or (student_email and str(app.get('student_email', '')).strip().lower() == student_email.strip().lower())
            )
        ]

    if intent == 'status':
        if not tracked_applications:
            return {
                'answer': 'I do not see any application records for you yet. Once you apply, I can summarize their status here.',
                'sources': sources,
            }

        lines = []
        for app in tracked_applications[:6]:
            title = app.get('internship_title') or app.get('title') or app.get('internship_id') or 'Internship'
            company = app.get('company') or app.get('company_name') or ''
            status = app.get('status', 'pending')
            lines.append(f"{title} {f'({company})' if company else ''} -> {status}")

        return {
            'answer': 'Here is your current application status:\n' + '\n'.join(lines),
            'sources': sources,
        }

    if intent == 'compare' and len(top_matches) >= 2:
        second_summary = summarize_internship_match(top_matches.iloc[1], resume_text)
        answer = (
            f"I compared your top two matches. {first_summary['role']} is currently ahead with a {first_summary['match_score']}% fit, "
            f"while {second_summary['role']} is at {second_summary['match_score']}%. "
            f"{first_summary['role']} is stronger on overall relevance, while {second_summary['role']} differs mainly in location and requirements."
        )
        return {'answer': answer, 'sources': sources[:2]}

    if intent == 'gap':
        missing_pool = []
        for summary in sources[:3]:
            missing_pool.extend(summary['missing_skills'])
        missing_unique = []
        for skill in missing_pool:
            if skill not in missing_unique:
                missing_unique.append(skill)

        if missing_unique:
            answer = (
                f"Your strongest matches are {', '.join(item['role'] for item in sources[:3])}. "
                f"The most common skills you are missing are {', '.join(missing_unique[:5])}. "
                f"For the current #1 match, focus on {', '.join(first_summary['missing_skills'][:3]) or 'the listed internship requirements'} next."
            )
        else:
            answer = (
                f"Your resume already covers the main requirements for {first_summary['role']}. "
                "I do not see a clear skill gap from the top matches, so the next improvement would be tailoring your projects and summary to the role."
            )
        return {'answer': answer, 'sources': sources[:3]}

    if intent == 'explain':
        matched_text = ', '.join(first_summary['matched_skills']) if first_summary['matched_skills'] else 'the role description and your resume content'
        missing_text = ', '.join(first_summary['missing_skills'][:3]) if first_summary['missing_skills'] else 'no obvious gaps'
        answer = (
            f"{first_summary['role']} is ranked #1 because your resume overlaps with {matched_text}. "
            f"The main missing or less explicit requirements are {missing_text}. "
            f"That combination gives it a {first_summary['match_score']}% fit in the current ranking."
        )
        return {'answer': answer, 'sources': sources[:3]}

    top_roles = ', '.join(item['role'] for item in sources[:3])
    answer = (
        f"Based on your profile, your strongest matches are {top_roles}. "
        f"{first_summary['role']} is the best fit right now with a {first_summary['match_score']}% score. "
        f"It matches on {', '.join(first_summary['matched_skills']) if first_summary['matched_skills'] else 'the main role requirements'}"
    )
    if first_summary['missing_skills']:
        answer += f" and still has some room to grow on {', '.join(first_summary['missing_skills'][:3])}."
    else:
        answer += "."

    return {'answer': answer, 'sources': sources[:3]}


def get_top_matches_with_final_score(resume_index, similarity_matrix, resumes_df, internships_df, top_n=5):
    resume_scores = similarity_matrix[resume_index]
    selected_resume = resumes_df.iloc[resume_index]

    combined_scores = internships_df.copy()
    combined_scores['Skills_Score'] = resume_scores

    combined_scores['Final_Score'] = combined_scores.apply(
        lambda row: calculate_final_score(
            skills_score=row['Skills_Score'],
            resume_location=selected_resume['Location'],
            internship_location=row['Location'],
            resume_social_cat=selected_resume['SocialCategory'],
            internship_aa_preference=row['AA_Preference'],
            past_participation=(selected_resume['PastParticipation'] > 0)
        ), axis=1
    )

    available_internships = combined_scores[combined_scores['Allocated_Spots'] < combined_scores['Capacity']].copy()
    top_matches = available_internships.sort_values(by='Final_Score', ascending=False).head(top_n)

    return top_matches[['Role', 'Company Name', 'Location', 'Skills', 'Stipend', 'Sector', 'Skills_Score', 'Final_Score', 'AA_Preference', 'Capacity', 'Allocated_Spots', 'Internship_Index']]


def get_top_resumes_for_job(job_index, similarity_matrix, resumes_df, internships_df, top_n=15):
    job_scores = similarity_matrix[:, job_index]
    selected_job = internships_df.iloc[job_index]

    combined_scores = resumes_df.copy()
    combined_scores['Skills_Score'] = job_scores

    combined_scores['Final_Score'] = combined_scores.apply(
        lambda row: calculate_final_score(
            skills_score=row['Skills_Score'],
            resume_location=row['Location'],
            internship_location=selected_job['Location'],
            resume_social_cat=row['SocialCategory'],
            internship_aa_preference=selected_job['AA_Preference'],
            past_participation=(row['PastParticipation'] > 0)
        ), axis=1
    )

    top_matches = combined_scores.sort_values(by='Final_Score', ascending=False).head(top_n)

    return top_matches[['Category', 'Resume', 'Skills_Score', 'Final_Score', 'Location', 'SocialCategory', 'PastParticipation']]


# File upload configuration
UPLOAD_FOLDER = os.path.join(BASE_DIR, 'uploads')
ALLOWED_EXTENSIONS = {'pdf', 'docx', 'txt'}

# Create upload folder if it doesn't exist
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def extract_text_from_pdf(file_path):
    """Extract text from PDF file"""
    try:
        with open(file_path, 'rb') as file:
            pdf_reader = PdfReader(file)
            text = ""
            for page in pdf_reader.pages:
                text += page.extract_text()
        return text
    except Exception as e:
        print(f"Error extracting text from PDF: {e}")
        return ""

def extract_text_from_docx(file_path):
    """Extract text from DOCX file"""
    try:
        doc = Document(file_path)
        text = ""
        for paragraph in doc.paragraphs:
            text += paragraph.text + "\n"
        return text
    except Exception as e:
        print(f"Error extracting text from DOCX: {e}")
        return ""

def validate_resume_content(text):
    """Validate if the extracted text appears to be a resume"""
    if not text or len(text.strip()) < 100:
        return False, "Document too short to be a resume"
    
    text_lower = text.lower()
    
    # Resume keywords - must have at least 3 categories
    resume_indicators = {
        'personal_info': ['resume', 'cv', 'curriculum vitae'],
        'experience': ['experience', 'work experience', 'employment', 'job', 'position', 'role', 'worked at', 'intern', 'internship'],
        'education': ['education', 'degree', 'university', 'college', 'school', 'graduated', 'bachelor', 'master', 'phd', 'diploma'],
        'skills': ['skills', 'programming', 'software', 'technology', 'proficient', 'familiar', 'knowledge', 'languages', 'tools'],
        'contact': ['email', 'phone', 'contact', 'linkedin', 'github']
    }
    
    categories_found = 0
    found_keywords = []
    
    for category, keywords in resume_indicators.items():
        category_matches = [kw for kw in keywords if kw in text_lower]
        if category_matches:
            categories_found += 1
            found_keywords.extend(category_matches)
    
    # Strong indicators that this is NOT a resume
    strong_non_resume_indicators = [
        'invoice #', 'bill to:', 'amount due:', 'payment terms:', 'total cost:', 'invoice number:',
        'menu', 'appetizers', 'main courses', 'desserts', 'restaurant menu',
        'abstract\n', 'methodology\n', 'bibliography\n', 'references cited\n', 'chapter 1',
        'once upon a time', 'the end', 'dear sir/madam', 'sincerely yours',
        'recipe:', 'ingredients:', 'cooking instructions:', 'serves 4',
        'terms and conditions', 'warranty information', 'disclaimer:',
        'patient name:', 'diagnosis:', 'treatment plan:', 'medication:',
        'balance sheet', 'profit and loss statement', 'financial statement'
    ]
    
    # Weak indicators (less certain)
    weak_non_resume_indicators = [
        'table of contents', 'introduction', 'conclusion',
        'figure', 'chart', 'graph', 'data analysis'
    ]
    
    strong_non_resume_found = sum(1 for indicator in strong_non_resume_indicators if indicator in text_lower)
    weak_non_resume_found = sum(1 for indicator in weak_non_resume_indicators if indicator in text_lower)
    
    # Validation logic - stricter requirements
    if strong_non_resume_found > 0:
        return False, f"Document appears to be a {strong_non_resume_indicators[0] if 'invoice' in text_lower else 'non-resume document'} based on content analysis"
    
    if categories_found < 3:
        return False, f"Document doesn't appear to be a resume. Found only {categories_found}/5 resume categories. Expected keywords like experience, education, skills, etc."
    
    if weak_non_resume_found > 3:
        return False, "Document appears to be an academic paper or report rather than a resume"
    
    # Check if it's too repetitive (spam-like content)
    words = text_lower.split()
    if len(set(words)) < len(words) * 0.3:  # Less than 30% unique words
        return False, "Document content appears to be repetitive or spam-like"
    
    # Additional check: ensure we have both experience/education AND skills/contact
    has_career_info = any(kw in text_lower for kw in resume_indicators['experience'] + resume_indicators['education'])
    has_skills_or_contact = any(kw in text_lower for kw in resume_indicators['skills'] + resume_indicators['contact'])
    
    if not (has_career_info and has_skills_or_contact):
        return False, "Document lacks essential resume components (career info + skills/contact details)"
    
    return True, f"Valid resume detected with {categories_found} resume categories"

def parse_resume_file(file_path, filename):
    """Parse resume file and extract text based on file type"""
    file_extension = filename.rsplit('.', 1)[1].lower()
    
    if file_extension == 'pdf':
        return extract_text_from_pdf(file_path)
    elif file_extension == 'docx':
        return extract_text_from_docx(file_path)
    elif file_extension == 'txt':
        with open(file_path, 'r', encoding='utf-8') as file:
            return file.read()
    else:
        return ""


app = Flask(__name__)
app.config.update(
    SECRET_KEY=SESSION_SECRET,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SECURE=os.getenv('SESSION_COOKIE_SECURE', '0') == '1',
    SESSION_COOKIE_SAMESITE='Lax',
)
CORS(
    app,
    origins=os.getenv('FRONTEND_ORIGIN', 'http://localhost:5173'),
    supports_credentials=True,
)
initialize_database()


@app.route('/register', methods=['POST'])
def register():
    data = request.get_json(silent=True) or {}
    name = str(data.get('name', '')).strip()
    email = str(data.get('email', '')).strip().lower()
    password = data.get('password', '')
    requested_role = str(data.get('role', 'student')).strip().lower()

    if not name or not email or not isinstance(password, str) or len(password) < 8:
        return jsonify({'error': 'Name, email, and a password of at least 8 characters are required'}), 400
    if requested_role == 'admin':
        return jsonify({'error': 'Public registration cannot create admin accounts'}), 403

    try:
        with get_db_connection() as connection:
            cursor = connection.execute(
                '''
                INSERT INTO users (name, email, password_hash, role)
                VALUES (?, ?, ?, 'student')
                ''',
                (name, email, generate_password_hash(password)),
            )
            user_id = cursor.lastrowid
            user = connection.execute(
                'SELECT id, name, email, role, created_at FROM users WHERE id = ?',
                (user_id,),
            ).fetchone()
    except sqlite3.IntegrityError:
        return jsonify({'error': 'An account with that email already exists'}), 409

    session.clear()
    session['user_id'] = user['id']
    csrf_token = secrets.token_urlsafe(32)
    response = make_response(jsonify({'user': serialize_user(user)}), 201)
    response.set_cookie(
        'csrf_token',
        csrf_token,
        httponly=False,
        secure=app.config['SESSION_COOKIE_SECURE'],
        samesite='Lax',
    )
    return response


@app.route('/login', methods=['POST'])
def login():
    data = request.get_json(silent=True) or {}
    email = str(data.get('email', '')).strip().lower()
    password = data.get('password', '')

    with get_db_connection() as connection:
        user = connection.execute(
            'SELECT id, name, email, role, created_at, password_hash FROM users WHERE email = ?',
            (email,),
        ).fetchone()

    if user is None or not isinstance(password, str) or not check_password_hash(user['password_hash'], password):
        return jsonify({'error': 'Invalid email or password'}), 401

    session.clear()
    session['user_id'] = user['id']
    csrf_token = secrets.token_urlsafe(32)
    response = make_response(jsonify({'user': serialize_user(user)}))
    response.set_cookie(
        'csrf_token',
        csrf_token,
        httponly=False,
        secure=app.config['SESSION_COOKIE_SECURE'],
        samesite='Lax',
    )
    return response


@app.route('/me', methods=['GET'])
@login_required
def me():
    return jsonify({'user': serialize_user(current_user())})


@app.route('/logout', methods=['POST'])
@login_required
@csrf_required
def logout():
    session.clear()
    response = make_response(jsonify({'message': 'Logged out successfully'}))
    response.delete_cookie('csrf_token', samesite='Lax')
    return response


@app.before_request
def enforce_csrf_for_authenticated_writes():
    if request.method in {'POST', 'PUT', 'PATCH', 'DELETE'} and request.endpoint not in {'login', 'register'}:
        csrf_cookie = request.cookies.get('csrf_token')
        csrf_header = request.headers.get('X-CSRF-Token')
        if not csrf_cookie or not csrf_header or not secrets.compare_digest(csrf_cookie, csrf_header):
            return jsonify({'error': 'CSRF validation failed'}), 403

@app.route('/')
def home():
    return "Flask app is running. Matchmaking endpoints available at /match_internships, /match_resumes, and /student/chat."


@app.route('/get_internships', methods=['GET'])
@login_required
def get_internships():
    with get_db_connection() as connection:
        internships = connection.execute(
            '''
            SELECT id, source_internship_id, role, company_name, location,
                   duration, stipend, intern_type, skills, perks, hiring_since,
                   opportunity_date, opening, hired_candidate,
                   number_of_applications, website_link, sector, aa_preference,
                   capacity, allocated_spots
            FROM internships
            WHERE allocated_spots < capacity
            ORDER BY id
            '''
        ).fetchall()
    return jsonify({'data': [serialize_internship(internship) for internship in internships]})


@app.route('/admin/dashboard/stats', methods=['GET'])
@role_required('admin')
def get_admin_dashboard_stats():
    with get_db_connection() as connection:
        total_students = connection.execute(
            "SELECT COUNT(*) FROM users WHERE role = 'student'"
        ).fetchone()[0]
        total_internships = connection.execute(
            'SELECT COUNT(*) FROM internships'
        ).fetchone()[0]
        filled_positions = connection.execute(
            'SELECT COALESCE(SUM(allocated_spots), 0) FROM internships'
        ).fetchone()[0]
        pending_applications = connection.execute(
            "SELECT COUNT(*) FROM applications WHERE status = 'pending'"
        ).fetchone()[0]
        successful_matches = connection.execute(
            "SELECT COUNT(*) FROM applications WHERE status = 'selected'"
        ).fetchone()[0]

    return jsonify({
        'data': {
            'totalStudents': total_students,
            'totalInternships': total_internships,
            'filledPositions': filled_positions,
            'pendingApplications': pending_applications,
            'successfulMatches': successful_matches,
            'averageMatchScore': None,
        }
    })


@app.route('/match_internships', methods=['POST'])
@role_required('student')
@matching_data_required
def match_internships():
    try:
        resume_data = request.get_json()
        resume_index = resume_data.get('resume_index')
        top_n = resume_data.get('top_n', 15)

        if resume_index is None:
            return jsonify({"error": "Missing 'resume_index'"}), 400

        global resumes_df_loaded, internships_df_loaded, similarity_matrix
        if resumes_df_loaded is None or internships_df_loaded is None or similarity_matrix is None:
            load_data_and_model()
            if resumes_df_loaded is None or internships_df_loaded is None or similarity_matrix is None:
                return jsonify({"error": "Data and model could not be loaded"}), 500

        top_matches = get_top_matches_with_final_score(
            resume_index=resume_index,
            similarity_matrix=similarity_matrix,
            resumes_df=resumes_df_loaded,
            internships_df=internships_df_loaded.copy(),
            top_n=top_n
        )

        return jsonify(to_json_safe(top_matches.to_dict(orient='records')))

    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/match_resumes', methods=['POST'])
@role_required('admin')
@matching_data_required
def match_resumes():
    try:
        job_data = request.get_json()
        job_index = job_data.get('job_index')
        top_n = job_data.get('top_n', 15)

        if job_index is None:
            return jsonify({"error": "Missing 'job_index'"}), 400

        global resumes_df_loaded, internships_df_loaded, similarity_matrix
        if resumes_df_loaded is None or internships_df_loaded is None or similarity_matrix is None:
            load_data_and_model()
            if resumes_df_loaded is None or internships_df_loaded is None or similarity_matrix is None:
                return jsonify({"error": "Data and model could not be loaded"}), 500

        top_matches = get_top_resumes_for_job(
            job_index=job_index,
            similarity_matrix=similarity_matrix,
            resumes_df=resumes_df_loaded.copy(),
            internships_df=internships_df_loaded,
            top_n=top_n
        )

        return jsonify(to_json_safe(top_matches.to_dict(orient='records')))
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route('/student/chat', methods=['POST'])
@role_required('student')
def student_chat():
    try:
        data = request.get_json() or {}
        message = data.get('message', '').strip()
        resume_text = data.get('resume_text', '').strip()
        resume_location = data.get('location', 'Unknown')
        social_category = data.get('social_category', 'General')
        past_participation = int(data.get('past_participation', 0) or 0)
        student_name = data.get('student_name', '').strip()
        student_email = data.get('student_email', '').strip()
        applications = data.get('applications', [])

        if not message:
            return jsonify({'error': 'Missing message'}), 400

        intent = detect_chat_intent(message)
        chat_response = build_chat_answer(
            intent=intent,
            message=message,
            resume_text=resume_text,
            resume_location=resume_location,
            social_category=social_category,
            past_participation=past_participation,
            student_name=student_name,
            student_email=student_email,
            applications=applications,
        )

        return jsonify({
            'answer': chat_response['answer'],
            'sources': chat_response.get('sources', []),
            'intent': intent,
        })

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/upload_resume', methods=['POST'])
@role_required('student')
def upload_resume():
    """Upload and parse resume file (PDF/DOCX)"""
    try:
        print("Starting upload_resume function")
        
        if 'file' not in request.files:
            print("Error: No file in request")
            return jsonify({"error": "No file uploaded"}), 400
        
        file = request.files['file']
        print(f"File received: {file.filename}")
        
        if file.filename == '':
            print("Error: Empty filename")
            return jsonify({"error": "No file selected"}), 400
        
        if file and allowed_file(file.filename):
            print("File type allowed, processing...")
            filename = secure_filename(file.filename)
            instant_match = request.form.get('instant_match', 'false').lower() == 'true'
            if instant_match:
                unavailable_response = matching_data_unavailable_response()
                if unavailable_response is not None:
                    return unavailable_response
            file_path = os.path.join(UPLOAD_FOLDER, filename)
            print(f"Saving to: {file_path}")
            
            try:
                file.save(file_path)
                print("File saved successfully")
            except Exception as e:
                print(f"Error saving file: {e}")
                return jsonify({"error": f"Error saving file: {str(e)}"}), 500
            
            # Extract text from file
            try:
                print("Extracting text from file...")
                resume_text = parse_resume_file(file_path, filename)
                print(f"Extracted text length: {len(resume_text)}")
            except Exception as e:
                print(f"Error parsing file: {e}")
                return jsonify({"error": f"Error parsing file: {str(e)}"}), 500
            
            if not resume_text.strip():
                print("Error: No text extracted")
                return jsonify({"error": "Could not extract text from file"}), 400
            
            # Validate if the content is actually a resume
            try:
                print("Validating resume content...")
                is_valid, validation_message = validate_resume_content(resume_text)
                print(f"Validation result: {is_valid}, Message: {validation_message}")
                
                # Additional debugging for failed validation
                if not is_valid:
                    print(f"Resume text preview (first 500 chars): {resume_text[:500]}")
                    print(f"Resume text length: {len(resume_text)}")
                    
                    # Check what triggered the rejection
                    text_lower = resume_text.lower()
                    strong_non_resume_indicators = [
                        'invoice', 'bill to', 'amount due', 'payment terms', 'total cost', 'price',
                        'menu', 'appetizers', 'main courses', 'desserts', 'restaurant',
                        'abstract', 'methodology', 'bibliography', 'references cited', 'chapter',
                        'once upon a time', 'the end', 'dear sir', 'sincerely yours',
                        'recipe', 'ingredients', 'cooking instructions', 'serves',
                        'terms and conditions', 'warranty', 'disclaimer',
                        'patient', 'diagnosis', 'treatment', 'medication',
                        'balance sheet', 'profit and loss', 'financial statement'
                    ]
                    
                    found_triggers = [indicator for indicator in strong_non_resume_indicators if indicator in text_lower]
                    if found_triggers:
                        print(f"Strong rejection triggers found: {found_triggers}")
                
                if not is_valid:
                    return jsonify({"error": f"Invalid resume content: {validation_message}"}), 400
                    
            except Exception as e:
                print(f"Error validating resume content: {e}")
                return jsonify({"error": f"Error validating resume content: {str(e)}"}), 500
            
            # Clean and preprocess the resume text
            try:
                print("Preprocessing text...")
                cleaned_resume = preprocess_text(resume_text)
                print("Text preprocessed successfully")
            except Exception as e:
                print(f"Error preprocessing text: {e}")
                return jsonify({"error": f"Error preprocessing text: {str(e)}"}), 500
            
            # Get instant matching if requested
            print(f"Instant match requested: {instant_match}")
            
            if instant_match:
                try:
                    print("Starting instant matching...")
                    top_n = int(request.form.get('top_n', 10))
                    
                    # Create temporary resume entry for matching
                    global model, internship_embeddings, internships_df_loaded
                    
                    print("Generating embeddings...")
                    # Generate embedding for uploaded resume
                    resume_embedding = model.encode([cleaned_resume], convert_to_tensor=True).cpu().numpy()
                    print("Embeddings generated")
                    
                    # Calculate similarity with all internships
                    similarities = cosine_similarity(resume_embedding, internship_embeddings)[0]
                    print("Similarities calculated")
                    
                    # Create mock resume data for scoring
                    mock_resume_data = {
                        'Location': request.form.get('location', 'Unknown'),
                        'SocialCategory': request.form.get('social_category', 'General'),
                        'PastParticipation': int(request.form.get('past_participation', 0))
                    }
                    print(f"Mock resume data: {mock_resume_data}")
                    
                    # Calculate final scores
                    combined_scores = internships_df_loaded.copy()
                    combined_scores['Skills_Score'] = similarities
                    combined_scores['Final_Score'] = combined_scores.apply(
                        lambda row: calculate_final_score(
                            skills_score=row['Skills_Score'],
                            resume_location=mock_resume_data['Location'],
                            internship_location=row['Location'],
                            resume_social_cat=mock_resume_data['SocialCategory'],
                            internship_aa_preference=row['AA_Preference'],
                            past_participation=(mock_resume_data['PastParticipation'] > 0)
                        ), axis=1
                    )
                    print("Final scores calculated")
                    
                    # Get top matches
                    available_internships = combined_scores[combined_scores['Allocated_Spots'] < combined_scores['Capacity']].copy()
                    top_matches = available_internships.sort_values(by='Final_Score', ascending=False).head(top_n)
                    print(f"Found {len(top_matches)} top matches")
                    
                    result = {
                        "message": "Resume uploaded and processed successfully",
                        "resume_text": resume_text[:500] + "..." if len(resume_text) > 500 else resume_text,
                        "instant_matches": to_json_safe(top_matches[['Role', 'Company Name', 'Location', 'Skills', 'Stipend', 'Sector', 'Skills_Score', 'Final_Score', 'Capacity', 'Internship_Index']].to_dict(orient='records'))
                    }
                    print("Result prepared successfully")
                    
                except Exception as e:
                    print(f"Error in instant matching: {e}")
                    return jsonify({"error": f"Error in instant matching: {str(e)}"}), 500
            else:
                print("No instant matching requested")
                result = {
                    "message": "Resume uploaded and processed successfully",
                    "resume_text": resume_text[:500] + "..." if len(resume_text) > 500 else resume_text
                }
            
            # Clean up uploaded file
            try:
                os.remove(file_path)
                print("Uploaded file cleaned up")
            except Exception as e:
                print(f"Warning: Could not remove uploaded file: {e}")
            
            print("Upload resume function completed successfully")
            return jsonify(result)
        else:
            print("File type not allowed")
            return jsonify({"error": "File type not allowed. Please upload PDF, DOCX, or TXT files."}), 400
            
    except Exception as e:
        print(f"General error in upload_resume: {e}")
        return jsonify({"error": str(e)}), 500


@app.route('/submit_application', methods=['POST'])
@role_required('student')
def submit_application():
    """Submit application for internship with deadline support"""
    try:
        data = request.get_json(silent=True) or {}
        user = current_user()
        if user is None:
            return jsonify({"error": "Authentication required"}), 401

        try:
            internship_index = int(data.get("internship_id"))
            internship = get_internship_by_id(internship_index)
            if internship is None:
                raise IndexError
        except (TypeError, ValueError, IndexError):
            return jsonify({"error": "'internship_id' must identify a valid internship"}), 400

        try:
            with get_db_connection() as connection:
                cursor = connection.execute(
                    '''
                    INSERT INTO applications (
                        student_id, internship_id, resume_text, location,
                        social_category, past_participation, submitted_at,
                        status, internship_title, company
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)
                    ''',
                    (
                        user['id'],
                        internship_index,
                        data.get('resume_text'),
                        data.get('location'),
                        data.get('social_category'),
                        int(data.get('past_participation', 0) or 0),
                        datetime.now().isoformat(),
                        internship.get("Role", ""),
                        internship.get("Company Name", ""),
                    ),
                )
                application_id = cursor.lastrowid
        except sqlite3.IntegrityError as error:
            if 'UNIQUE' in str(error).upper():
                return jsonify({"error": "You have already applied to this internship"}), 409
            return jsonify({"error": "Unable to save application"}), 400

        return jsonify({
            "message": "Application submitted successfully",
            "application_id": application_id,
            "status": "pending"
        }), 201
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route('/set_deadline', methods=['POST'])
@role_required('admin')
def set_deadline():
    """Set application deadline for internships"""
    try:
        data = request.get_json(silent=True) or {}
        internship_id = data.get('internship_id')
        deadline_str = data.get('deadline')

        if internship_id is None or not deadline_str:
            return jsonify({"error": "Both 'internship_id' and 'deadline' are required"}), 400

        try:
            internship_index = int(internship_id)
            deadline = datetime.fromisoformat(deadline_str)
        except (TypeError, ValueError):
            return jsonify({"error": "'internship_id' must be an integer and 'deadline' must be ISO formatted"}), 400

        if get_internship_by_id(internship_index) is None:
            return jsonify({"error": "Internship not found"}), 404

        with get_db_connection() as connection:
            connection.execute(
                '''
                INSERT INTO deadlines (internship_id, deadline, updated_at)
                VALUES (?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(internship_id) DO UPDATE SET
                    deadline = excluded.deadline,
                    updated_at = CURRENT_TIMESTAMP
                ''',
                (internship_index, deadline.isoformat()),
            )
        
        return jsonify({
            "message": "Deadline set successfully",
            "internship_id": internship_index,
            "deadline": deadline.isoformat()
        })
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route('/get_applications', methods=['GET'])
@role_required('admin')
def get_applications():
    """Get all submitted applications"""
    try:
        internship_id = request.args.get('internship_id')
        if internship_id:
            try:
                internship_id = int(internship_id)
            except ValueError:
                return jsonify({"error": "'internship_id' must be an integer"}), 400
        return jsonify(get_persisted_applications(internship_id))
            
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route('/process_deadline_matching', methods=['POST'])
@role_required('admin')
@matching_data_required
def process_deadline_matching():
    """Process AI matching after deadline expires"""
    try:
        global model, internships_df_loaded
        data = request.get_json()
        internship_id = data.get('internship_id')

        if internship_id is None:
            return jsonify({"error": "Missing 'internship_id'"}), 400

        try:
            internship_index = int(internship_id)
        except (TypeError, ValueError):
            return jsonify({"error": "'internship_id' must be an integer"}), 400

        internship_data = get_internship_by_id(internship_index)
        if internship_data is None:
            return jsonify({"error": "Internship not found"}), 404

        with get_db_connection() as connection:
            deadline_row = connection.execute(
                'SELECT deadline FROM deadlines WHERE internship_id = ?',
                (internship_index,),
            ).fetchone()
        if deadline_row is None:
            return jsonify({"error": "No deadline has been set for this internship"}), 400
        
        # Check if deadline has passed
        deadline = datetime.fromisoformat(deadline_row['deadline'])
        if datetime.now() < deadline:
            return jsonify({"error": "Deadline has not yet passed"}), 400
        
        # Only pending applications are eligible for a first allocation.
        internship_applications = get_persisted_applications(internship_index, status='pending')
        
        if not internship_applications:
            return jsonify({"error": "No applications found for this internship"}), 404
        
        # Load model if needed
        if model is None or internship_embeddings is None:
            load_data_and_model()
        if model is None:
            return jsonify({"error": "Matching model could not be loaded"}), 503

        # Process each application
        results = []
        for app in internship_applications:
            # Preprocess resume text
            cleaned_resume = preprocess_text(app['resume_text'])
            
            # Generate embedding
            resume_embedding = model.encode([cleaned_resume], convert_to_tensor=True).cpu().numpy()
            
            # Find internship details
            internship_embedding = model.encode([preprocess_text(internship_data['Role'])], convert_to_tensor=True).cpu().numpy()
            
            # Calculate similarity
            similarity = cosine_similarity(resume_embedding, internship_embedding)[0][0]
            
            # Calculate final score
            final_score = calculate_final_score(
                skills_score=similarity,
                resume_location=app['location'],
                internship_location=internship_data['Location'],
                resume_social_cat=app['social_category'],
                internship_aa_preference=internship_data['AA_Preference'],
                past_participation=(app['past_participation'] > 0)
            )
            
            results.append({
                "application_id": app["id"],
                "student_name": app["student_name"],
                "student_email": app["student_email"],
                "Skills_Score": float(similarity),
                "Final_Score": float(final_score),
                "Role": internship_data['Role'],
                "Company Name": internship_data.get('Company Name', ''),
                "Location": internship_data.get('Location', ''),
                "Category": internship_data.get('Category', ''),
                "student_name": app["student_name"],
                "student_email": app["student_email"]
            })
        
        # Sort by final score
        results.sort(key=lambda x: x['Final_Score'], reverse=True)
        
        # Update application statuses and allocated capacity atomically.
        capacity = int(internship_data['Capacity'])
        with get_db_connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            persisted_internship = connection.execute(
                'SELECT capacity, allocated_spots FROM internships WHERE id = ?',
                (internship_index,),
            ).fetchone()
            if persisted_internship is None:
                raise ValueError("Internship not found")

            allocated_spots = int(persisted_internship['allocated_spots'])
            selected_count = 0
            for result in results:
                if allocated_spots + selected_count < capacity:
                    status = "selected"
                    selected_count += 1
                else:
                    status = "not_selected"
                updated = connection.execute(
                    '''
                    UPDATE applications
                    SET status = ?
                    WHERE id = ? AND status = 'pending'
                    ''',
                    (status, result["application_id"]),
                )
                if updated.rowcount != 1:
                    raise RuntimeError("Application changed while allocation was in progress")
                result["status"] = status

            new_allocated_spots = allocated_spots + selected_count
            updated_internship = connection.execute(
                '''
                UPDATE internships
                SET allocated_spots = ?
                WHERE id = ? AND allocated_spots + ? <= capacity
                ''',
                (new_allocated_spots, internship_index, selected_count),
            )
            if updated_internship.rowcount != 1:
                raise RuntimeError("Allocation exceeds internship capacity")

        internships_df_loaded.loc[
            internships_df_loaded['Internship_Index'] == internship_index,
            'Allocated_Spots'
        ] = new_allocated_spots

        return jsonify(to_json_safe({
            "message": "Deadline matching completed",
            "total_applications": len(results),
            "selected_count": selected_count,
            "capacity": capacity,
            "results": results
        }))
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500


if __name__ == '__main__':
    app.run(debug=True, port=5000)