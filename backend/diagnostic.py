"""Syllabus topic mapping, past-paper linking, gap diagnosis, and adaptive revision planning."""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional

import numpy as np
from sqlalchemy.orm import Session

from backend.database import (
    Document,
    PastPaperQuestion,
    QuizAttempt,
    QuizQuestion,
    RevisionPlan,
    Topic,
)
from backend.ingestion import (
    LocalHybridEmbeddingFunction,
    cosine_lexical_similarity,
    get_user_chunks_by_type,
    tokenize_terms,
)
from backend.rag_engine import (
    _call_llm_raw,
    _parse_json_safe,
    retrieve_topic_context,
)

_embedder = LocalHybridEmbeddingFunction(dim=384)


def _extract_topics_deterministic(syllabus_text: str) -> List[Dict[str, Any]]:
    """Parse structured topics & subtopics from syllabus text without an LLM."""
    topics: List[Dict[str, Any]] = []
    current_topic: Optional[Dict[str, Any]] = None

    for raw_line in syllabus_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        # Skip boilerplate title lines
        if re.match(r"^(course\s+syllabus|syllabus|table\s+of\s+contents|page\s+\d+)$", line, re.I):
            continue

        # Topic headers: "Topic 1: ...", "Unit 2 - ...", "1. ...", "## ..."
        m_top = re.match(
            r"^(?:topic|unit|module|chapter)\s*\d+\s*[:.\-–]\s*(.+)$", line, re.I
        ) or re.match(r"^#{1,3}\s*(?:\d+[.)]\s*)?(.+)$", line) or re.match(
            r"^(\d+)[.)]\s+([A-Z].+)$", line
        )
        if m_top:
            title = m_top.group(m_top.lastindex or 1).strip()
            # Clean trailing weight/hours annotations like "(20%)"
            title_clean = re.sub(r"\s*\(\d+%.*?\)$", "", title).strip()
            if len(title_clean) >= 3:
                current_topic = {
                    "name": title_clean,
                    "description": f"Syllabus unit covering {title_clean}.",
                    "subtopics": [],
                }
                topics.append(current_topic)
                continue

        # Subtopics: "- ...", "* ...", "• ...", "1.1 ...", "a) ..."
        m_sub = re.match(r"^(?:[-*•]|(?:\d+\.\d+)|(?:[a-z][.)]))\s+(.+)$", line, re.I)
        if m_sub and current_topic is not None:
            sub = m_sub.group(1).strip().rstrip(".;")
            if sub and sub not in current_topic["subtopics"]:
                current_topic["subtopics"].append(sub)
        elif current_topic is not None and len(line) < 90 and not line.endswith("?"):
            if line.lower().startswith("learning outcome") or line.lower().startswith("objectives"):
                continue
            if len(current_topic["subtopics"]) < 6 and ":" not in line[:15]:
                current_topic["subtopics"].append(line.rstrip(".;"))

    # Deduplicate by name
    deduped: List[Dict[str, Any]] = []
    seen = set()
    for t in topics:
        key = t["name"].lower()
        if key not in seen:
            seen.add(key)
            if not t["subtopics"]:
                t["subtopics"] = [f"Core principles of {t['name']}"]
            deduped.append(t)

    if not deduped and syllabus_text.strip():
        # Fallback: split lines into reasonable topics
        lines = [ln.strip(" -*\t") for ln in syllabus_text.splitlines() if len(ln.strip()) > 6]
        for ln in lines[:6]:
            deduped.append(
                {
                    "name": ln[:80],
                    "description": f"Topics covered under {ln[:80]}",
                    "subtopics": [ln[:80]],
                }
            )
    return deduped


def _merge_overlapping_chunks(chunks: List[str]) -> str:
    """Reassemble consecutive overlapping chunks on the same page without duplicating overlap."""
    if not chunks:
        return ""
    merged = chunks[0]
    for nxt in chunks[1:]:
        if nxt in merged:
            continue
        max_ol = min(len(merged), len(nxt), 220)
        overlap_len = 0
        for k in range(max_ol, 15, -1):
            if merged.endswith(nxt[:k]):
                overlap_len = k
                break
        if overlap_len > 0:
            merged += nxt[overlap_len:]
        else:
            merged += "\n" + nxt
    return merged


def _extract_past_questions_from_chunks(chunks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Extract individual exam questions with citations from past-paper chunks."""
    # Reassemble text per (filename, page) cleanly without duplicating chunk overlap
    page_chunks: Dict[tuple[str, int], List[str]] = {}
    for ch in chunks:
        key = (ch["filename"], ch["page"])
        page_chunks.setdefault(key, []).append(ch["content"])

    page_map: Dict[tuple[str, int], str] = {
        k: _merge_overlapping_chunks(v) for k, v in page_chunks.items()
    }

    questions: List[Dict[str, Any]] = []
    seen_q = set()

    for (filename, page), text in sorted(page_map.items()):
        # Split on question markers like "Q1.", "Question 1:", "1.", "2)"
        lines = text.splitlines()
        buffer: List[str] = []

        def flush_buf():
            nonlocal buffer
            q_str = re.sub(r"\s+", " ", " ".join(buffer)).strip()
            q_str = re.sub(r"^(?:Q(?:uestion)?\s*\d+[:.)]?|\d+[.)])\s*", "", q_str, flags=re.I).strip()
            if len(q_str) >= 18 and not re.match(r"^(past\s+paper|exam|time|instructions|total\s+marks)", q_str, re.I):
                norm_key = q_str[:80].lower()
                if norm_key not in seen_q:
                    seen_q.add(norm_key)
                    questions.append(
                        {
                            "question_text": q_str,
                            "citation": f"{filename}, Page {page}",
                        }
                    )
            buffer = []

        for raw_ln in lines:
            ln = raw_ln.strip()
            if not ln:
                if buffer:
                    flush_buf()
                continue
            if re.match(r"^(?:Q(?:uestion)?\s*\d+[:.)]|\d+[.)]\s+[A-Z])", ln, re.I):
                if buffer:
                    flush_buf()
                buffer.append(ln)
            elif buffer:
                # Stop appending MCQ options if they look like A) B) C) D)
                if re.match(r"^[A-D][.)]\s+", ln):
                    continue
                buffer.append(ln)
            elif ln.endswith("?") and len(ln) >= 20:
                buffer.append(ln)
                flush_buf()

        if buffer:
            flush_buf()

    return questions


def build_topic_map_and_link_past_papers(db: Session, user_id: int) -> List[Dict[str, Any]]:
    """Extract structured syllabus topics and link past-paper questions via vector similarity."""
    syllabus_chunks = get_user_chunks_by_type(user_id, "syllabus", limit=200)
    notes_chunks = get_user_chunks_by_type(user_id, "notes", limit=200)
    past_chunks = get_user_chunks_by_type(user_id, "past_paper", limit=200)

    # Deduplicate overlapping syllabus text by page
    page_texts: Dict[tuple[str, int], str] = {}
    for ch in syllabus_chunks:
        key = (ch["filename"], ch["page"])
        if key not in page_texts:
            page_texts[key] = ch["content"]
        elif ch["content"] not in page_texts[key]:
            page_texts[key] += "\n" + ch["content"]

    full_syllabus = "\n\n".join(page_texts[k] for k in sorted(page_texts))

    extracted_topics: List[Dict[str, Any]] = []
    if full_syllabus.strip():
        sys_p = (
            "You extract a clean hierarchical syllabus topic map from the provided syllabus text. "
            'Return valid JSON: {"topics": [{"name": "...", "description": "...", "subtopics": ["..."]}]}.'
        )
        usr_p = f"Extract the topics and subtopics from this syllabus:\n\n{full_syllabus[:12000]}"
        parsed = _parse_json_safe(_call_llm_raw(sys_p, usr_p, expect_json=True))
        if isinstance(parsed, dict) and isinstance(parsed.get("topics"), list) and parsed["topics"]:
            for t in parsed["topics"]:
                name = str(t.get("name", "")).strip()
                if name:
                    extracted_topics.append(
                        {
                            "name": name,
                            "description": str(t.get("description", f"Covers {name}")).strip(),
                            "subtopics": [str(s).strip() for s in (t.get("subtopics") or []) if str(s).strip()],
                        }
                    )
        if not extracted_topics:
            extracted_topics = _extract_topics_deterministic(full_syllabus)
    elif notes_chunks:
        # Fallback if student uploaded notes before syllabus: infer topics from section headings
        seen_headings: List[str] = []
        for ch in notes_chunks:
            h = ch["section_heading"]
            if h and h.lower() not in ("general", "overview") and h not in seen_headings:
                seen_headings.append(h)
        for h in seen_headings[:8]:
            extracted_topics.append(
                {
                    "name": h,
                    "description": f"Inferred from study material section '{h}'.",
                    "subtopics": [h],
                }
            )

    # Clear existing topics & past paper links for user before rebuilding
    db.query(PastPaperQuestion).filter(PastPaperQuestion.user_id == user_id).delete()
    db.query(Topic).filter(Topic.user_id == user_id).delete()
    db.commit()

    if not extracted_topics:
        return []

    topic_rows: List[Topic] = []
    for idx, t in enumerate(extracted_topics):
        row = Topic(
            user_id=user_id,
            name=t["name"],
            description=t["description"],
            subtopics_json=json.dumps(t["subtopics"]),
            past_paper_frequency=0,
            exam_weightage=0.0,
            order_index=idx,
        )
        db.add(row)
        topic_rows.append(row)
    db.commit()
    for r in topic_rows:
        db.refresh(r)

    # Link Past Paper Questions to Syllabus Topics using vector + lexical similarity
    past_questions = _extract_past_questions_from_chunks(past_chunks)
    if past_questions and topic_rows:
        topic_texts = [
            f"{t.name}. {t.description} {' '.join(json.loads(t.subtopics_json))}"
            for t in topic_rows
        ]
        topic_vecs = np.array(_embedder(topic_texts), dtype=np.float32)

        past_docs = (
            db.query(Document)
            .filter(Document.user_id == user_id, Document.doc_type == "past_paper")
            .all()
        )
        doc_by_name = {d.filename: d.id for d in past_docs}

        q_vecs = np.array(_embedder([q["question_text"] for q in past_questions]), dtype=np.float32)

        for q_idx, q in enumerate(past_questions):
            q_vec = q_vecs[q_idx]
            best_idx = 0
            best_score = -1.0
            for t_idx, t_row in enumerate(topic_rows):
                vec_sim = float(np.dot(q_vec, topic_vecs[t_idx]))
                lex_sim = cosine_lexical_similarity(q["question_text"], topic_texts[t_idx])
                score = 0.55 * max(0.0, vec_sim) + 0.45 * lex_sim
                if score > best_score:
                    best_score = score
                    best_idx = t_idx

            matched_topic = topic_rows[best_idx]
            matched_topic.past_paper_frequency += 1

            fn = q["citation"].split(", Page ")[0].strip()
            db.add(
                PastPaperQuestion(
                    user_id=user_id,
                    document_id=doc_by_name.get(fn),
                    topic_id=matched_topic.id,
                    topic_name=matched_topic.name,
                    question_text=q["question_text"],
                    similarity_score=round(best_score, 3),
                    citation=q["citation"],
                )
            )

    total_freq = sum(t.past_paper_frequency for t in topic_rows)
    for t in topic_rows:
        if total_freq > 0:
            t.exam_weightage = round((t.past_paper_frequency / total_freq) * 100.0, 1)
        else:
            t.exam_weightage = round(100.0 / len(topic_rows), 1)

    db.commit()
    return serialize_topics(db, user_id)


def serialize_topics(db: Session, user_id: int) -> List[Dict[str, Any]]:
    topics = (
        db.query(Topic)
        .filter(Topic.user_id == user_id)
        .order_by(Topic.order_index.asc(), Topic.id.asc())
        .all()
    )
    past_qs = db.query(PastPaperQuestion).filter(PastPaperQuestion.user_id == user_id).all()
    pq_by_topic: Dict[int, List[Dict[str, Any]]] = {}
    for pq in past_qs:
        if pq.topic_id is not None:
            pq_by_topic.setdefault(pq.topic_id, []).append(
                {
                    "id": pq.id,
                    "question_text": pq.question_text,
                    "similarity_score": pq.similarity_score,
                    "citation": pq.citation,
                }
            )

    return [
        {
            "id": t.id,
            "name": t.name,
            "description": t.description,
            "subtopics": json.loads(t.subtopics_json or "[]"),
            "past_paper_frequency": t.past_paper_frequency,
            "exam_weightage": t.exam_weightage,
            "linked_questions": pq_by_topic.get(t.id, []),
        }
        for t in topics
    ]


def classify_topic_gap(correct: int, total: int, exam_frequency: int) -> Dict[str, Any]:
    """Classify a topic into Weak (Red), Medium (Yellow), or Strong (Green) + Priority Score."""
    accuracy = (correct / total) if total > 0 else 0.0

    if accuracy < 0.50:
        status = "Weak"
        color = "red"
    elif accuracy < 0.80:
        status = "Medium"
        color = "yellow"
    else:
        status = "Strong"
        color = "green"

    priority_score = round((1.0 - accuracy) * (1.0 + exam_frequency * 0.25), 2)
    return {
        "accuracy_pct": round(accuracy * 100.0, 1),
        "status": status,
        "badge_color": color,
        "priority_score": priority_score,
    }


def _build_diagnostic_reason(
    topic_name: str,
    status: str,
    correct: int,
    total: int,
    exam_frequency: int,
    missed_questions: List[QuizQuestion],
    subtopics: List[str],
) -> str:
    if total == 0:
        return (
            f"Not tested yet. Appears {exam_frequency} time(s) in past papers — "
            f"take a diagnostic quiz on {topic_name} to uncover blind spots."
        )

    if status == "Strong":
        return (
            f"Strong mastery: answered {correct}/{total} questions correctly ({round(correct/total*100)}%). "
            f"Keep a brief maintenance review before the exam."
        )

    missed_details = [
        f'"{q.question_text[:95]}..." ({q.citation})'
        for q in missed_questions[:2]
    ]
    # Try LLM diagnostic synthesis if available
    if missed_questions:
        sys_p = (
            "Write a concise 1-sentence clinical study diagnosis explaining why the student struggled on this topic. "
            "Mention the specific missed concept and citation."
        )
        missed_summary = "\n".join(
            f"- Q: {q.question_text} | Student answered: {q.student_answer} | Correct: {q.correct_answer} | Source: {q.citation}"
            for q in missed_questions[:3]
        )
        usr_p = f"Topic: {topic_name}\nScore: {correct}/{total}\nMissed items:\n{missed_summary}"
        llm_reason = _call_llm_raw(sys_p, usr_p, expect_json=False)
        if llm_reason:
            return llm_reason.strip()

    # Deterministic diagnostic reason matching missed terms to subtopics
    missed_blob = " ".join(f"{q.question_text} {q.correct_answer}" for q in missed_questions)
    matched_sub = None
    best_ov = 0
    for sub in subtopics:
        ov = len(set(tokenize_terms(sub)) & set(tokenize_terms(missed_blob)))
        if ov > best_ov:
            best_ov = ov
            matched_sub = sub

    focus_hint = f", especially around {matched_sub}" if matched_sub else ""
    cit_list = list(dict.fromkeys(q.citation for q in missed_questions if q.citation))
    cit_hint = f" Review {', '.join(cit_list[:2])}." if cit_list else ""
    return (
        f"You missed {total - correct} of {total} questions on {topic_name}{focus_hint}.{cit_hint}"
    )


def compute_gap_report(db: Session, user_id: int) -> Dict[str, Any]:
    """Aggregate the latest quiz evidence per topic into the core Weak/Medium/Strong Gap Report."""
    topics = (
        db.query(Topic)
        .filter(Topic.user_id == user_id)
        .order_by(Topic.order_index.asc(), Topic.id.asc())
        .all()
    )
    attempts = (
        db.query(QuizAttempt)
        .filter(QuizAttempt.user_id == user_id, QuizAttempt.status == "submitted")
        .order_by(QuizAttempt.submitted_at.asc(), QuizAttempt.id.asc())
        .all()
    )

    # Track per-topic attempt history so re-testing updates current status cleanly
    history_by_topic: Dict[str, List[Dict[str, Any]]] = {}
    for att in attempts:
        by_t: Dict[str, List[QuizQuestion]] = {}
        for q in att.questions:
            by_t.setdefault(q.topic_name, []).append(q)
        for t_name, q_list in by_t.items():
            correct_cnt = sum(1 for q in q_list if q.is_correct)
            total_cnt = len(q_list)
            history_by_topic.setdefault(t_name, []).append(
                {
                    "attempt_id": att.id,
                    "correct": correct_cnt,
                    "total": total_cnt,
                    "accuracy_pct": round((correct_cnt / total_cnt) * 100.0, 1) if total_cnt else 0.0,
                    "questions": q_list,
                }
            )

    topic_reports: List[Dict[str, Any]] = []
    for t in topics:
        hist = history_by_topic.get(t.name, [])
        subtopics = json.loads(t.subtopics_json or "[]")
        if hist:
            latest = hist[-1]
            correct = latest["correct"]
            total = latest["total"]
            missed = [q for q in latest["questions"] if not q.is_correct]
            prev_pct = hist[-2]["accuracy_pct"] if len(hist) >= 2 else None
            delta_pct = round(latest["accuracy_pct"] - prev_pct, 1) if prev_pct is not None else None
        else:
            correct = 0
            total = 0
            missed = []
            delta_pct = None

        gap_meta = classify_topic_gap(correct, total, t.past_paper_frequency)
        reason = _build_diagnostic_reason(
            topic_name=t.name,
            status=gap_meta["status"],
            correct=correct,
            total=total,
            exam_frequency=t.past_paper_frequency,
            missed_questions=missed,
            subtopics=subtopics,
        )

        # Retrieve top citation from notes for quick jump
        cited_sources = list(dict.fromkeys(q.citation for q in missed if q.citation))
        if not cited_sources:
            stage_a = retrieve_topic_context(user_id, t.name, subtopics=subtopics, top_k=2)
            cited_sources = [c["citation"] for c in stage_a]

        topic_reports.append(
            {
                "topic_id": t.id,
                "topic_name": t.name,
                "subtopics": subtopics,
                "past_paper_frequency": t.past_paper_frequency,
                "exam_weightage": t.exam_weightage,
                "correct": correct,
                "total": total,
                "attempted": total > 0,
                "accuracy_pct": gap_meta["accuracy_pct"],
                "delta_pct": delta_pct,
                "status": gap_meta["status"],
                "badge_color": gap_meta["badge_color"],
                "priority_score": gap_meta["priority_score"],
                "diagnostic_reason": reason,
                "recommended_sources": cited_sources[:3],
                "attempts_on_topic": len(hist),
            }
        )

    # Sort Weak first, then Medium, then Strong, and by priority_score descending
    status_order = {"Weak": 0, "Medium": 1, "Strong": 2}
    topic_reports.sort(key=lambda r: (status_order.get(r["status"], 3), -r["priority_score"]))

    weak_cnt = sum(1 for r in topic_reports if r["status"] == "Weak")
    med_cnt = sum(1 for r in topic_reports if r["status"] == "Medium")
    strong_cnt = sum(1 for r in topic_reports if r["status"] == "Strong")

    attempted_topics = [r for r in topic_reports if r["attempted"]]
    overall_readiness = (
        round(sum(r["accuracy_pct"] for r in attempted_topics) / len(attempted_topics), 1)
        if attempted_topics
        else 0.0
    )

    return {
        "summary": {
            "total_topics": len(topic_reports),
            "weak_count": weak_cnt,
            "medium_count": med_cnt,
            "strong_count": strong_cnt,
            "overall_readiness_pct": overall_readiness,
            "submitted_attempts": len(attempts),
        },
        "topics": topic_reports,
    }


def generate_adaptive_revision_plan(
    db: Session,
    user_id: int,
    days_available: int,
    hours_per_day: float,
) -> Dict[str, Any]:
    """Generate or adapt a time-bound day-by-day revision plan from the current Gap Report."""
    gap_report = compute_gap_report(db, user_id)
    topics = gap_report["topics"]
    latest_attempt = (
        db.query(QuizAttempt)
        .filter(QuizAttempt.user_id == user_id, QuizAttempt.status == "submitted")
        .order_by(QuizAttempt.id.desc())
        .first()
    )
    prev_plan = (
        db.query(RevisionPlan)
        .filter(RevisionPlan.user_id == user_id)
        .order_by(RevisionPlan.id.desc())
        .first()
    )

    if not topics:
        empty_payload = {
            "days_available": days_available,
            "hours_per_day": hours_per_day,
            "total_hours": round(days_available * hours_per_day, 1),
            "priority_queue": [],
            "schedule": [],
        }
        return {
            "id": None,
            "days_available": days_available,
            "hours_per_day": hours_per_day,
            "diff_summary": "Upload a syllabus and take a diagnostic quiz to generate your personalized plan.",
            "plan": empty_payload,
        }

    # Priority queue sorted descending by priority_score
    priority_queue = sorted(topics, key=lambda t: t["priority_score"], reverse=True)
    total_hours = round(days_available * hours_per_day, 1)

    # Give Strong topics small maintenance weight (0.15) so weak/medium dominate schedule
    weights = [max(0.15, t["priority_score"]) for t in priority_queue]
    weight_sum = sum(weights) or 1.0

    allocated_topics: List[Dict[str, Any]] = []
    for t, w in zip(priority_queue, weights):
        hrs = round(max(0.25, (w / weight_sum) * total_hours), 2)
        stage_a_chunks = retrieve_topic_context(user_id, t["topic_name"], subtopics=t["subtopics"], top_k=2)
        citations = [c["citation"] for c in stage_a_chunks] or t.get("recommended_sources", [])
        allocated_topics.append(
            {
                "topic_id": t["topic_id"],
                "topic_name": t["topic_name"],
                "status": t["status"],
                "badge_color": t["badge_color"],
                "accuracy_pct": t["accuracy_pct"],
                "exam_weightage": t["exam_weightage"],
                "priority_score": t["priority_score"],
                "allocated_hours": hrs,
                "citations": citations[:2],
                "reason": t["diagnostic_reason"],
            }
        )

    # Pack allocated topics cleanly into Day 1 .. Day N slots
    schedule: List[Dict[str, Any]] = []
    day_items: List[List[Dict[str, Any]]] = [[] for _ in range(days_available)]
    day_remaining = [float(hours_per_day) for _ in range(days_available)]

    # Reserve 0.5h on final day (if budget allows) for final re-test checkpoint
    if total_hours >= 2.0 and hours_per_day >= 1.0:
        day_remaining[-1] = max(0.5, day_remaining[-1] - 0.5)

    for item in allocated_topics:
        rem_hrs = item["allocated_hours"]
        action_verb = (
            "Deep Repair & Active Recall"
            if item["status"] == "Weak"
            else ("Targeted Practice" if item["status"] == "Medium" else "Quick Maintenance Review")
        )
        cit_str = ", ".join(item["citations"]) if item["citations"] else "Uploaded study notes"

        for d_idx in range(days_available):
            if rem_hrs <= 0.05:
                break
            if day_remaining[d_idx] <= 0.05:
                continue
            chunk_hrs = round(min(rem_hrs, day_remaining[d_idx]), 2)
            if chunk_hrs < 0.15:
                continue
            day_items[d_idx].append(
                {
                    "topic_id": item["topic_id"],
                    "topic_name": item["topic_name"],
                    "status": item["status"],
                    "badge_color": item["badge_color"],
                    "priority_score": item["priority_score"],
                    "hours": chunk_hrs,
                    "task_title": f"{action_verb}: {item['topic_name']}",
                    "instructions": (
                        f"Study {cit_str}. Focus on: {item['reason']}"
                        if item["status"] != "Strong"
                        else f"Skim summary & key definitions in {cit_str} to retain mastery."
                    ),
                    "citations": item["citations"],
                }
            )
            day_remaining[d_idx] = round(day_remaining[d_idx] - chunk_hrs, 2)
            rem_hrs = round(rem_hrs - chunk_hrs, 2)

    # Add Re-test checkpoint on final day (or mid-point + final day)
    if days_available >= 3:
        mid = days_available // 2 - 1
        day_items[mid].append(
            {
                "topic_id": None,
                "topic_name": "Mid-Plan Diagnostic Re-Test",
                "status": "Checkpoint",
                "badge_color": "indigo",
                "priority_score": 0,
                "hours": 0.25,
                "task_title": "Re-Test Weak Topics to Update Plan",
                "instructions": "Run a focused diagnostic quiz on your Weak topics to verify improvement and dynamically shrink your remaining plan.",
                "citations": [],
            }
        )

    day_items[-1].append(
        {
            "topic_id": None,
            "topic_name": "Full Readiness Re-Test",
            "status": "Checkpoint",
            "badge_color": "indigo",
            "priority_score": 0,
            "hours": 0.5 if total_hours >= 2.0 else 0.25,
            "task_title": "Final Diagnostic Simulation",
            "instructions": "Take a full-syllabus diagnostic quiz to confirm Weak topics have moved to Medium/Strong.",
            "citations": [],
        }
    )

    for d_idx in range(days_available):
        total_day_hrs = round(sum(t["hours"] for t in day_items[d_idx]), 2)
        focus_names = [t["topic_name"] for t in day_items[d_idx] if t["status"] != "Checkpoint"]
        schedule.append(
            {
                "day": d_idx + 1,
                "label": f"Day {d_idx + 1}",
                "focus": ", ".join(dict.fromkeys(focus_names)) or "Final Diagnostic Check",
                "total_hours": total_day_hrs,
                "tasks": day_items[d_idx],
            }
        )

    # Compare with previous plan to explain what adapted!
    diff_summary = "Initial adaptive plan prioritized by (1 - Accuracy) × Exam Weightage."
    if prev_plan:
        try:
            old_data = json.loads(prev_plan.plan_json or "{}")
            old_map = {p["topic_name"]: p for p in old_data.get("priority_queue", [])}
            changes = []
            for cur in allocated_topics:
                old = old_map.get(cur["topic_name"])
                if old:
                    if old["status"] != cur["status"]:
                        changes.append(
                            f"{cur['topic_name']}: {old['status']} ({old['accuracy_pct']}%) → {cur['status']} ({cur['accuracy_pct']}%)"
                        )
                    elif abs(cur["allocated_hours"] - old["allocated_hours"]) >= 0.25:
                        direction = "reduced" if cur["allocated_hours"] < old["allocated_hours"] else "increased"
                        changes.append(
                            f"{cur['topic_name']} time {direction} ({old['allocated_hours']}h → {cur['allocated_hours']}h)"
                        )
            if changes:
                diff_summary = "Plan adapted after latest quiz results: " + "; ".join(changes[:4]) + "."
            else:
                diff_summary = f"Plan refreshed for {days_available} day(s) × {hours_per_day} hr/day."
        except Exception:
            pass

    plan_payload = {
        "days_available": days_available,
        "hours_per_day": hours_per_day,
        "total_hours": total_hours,
        "formula": "Priority = (1 - Accuracy) × (1 + 0.25 × Past_Paper_Frequency)",
        "priority_queue": allocated_topics,
        "schedule": schedule,
    }

    row = RevisionPlan(
        user_id=user_id,
        days_available=days_available,
        hours_per_day=hours_per_day,
        plan_json=json.dumps(plan_payload),
        trigger_attempt_id=latest_attempt.id if latest_attempt else None,
        diff_summary=diff_summary,
    )
    db.add(row)
    db.commit()
    db.refresh(row)

    return {
        "id": row.id,
        "days_available": days_available,
        "hours_per_day": hours_per_day,
        "diff_summary": diff_summary,
        "created_at": row.created_at.isoformat() if row.created_at else "",
        "plan": plan_payload,
    }
