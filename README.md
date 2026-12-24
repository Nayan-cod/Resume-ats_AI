# 📄 ResumeAI ATS — AI-Powered Applicant Tracking System

Welcome to **ResumeAI ATS**, a dual-interface, AI-driven Applicant Tracking System. This project automates the resume screening process by parsing PDF documents, anonymizing PII (Personally Identifiable Information) to prevent recruitment bias, performing similarity searches via vector embeddings, and scoring/ranking candidates against Job Descriptions using an LLM.

---

## 🏗️ Architecture Overview

The system consists of a **FastAPI backend** (serving REST endpoints and WebSocket notifications), a **Vite + React frontend** (providing candidate and recruiter dashboards), and integrates AI components for RAG (Retrieval-Augmented Generation) and PII redaction.

```mermaid
graph TD
    %% Roles
    Candidate[Candidate User] -->|1. Register/Login & Upload Resume| FE[React/Vite Frontend]
    Recruiter[Recruiter / HR] -->|Create JDs & Review Scores| FE

    %% Frontend to Backend
    FE -->|API Requests & JWT Auth| BE[FastAPI Backend]
    BE -->|Real-time WS Notifications| FE

    %% Backend Services
    subgraph Backend Services
        BE -->|User & Application DB| DB[(SQLite / PostgreSQL)]
        BE -->|Parse PDF| Docling[Docling Parser]
        BE -->|Detect & Redact PII| CustomAnonymizer[Custom PII Anonymizer]
        BE -->|Generate Embeddings| Embeddings[Gemini / MiniLM Embeddings]
        BE -->|Semantic Similarity Vector DB| Qdrant[(Qdrant In-Memory Vector Store)]
        BE -->|Reasoning, Scoring & QA| LLM[Google Gemini / Fallback LLMs]
    end
    %% Automatic Workflows
    BE -.->|Notification Emails| SMTP[Gmail SMTP Service]
```
---

## ✨ Feature Highlights

*   👥 **Dual-Interface Dashboards**: 
    *   **Candidate Portal**: Job listing views, resume upload dropzones, application status logs, and feedback notifications.
    *   **Recruiter Portal**: Job creation forms, candidate rosters sorted by AI score, visual analysis graphs, and status controls (Approve/Reject).
*   🤖 **AI Screen & Match scoring**: Evaluates candidate resumes against target job descriptions, outputting a match score (0-100), detailed strengths/weaknesses justification, and interview question suggestions.
*   🔒 **PII Redaction & Privacy**: Uses a high-precision custom PII anonymizer targeting names, email addresses, phone numbers, and social URLs to eliminate unconscious bias during candidate screening.
*   💬 **AI Assistant (RAG Chatbot)**: Includes a real-time virtual assistant to answer questions about candidate applications or platform capabilities.
*   ⚡ **Real-Time WebSockets**: Instantly pushes recruitment progress, application receipts, and processing completions directly to the frontend dashboards.
*   📬 **Automated Email Notifications**: Integrates SMTP (with Fernet encrypted credentials) and supports automation for select/reject candidate communications.

---

## 🛠️ Technology Stack

### Backend
*   **Framework**: FastAPI (Python 3.10+)
*   **Parsing**: Docling (high-fidelity PDF-to-Markdown)
*   **PII Anonymization**: Custom Regex & Anchor-Based Redactor (Name, Email, Phone, Social URLs)
*   **Orchestration**: LangChain, LangChain Hugging Face, and LangSmith (optional tracing)
*   **Vector Database**: Qdrant (In-Memory collection)
*   **Primary DB**: SQLite (for zero-setup dev) and PostgreSQL (for production)
*   **Authentication**: JWT (JSON Web Tokens) with `bcrypt` password hashing

### Frontend
*   **Framework**: React 19 (Vite)
*   **Styling**: TailwindCSS
*   **Animations**: Framer Motion
*   **Charts**: Recharts (for visual application demographics and score distributions)
*   **Icons**: Lucide React

---

## 📂 Repository Structure

*   [`backend/`](file:///c:/College/Resume-ats_AI/backend): FastAPI source code, routers, services, database configurations, and environment configurations.
*   [`frontend/`](file:///c:/College/Resume-ats_AI/frontend): React SPA, state contexts, dashboard views, custom components, and asset configurations.
*   [`documents/`](file:///c:/College/Resume-ats_AI/documents): Project design documentation, canvases, and archive reports.
*   [`Makefile`](file:///c:/College/Resume-ats_AI/Makefile): Automation commands to install dependencies, run developments servers, and clean caches.

---

## 🚀 Getting Started

### Prerequisites
*   Python 3.10 or higher installed.
*   Node.js (v18+) and npm installed.
*   A Google Gemini API Key (or an alternative supported provider key such as Groq, OpenAI, OpenRouter, or Hugging Face).

### Quick Setup

You can run the entire workspace using the provided [`Makefile`](file:///c:/College/Resume-ats_AI/Makefile):

1.  **Clone the repository**:
    ```bash
    git clone https://github.com/your-username/Resume-ats_AI.git
    cd Resume-ats_AI
    ```

2.  **Install all dependencies**:
    ```bash
    make install
    ```
    *This runs `pip install` inside the backend directory and `npm install` inside the frontend.*

3.  **Configure Environment Variables**:
    *   Navigate to [`backend/`](file:///c:/College/Resume-ats_AI/backend) and copy `.env.example` to `.env`.
        ```bash
        cp backend/.env.example backend/.env
        ```
    *   Populate your `GEMINI_API_KEY` (or another supported LLM provider key) and make any adjustments to database or authentication secrets. Refer to the **Environment Configuration** section below.

4.  **Run Development Servers**:
    *   In terminal 1, launch the FastAPI backend:
        ```bash
        make dev-backend
        ```
    *   In terminal 2, launch the Vite frontend:
        ```bash
        make dev-frontend
        ```

5.  **Verify Setup**:
    *   Open your browser and navigate to `http://localhost:5173`.
    *   The API Swagger documentation will be available at `http://localhost:8001/docs`.

---

### 💻 Running the Project Step-by-Step (Manual / Windows Setup)

If you are on Windows or do not have `make` installed, follow these manual steps to get the project up and running:

#### 1. Setup the Backend
1. Open a new terminal and navigate to the `backend` directory:
   ```bash
   cd backend
   ```
2. Create a Python virtual environment:
   ```bash
   python -m venv venv
   ```
3. Activate the virtual environment:(.\venv\Scripts\Activate  )
   * **Windows (PowerShell)**:
     ```powershell
     .\venv\Scripts\Activate.ps1
     ```
   * **Windows (Command Prompt)**:
     ```cmd
     .\venv\Scripts\activate.bat
     ```
   * **macOS / Linux**:
     ```bash
     source venv/bin/activate
     ```
4. Install all Python dependencies:
   ```bash
   pip install -r requirements.txt
   ```
5. Configure environment variables:
   * Copy the `.env.example` file to `.env`:
     ```bash
     cp .env.example .env
     ```
   * Open the `.env` file and fill in your credentials (such as `GEMINI_API_KEY`, `DATABASE_URL`, `SMTP_EMAIL`, `SMTP_PASSWORD`, and `DEMO_RECIPIENT_EMAIL`).
6. Start the FastAPI backend server:
   ```bash
   python main.py
   ```

#### 2. Setup the Frontend
1. Open a second terminal window and navigate to the `frontend` directory:
   ```bash
   cd frontend
   ```
2. Install the Node.js package dependencies:
   ```bash
   npm install
   ```
3. Start the Vite React development server:
   ```bash
   npm run dev
   ```

#### 3. Access the Applications
* **Frontend Web App**: Open your browser and navigate to `http://localhost:5173` to log in as an HR or Candidate.
* **FastAPI Docs (Swagger UI)**: Navigate to `http://localhost:8001/docs` (requires an authenticated `hr` Bearer token — deny-by-default).

---

## 🔒 Security Highlights

* **Deny-by-Default Access Control**: `AccessControlMiddleware` requires a valid Bearer JWT on every endpoint outside the explicit public allowlist, with role gates on HR/admin routes (`/api/hr/*`, `/api/candidates`, `/docs`, `/openapi.json`) and candidate routes (`/api/my-applications`).
* **Object-Level Authorization (OLA)**: Job and application endpoints enforce ownership checks via `authorize_job_owner` and `authorize_application_access`; raw storage paths and internal `hr_id` fields are stripped from API responses.
* **Private Resume Streaming**: The unauthenticated `/uploads` static mount is removed; resumes are streamed exclusively via ownership-verified `GET /api/applications/{app_id}/resume`.
* **HR Invite Code Gate**: Registering with `role="hr"` requires a matching `HR_INVITE_CODE` (fails closed with `403` if unset).
* **Upload, SSRF & Abuse Protection**: PDF uploads verify `.pdf` extension, 5 MB limit, and `%PDF-` magic bytes; custom SMTP settings block private/loopback/metadata IPs and non-mail ports; sliding-window rate limits protect auth, `/analyze`, and `/api/chat`.
* **Secret Hygiene & Production Fail-Closed**: `JWT_SECRET`, `SMTP_ENCRYPTION_KEY`, and `DATABASE_URL` have no hardcoded credential defaults and fail closed in production. Vite loads only `VITE_*` public variables.

---

## ⚙️ Environment Configuration

Here are the key environment configurations required in [`backend/.env`](file:///c:/College/Resume-ats_AI/backend/.env):

| Variable | Description | Default / Example |
| :--- | :--- | :--- |
| `GEMINI_API_KEY` | Google Gemini API key for matcher, chatbot, and embeddings | `AIza...` |
| `GEMINI_MODEL` | Primary Gemini model (with automatic Flash fallback on 503/429) | `gemini-3.8-flash` |
| `HUGGINGFACEHUB_API_TOKEN` | Optional Hugging Face fallback token for LLM/embeddings | `hf_...` |
| `EMBEDDINGS_MODEL` | Fallback Hugging Face embedding model | `sentence-transformers/all-MiniLM-L6-v2` |
| `DATABASE_URL` | PostgreSQL connection URI (required; fails closed if unset) | `postgresql://user:pass@host:5432/ats_db` |
| `JWT_SECRET` | Strong random secret for signing JWT tokens (HS256) | *Required in production* |
| `HR_INVITE_CODE` | Required invite code for registering new `hr` accounts | *Fails closed if unset* |
| `CORS_ORIGINS` | Comma-separated allowed frontend origins | `http://localhost:5173` |
| `CORS_ORIGIN_REGEX` | Optional regex for preview origins (disabled by default) | *Unset by default* |
| `SMTP_EMAIL` | Credentials for automated HR email notifications | `your-email@gmail.com` |
| `SMTP_ENCRYPTION_KEY` | Fernet key for encrypting SMTP credentials in DB | *Required in production* |

> [!IMPORTANT]
> **Outbound SMTP Port Blocks on Render Free Tier**:
> Standard SMTP ports (`25`, `465`, `587`) are **blocked** on Render's Free Tier, which causes direct Gmail SMTP connection timeouts. 
> 
> **How to make it work:**
> * **Option A (Local Testing)**: Test it locally on your computer using standard Gmail SMTP on port `587`, as local ISPs do not block SMTP traffic.

> * **Option B (Clean Production Setup)**: Upgrade your Render Web Service to any paid tier (starting at $7/month), which instantly unblocks ports `587` and `465`.
> 
> For full details, see the [Deployment & Troubleshooting Guide](file:///c:/College/Resume-ats_AI/documents/documentation/deployment_troubleshooting.md#Issue-7b-HR-Email-Settings--SMTP-Port-Blocks-on-Render-Free-Tier).

---
