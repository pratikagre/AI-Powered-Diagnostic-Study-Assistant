# GapFinder AI — Diagnostic Study Assistant ("Study Doctor")

GapFinder AI is a full-stack, RAG-powered diagnostic study application built for **Hackathon PS 2026**. Instead of waiting passively for students to ask questions, it ingests their syllabus, textbook/lecture notes, and past exam papers, runs citation-grounded diagnostic quizzes, diagnoses exact knowledge gaps (**Weak / Medium / Strong**), and generates an adaptive revision plan that updates automatically as scores improve.

## Core Loop

```
Upload (Syllabus + Notes + Past Papers)
  → Build Syllabus Topic Map & Exam Weightage
  → Take Grounded Diagnostic Quiz (with exact page/section citations)
  → Inspect Gap Report (Weak / Medium / Strong + clinical reasons)
  → Follow Personalized Revision Plan (time-bound & priority-sorted)
  → Re-Test Weak Spots → Plan Adapts Automatically
```

## Strict Two-Stage RAG Architecture

GapFinder AI enforces a strict separation between **Retrieval** and **Generation** in `backend/rag_engine.py`:

1. **Stage A — Deterministic Retrieval Only (`retrieve_context`, `retrieve_topic_context`)**
   - Queries ChromaDB (`storage/chroma_db`) filtered strictly by `user_id` and `doc_type="notes"`.
   - Scores candidate chunks using hybrid similarity (60% vector cosine similarity + 40% lexical keyword overlap) and filters out low-relevance noise.
   - Attaches immutable citation metadata (`filename`, `page`, `section_heading`). Zero LLM calls occur in Stage A.

2. **Stage B — Constrained Grounded Generation (`generate_grounded_quiz`, `evaluate_answer_grounded`, `answer_topic_chat_grounded`)**
   - Receives **only** Stage A retrieved chunks.
   - Validates every generated citation against Stage A's retrieved metadata.
   - In the "Explain This Topic" assistant, if Stage A returns no chunks above threshold, Stage B refuses outside knowledge rather than hallucinating.
   - Every quiz question and tutor reply exposes an **Inspect Stage A Chunks** view in the UI.

## Quick Start

### 1. Run the App (Unified Backend + Built Frontend)

```powershell
# Optional: copy .env.example to .env and add GEMINI_API_KEY or OPENAI_API_KEY
# (Works out-of-the-box without an API key via Built-in Grounded Local Mode)

uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```

Open `http://127.0.0.1:8000` in your browser.

### 2. Development Mode (Separate Vite HMR Frontend)

```powershell
# Terminal 1 (Backend)
uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload

# Terminal 2 (Frontend)
cd frontend
npm install
npm run dev
```

### Demo Credentials

- **Email:** `student@demo.com`
- **Password:** `demo123`
- Includes a 1-click **Demo Login** button and pre-seeded multi-page PDFs (`Bio201_Syllabus.pdf`, `Bio201_Cellular_Energetics_Notes.pdf`, `Bio201_Past_Exam_2025.pdf`), linked past-paper questions, two historical quiz attempts, a Gap Report, and an Adaptive Revision Plan.

## Running Tests

```powershell
pytest tests/test_backend.py -v
```
