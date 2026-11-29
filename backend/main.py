"""FastAPI entry point and REST API routes for GapFinder AI."""

from __future__ import annotations

import json
import shutil
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

from backend.auth import (
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)
from backend.config import BASE_DIR, UPLOADS_DIR
from backend.database import (
    ChatMessage,
    Document,
    PastPaperQuestion,
    QuizAttempt,
    QuizQuestion,
    RevisionPlan,
    SessionLocal,
    Topic,
    User,
    get_db,
    init_db,
)
from backend.diagnostic import (
    build_topic_map_and_link_past_papers,
    compute_gap_report,
    generate_adaptive_revision_plan,
    serialize_topics,
)
from backend.ingestion import (
    chunk_pages,
    delete_document_chunks,
    extract_pages_from_file,
    get_chroma_collection,
    index_document_chunks,
)
from backend.models import (
    ApiKeyConfigRequest,
    AuthResponse,
    GenerateQuizRequest,
    LoginRequest,
    RegisterRequest,
    RevisionPlanRequest,
    SubmitQuizRequest,
    TopicChatRequest,
    UserOut,
)
from backend.rag_engine import (
    answer_topic_chat_grounded,
    evaluate_answer_grounded,
    generate_grounded_quiz,
    get_effective_llm_status,
    retrieve_context,
    retrieve_topic_context,
    set_runtime_api_config,
)
from backend.seed_demo import seed_demo_data

_bootstrapped = False


def ensure_bootstrapped() -> None:
    global _bootstrapped
    if _bootstrapped:
        return
    init_db()
    db = SessionLocal()
    try:
        seed_demo_data(db, force_reset=False)
        _bootstrapped = True
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_bootstrapped()
    yield


app = FastAPI(
    title="GapFinder AI — Diagnostic Study Assistant",
    version="1.0.0",
    description="RAG-powered diagnostic study engine with strict Retrieval/Generation separation.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def bootstrap_middleware(request, call_next):
    ensure_bootstrapped()
    return await call_next(request)


@app.get("/api/health")
def health_check() -> Dict[str, Any]:
    return {
        "status": "ok",
        "app": "GapFinder AI",
        "llm": get_effective_llm_status(),
    }


# ==============================================================================
# AUTHENTICATION
# ==============================================================================
@app.post("/api/auth/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower().strip()).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    token = create_access_token(user.id, user.email)
    return AuthResponse(
        access_token=token,
        user=UserOut(id=user.id, email=user.email, name=user.name, role=user.role),
    )


@app.post("/api/auth/register", response_model=AuthResponse)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    existing = db.query(User).filter(User.email == email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An account with this email already exists",
        )
    user = User(
        email=email,
        name=payload.name.strip(),
        password_hash=hash_password(payload.password),
        role="student",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token(user.id, user.email)
    return AuthResponse(
        access_token=token,
        user=UserOut(id=user.id, email=user.email, name=user.name, role=user.role),
    )


@app.get("/api/auth/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    return UserOut(
        id=current_user.id,
        email=current_user.email,
        name=current_user.name,
        role=current_user.role,
    )


@app.post("/api/config/llm")
def configure_llm(
    payload: ApiKeyConfigRequest,
    current_user: User = Depends(get_current_user),
):
    return {"llm": set_runtime_api_config(payload.provider, payload.api_key)}


# ==============================================================================
# DOCUMENT UPLOAD & INGESTION
# ==============================================================================
@app.get("/api/documents")
def list_documents(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    docs = (
        db.query(Document)
        .filter(Document.user_id == current_user.id)
        .order_by(Document.uploaded_at.desc(), Document.id.desc())
        .all()
    )
    return {
        "documents": [
            {
                "id": d.id,
                "filename": d.filename,
                "doc_type": d.doc_type,
                "page_count": d.page_count,
                "chunk_count": d.chunk_count,
                "preview_text": d.preview_text,
                "uploaded_at": d.uploaded_at.isoformat() if d.uploaded_at else "",
            }
            for d in docs
        ]
    }


@app.post("/api/documents/upload")
async def upload_document(
    file: UploadFile = File(...),
    doc_type: str = Form(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if doc_type not in ("syllabus", "notes", "past_paper"):
        raise HTTPException(
            status_code=400,
            detail="doc_type must be 'syllabus', 'notes', or 'past_paper'",
        )

    filename = Path(file.filename or "upload.txt").name
    ext = Path(filename).suffix.lower()
    if ext not in (".pdf", ".txt", ".md"):
        raise HTTPException(
            status_code=400,
            detail="Only .pdf, .txt, and .md files are supported",
        )

    user_dir = UPLOADS_DIR / f"user_{current_user.id}"
    user_dir.mkdir(parents=True, exist_ok=True)
    target_path = user_dir / filename
    if target_path.exists():
        stem = target_path.stem
        target_path = user_dir / f"{stem}_{int(datetime.now().timestamp())}{ext}"

    content = await file.read()
    target_path.write_bytes(content)

    pages = extract_pages_from_file(target_path)
    if not pages:
        target_path.unlink(missing_ok=True)
        raise HTTPException(
            status_code=400,
            detail="Could not extract readable text from the uploaded file.",
        )

    preview = pages[0]["text"][:280].replace("\n", " ")
    doc_row = Document(
        user_id=current_user.id,
        filename=filename,
        doc_type=doc_type,
        file_path=str(target_path),
        page_count=len(pages),
        chunk_count=0,
        preview_text=preview,
    )
    db.add(doc_row)
    db.commit()
    db.refresh(doc_row)

    chunks = chunk_pages(
        pages=pages,
        user_id=current_user.id,
        doc_id=doc_row.id,
        filename=filename,
        doc_type=doc_type,
    )
    doc_row.chunk_count = index_document_chunks(chunks)
    db.commit()
    db.refresh(doc_row)

    return {
        "document": {
            "id": doc_row.id,
            "filename": doc_row.filename,
            "doc_type": doc_row.doc_type,
            "page_count": doc_row.page_count,
            "chunk_count": doc_row.chunk_count,
            "preview_text": doc_row.preview_text,
            "uploaded_at": doc_row.uploaded_at.isoformat() if doc_row.uploaded_at else "",
        }
    }


@app.get("/api/documents/{doc_id}/chunks")
def get_document_chunks(
    doc_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = (
        db.query(Document)
        .filter(Document.id == doc_id, Document.user_id == current_user.id)
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    collection = get_chroma_collection()
    res = collection.get(
        where={"$and": [{"user_id": current_user.id}, {"doc_id": doc_id}]},
        include=["documents", "metadatas"],
    )
    chunks = []
    for cid, txt, meta in zip(res.get("ids") or [], res.get("documents") or [], res.get("metadatas") or []):
        chunks.append(
            {
                "chunk_id": cid,
                "content": txt,
                "page": meta.get("page", 1),
                "section_heading": meta.get("section_heading", "General"),
                "chunk_index": meta.get("chunk_index", 0),
            }
        )
    chunks.sort(key=lambda c: c["chunk_index"])
    return {"filename": doc.filename, "doc_type": doc.doc_type, "chunks": chunks}


@app.delete("/api/documents/{doc_id}")
def delete_document(
    doc_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = (
        db.query(Document)
        .filter(Document.id == doc_id, Document.user_id == current_user.id)
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    delete_document_chunks(current_user.id, doc_id)
    Path(doc.file_path).unlink(missing_ok=True)
    db.delete(doc)
    db.commit()
    return {"deleted": True, "doc_id": doc_id}


# ==============================================================================
# TOPIC MAP & PAST PAPER LINKING
# ==============================================================================
@app.get("/api/topics")
def get_topics(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return {"topics": serialize_topics(db, current_user.id)}


@app.post("/api/topics/build")
def rebuild_topic_map(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    topics = build_topic_map_and_link_past_papers(db, current_user.id)
    if not topics:
        raise HTTPException(
            status_code=400,
            detail="Upload a syllabus or study notes file before building the topic map.",
        )
    return {"topics": topics}


# ==============================================================================
# DIAGNOSTIC QUIZ & EVALUATION (Strict Stage A -> Stage B)
# ==============================================================================
@app.post("/api/quiz/generate")
def create_diagnostic_quiz(
    payload: GenerateQuizRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    all_topics = (
        db.query(Topic)
        .filter(Topic.user_id == current_user.id)
        .order_by(Topic.order_index.asc(), Topic.id.asc())
        .all()
    )
    if not all_topics:
        all_topics_data = build_topic_map_and_link_past_papers(db, current_user.id)
        all_topics = (
            db.query(Topic)
            .filter(Topic.user_id == current_user.id)
            .order_by(Topic.order_index.asc(), Topic.id.asc())
            .all()
        )
    if not all_topics:
        raise HTTPException(
            status_code=400,
            detail="No syllabus topics found. Please upload your syllabus and build the topic map first.",
        )

    selected_topics = all_topics
    title = "Full Diagnostic Quiz"
    topic_filter_label = "all"

    if payload.topic_ids:
        id_set = set(payload.topic_ids)
        selected_topics = [t for t in all_topics if t.id in id_set]
        if selected_topics:
            title = (
                f"Focused Quiz: {selected_topics[0].name}"
                if len(selected_topics) == 1
                else f"Focused Quiz ({len(selected_topics)} Topics)"
            )
            topic_filter_label = ", ".join(t.name for t in selected_topics)
    elif payload.focus_mode == "weak_and_untested":
        gap = compute_gap_report(db, current_user.id)
        weak_ids = {
            r["topic_id"] for r in gap["topics"] if r["status"] in ("Weak", "Medium") or not r["attempted"]
        }
        focused = [t for t in all_topics if t.id in weak_ids]
        if focused:
            selected_topics = focused
            title = "Weak-Spot Re-Test Quiz"
            topic_filter_label = "weak_and_untested"

    generated_items: List[Dict[str, Any]] = []
    for topic in selected_topics:
        subtopics = json.loads(topic.subtopics_json or "[]")
        # STAGE A: RETRIEVAL ONLY
        retrieved_blocks = retrieve_topic_context(
            user_id=current_user.id,
            topic_name=topic.name,
            subtopics=subtopics,
            top_k=4,
        )
        if not retrieved_blocks:
            continue
        # STAGE B: GROUNDED GENERATION USING STRICTLY STAGE A OUTPUTS
        qs = generate_grounded_quiz(
            topic_name=topic.name,
            retrieved_blocks=retrieved_blocks,
            num_questions=payload.questions_per_topic,
            include_short_answer=payload.include_short_answer,
        )
        for q in qs:
            generated_items.append(
                {
                    "topic_id": topic.id,
                    "topic_name": topic.name,
                    "retrieved_blocks": retrieved_blocks,
                    **q,
                }
            )

    if not generated_items:
        raise HTTPException(
            status_code=400,
            detail="Could not retrieve study material chunks to ground quiz questions. Please upload study notes.",
        )

    attempt = QuizAttempt(
        user_id=current_user.id,
        title=title,
        topic_filter=topic_filter_label,
        total_questions=len(generated_items),
        correct_count=0,
        score_pct=0.0,
        status="in_progress",
    )
    db.add(attempt)
    db.commit()
    db.refresh(attempt)

    q_rows: List[QuizQuestion] = []
    for item in generated_items:
        row = QuizQuestion(
            attempt_id=attempt.id,
            topic_id=item["topic_id"],
            topic_name=item["topic_name"],
            question_type=item["question_type"],
            question_text=item["question_text"],
            options_json=json.dumps(item["options"]),
            correct_answer=item["correct_answer"],
            explanation=item["explanation"],
            citation=item["citation"],
            retrieved_chunks_json=json.dumps(item["retrieved_blocks"]),
        )
        db.add(row)
        q_rows.append(row)
    db.commit()
    for row in q_rows:
        db.refresh(row)

    return _serialize_attempt(attempt, include_answers=False)


def _serialize_attempt(attempt: QuizAttempt, include_answers: bool = True) -> Dict[str, Any]:
    questions_out = []
    for q in attempt.questions:
        item: Dict[str, Any] = {
            "id": q.id,
            "topic_id": q.topic_id,
            "topic_name": q.topic_name,
            "question_type": q.question_type,
            "question_text": q.question_text,
            "options": json.loads(q.options_json or "[]"),
            "citation": q.citation,
            "retrieved_chunks": json.loads(q.retrieved_chunks_json or "[]"),
        }
        if include_answers or attempt.status == "submitted":
            item["correct_answer"] = q.correct_answer
            item["student_answer"] = q.student_answer
            item["is_correct"] = q.is_correct
            item["explanation"] = q.explanation
        questions_out.append(item)

    return {
        "id": attempt.id,
        "title": attempt.title,
        "topic_filter": attempt.topic_filter,
        "total_questions": attempt.total_questions,
        "correct_count": attempt.correct_count,
        "score_pct": attempt.score_pct,
        "status": attempt.status,
        "created_at": attempt.created_at.isoformat() if attempt.created_at else "",
        "submitted_at": attempt.submitted_at.isoformat() if attempt.submitted_at else None,
        "questions": questions_out,
    }


@app.get("/api/quiz/attempts")
def list_quiz_attempts(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    attempts = (
        db.query(QuizAttempt)
        .filter(QuizAttempt.user_id == current_user.id)
        .order_by(QuizAttempt.id.desc())
        .all()
    )
    return {
        "attempts": [
            {
                "id": a.id,
                "title": a.title,
                "topic_filter": a.topic_filter,
                "total_questions": a.total_questions,
                "correct_count": a.correct_count,
                "score_pct": a.score_pct,
                "status": a.status,
                "created_at": a.created_at.isoformat() if a.created_at else "",
                "submitted_at": a.submitted_at.isoformat() if a.submitted_at else None,
            }
            for a in attempts
        ]
    }


@app.get("/api/quiz/attempts/{attempt_id}")
def get_quiz_attempt(
    attempt_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    attempt = (
        db.query(QuizAttempt)
        .filter(QuizAttempt.id == attempt_id, QuizAttempt.user_id == current_user.id)
        .first()
    )
    if not attempt:
        raise HTTPException(status_code=404, detail="Quiz attempt not found")
    return _serialize_attempt(attempt, include_answers=(attempt.status == "submitted"))


@app.post("/api/quiz/attempts/{attempt_id}/submit")
def submit_quiz_attempt(
    attempt_id: int,
    payload: SubmitQuizRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    attempt = (
        db.query(QuizAttempt)
        .filter(QuizAttempt.id == attempt_id, QuizAttempt.user_id == current_user.id)
        .first()
    )
    if not attempt:
        raise HTTPException(status_code=404, detail="Quiz attempt not found")

    answer_map = {a.question_id: a.student_answer for a in payload.answers}
    correct_cnt = 0

    for q in attempt.questions:
        stu_ans = answer_map.get(q.id, "")
        chunks = json.loads(q.retrieved_chunks_json or "[]")
        eval_res = evaluate_answer_grounded(
            question_text=q.question_text,
            question_type=q.question_type,
            correct_answer=q.correct_answer,
            student_answer=stu_ans,
            citation=q.citation,
            retrieved_blocks=chunks,
        )
        q.student_answer = stu_ans
        q.is_correct = bool(eval_res["is_correct"])
        q.explanation = eval_res["explanation"]
        if q.is_correct:
            correct_cnt += 1

    attempt.correct_count = correct_cnt
    attempt.total_questions = len(attempt.questions)
    attempt.score_pct = (
        round((correct_cnt / attempt.total_questions) * 100.0, 1)
        if attempt.total_questions
        else 0.0
    )
    attempt.status = "submitted"
    attempt.submitted_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(attempt)

    # Dynamically adapt the student's revision plan using their latest time settings!
    last_plan = (
        db.query(RevisionPlan)
        .filter(RevisionPlan.user_id == current_user.id)
        .order_by(RevisionPlan.id.desc())
        .first()
    )
    days_avail = last_plan.days_available if last_plan else 5
    hrs_day = last_plan.hours_per_day if last_plan else 2.0
    updated_plan = generate_adaptive_revision_plan(db, current_user.id, days_avail, hrs_day)

    return {
        "attempt": _serialize_attempt(attempt, include_answers=True),
        "gap_report": compute_gap_report(db, current_user.id),
        "updated_plan": updated_plan,
    }


# ==============================================================================
# GAP REPORT, REVISION PLAN, PROGRESS DASHBOARD & GROUNDED CHAT
# ==============================================================================
@app.get("/api/gap-report")
def get_gap_report(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return compute_gap_report(db, current_user.id)


@app.get("/api/revision-plan")
def get_latest_revision_plan(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    latest = (
        db.query(RevisionPlan)
        .filter(RevisionPlan.user_id == current_user.id)
        .order_by(RevisionPlan.id.desc())
        .first()
    )
    if not latest:
        return generate_adaptive_revision_plan(db, current_user.id, days_available=5, hours_per_day=2.0)
    return {
        "id": latest.id,
        "days_available": latest.days_available,
        "hours_per_day": latest.hours_per_day,
        "diff_summary": latest.diff_summary,
        "created_at": latest.created_at.isoformat() if latest.created_at else "",
        "plan": json.loads(latest.plan_json or "{}"),
    }


@app.post("/api/revision-plan/generate")
def create_revision_plan(
    payload: RevisionPlanRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return generate_adaptive_revision_plan(
        db=db,
        user_id=current_user.id,
        days_available=payload.days_available,
        hours_per_day=payload.hours_per_day,
    )


@app.get("/api/progress")
def get_progress_dashboard(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    attempts = (
        db.query(QuizAttempt)
        .filter(QuizAttempt.user_id == current_user.id, QuizAttempt.status == "submitted")
        .order_by(QuizAttempt.submitted_at.asc(), QuizAttempt.id.asc())
        .all()
    )
    topics = (
        db.query(Topic)
        .filter(Topic.user_id == current_user.id)
        .order_by(Topic.order_index.asc())
        .all()
    )

    attempt_series = []
    topic_trajectories: Dict[str, List[Dict[str, Any]]] = {t.name: [] for t in topics}

    for idx, att in enumerate(attempts, start=1):
        by_t: Dict[str, List[QuizQuestion]] = {}
        for q in att.questions:
            by_t.setdefault(q.topic_name, []).append(q)

        topic_scores = {}
        for t_name, q_list in by_t.items():
            ok = sum(1 for q in q_list if q.is_correct)
            pct = round((ok / len(q_list)) * 100.0, 1) if q_list else 0.0
            topic_scores[t_name] = pct
            topic_trajectories.setdefault(t_name, []).append(
                {"attempt_label": f"Attempt #{idx}", "attempt_id": att.id, "accuracy_pct": pct}
            )

        attempt_series.append(
            {
                "attempt_number": idx,
                "attempt_id": att.id,
                "label": f"Attempt #{idx}",
                "title": att.title,
                "score_pct": att.score_pct,
                "correct_count": att.correct_count,
                "total_questions": att.total_questions,
                "submitted_at": att.submitted_at.isoformat() if att.submitted_at else "",
                "topic_scores": topic_scores,
            }
        )

    gap = compute_gap_report(db, current_user.id)
    first_score = attempt_series[0]["score_pct"] if attempt_series else 0.0
    latest_score = attempt_series[-1]["score_pct"] if attempt_series else 0.0

    return {
        "attempt_series": attempt_series,
        "topic_trajectories": topic_trajectories,
        "improvement_pct": round(latest_score - first_score, 1) if len(attempt_series) >= 2 else 0.0,
        "gap_summary": gap["summary"],
        "topic_snapshot": gap["topics"],
    }


@app.get("/api/chat")
def get_chat_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    msgs = (
        db.query(ChatMessage)
        .filter(ChatMessage.user_id == current_user.id)
        .order_by(ChatMessage.id.asc())
        .limit(80)
        .all()
    )
    return {
        "messages": [
            {
                "id": m.id,
                "topic_name": m.topic_name,
                "role": m.role,
                "content": m.content,
                "citations": json.loads(m.citations_json or "[]"),
                "retrieved_chunks": json.loads(m.retrieved_chunks_json or "[]"),
                "created_at": m.created_at.isoformat() if m.created_at else "",
            }
            for m in msgs
        ]
    }


@app.post("/api/chat/ask")
def ask_grounded_tutor(
    payload: TopicChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # STAGE A: RETRIEVAL ONLY (notes/study material)
    query_str = (
        f"{payload.topic_name}: {payload.question}"
        if payload.topic_name and payload.topic_name != "General"
        else payload.question
    )
    retrieved = retrieve_context(
        user_id=current_user.id,
        query=query_str,
        doc_type="notes",
        top_k=4,
        min_score=0.14,
    )

    # STAGE B: GROUNDED GENERATION (Strictly uses Stage A output)
    reply = answer_topic_chat_grounded(
        topic_name=payload.topic_name,
        question=payload.question,
        retrieved_blocks=retrieved,
    )

    user_msg = ChatMessage(
        user_id=current_user.id,
        topic_name=payload.topic_name,
        role="user",
        content=payload.question,
        citations_json="[]",
        retrieved_chunks_json="[]",
    )
    bot_msg = ChatMessage(
        user_id=current_user.id,
        topic_name=payload.topic_name,
        role="assistant",
        content=reply["answer"],
        citations_json=json.dumps(reply["citations"]),
        retrieved_chunks_json=json.dumps(retrieved),
    )
    db.add(user_msg)
    db.add(bot_msg)
    db.commit()
    db.refresh(bot_msg)

    return {
        "message": {
            "id": bot_msg.id,
            "topic_name": bot_msg.topic_name,
            "role": "assistant",
            "content": bot_msg.content,
            "citations": reply["citations"],
            "retrieved_chunks": retrieved,
            "grounded": reply["grounded"],
            "created_at": bot_msg.created_at.isoformat() if bot_msg.created_at else "",
        }
    }


@app.delete("/api/chat")
def clear_chat_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    db.query(ChatMessage).filter(ChatMessage.user_id == current_user.id).delete()
    db.commit()
    return {"cleared": True}


# ==============================================================================
# DEMO RESET & WORKSPACE CLEAR
# ==============================================================================
@app.post("/api/demo/reset")
def reset_demo(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.email != "student@demo.com":
        raise HTTPException(
            status_code=403,
            detail="Demo reset is only available for the demo account (student@demo.com).",
        )
    seed_demo_data(db, force_reset=True)
    return {"reset": True}


@app.post("/api/workspace/clear")
def clear_user_workspace(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    delete_document_chunks(current_user.id)
    user_dir = UPLOADS_DIR / f"user_{current_user.id}"
    if user_dir.exists():
        shutil.rmtree(user_dir, ignore_errors=True)
    db.query(ChatMessage).filter(ChatMessage.user_id == current_user.id).delete()
    db.query(RevisionPlan).filter(RevisionPlan.user_id == current_user.id).delete()
    db.query(QuizAttempt).filter(QuizAttempt.user_id == current_user.id).delete()
    db.query(PastPaperQuestion).filter(PastPaperQuestion.user_id == current_user.id).delete()
    db.query(Topic).filter(Topic.user_id == current_user.id).delete()
    db.query(Document).filter(Document.user_id == current_user.id).delete()
    db.commit()
    return {"cleared": True}


# Serve built React frontend if dist exists
FRONTEND_DIST = BASE_DIR / "frontend" / "dist"
if FRONTEND_DIST.exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API endpoint not found")
        candidate = FRONTEND_DIST / full_path
        if candidate.is_file():
            return FileResponse(str(candidate))
        return FileResponse(str(FRONTEND_DIST / "index.html"))
