# AI-Based Smart Internship Allocation Engine

## 1. Project Overview

The AI-Based Smart Internship Allocation Engine is a Flask and React application
for matching resumes with internship opportunities and managing the application
and allocation workflow. It combines Sentence-BERT embeddings with cosine
similarity and additional rule-based factors such as location, social category,
and past participation.

The backend provides session-based authentication, SQLite persistence, resume
upload and parsing, matching endpoints, application management, deadlines, and
capacity-aware deadline processing. The frontend provides student and admin
interfaces built with React, Vite, and Material UI.

This project is suitable for local development and portfolio demonstration. It
has not been hardened or configured as a production-ready deployment.

## 2. Key Features

- Student registration and login.
- Separate student and administrator roles.
- Flask session authentication with server-side role checks.
- CSRF protection for authenticated write requests.
- Internship data imported from CSV into SQLite.
- Resume-to-internship matching for students.
- Internship-to-resume matching for administrators.
- Resume upload and text extraction for PDF, DOCX, and TXT files.
- Resume-content validation before processing.
- Optional instant matching after resume upload.
- Student application submission with duplicate-application prevention.
- Administrator application listing.
- Internship deadlines and deadline-triggered matching.
- SQLite persistence for users, internships, applications, deadlines, capacity,
  and allocated spots.
- Student chatbot responses based on internship and application information.

## 3. Technology Stack

### Backend

- Python
- Flask
- SQLite
- pandas and NumPy
- scikit-learn cosine similarity
- Sentence Transformers with `all-MiniLM-L6-v2`
- NLTK preprocessing resources
- `pypdf` for PDF extraction
- `python-docx` for DOCX extraction
- Flask-CORS
- pytest

### Frontend

- React 19
- Vite
- React Router
- Material UI and Emotion
- Chart.js and `react-chartjs-2`
- Browser `fetch` API

The backend dependency versions are listed in
[`backend/requirements.txt`](backend/requirements.txt). Frontend dependencies
are listed in [`frontend/package.json`](frontend/package.json).

## 4. System Architecture

```text
React/Vite frontend
        |
        | HTTP fetch requests with session cookies and CSRF headers
        v
Flask API (backend/app.py)
        |
        +-- SQLite: users, internships, applications, deadlines
        +-- internships_updated.csv: imported into SQLite at startup
        +-- resumes_updated.csv: local-only resume matching dataset
        +-- Sentence-BERT model name: runtime embeddings and similarity scoring
        +-- PDF/DOCX/TXT parsing for uploaded resumes
```

Internship records are imported idempotently from
`backend/internships_updated.csv` into SQLite. Resume matching data is loaded
from a separate local CSV and is not stored in the repository.

If the resume dataset or matching model cannot be loaded, Flask startup
continues, but matching-dependent operations return HTTP `503 Service
Unavailable` with a JSON error indicating that matching data is unavailable.
Ordinary resume parsing does not require the stored resume dataset.

## 5. How the AI Matching Works

### Resume parsing

Uploaded files are accepted with PDF, DOCX, or TXT extensions. The backend:

1. Saves the upload temporarily under `backend/uploads/`.
2. Extracts text using `pypdf`, `python-docx`, or UTF-8 text reading.
3. Validates that the content resembles a resume.
4. Normalizes the text by lowercasing, removing URLs, email-like strings,
   digits, punctuation, stop words, and applying lemmatization.

Uploaded files are intended to be temporary and are removed after processing
when the processing path completes.

### Sentence-BERT embeddings

The backend asks Sentence Transformers to load the model by the name
`all-MiniLM-L6-v2` and generates embeddings for cleaned resume text and
internship descriptions. The current code does not pass the bundled
`backend/sentence_bert_model/` directory to Sentence Transformers, so that
directory is not the explicit runtime loading path. The library may resolve
the named model from its local cache or download it according to the installed
Sentence Transformers configuration.

The committed resume pickle and NumPy embedding artifacts are not required by
the current runtime path and should not be published with the project.

### Cosine similarity

Cosine similarity compares the resume and internship embeddings. Results are
ranked from highest to lowest similarity.

### Additional matching factors

The final score combines the semantic skills score with weighted rule-based
factors:

- Skills similarity: default weight `0.7`.
- Location compatibility: default weight `0.1`.
- Social-category and affirmative-action preference compatibility: default
  weight `0.1`.
- Past-participation factor: default weight `0.1`.

The matching implementation is a ranking system. It does not claim model
accuracy, fairness, or eligibility compliance, and it does not replace human
review.

## 6. Database Architecture

### SQLite

The default database is:

```text
backend/users.sqlite3
```

This file is local application data and must not be committed or uploaded to
GitHub. It may contain account records, password hashes, applications,
deadlines, and allocation state.

### Tables

- `users`: student and administrator accounts, password hashes, roles, and
  creation timestamps.
- `internships`: imported internship records, capacity, and allocated spots.
- `applications`: student applications, submitted resume text, status, and
  internship references.
- `deadlines`: internship deadlines and update timestamps.

### Database initialization

The database and tables are created automatically when the Flask application is
initialized. Internship rows are imported from
`backend/internships_updated.csv` using a repeatable import key, so repeated
startup does not duplicate imported rows. Imported internships receive an
initial capacity of `1` when the source CSV does not provide a capacity field.

## 7. Project Structure

```text
backend/
  app.py                         Flask API and matching workflow
  create_admin.py                Private administrator creation CLI
  internships_updated.csv        Internship source data
  sentence_bert_model/           Bundled model assets
  requirements.txt               Python dependencies
  test_*.py                      Backend tests
  users.sqlite3                  Local database; ignored by Git
  uploads/                       Temporary local uploads; ignored by Git

frontend/
  src/
    api/                         Frontend API client and development mocks
    components/Auth/             Authentication screens and route guard
    components/Student/          Student dashboard and chatbot
    components/Admin/            Administrator screens
  package.json                   Frontend dependencies and scripts
  vite.config.js                 Vite configuration
```

The following sensitive resume artifacts are intentionally excluded from the
repository:

- `backend/resumes_updated.csv`
- `backend/resumes_df_loaded.pkl`
- `backend/resume_embeddings.npy`

## 8. Prerequisites

- Windows PowerShell
- Python 3.10 or newer
- Node.js 18 or newer
- npm
- Access to an authorized copy of the resume dataset, if dataset-based
  matching is required

The first backend initialization may also need to download or access the
Sentence Transformer model and NLTK resources (`stopwords`, `wordnet`, and
`omw-1.4`).

## 9. Installation and Setup

### Backend setup for Windows

From the repository root:

```powershell
cd backend
py -3 -m venv ..\.venv
..\.venv\Scripts\python.exe -m pip install --upgrade pip
..\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

The project can also use an existing virtual environment. Keep virtual
environments outside Git-tracked source and do not commit them.

### Frontend setup

From the repository root:

```powershell
cd frontend
npm install
```

### Environment variables

Set these variables in the backend process environment as needed:

| Variable | Purpose | Default |
|---|---|---|
| `DATABASE_PATH` | SQLite database location | `backend/users.sqlite3` |
| `FLASK_SECRET_KEY` | Flask session signing key | A temporary random key |
| `FRONTEND_ORIGIN` | Allowed frontend origin for CORS | `http://localhost:5173` |
| `SESSION_COOKIE_SECURE` | Set to `1` when using HTTPS | `0` |
| `SKIP_MODEL_LOAD` | Set to `1` for tests or startup without model loading | Unset |

For development in PowerShell:

```powershell
$env:FLASK_SECRET_KEY = "use-a-local-development-secret"
$env:FRONTEND_ORIGIN = "http://localhost:5173"
```

For production, use a long, stable, private `FLASK_SECRET_KEY`, HTTPS, secure
cookies, and a production WSGI server. Do not put secrets in source code or
commit `.env` files.

### Admin creation

Create an administrator from the `backend` directory. The command prompts for
the name, email, and password and writes a password hash to SQLite:

```powershell
cd backend
..\.venv\Scripts\python.exe create_admin.py
```

Set `DATABASE_PATH` first if the application uses a non-default database path.
Public registration cannot create administrator accounts.

### Resume dataset setup

The application requires `backend/resumes_updated.csv` for dataset-based
resume matching. This file is excluded from GitHub because it contains resume
text and may contain personally identifying information.

The CSV must contain these columns:

- `Category`: text category returned with internship-to-resume matches.
- `Resume`: resume text. This is the source text used for preprocessing and
  embedding generation.
- `Location`: text location used in the final score.
- `SocialCategory`: text social-category value used in the final score.
- `PastParticipation`: boolean or numeric value that can be compared with
  zero; values greater than zero are treated as prior participation.

The current dataset also contains `cleaned_resume`, but the backend regenerates
that column from `Resume` with its preprocessing function, so it is not an
independent runtime input requirement. Resume text and text-like fields must
be readable by pandas as strings; missing values are not a substitute for the
required columns.

Obtain the dataset separately from an authorized source, or use a properly
licensed synthetic/public replacement. Do not assume that a dataset is
redistributable without verifying its license and privacy status. Place the
authorized local copy at:

```text
backend/resumes_updated.csv
```

The application does not download or reconstruct this file automatically. If
it is absent, Flask can still start, authenticate users, initialize SQLite,
and parse ordinary uploaded resumes, but matching-dependent endpoints return
HTTP `503`.

## 10. API Documentation

Protected routes use the Flask session cookie and server-side role checks.
The global CSRF middleware checks every `POST`, `PUT`, `PATCH`, and `DELETE`
request except `/login` and `/register`. A matching `csrf_token` cookie and
`X-CSRF-Token` request header are therefore required for all other write
requests, including matching, chat, upload, application, deadline, allocation,
and logout requests. `GET` requests do not require the CSRF header.

| Endpoint | Method | Purpose | Authentication |
|---|---:|---|---|
| `/` | GET | Health/welcome response | Public |
| `/register` | POST | Create a student account and start a session | Public; admin role rejected |
| `/login` | POST | Authenticate a user and start a session | Public |
| `/me` | GET | Return the current authenticated user | Authenticated |
| `/logout` | POST | Clear the current session | Authenticated + CSRF |
| `/get_internships` | GET | List available internships from SQLite | Authenticated |
| `/admin/dashboard/stats` | GET | Return administrator dashboard counts | Admin |
| `/match_internships` | POST | Rank internships for a dataset resume index | Student + matching data + CSRF |
| `/match_resumes` | POST | Rank resumes for an internship index | Admin + matching data + CSRF |
| `/student/chat` | POST | Return a student-oriented chatbot response | Student + CSRF |
| `/upload_resume` | POST | Parse and validate a PDF, DOCX, or TXT resume; optionally match it | Student + CSRF; instant matching also requires matching data |
| `/submit_application` | POST | Persist a student application in SQLite | Student + CSRF |
| `/set_deadline` | POST | Set or update an internship deadline | Admin + CSRF |
| `/get_applications` | GET | List persisted applications, optionally filtered by internship | Admin |
| `/process_deadline_matching` | POST | Rank pending applications and allocate available spots after a deadline | Admin + matching data + CSRF |

Matching-dependent endpoints return HTTP `503` with a JSON error when the
resume dataset or matching model is unavailable.

## 11. Running the Application

### Start the backend

```powershell
cd backend
..\.venv\Scripts\python.exe -m flask --app app run --debug --port 5000
```

The Flask development server listens on `http://localhost:5000`.

### Start the frontend

In a second PowerShell window:

```powershell
cd frontend
npm run dev
```

The Vite development server normally listens on `http://localhost:5173`.

The current frontend API client uses the local backend URL
`http://localhost:5000`. Update the frontend API configuration before using a
different backend host. The Flask development server and `debug` mode are for
local development only.

## 12. Running Backend Tests

From the repository root:

```powershell
..\.venv\Scripts\python.exe -m pytest -q
```

The tests use temporary SQLite databases and do not require the local
production database. Tests cover authentication, authorization, applications,
internship import and capacity persistence, deadlines, allocation, and
missing matching-data behavior.

## 13. Frontend Build and Lint

From the `frontend` directory:

```powershell
npm run lint
npm run build
```

The build command creates the production bundle under `frontend/dist/`.
Development mock utilities remain available for isolated development, but
production application flows should use the Flask API.

## 14. Limitations and Future Enhancements

- The application is not production-ready.
- The resume dataset is an external local dependency and is not distributed
  with the repository.
- Matching scores are not persisted for later analytics; the dashboard
  displays `N/A` when an average score is unavailable.
- The application uses SQLite, which may not be suitable for high-concurrency
  deployments.
- There is no automated database migration system.
- The backend uses the Flask development server for local execution.
- File upload validation and operational logging should be strengthened before
  deployment.
- The frontend still contains development/legacy mock utilities and some
  screens require further integration with backend management APIs.
- The matching system has no validated accuracy, fairness, or bias metrics.
- Human review, eligibility policy enforcement, appeals, audit logging, and
  production monitoring are not implemented.
- A production deployment should use a WSGI server, HTTPS, secure secret
  management, restricted CORS, backups, and stronger upload controls.

## License

No license file is currently included. Add an appropriate license before
publishing or redistributing the project.
