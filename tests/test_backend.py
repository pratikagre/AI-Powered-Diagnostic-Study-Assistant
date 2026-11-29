"""End-to-end pytest suite for GapFinder AI backend."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Use isolated test storage before importing backend modules
TEST_STORAGE = ROOT / "storage_test"
os.environ["STORAGE_DIR"] = str(TEST_STORAGE)
os.environ["GEMINI_API_KEY"] = ""
os.environ["OPENAI_API_KEY"] = ""

from backend.main import app  # noqa: E402
from backend.rag_engine import retrieve_context  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _login_demo(client: TestClient) -> dict[str, str]:
    resp = client.post(
        "/api/auth/login",
        json={"email": "student@demo.com", "password": "demo123"},
    )
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_health_and_demo_login(client: TestClient):
    h = client.get("/api/health")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"

    headers = _login_demo(client)
    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == "student@demo.com"


def test_seeded_documents_topics_gap_report_and_progress(client: TestClient):
    headers = _login_demo(client)

    docs = client.get("/api/documents", headers=headers).json()["documents"]
    assert len(docs) == 3
    doc_types = {d["doc_type"] for d in docs}
    assert doc_types == {"syllabus", "notes", "past_paper"}
    assert all(d["chunk_count"] > 0 for d in docs)

    topics = client.get("/api/topics", headers=headers).json()["topics"]
    assert len(topics) == 4
    total_linked = sum(t["past_paper_frequency"] for t in topics)
    assert total_linked == 8

    gap = client.get("/api/gap-report", headers=headers).json()
    assert gap["summary"]["total_topics"] == 4
    assert gap["summary"]["weak_count"] >= 1
    statuses = {t["topic_name"]: t["status"] for t in gap["topics"]}
    assert "Weak" in statuses.values()
    assert "Strong" in statuses.values()

    prog = client.get("/api/progress", headers=headers).json()
    assert len(prog["attempt_series"]) == 2
    assert prog["improvement_pct"] > 0


def test_stage_a_retrieval_separation_and_grounded_chat_refusal(client: TestClient):
    headers = _login_demo(client)
    me = client.get("/api/auth/me", headers=headers).json()

    # Stage A directly returns chunks with exact citation metadata without LLM
    chunks = retrieve_context(
        user_id=me["id"],
        query="Photosystem II photolysis water thylakoid",
        doc_type="notes",
        top_k=3,
    )
    assert len(chunks) >= 1
    assert "Bio201_Cellular_Energetics_Notes.pdf" in chunks[0]["citation"]

    # Grounded chat on syllabus topic returns cited answer
    res_ok = client.post(
        "/api/chat/ask",
        headers=headers,
        json={
            "topic_name": "Unit 1: Photosynthesis & Light Reactions",
            "question": "What does Photosystem II do in the thylakoid membrane?",
        },
    )
    assert res_ok.status_code == 200
    msg_ok = res_ok.json()["message"]
    assert msg_ok["grounded"] is True
    assert len(msg_ok["citations"]) >= 1

    # Out-of-scope question (not in uploaded biology notes) must be refused cleanly
    res_refuse = client.post(
        "/api/chat/ask",
        headers=headers,
        json={
            "topic_name": "General",
            "question": "Who won the 1998 FIFA World Cup final in Paris?",
        },
    )
    assert res_refuse.status_code == 200
    msg_ref = res_refuse.json()["message"]
    assert msg_ref["grounded"] is False
    assert msg_ref["citations"] == []


def test_quiz_generation_submission_and_adaptive_plan_update(client: TestClient):
    headers = _login_demo(client)

    # Generate focused quiz on the Weak topic (first topic in gap report)
    gap_before = client.get("/api/gap-report", headers=headers).json()
    weak_topic = next(t for t in gap_before["topics"] if t["status"] == "Weak")

    quiz_resp = client.post(
        "/api/quiz/generate",
        headers=headers,
        json={
            "topic_ids": [weak_topic["topic_id"]],
            "focus_mode": "single_topic",
            "questions_per_topic": 2,
            "include_short_answer": True,
        },
    )
    assert quiz_resp.status_code == 200, quiz_resp.text
    quiz = quiz_resp.json()
    assert quiz["status"] == "in_progress"
    assert len(quiz["questions"]) >= 1
    for q in quiz["questions"]:
        assert q["citation"]
        assert len(q["retrieved_chunks"]) >= 1

    # Fetch full attempt with answers via DB? No, submit exact correct answers for a test user flow:
    # Let's register a fresh user to test clean upload -> map -> quiz -> gap -> plan!
    reg = client.post(
        "/api/auth/register",
        json={
            "name": "Test Student",
            "email": "tester@example.com",
            "password": "password123",
        },
    )
    assert reg.status_code == 200
    t_headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    syllabus_txt = (
        "Unit 1: Thermodynamics\n"
        "- First Law of Thermodynamics and energy conservation\n"
        "- Adiabatic vs isothermal expansion\n\n"
        "Unit 2: Electrostatics\n"
        "- Coulomb's Law and electric field lines\n"
    )
    notes_txt = (
        "Chapter 1: Thermodynamics\n"
        "The First Law of Thermodynamics states that energy cannot be created or destroyed, "
        "so internal energy change equals heat added minus work done by the system.\n"
        "An adiabatic process is a thermodynamic process with zero heat transfer into or out of the system.\n\n"
        "--- Page 2 ---\n"
        "Chapter 2: Electrostatics\n"
        "Coulomb's Law describes the electrostatic force between two stationary point charges as "
        "proportional to the product of the charges and inversely proportional to the square of their separation.\n"
    )
    past_txt = (
        "Q1. State the First Law of Thermodynamics and explain what happens during an adiabatic process.\n"
        "Q2. How does electrostatic force change with distance according to Coulomb's Law?\n"
    )

    for fname, dtype, body in [
        ("physics_syllabus.txt", "syllabus", syllabus_txt),
        ("physics_notes.txt", "notes", notes_txt),
        ("physics_past.txt", "past_paper", past_txt),
    ]:
        up = client.post(
            "/api/documents/upload",
            headers=t_headers,
            files={"file": (fname, body.encode("utf-8"), "text/plain")},
            data={"doc_type": dtype},
        )
        assert up.status_code == 200, up.text

    built = client.post("/api/topics/build", headers=t_headers)
    assert built.status_code == 200, built.text
    t_topics = built.json()["topics"]
    assert len(t_topics) == 2

    q_gen = client.post(
        "/api/quiz/generate",
        headers=t_headers,
        json={"focus_mode": "all", "questions_per_topic": 2, "include_short_answer": True},
    )
    assert q_gen.status_code == 200, q_gen.text
    att = q_gen.json()
    assert len(att["questions"]) >= 2

    # Submit wrong answers first to verify Weak classification
    wrong_answers = [
        {"question_id": q["id"], "student_answer": "Completely wrong guess"}
        for q in att["questions"]
    ]
    sub1 = client.post(
        f"/api/quiz/attempts/{att['id']}/submit",
        headers=t_headers,
        json={"answers": wrong_answers},
    )
    assert sub1.status_code == 200
    sub1_data = sub1.json()
    assert sub1_data["attempt"]["score_pct"] == 0.0
    assert sub1_data["gap_report"]["summary"]["weak_count"] == 2
    assert len(sub1_data["updated_plan"]["plan"]["schedule"]) == 5

    # Customize revision plan time budget
    plan_custom = client.post(
        "/api/revision-plan/generate",
        headers=t_headers,
        json={"days_available": 3, "hours_per_day": 1.5},
    )
    assert plan_custom.status_code == 200
    assert len(plan_custom.json()["plan"]["schedule"]) == 3
    assert plan_custom.json()["plan"]["total_hours"] == 4.5
