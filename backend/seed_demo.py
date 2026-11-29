"""Seed demo user (student@demo.com / demo123) and realistic multi-page PDF course materials."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List

try:
    from reportlab.lib.pagesizes import LETTER
    from reportlab.pdfgen import canvas
    HAS_REPORTLAB = True
except ImportError:
    LETTER = None
    canvas = None
    HAS_REPORTLAB = False

from sqlalchemy.orm import Session

from backend.auth import hash_password
from backend.config import UPLOADS_DIR
from backend.database import (
    ChatMessage,
    Document,
    QuizAttempt,
    QuizQuestion,
    RevisionPlan,
    Topic,
    User,
)
from backend.diagnostic import (
    build_topic_map_and_link_past_papers,
    generate_adaptive_revision_plan,
)
from backend.ingestion import (
    chunk_pages,
    delete_document_chunks,
    extract_pages_from_file,
    index_document_chunks,
)
from backend.rag_engine import retrieve_topic_context


def _write_multipage_doc(path: Path, pages_lines: List[List[str]]) -> Path:
    """Create a multi-page PDF via reportlab, or a virtual-paged .txt fallback if reportlab is absent."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if not HAS_REPORTLAB or canvas is None:
        txt_path = path.with_suffix(".txt")
        blocks = []
        for idx, lines in enumerate(pages_lines, start=1):
            blocks.append(f"--- Page {idx} ---\n" + "\n".join(lines))
        txt_path.write_text("\n\n".join(blocks), encoding="utf-8")
        return txt_path

    c = canvas.Canvas(str(path), pagesize=LETTER)
    width, height = LETTER

    for page_idx, lines in enumerate(pages_lines, start=1):
        y = height - 56
        c.setFont("Helvetica-Bold", 11)
        c.drawString(50, y, f"{path.name}  |  Page {page_idx}")
        y -= 24
        c.setFont("Helvetica", 10.5)
        for line in lines:
            if y < 60:
                c.showPage()
                y = height - 56
                c.setFont("Helvetica", 10.5)
            if line.startswith("## "):
                y -= 6
                c.setFont("Helvetica-Bold", 12)
                c.drawString(50, y, line[3:])
                c.setFont("Helvetica", 10.5)
                y -= 18
            else:
                words = line.split(" ")
                cur = ""
                for w in words:
                    if len(cur) + len(w) + 1 > 88:
                        c.drawString(50, y, cur)
                        y -= 15
                        cur = w
                    else:
                        cur = f"{cur} {w}".strip()
                if cur:
                    c.drawString(50, y, cur)
                    y -= 15
        c.showPage()
    c.save()
    return path


SYLLABUS_PAGES = [
    [
        "## COURSE SYLLABUS: BIO 201 — CELLULAR ENERGETICS & GENETICS",
        "Instructor: Dr. Maya Lin | Term: Fall 2026",
        "",
        "## Unit 1: Photosynthesis & Light Reactions",
        "- Structure of chloroplasts, thylakoid membranes, and stroma",
        "- Light-dependent reactions, Photosystem II, and photolysis of water",
        "- Electron transport chain, proton gradient, and ATP synthase chemiosmosis",
        "- Calvin Cycle: carbon fixation by RuBisCO, reduction, and RuBP regeneration",
        "",
        "## Unit 2: Cellular Respiration & ATP Synthesis",
        "- Glycolysis in the cytosol: investment and payoff phases",
        "- Pyruvate oxidation and the Citric Acid (Krebs) Cycle in mitochondrial matrix",
        "- Oxidative phosphorylation, NADH/FADH2 electron carriers, and oxygen as final acceptor",
        "- Anaerobic fermentation: lactic acid vs ethanol pathways",
        "",
        "## Unit 3: Enzyme Kinetics & Thermodynamics",
        "- Activation energy, transition states, and induced-fit catalysis",
        "- Competitive vs non-competitive inhibition and allosteric regulation",
        "- Gibbs free energy (delta G) and coupled exergonic/endergonic reactions",
        "",
        "## Unit 4: DNA Replication & Gene Expression",
        "- Semiconservative replication: helicase, DNA polymerase III, leading vs lagging strands",
        "- Transcription by RNA polymerase and mRNA processing (introns, exons, 5' cap)",
        "- Translation on ribosomes: codons, tRNA anticodons, and peptide bond formation",
    ]
]

NOTES_PAGES = [
    [
        "## Chapter 1: Photosynthesis & Light Reactions",
        "Photosynthesis converts solar energy into chemical energy inside plant chloroplasts.",
        "The chloroplast contains stacked thylakoid membranes surrounded by an aqueous fluid called the stroma.",
        "Light-dependent reactions take place across the thylakoid membrane and require water and sunlight.",
        "Photosystem II absorbs 680 nm light and splits water molecules through photolysis, releasing oxygen gas, protons, and high-energy electrons.",
        "Electrons move along the thylakoid electron transport chain to Photosystem I, pumping protons into the thylakoid lumen.",
        "Chemiosmosis drives ATP synthesis as protons flow back into the stroma through ATP synthase, while NADP+ is reduced to NADPH.",
    ],
    [
        "## Section 1.2: The Calvin Cycle",
        "The Calvin Cycle occurs in the chloroplast stroma and uses ATP and NADPH generated by the light reactions.",
        "Carbon fixation is catalyzed by the enzyme RuBisCO, which attaches carbon dioxide to five-carbon RuBP to form unstable six-carbon intermediates that split into 3-PGA.",
        "During the reduction phase, ATP and NADPH convert 3-PGA into glyceraldehyde-3-phosphate (G3P), a three-carbon sugar.",
        "Five of every six G3P molecules are recycled using ATP to regenerate RuBP so the cycle can continue.",
    ],
    [
        "## Chapter 2: Cellular Respiration & ATP Synthesis",
        "Cellular respiration extracts chemical energy from glucose to produce ATP.",
        "Glycolysis occurs in the cytosol without requiring oxygen and breaks one six-carbon glucose into two three-carbon pyruvate molecules, yielding a net gain of 2 ATP and 2 NADH.",
        "In the presence of oxygen, pyruvate enters the mitochondrial matrix and is oxidized to acetyl-CoA, releasing carbon dioxide.",
        "The Citric Acid Cycle (Krebs Cycle) completely oxidizes acetyl-CoA, generating 2 ATP, 6 NADH, and 2 FADH2 per glucose molecule.",
    ],
    [
        "## Section 2.2: Oxidative Phosphorylation and Fermentation",
        "Oxidative phosphorylation takes place on the inner mitochondrial membrane cristae and produces roughly 26 to 28 ATP per glucose.",
        "NADH and FADH2 donate electrons to the electron transport chain, creating an electrochemical proton gradient across the inner membrane.",
        "Oxygen acts as the terminal electron acceptor in the electron transport chain, combining with electrons and protons to form water.",
        "When oxygen is absent, cells use fermentation to regenerate NAD+ so glycolysis can continue producing 2 ATP.",
    ],
    [
        "## Chapter 3: Enzyme Kinetics & Thermodynamics",
        "Enzymes are biological catalysts that speed up reactions by lowering the activation energy barrier without altering the overall Gibbs free energy change (delta G).",
        "The induced-fit model describes how an enzyme active site slightly changes shape upon substrate binding to stabilize the transition state.",
        "Competitive inhibitors resemble the substrate and bind directly to the active site, so their effect can be overcome by adding excess substrate.",
        "Non-competitive inhibitors bind to an allosteric site away from the active site, altering enzyme shape and reducing maximum reaction velocity (Vmax) regardless of substrate concentration.",
    ],
    [
        "## Chapter 4: DNA Replication & Gene Expression",
        "DNA replication is semiconservative, meaning each daughter DNA molecule consists of one parental strand and one newly synthesized strand.",
        "Helicase unwinds the double helix at the replication fork, and DNA polymerase III adds nucleotides exclusively in the 5-prime to 3-prime direction.",
        "Because DNA strands are antiparallel, the leading strand is synthesized continuously whereas the lagging strand is synthesized discontinuously as Okazaki fragments.",
        "During transcription in the nucleus, RNA polymerase synthesizes a complementary pre-mRNA strand, and splicing removes non-coding introns while joining coding exons.",
        "Translation occurs at ribosomes in the cytoplasm, where transfer RNA (tRNA) anticodons pair with mRNA codons to assemble amino acids into polypeptides.",
    ],
]

PAST_PAPER_PAGES = [
    [
        "## BIO 201 PAST EXAMINATION PAPER (2025)",
        "Answer all questions. Each question is worth equal weight.",
        "",
        "Q1. Explain how Photosystem II splits water during light-dependent reactions and how the resulting proton gradient drives ATP synthase chemiosmosis.",
        "Q2. Where does the Calvin Cycle occur, and what specific role does the enzyme RuBisCO play during carbon fixation?",
        "Q3. Why is oxygen required as the final electron acceptor in oxidative phosphorylation, and what happens to NADH if oxygen is absent?",
        "Q4. Compare the net ATP yield of glycolysis in the cytosol with the total yield of oxidative phosphorylation on the inner mitochondrial membrane.",
        "Q5. Why does adding excess substrate overcome competitive inhibition but fail to restore Vmax during non-competitive inhibition?",
        "Q6. Explain why the lagging strand must be synthesized as Okazaki fragments while the leading strand is synthesized continuously by DNA polymerase III.",
        "Q7. In the thylakoid membrane, what two energy carriers produced by light-dependent reactions power the reduction of 3-PGA to G3P in the Calvin Cycle?",
        "Q8. How does mRNA splicing distinguish introns from exons before translation occurs on ribosomes?",
    ]
]


def _ingest_local_file(
    db: Session,
    user_id: int,
    file_path: Path,
    doc_type: str,
) -> Document:
    pages = extract_pages_from_file(file_path)
    preview = pages[0]["text"][:280].replace("\n", " ") if pages else ""
    doc_row = Document(
        user_id=user_id,
        filename=file_path.name,
        doc_type=doc_type,
        file_path=str(file_path),
        page_count=max(1, len(pages)),
        chunk_count=0,
        preview_text=preview,
    )
    db.add(doc_row)
    db.commit()
    db.refresh(doc_row)

    chunks = chunk_pages(
        pages=pages,
        user_id=user_id,
        doc_id=doc_row.id,
        filename=file_path.name,
        doc_type=doc_type,
    )
    doc_row.chunk_count = index_document_chunks(chunks)
    db.commit()
    db.refresh(doc_row)
    return doc_row


def seed_demo_data(db: Session, force_reset: bool = False) -> User:
    """Ensure student@demo.com exists and has pre-seeded PDFs, topic map, attempts, and plan."""
    demo_email = "student@demo.com"
    user = db.query(User).filter(User.email == demo_email).first()

    if user and not force_reset:
        return user

    if user and force_reset:
        delete_document_chunks(user.id)
        db.query(ChatMessage).filter(ChatMessage.user_id == user.id).delete()
        db.query(RevisionPlan).filter(RevisionPlan.user_id == user.id).delete()
        db.query(QuizAttempt).filter(QuizAttempt.user_id == user.id).delete()
        db.query(Document).filter(Document.user_id == user.id).delete()
        db.query(Topic).filter(Topic.user_id == user.id).delete()
        db.commit()
    else:
        user = User(
            email=demo_email,
            name="Alex Rivera (Demo Student)",
            password_hash=hash_password("demo123"),
            role="student",
        )
        db.add(user)
        db.commit()
        db.refresh(user)

    user_upload_dir = UPLOADS_DIR / f"user_{user.id}"
    syllabus_file = _write_multipage_doc(user_upload_dir / "Bio201_Syllabus.pdf", SYLLABUS_PAGES)
    notes_file = _write_multipage_doc(user_upload_dir / "Bio201_Cellular_Energetics_Notes.pdf", NOTES_PAGES)
    past_file = _write_multipage_doc(user_upload_dir / "Bio201_Past_Exam_2025.pdf", PAST_PAPER_PAGES)

    _ingest_local_file(db, user.id, syllabus_file, "syllabus")
    _ingest_local_file(db, user.id, notes_file, "notes")
    _ingest_local_file(db, user.id, past_file, "past_paper")

    build_topic_map_and_link_past_papers(db, user.id)
    topics = db.query(Topic).filter(Topic.user_id == user.id).order_by(Topic.order_index.asc()).all()
    topic_by_idx = {i: t for i, t in enumerate(topics)}

    # Seed 2 historical diagnostic attempts so the Progress Dashboard & Gap Report immediately demonstrate the loop
    now = datetime.now(timezone.utc)
    t0 = topic_by_idx.get(0)  # Photosynthesis
    t1 = topic_by_idx.get(1)  # Cellular Respiration
    t2 = topic_by_idx.get(2)  # Enzyme Kinetics
    t3 = topic_by_idx.get(3)  # DNA Replication

    def get_ctx_json(topic: Topic) -> str:
        sub = json.loads(topic.subtopics_json or "[]") if topic else []
        return json.dumps(retrieve_topic_context(user.id, topic.name, subtopics=sub, top_k=2))

    # Attempt 1: Baseline diagnostic (40% overall)
    att1 = QuizAttempt(
        user_id=user.id,
        title="Baseline Diagnostic Quiz #1",
        topic_filter="all",
        total_questions=8,
        correct_count=3,
        score_pct=37.5,
        status="submitted",
        created_at=now - timedelta(days=3),
        submitted_at=now - timedelta(days=3),
    )
    db.add(att1)
    db.commit()
    db.refresh(att1)

    att1_questions = [
        (t0, "mcq", "Where do light-dependent reactions take place in the chloroplast?",
         ["Thylakoid membrane", "Cytosol", "Mitochondrial matrix", "Ribosome"],
         "Thylakoid membrane", "Mitochondrial matrix", False,
         "Incorrect. Light-dependent reactions take place across the thylakoid membrane (Bio201_Cellular_Energetics_Notes.pdf, Page 1).",
         "Bio201_Cellular_Energetics_Notes.pdf, Page 1 (Chapter 1: Photosynthesis & Light Reactions)"),
        (t0, "mcq", "Which enzyme catalyzes carbon fixation in the Calvin Cycle?",
         ["RuBisCO", "Helicase", "ATP synthase", "RNA polymerase"],
         "RuBisCO", "ATP synthase", False,
         "Incorrect. RuBisCO attaches CO2 to RuBP during carbon fixation (Bio201_Cellular_Energetics_Notes.pdf, Page 2).",
         "Bio201_Cellular_Energetics_Notes.pdf, Page 2 (Section 1.2: The Calvin Cycle)"),
        (t1, "mcq", "Which molecule acts as the terminal electron acceptor in oxidative phosphorylation?",
         ["Oxygen", "Water", "Pyruvate", "NADP+"],
         "Oxygen", "Water", False,
         "Incorrect. Oxygen acts as the terminal electron acceptor, combining with electrons and protons to form water (Page 4).",
         "Bio201_Cellular_Energetics_Notes.pdf, Page 4 (Section 2.2: Oxidative Phosphorylation and Fermentation)"),
        (t1, "mcq", "Where does glycolysis occur and what is its net ATP gain per glucose?",
         ["Cytosol; 2 ATP", "Mitochondrial matrix; 28 ATP", "Stroma; 6 ATP", "Nucleus; 4 ATP"],
         "Cytosol; 2 ATP", "Cytosol; 2 ATP", True,
         "Correct! Glycolysis occurs in the cytosol with a net gain of 2 ATP and 2 NADH (Page 3).",
         "Bio201_Cellular_Energetics_Notes.pdf, Page 3 (Chapter 2: Cellular Respiration & ATP Synthesis)"),
        (t2, "mcq", "How can the effect of a competitive inhibitor be overcome?",
         ["Adding excess substrate", "Lowering temperature", "Removing the active site", "Adding more inhibitor"],
         "Adding excess substrate", "Adding excess substrate", True,
         "Correct! Competitive inhibitors bind the active site, so excess substrate outcompetes them (Page 5).",
         "Bio201_Cellular_Energetics_Notes.pdf, Page 5 (Chapter 3: Enzyme Kinetics & Thermodynamics)"),
        (t2, "mcq", "What effect does a non-competitive inhibitor have on Vmax?",
         ["Reduces Vmax regardless of substrate concentration", "Increases delta G", "Doubles substrate affinity", "Has no effect at high substrate"],
         "Reduces Vmax regardless of substrate concentration", "Has no effect at high substrate", False,
         "Incorrect. Non-competitive inhibitors bind an allosteric site and reduce Vmax regardless of substrate concentration (Page 5).",
         "Bio201_Cellular_Energetics_Notes.pdf, Page 5 (Chapter 3: Enzyme Kinetics & Thermodynamics)"),
        (t3, "mcq", "In which direction does DNA polymerase III synthesize new DNA strands?",
         ["5-prime to 3-prime", "3-prime to 5-prime", "Bidirectionally on one strand", "From introns to exons"],
         "5-prime to 3-prime", "5-prime to 3-prime", True,
         "Correct! DNA polymerase III adds nucleotides exclusively in the 5' to 3' direction (Page 6).",
         "Bio201_Cellular_Energetics_Notes.pdf, Page 6 (Chapter 4: DNA Replication & Gene Expression)"),
        (t3, "mcq", "What are the short discontinuous segments formed on the lagging DNA strand called?",
         ["Okazaki fragments", "Codons", "Exons", "Cristae"],
         "Okazaki fragments", "Exons", False,
         "Incorrect. The lagging strand is synthesized discontinuously as Okazaki fragments (Page 6).",
         "Bio201_Cellular_Energetics_Notes.pdf, Page 6 (Chapter 4: DNA Replication & Gene Expression)"),
    ]

    for top, qtype, qtxt, opts, corr, stu, is_ok, expl, cit in att1_questions:
        if not top:
            continue
        db.add(
            QuizQuestion(
                attempt_id=att1.id,
                topic_id=top.id,
                topic_name=top.name,
                question_type=qtype,
                question_text=qtxt,
                options_json=json.dumps(opts),
                correct_answer=corr,
                student_answer=stu,
                is_correct=is_ok,
                explanation=expl,
                citation=cit,
                retrieved_chunks_json=get_ctx_json(top),
            )
        )
    db.commit()

    # Attempt 2: Follow-up quiz showing partial improvement in Enzyme Kinetics & DNA Replication, while Photosynthesis remains Weak
    att2 = QuizAttempt(
        user_id=user.id,
        title="Follow-Up Diagnostic Quiz #2",
        topic_filter="all",
        total_questions=8,
        correct_count=5,
        score_pct=62.5,
        status="submitted",
        created_at=now - timedelta(days=1),
        submitted_at=now - timedelta(days=1),
    )
    db.add(att2)
    db.commit()
    db.refresh(att2)

    att2_questions = [
        (t0, "mcq", "What does Photosystem II split during photolysis, releasing oxygen gas?",
         ["Water molecules", "Glucose", "Carbon dioxide", "RuBP"],
         "Water molecules", "Carbon dioxide", False,
         "Incorrect. Photosystem II splits water molecules through photolysis, releasing oxygen, protons, and electrons (Page 1).",
         "Bio201_Cellular_Energetics_Notes.pdf, Page 1 (Chapter 1: Photosynthesis & Light Reactions)"),
        (t0, "mcq", "Which two energy carriers from light reactions power the Calvin Cycle?",
         ["ATP and NADPH", "FADH2 and pyruvate", "Glucose and RuBP", "Water and O2"],
         "ATP and NADPH", "FADH2 and pyruvate", False,
         "Incorrect. The Calvin Cycle uses ATP and NADPH generated by light reactions (Page 2).",
         "Bio201_Cellular_Energetics_Notes.pdf, Page 2 (Section 1.2: The Calvin Cycle)"),
        (t0, "mcq", "Where does the Calvin Cycle take place?",
         ["Chloroplast stroma", "Thylakoid lumen", "Mitochondrial cristae", "Cytosol"],
         "Chloroplast stroma", "Chloroplast stroma", True,
         "Correct! The Calvin Cycle occurs in the chloroplast stroma (Page 2).",
         "Bio201_Cellular_Energetics_Notes.pdf, Page 2 (Section 1.2: The Calvin Cycle)"),
        (t1, "mcq", "How much ATP is produced roughly by oxidative phosphorylation per glucose?",
         ["26 to 28 ATP", "2 ATP", "6 ATP", "100 ATP"],
         "26 to 28 ATP", "26 to 28 ATP", True,
         "Correct! Oxidative phosphorylation produces roughly 26 to 28 ATP per glucose (Page 4).",
         "Bio201_Cellular_Energetics_Notes.pdf, Page 4 (Section 2.2: Oxidative Phosphorylation and Fermentation)"),
        (t1, "mcq", "Why do cells perform fermentation when oxygen is absent?",
         ["To regenerate NAD+ so glycolysis continues", "To produce 28 ATP in mitochondria", "To fix carbon dioxide", "To unwind DNA"],
         "To regenerate NAD+ so glycolysis continues", "To produce 28 ATP in mitochondria", False,
         "Incorrect. Fermentation regenerates NAD+ so glycolysis can keep producing 2 ATP without oxygen (Page 4).",
         "Bio201_Cellular_Energetics_Notes.pdf, Page 4 (Section 2.2: Oxidative Phosphorylation and Fermentation)"),
        (t2, "mcq", "Do enzymes change the overall Gibbs free energy (delta G) of a reaction?",
         ["No, they only lower activation energy", "Yes, they make delta G positive", "Yes, they double delta G", "Only at high Vmax"],
         "No, they only lower activation energy", "No, they only lower activation energy", True,
         "Correct! Enzymes lower activation energy without altering delta G (Page 5).",
         "Bio201_Cellular_Energetics_Notes.pdf, Page 5 (Chapter 3: Enzyme Kinetics & Thermodynamics)"),
        (t3, "mcq", "What happens during pre-mRNA splicing?",
         ["Non-coding introns are removed and coding exons are joined", "DNA is unwound by helicase", "tRNA binds ribosomes", "Pyruvate enters mitochondria"],
         "Non-coding introns are removed and coding exons are joined", "Non-coding introns are removed and coding exons are joined", True,
         "Correct! Splicing removes non-coding introns and joins coding exons (Page 6).",
         "Bio201_Cellular_Energetics_Notes.pdf, Page 6 (Chapter 4: DNA Replication & Gene Expression)"),
        (t3, "mcq", "Where does translation occur and which molecule pairs anticodons with mRNA codons?",
         ["Ribosomes in cytoplasm; tRNA", "Nucleus; helicase", "Stroma; RuBisCO", "Thylakoid; ATP synthase"],
         "Ribosomes in cytoplasm; tRNA", "Ribosomes in cytoplasm; tRNA", True,
         "Correct! Translation occurs at ribosomes in the cytoplasm via tRNA anticodon-codon pairing (Page 6).",
         "Bio201_Cellular_Energetics_Notes.pdf, Page 6 (Chapter 4: DNA Replication & Gene Expression)"),
    ]

    for top, qtype, qtxt, opts, corr, stu, is_ok, expl, cit in att2_questions:
        if not top:
            continue
        db.add(
            QuizQuestion(
                attempt_id=att2.id,
                topic_id=top.id,
                topic_name=top.name,
                question_type=qtype,
                question_text=qtxt,
                options_json=json.dumps(opts),
                correct_answer=corr,
                student_answer=stu,
                is_correct=is_ok,
                explanation=expl,
                citation=cit,
                retrieved_chunks_json=get_ctx_json(top),
            )
        )
    db.commit()

    # Generate initial Adaptive Revision Plan
    generate_adaptive_revision_plan(db, user.id, days_available=5, hours_per_day=2.0)

    # Seed one grounded chat example
    if t0:
        chunks = retrieve_topic_context(user.id, t0.name, top_k=2)
        db.add(
            ChatMessage(
                user_id=user.id,
                topic_name=t0.name,
                role="user",
                content="Why do light-dependent reactions matter for the Calvin Cycle?",
                citations_json="[]",
                retrieved_chunks_json="[]",
            )
        )
        db.add(
            ChatMessage(
                user_id=user.id,
                topic_name=t0.name,
                role="assistant",
                content=(
                    "Based strictly on your uploaded study materials:\n\n"
                    "- Light-dependent reactions across the thylakoid membrane split water at Photosystem II and drive chemiosmosis to produce **ATP** and **NADPH** *(Source: Bio201_Cellular_Energetics_Notes.pdf, Page 1)*.\n"
                    "- The **Calvin Cycle** in the chloroplast stroma depends directly on that **ATP and NADPH** to reduce 3-PGA into G3P sugar and regenerate RuBP *(Source: Bio201_Cellular_Energetics_Notes.pdf, Page 2)*."
                ),
                citations_json=json.dumps([c["citation"] for c in chunks]),
                retrieved_chunks_json=json.dumps(chunks),
            )
        )
        db.commit()

    return user
