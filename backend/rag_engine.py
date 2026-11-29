"""Strict Two-Stage RAG Engine:
Stage A: Retrieval Only (ChromaDB vector search + lexical reranking, NO LLM).
Stage B: Constrained Grounded Generation (uses ONLY Stage A chunks + citations).
"""

from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, List, Optional

from backend.config import GEMINI_MODEL, OPENAI_MODEL, get_active_llm_provider
from backend.ingestion import (
    cosine_lexical_similarity,
    get_chroma_collection,
    tokenize_terms,
)

# Optional in-memory runtime override (never persisted to DB)
_RUNTIME_API_CONFIG: Dict[str, str] = {}


def set_runtime_api_config(provider: str, api_key: str) -> Dict[str, str]:
    global _RUNTIME_API_CONFIG
    provider = provider.strip().lower()
    api_key = api_key.strip()
    if provider in ("gemini", "openai") and api_key:
        _RUNTIME_API_CONFIG = {"provider": provider, "api_key": api_key}
    else:
        _RUNTIME_API_CONFIG = {}
    return get_effective_llm_status()


def get_effective_llm_status() -> Dict[str, str]:
    if _RUNTIME_API_CONFIG.get("provider") == "gemini" and _RUNTIME_API_CONFIG.get("api_key"):
        return {"provider": "gemini", "model": GEMINI_MODEL, "mode": "llm"}
    if _RUNTIME_API_CONFIG.get("provider") == "openai" and _RUNTIME_API_CONFIG.get("api_key"):
        return {"provider": "openai", "model": OPENAI_MODEL, "mode": "llm"}
    return get_active_llm_provider()


# ==============================================================================
# STAGE A: RETRIEVAL ONLY (Deterministic Vector + Lexical Search, ZERO LLM calls)
# ==============================================================================
def retrieve_context(
    user_id: int,
    query: str,
    doc_type: Optional[str] = "notes",
    top_k: int = 4,
    min_score: float = 0.14,
) -> List[Dict[str, Any]]:
    """Stage A: Query ChromaDB strictly filtered by user_id (and doc_type if given).
    Returns top_k chunks with metadata and exact citation strings. Never calls an LLM.
    """
    collection = get_chroma_collection()

    if doc_type:
        where_filter: Dict[str, Any] = {
            "$and": [{"user_id": int(user_id)}, {"doc_type": doc_type}]
        }
    else:
        where_filter = {"user_id": int(user_id)}

    existing = collection.get(where=where_filter, include=[])
    available_count = len(existing.get("ids") or [])
    if available_count == 0:
        return []

    n_fetch = min(available_count, max(top_k * 3, 8))
    results = collection.query(
        query_texts=[query],
        n_results=n_fetch,
        where=where_filter,
        include=["documents", "metadatas", "distances"],
    )

    docs = (results.get("documents") or [[]])[0]
    metas = (results.get("metadatas") or [[]])[0]
    dists = (results.get("distances") or [[]])[0]
    ids = (results.get("ids") or [[]])[0]

    candidates: List[Dict[str, Any]] = []
    for cid, text, meta, dist in zip(ids, docs, metas, dists):
        # Chroma cosine distance is in [0, 2]; convert to similarity in [0, 1]
        vec_sim = max(0.0, min(1.0, 1.0 - float(dist)))
        lex_sim = cosine_lexical_similarity(query, f"{meta.get('section_heading', '')} {text}")
        hybrid_score = round(0.60 * vec_sim + 0.40 * lex_sim, 4)

        page_num = int(meta.get("page", 1))
        filename = str(meta.get("filename", "Unknown"))
        section = str(meta.get("section_heading", "General"))
        citation = f"{filename}, Page {page_num}"
        if section and section.lower() not in ("general", "overview"):
            citation = f"{filename}, Page {page_num} ({section})"

        candidates.append(
            {
                "chunk_id": cid,
                "content": text,
                "filename": filename,
                "doc_type": str(meta.get("doc_type", doc_type or "notes")),
                "page": page_num,
                "section_heading": section,
                "citation": citation,
                "vector_score": round(vec_sim, 4),
                "lexical_score": round(lex_sim, 4),
                "score": hybrid_score,
            }
        )

    candidates.sort(key=lambda c: c["score"], reverse=True)
    filtered = [c for c in candidates if c["score"] >= min_score]
    return filtered[:top_k]


def retrieve_topic_context(
    user_id: int,
    topic_name: str,
    subtopics: Optional[List[str]] = None,
    top_k: int = 4,
) -> List[Dict[str, Any]]:
    """Stage A wrapper that expands a syllabus topic with its subtopics for retrieval."""
    sub_str = ", ".join(subtopics or [])
    query = f"{topic_name}. {sub_str}".strip()
    chunks = retrieve_context(
        user_id=user_id,
        query=query,
        doc_type="notes",
        top_k=top_k,
        min_score=0.10,
    )
    if not chunks:
        # Fallback: also search syllabus if notes weren't uploaded yet
        chunks = retrieve_context(
            user_id=user_id,
            query=query,
            doc_type="syllabus",
            top_k=top_k,
            min_score=0.10,
        )
    return chunks


# ==============================================================================
# STAGE B: GROUNDED GENERATION (Strictly consumes Stage A outputs ONLY)
# ==============================================================================
def _call_llm_raw(system_prompt: str, user_prompt: str, expect_json: bool = False) -> Optional[str]:
    """Call configured Gemini or OpenAI model; return None if in local mode or unavailable."""
    status = get_effective_llm_status()
    provider = status["provider"]

    if provider == "gemini":
        api_key = _RUNTIME_API_CONFIG.get("api_key") or os.getenv("GEMINI_API_KEY", "").strip()
        if not api_key:
            return None
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=api_key)
            config_kwargs: Dict[str, Any] = {
                "system_instruction": system_prompt,
                "temperature": 0.2,
            }
            if expect_json:
                config_kwargs["response_mime_type"] = "application/json"
            response = client.models.generate_content(
                model=GEMINI_MODEL,
                contents=user_prompt,
                config=types.GenerateContentConfig(**config_kwargs),
            )
            return (response.text or "").strip() or None
        except Exception:
            return None

    if provider == "openai":
        api_key = _RUNTIME_API_CONFIG.get("api_key") or os.getenv("OPENAI_API_KEY", "").strip()
        if not api_key:
            return None
        try:
            from openai import OpenAI

            client = OpenAI(api_key=api_key)
            kwargs: Dict[str, Any] = {
                "model": OPENAI_MODEL,
                "temperature": 0.2,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            }
            if expect_json:
                kwargs["response_format"] = {"type": "json_object"}
            resp = client.chat.completions.create(**kwargs)
            return (resp.choices[0].message.content or "").strip() or None
        except Exception:
            return None

    return None


def _parse_json_safe(raw: Optional[str]) -> Optional[Any]:
    if not raw:
        return None
    cleaned = raw.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned)
    except Exception:
        match = re.search(r"(\{[\s\S]*\}|\[[\s\S]*\])", cleaned)
        if match:
            try:
                return json.loads(match.group(1))
            except Exception:
                return None
    return None


def format_stage_a_context(retrieved_blocks: List[Dict[str, Any]]) -> str:
    """Serialize Stage A retrieved blocks with explicit citation headers for Stage B."""
    return "\n\n".join(
        f"[Source Citation: {b['citation']} | Relevance: {b['score']:.2f}]\n{b['content']}"
        for b in retrieved_blocks
    )


def build_grounded_quiz_prompt(
    topic_name: str,
    retrieved_blocks: List[Dict[str, Any]],
    num_questions: int = 2,
    include_short_answer: bool = True,
) -> str:
    context_str = format_stage_a_context(retrieved_blocks)
    q_types = "multiple-choice (mcq) and 1 short_answer" if include_short_answer and num_questions >= 2 else "multiple-choice (mcq)"
    return (
        f'You are a strict diagnostic exam generator testing a student on "{topic_name}".\n'
        f"Generate exactly {num_questions} diagnostic questions ({q_types}).\n\n"
        "MANDATORY GROUNDING RULES:\n"
        "1. Base every question, option, correct answer, and explanation ONLY on the Context excerpts below.\n"
        "2. Do NOT introduce facts from outside memory.\n"
        "3. Every question MUST include the exact `citation` string copied from the `[Source Citation: ...]` header of the excerpt used.\n"
        "4. Return valid JSON matching:\n"
        '{"questions": [{"question_type": "mcq" | "short_answer", "question_text": "...", '
        '"options": ["A", "B", "C", "D"], "correct_answer": "...", '
        '"explanation": "...", "citation": "..."}]}\n'
        "For short_answer questions, set options to [].\n\n"
        f"STAGE A RETRIEVED CONTEXT:\n{context_str}"
    )


def _split_factual_sentences(text: str) -> List[str]:
    """Extract clean declarative sentences from retrieved chunks."""
    raw = re.split(r"(?<=[.!?])\s+", re.sub(r"\s+", " ", text).strip())
    sentences = []
    for s in raw:
        s = s.strip()
        if 35 <= len(s) <= 260 and not s.endswith("?"):
            # Skip pure header lines
            if not re.match(r"^(Chapter|Section|Unit|Topic)\s+\d+", s, re.I):
                sentences.append(s)
    return sentences


def _extract_key_fact_from_sentence(sentence: str) -> Optional[tuple[str, str]]:
    """Turn a grounded factual sentence into a (question_stem, target_term) pair."""
    # Pattern 1: "X is/are Y" or "X refers to Y"
    patterns = [
        r"^([A-Z][A-Za-z0-9\s\-(),]{3,50}?)\s+(?:is|are|refers to|means|occurs in|takes place in|produces|catalyzes|converts)\s+(.+?)[.!]?$",
        r"^In\s+[A-Za-z0-9\s\-]{3,35},\s+([A-Za-z0-9\s\-]{3,45}?)\s+(?:produces|generates|drives|requires|uses|releases)\s+(.+?)[.!]?$",
    ]
    for pat in patterns:
        m = re.match(pat, sentence)
        if m:
            subj = m.group(1).strip()
            pred = m.group(2).strip().rstrip(".!")
            if 4 <= len(pred) <= 130 and len(subj.split()) <= 7:
                return subj, pred
    return None


def _local_generate_quiz_questions(
    topic_name: str,
    retrieved_blocks: List[Dict[str, Any]],
    num_questions: int,
    include_short_answer: bool,
) -> List[Dict[str, Any]]:
    """Deterministic Stage B generator that builds grounded MCQ & short-answer questions
    exclusively from Stage A retrieved chunks."""
    pool_sentences: List[tuple[str, str]] = []
    for blk in retrieved_blocks:
        for sent in _split_factual_sentences(blk["content"]):
            pool_sentences.append((sent, blk["citation"]))

    if not pool_sentences:
        # Fallback if chunks are bullet-style
        for blk in retrieved_blocks:
            lines = [ln.strip(" -*\t") for ln in blk["content"].splitlines() if len(ln.strip()) > 30]
            for ln in lines:
                pool_sentences.append((ln, blk["citation"]))

    if not pool_sentences:
        return []

    # Collect distractor phrases from other sentences in the retrieved blocks
    all_predicates: List[str] = []
    parsed_facts: List[tuple[str, str, str, str]] = []  # (sent, cit, subj, pred)
    for sent, cit in pool_sentences:
        extracted = _extract_key_fact_from_sentence(sent)
        if extracted:
            subj, pred = extracted
            all_predicates.append(pred)
            parsed_facts.append((sent, cit, subj, pred))

    questions: List[Dict[str, Any]] = []
    used_sentences = set()

    # Create MCQ questions from structured facts first
    for sent, cit, subj, pred in parsed_facts:
        if len(questions) >= num_questions:
            break
        if sent in used_sentences:
            continue
        if include_short_answer and num_questions >= 2 and len(questions) == num_questions - 1:
            break

        distractors = [p for p in all_predicates if p.lower() != pred.lower() and len(p) <= 130]
        # Pad with grounded contrast options if fewer than 3 predicates
        fallback_distractors = [
            f"An unrelated process not described under {topic_name}",
            f"Only occurs in the absence of {subj.split()[0]}",
            "Directly consumes energy without any intermediate carrier",
            "Blocked completely when normal pathway conditions are met",
        ]
        options_pool = [pred]
        for d in distractors + fallback_distractors:
            if d not in options_pool and len(options_pool) < 4:
                options_pool.append(d)

        # Deterministic rotation so correct answer isn't always index 0
        rot = len(questions) % len(options_pool)
        rotated = options_pool[rot:] + options_pool[:rot]

        questions.append(
            {
                "question_type": "mcq",
                "question_text": f'According to your uploaded study material on "{topic_name}", what is true about {subj}?',
                "options": rotated,
                "correct_answer": pred,
                "explanation": f'The source text states: "{sent}" (Citation: {cit}).',
                "citation": cit,
            }
        )
        used_sentences.add(sent)

    # Fill remaining slots (including short_answer if requested)
    for sent, cit in pool_sentences:
        if len(questions) >= num_questions:
            break
        if sent in used_sentences:
            continue

        extracted = _extract_key_fact_from_sentence(sent)
        want_short = include_short_answer and (
            len(questions) == num_questions - 1 or not extracted
        )

        if want_short:
            if extracted:
                subj, pred = extracted
                q_text = f'Based on your notes on "{topic_name}", briefly explain {subj} and its role.'
                ans = sent
            else:
                terms = tokenize_terms(sent)
                focus = " ".join(terms[:3]) if terms else topic_name
                q_text = f'Using your uploaded material on "{topic_name}", explain the key mechanism involving "{focus}".'
                ans = sent
            questions.append(
                {
                    "question_type": "short_answer",
                    "question_text": q_text,
                    "options": [],
                    "correct_answer": ans,
                    "explanation": f'Grounded answer from source: "{sent}" (Citation: {cit}).',
                    "citation": cit,
                }
            )
            used_sentences.add(sent)
        else:
            # Cloze-style MCQ on an important technical term
            terms = [t for t in re.findall(r"\b[A-Za-z][a-zA-Z\-]{4,}\b", sent) if t.lower() not in {"which", "where", "there", "these", "those", "about", "because", "through", "between", "during"}]
            if not terms:
                continue
            target = max(terms, key=len)
            blanked = re.sub(rf"\b{re.escape(target)}\b", "______", sent, count=1)
            other_terms = []
            for s2, _ in pool_sentences:
                for t2 in re.findall(r"\b[A-Za-z][a-zA-Z\-]{4,}\b", s2):
                    if t2.lower() != target.lower() and t2 not in other_terms and t2.lower() not in {"which", "where", "there", "these", "those", "about"}:
                        other_terms.append(t2)
            distractors = other_terms[:3]
            while len(distractors) < 3:
                distractors.append(["Osmosis", "Glycolysis", "Transcription", "Catalysis"][len(distractors)])
            opts = [target] + distractors[:3]
            rot = (len(questions) + 1) % 4
            opts = opts[rot:] + opts[:rot]
            questions.append(
                {
                    "question_type": "mcq",
                    "question_text": f'Fill in the missing concept from your "{topic_name}" material: "{blanked}"',
                    "options": opts,
                    "correct_answer": target,
                    "explanation": f'The exact statement in your notes is: "{sent}" (Citation: {cit}).',
                    "citation": cit,
                }
            )
            used_sentences.add(sent)

    return questions[:num_questions]


def generate_grounded_quiz(
    topic_name: str,
    retrieved_blocks: List[Dict[str, Any]],
    num_questions: int = 2,
    include_short_answer: bool = True,
) -> List[Dict[str, Any]]:
    """Stage B: Generate diagnostic quiz questions strictly from Stage A retrieved blocks."""
    if not retrieved_blocks:
        return []

    prompt = build_grounded_quiz_prompt(
        topic_name=topic_name,
        retrieved_blocks=retrieved_blocks,
        num_questions=num_questions,
        include_short_answer=include_short_answer,
    )
    system_prompt = (
        "You are a strictly grounded diagnostic study assistant. "
        "You NEVER use outside knowledge; you only synthesize from Stage A retrieved excerpts."
    )
    raw = _call_llm_raw(system_prompt, prompt, expect_json=True)
    parsed = _parse_json_safe(raw)

    valid_citations = {b["citation"] for b in retrieved_blocks}
    default_citation = retrieved_blocks[0]["citation"]

    if isinstance(parsed, dict) and isinstance(parsed.get("questions"), list):
        cleaned: List[Dict[str, Any]] = []
        for q in parsed["questions"][:num_questions]:
            q_type = q.get("question_type", "mcq")
            if q_type not in ("mcq", "short_answer"):
                q_type = "mcq"
            cit = q.get("citation", default_citation)
            if cit not in valid_citations:
                # Snap to best matching retrieved citation
                cit = default_citation
            opts = q.get("options") or []
            if q_type == "mcq" and len(opts) < 2:
                continue
            cleaned.append(
                {
                    "question_type": q_type,
                    "question_text": str(q.get("question_text", "")).strip(),
                    "options": [str(o) for o in opts] if q_type == "mcq" else [],
                    "correct_answer": str(q.get("correct_answer", "")).strip(),
                    "explanation": str(q.get("explanation", "")).strip(),
                    "citation": cit,
                }
            )
        if cleaned:
            return cleaned

    return _local_generate_quiz_questions(
        topic_name=topic_name,
        retrieved_blocks=retrieved_blocks,
        num_questions=num_questions,
        include_short_answer=include_short_answer,
    )


def evaluate_answer_grounded(
    question_text: str,
    question_type: str,
    correct_answer: str,
    student_answer: str,
    citation: str,
    retrieved_blocks: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Stage B: Evaluate a student's answer strictly against the retrieved source material."""
    ans_clean = (student_answer or "").strip()
    if not ans_clean:
        return {
            "is_correct": False,
            "explanation": f"No answer was submitted. Expected answer grounded in {citation}: {correct_answer}",
        }

    if question_type == "mcq":
        is_correct = ans_clean.lower() == correct_answer.strip().lower()
        if is_correct:
            return {
                "is_correct": True,
                "explanation": f"Correct! Your answer matches the uploaded material ({citation}): {correct_answer}.",
            }
        return {
            "is_correct": False,
            "explanation": (
                f'Incorrect. You selected "{ans_clean}", but according to {citation}, '
                f'the correct answer is "{correct_answer}".'
            ),
        }

    # Short-answer evaluation: try LLM grounded rubric if active, else lexical + concept coverage
    context_str = format_stage_a_context(retrieved_blocks)
    if context_str:
        sys_p = (
            "You grade a student's short answer strictly against the provided reference excerpt. "
            "Return JSON: {\"is_correct\": boolean, \"explanation\": string}."
        )
        usr_p = (
            f"Question: {question_text}\n"
            f"Reference Answer: {correct_answer}\n"
            f"Student Answer: {ans_clean}\n"
            f"Citation: {citation}\n\n"
            f"Context:\n{context_str}\n\n"
            "Grade as correct if the student captures the core mechanism/fact from the context. "
            "Explain clearly why it is right or wrong and cite the source."
        )
        parsed = _parse_json_safe(_call_llm_raw(sys_p, usr_p, expect_json=True))
        if isinstance(parsed, dict) and "is_correct" in parsed and "explanation" in parsed:
            return {
                "is_correct": bool(parsed["is_correct"]),
                "explanation": str(parsed["explanation"]),
            }

    # Deterministic grounded short-answer grader
    ref_terms = set(tokenize_terms(correct_answer))
    stu_terms = set(tokenize_terms(ans_clean))
    overlap = len(ref_terms & stu_terms)
    coverage = overlap / max(1, min(len(ref_terms), 8))
    is_correct = coverage >= 0.40 and len(stu_terms) >= 2

    missing = sorted(list(ref_terms - stu_terms))[:5]
    if is_correct:
        return {
            "is_correct": True,
            "explanation": (
                f"Correct! Your explanation covers the key concepts from {citation} "
                f"(matched {overlap} key terms). Reference: {correct_answer}"
            ),
        }
    missing_str = ", ".join(missing) if missing else "the core mechanism"
    return {
        "is_correct": False,
        "explanation": (
            f"Needs improvement. Your response missed key ideas ({missing_str}) covered in "
            f"{citation}. Reference explanation: {correct_answer}"
        ),
    }


def answer_topic_chat_grounded(
    topic_name: str,
    question: str,
    retrieved_blocks: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Stage B: Grounded 'Explain this topic' tutor. Refuses outside knowledge if Stage A finds nothing."""
    if not retrieved_blocks:
        return {
            "answer": (
                "Your uploaded study materials do not appear to cover this question. "
                "Because GapFinder AI enforces strict Retrieval-Augmented Generation (RAG), "
                "I will not invent an answer from outside internet knowledge. "
                "Try uploading relevant notes or selecting a topic from your Topic Map."
            ),
            "citations": [],
            "grounded": False,
        }

    # Check whether the query actually relates to retrieved context (prevents answering unrelated general trivia)
    query_terms = set(tokenize_terms(question))
    top_score = max(b["score"] for b in retrieved_blocks)
    combined_ctx = " ".join(b["content"] for b in retrieved_blocks)
    ctx_terms = set(tokenize_terms(combined_ctx))
    term_overlap = len(query_terms & ctx_terms)

    if top_score < 0.16 and term_overlap == 0:
        return {
            "answer": (
                "I searched your uploaded study materials, but found no relevant section covering that question. "
                "To avoid hallucinations, this tutor only answers from your uploaded notes and textbook chapters."
            ),
            "citations": [],
            "grounded": False,
        }

    context_str = format_stage_a_context(retrieved_blocks)
    sys_p = (
        "You are GapFinder's strictly grounded 'Explain This Topic' tutor. "
        "CRITICAL RULE: Answer ONLY using the Stage A Retrieved Context below. "
        "If the context does not answer part of the question, say clearly that your uploaded material does not cover it. "
        "Include inline citations like [Filename, Page X] for every key claim."
    )
    usr_p = (
        f"Topic Focus: {topic_name}\n"
        f"Student Question: {question}\n\n"
        f"STAGE A RETRIEVED CONTEXT:\n{context_str}"
    )
    llm_answer = _call_llm_raw(sys_p, usr_p, expect_json=False)
    citations = list(dict.fromkeys(b["citation"] for b in retrieved_blocks))

    if llm_answer:
        return {
            "answer": llm_answer,
            "citations": citations,
            "grounded": True,
        }

    # Deterministic grounded synthesis from Stage A blocks
    bullet_points: List[str] = []
    seen = set()
    q_terms = set(tokenize_terms(f"{topic_name} {question}"))
    scored_sents: List[tuple[int, str, str]] = []
    for blk in retrieved_blocks:
        for sent in _split_factual_sentences(blk["content"]):
            s_terms = set(tokenize_terms(sent))
            overlap = len(q_terms & s_terms)
            scored_sents.append((overlap, sent, blk["citation"]))

    scored_sents.sort(key=lambda x: x[0], reverse=True)
    for _, sent, cit in scored_sents:
        if sent not in seen:
            bullet_points.append(f"- {sent} *(Source: {cit})*")
            seen.add(sent)
        if len(bullet_points) >= 4:
            break

    if not bullet_points:
        for blk in retrieved_blocks[:2]:
            snippet = blk["content"][:280].strip().replace("\n", " ")
            bullet_points.append(f"- {snippet}... *(Source: {blk['citation']})*")

    answer = (
        f"Based strictly on your uploaded study materials for **{topic_name}**:\n\n"
        + "\n".join(bullet_points)
        + "\n\n*Note: Every point above is cited directly from Stage A retrieved excerpts.*"
    )
    return {
        "answer": answer,
        "citations": citations,
        "grounded": True,
    }
