"""Idempotent database seeding for Question Bank India."""

from __future__ import annotations

import sqlite3
import uuid

from app.core.security import hash_password, slugify
from app.db.database import db_session, rebuild_all_fts

STATES_AND_UTS = [
    ("Andhra Pradesh", "AP", "State", "Amaravati", "APPSC Group 1"),
    ("Arunachal Pradesh", "AR", "State", "Itanagar", "APPSC Arunachal"),
    ("Assam", "AS", "State", "Dispur", "APSC CCE"),
    ("Bihar", "BR", "State", "Patna", "BPSC CCE"),
    ("Chhattisgarh", "CG", "State", "Raipur", "CGPSC"),
    ("Goa", "GA", "State", "Panaji", "Goa PSC"),
    ("Gujarat", "GJ", "State", "Gandhinagar", "GPSC Class 1-2"),
    ("Haryana", "HR", "State", "Chandigarh", "HPSC HCS"),
    ("Himachal Pradesh", "HP", "State", "Shimla", "HPPSC HAS"),
    ("Jharkhand", "JH", "State", "Ranchi", "JPSC CCE"),
    ("Karnataka", "KA", "State", "Bengaluru", "KPSC KAS"),
    ("Kerala", "KL", "State", "Thiruvananthapuram", "Kerala PSC"),
    ("Madhya Pradesh", "MP", "State", "Bhopal", "MPPSC State Service"),
    ("Maharashtra", "MH", "State", "Mumbai", "MPSC Rajyaseva"),
    ("Manipur", "MN", "State", "Imphal", "MPSC Manipur"),
    ("Meghalaya", "ML", "State", "Shillong", "MPSC Meghalaya"),
    ("Mizoram", "MZ", "State", "Aizawl", "MPSC Mizoram"),
    ("Nagaland", "NL", "State", "Kohima", "NPSC"),
    ("Odisha", "OD", "State", "Bhubaneswar", "OPSC OAS"),
    ("Punjab", "PB", "State", "Chandigarh", "PPSC PCS"),
    ("Rajasthan", "RJ", "State", "Jaipur", "RPSC RAS"),
    ("Sikkim", "SK", "State", "Gangtok", "SPSC"),
    ("Tamil Nadu", "TN", "State", "Chennai", "TNPSC Group 1"),
    ("Telangana", "TS", "State", "Hyderabad", "TGPSC Group 1"),
    ("Tripura", "TR", "State", "Agartala", "TPSC TCS"),
    ("Uttar Pradesh", "UP", "State", "Lucknow", "UPPSC PCS"),
    ("Uttarakhand", "UK", "State", "Dehradun", "UKPSC"),
    ("West Bengal", "WB", "State", "Kolkata", "WBCS"),
    ("Andaman and Nicobar Islands", "AN", "Union Territory", "Sri Vijaya Puram", "ANI Administration"),
    ("Chandigarh", "CH", "Union Territory", "Chandigarh", "Chandigarh CET / UT Recruitment"),
    ("Dadra and Nagar Haveli and Daman and Diu", "DN", "Union Territory", "Daman", "DNHDD Recruitment"),
    ("Delhi", "DL", "Union Territory", "New Delhi", "DSSSB"),
    ("Jammu and Kashmir", "JK", "Union Territory", "Srinagar / Jammu", "JKPSC KAS"),
    ("Ladakh", "LA", "Union Territory", "Leh", "LAHD-SSRB"),
    ("Lakshadweep", "LD", "Union Territory", "Kavaratti", "Lakshadweep Recruitment"),
    ("Puducherry", "PY", "Union Territory", "Puducherry", "Puducherry Recruitment"),
]


CATEGORIES = [
    (
        "Competitive Examinations",
        "competitive-examinations",
        "UPSC, SSC, Banking, Railways, Defence and national government recruitment papers.",
        "award",
        1,
    ),
    (
        "School Board Examinations",
        "school-board-examinations",
        "CBSE, ICSE, WBCHSE, UP Board, Bihar Board and state board Class 10 & 12 papers.",
        "book-open",
        2,
    ),
    (
        "Undergraduate Entrance",
        "undergraduate-entrance",
        "JEE Main, JEE Advanced, NEET UG, CUET UG, CLAT and national UG admission papers.",
        "graduation-cap",
        3,
    ),
    (
        "Postgraduate Entrance",
        "postgraduate-entrance",
        "GATE, CUET PG, CAT, UGC NET and postgraduate national entrance test archives.",
        "layers",
        4,
    ),
    (
        "State Government Examinations",
        "state-government-examinations",
        "WBCS, UPPSC, BPSC, MPSC, RPSC, TNPSC and state PSC previous-year papers.",
        "map-pin",
        5,
    ),
    (
        "University Examinations",
        "university-examinations",
        "Central, State, Private and Deemed university UG & PG semester question papers.",
        "landmark",
        6,
    ),
]


LANGUAGES = [
    ("English", "en", "English"),
    ("Hindi", "hi", "हिन्दी"),
    ("Bengali", "bn", "বাংলা"),
    ("Tamil", "ta", "தமிழ்"),
    ("Telugu", "te", "తెలుగు"),
    ("Marathi", "mr", "मराठी"),
    ("Gujarati", "gu", "ગુજરાતી"),
    ("Kannada", "kn", "ಕನ್ನಡ"),
    ("Malayalam", "ml", "മലയാളം"),
    ("Punjabi", "pa", "ਪੰਜਾਬੀ"),
    ("Urdu", "ur", "اردو"),
    ("Odia", "or", "ଓଡ଼ିଆ"),
]


SUBJECTS = [
    ("General Studies", "general-studies", "Indian Polity, Economy, History, Geography, Environment and Current Affairs"),
    ("Mathematics", "mathematics", "Algebra, Calculus, Geometry, Statistics and Applied Mathematics"),
    ("Physics", "physics", "Mechanics, Electrodynamics, Optics, Thermodynamics and Modern Physics"),
    ("Chemistry", "chemistry", "Physical, Organic and Inorganic Chemistry"),
    ("Biology", "biology", "Botany, Zoology, Genetics and Human Physiology"),
    ("English", "english", "Reading Comprehension, Grammar, Essay and Literature"),
    ("Computer Science", "computer-science", "Data Structures, Algorithms, DBMS, OS and Computer Networks"),
    ("Quantitative Aptitude", "quantitative-aptitude", "Arithmetic, Data Interpretation and Numerical Ability"),
    ("Reasoning & Aptitude", "reasoning-aptitude", "Logical, Analytical and Verbal Reasoning"),
    ("Economics", "economics", "Microeconomics, Macroeconomics and Indian Economic Development"),
    ("History", "history", "Ancient, Medieval, Modern Indian and World History"),
    ("Geography", "geography", "Physical, Indian and Economic Geography"),
    ("Polity & Governance", "polity-governance", "Indian Constitution, Public Administration and Governance"),
    ("Law & Legal Studies", "law-legal-studies", "Constitutional Law, Jurisprudence and Legal Reasoning"),
    ("Accountancy", "accountancy", "Financial, Corporate and Cost Accounting"),
]


def seed_database(conn: sqlite3.Connection | None = None) -> None:
    """Seed reference tables and realistic sample papers if empty."""
    if conn is None:
        with db_session() as owned_conn:
            seed_database(owned_conn)
        return

    existing_roles = conn.execute("SELECT COUNT(*) AS cnt FROM roles").fetchone()["cnt"]
    if existing_roles > 0:
        return

    # 1. Roles
    role_ids = {
        "STUDENT": str(uuid.uuid4()),
        "ADMIN": str(uuid.uuid4()),
        "SUPER_ADMIN": str(uuid.uuid4()),
    }
    for rname, rid in role_ids.items():
        desc = {
            "STUDENT": "Registered learner with bookmarks, download history and paper submissions.",
            "ADMIN": "Content administrator with upload, verification and taxonomy management access.",
            "SUPER_ADMIN": "Full platform administrator with user role, settings and audit log access.",
        }[rname]
        conn.execute(
            "INSERT INTO roles (id, name, description) VALUES (?, ?, ?)",
            (rid, rname, desc),
        )

    # 2. States (all 28 States + 8 Union Territories)
    state_ids: dict[str, str] = {}
    for name, code, stype, capital, featured_exam in STATES_AND_UTS:
        sid = str(uuid.uuid4())
        state_ids[name] = sid
        conn.execute(
            """
            INSERT INTO states (id, name, slug, code, type, capital, featured_exam, description)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                sid,
                name,
                slugify(name),
                code,
                stype,
                capital,
                featured_exam,
                f"Previous-year state government, board and university question papers from {name}.",
            ),
        )

    # 3. Users (demo accounts for immediate local verification)
    super_admin_id = str(uuid.uuid4())
    admin_id = str(uuid.uuid4())
    student_id = str(uuid.uuid4())
    users_seed = [
        (
            super_admin_id,
            "Platform Super Admin",
            "superadmin@questionbankindia.in",
            hash_password("Admin@12345"),
            role_ids["SUPER_ADMIN"],
            state_ids["Delhi"],
            "UPSC Civil Services",
        ),
        (
            admin_id,
            "Academic Editor Admin",
            "admin@questionbankindia.in",
            hash_password("Admin@12345"),
            role_ids["ADMIN"],
            state_ids["West Bengal"],
            "WBCS",
        ),
        (
            student_id,
            "Aarav Sharma",
            "student@questionbankindia.in",
            hash_password("Student@12345"),
            role_ids["STUDENT"],
            state_ids["Maharashtra"],
            "JEE Main",
        ),
    ]
    for uid, fname, email, pw_hash, rid, st_id, tex in users_seed:
        conn.execute(
            """
            INSERT INTO users (id, full_name, email, password_hash, role_id, preferred_state_id, target_exam)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (uid, fname, email, pw_hash, rid, st_id, tex),
        )

    # 4. Categories
    cat_ids: dict[str, str] = {}
    for name, slug, desc, icon, order in CATEGORIES:
        cid = str(uuid.uuid4())
        cat_ids[slug] = cid
        conn.execute(
            """
            INSERT INTO categories (id, name, slug, description, icon, display_order)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (cid, name, slug, desc, icon, order),
        )

    # 5. Languages
    lang_ids: dict[str, str] = {}
    for name, code, native in LANGUAGES:
        lid = str(uuid.uuid4())
        lang_ids[name] = lid
        conn.execute(
            "INSERT INTO languages (id, name, code, native_name) VALUES (?, ?, ?, ?)",
            (lid, name, code, native),
        )

    # 6. Subjects
    subj_ids: dict[str, str] = {}
    for name, slug, desc in SUBJECTS:
        sid = str(uuid.uuid4())
        subj_ids[name] = sid
        conn.execute(
            "INSERT INTO subjects (id, name, slug, description) VALUES (?, ?, ?, ?)",
            (sid, name, slug, desc),
        )

    # 7. Universities
    universities_seed = [
        ("University of Delhi", "DU", "Central", "Delhi", "New Delhi", "https://www.du.ac.in"),
        ("Jawaharlal Nehru University", "JNU", "Central", "Delhi", "New Delhi", "https://www.jnu.ac.in"),
        ("Banaras Hindu University", "BHU", "Central", "Uttar Pradesh", "Varanasi", "https://www.bhu.ac.in"),
        ("University of Calcutta", "CU", "State", "West Bengal", "Kolkata", "https://www.caluniv.ac.in"),
        ("University of Mumbai", "MU", "State", "Maharashtra", "Mumbai", "https://mu.ac.in"),
        ("Anna University", "AU", "State", "Tamil Nadu", "Chennai", "https://www.annauniv.edu"),
        ("Savitribai Phule Pune University", "SPPU", "State", "Maharashtra", "Pune", "http://www.unipune.ac.in"),
        ("Amity University", "Amity", "Private", "Uttar Pradesh", "Noida", "https://www.amity.edu"),
        ("Vellore Institute of Technology", "VIT", "Deemed", "Tamil Nadu", "Vellore", "https://vit.ac.in"),
        ("Manipal Academy of Higher Education", "MAHE", "Deemed", "Karnataka", "Manipal", "https://manipal.edu"),
    ]
    univ_ids: dict[str, str] = {}
    for uname, short, utype, st_name, city, website in universities_seed:
        uid = str(uuid.uuid4())
        univ_ids[short] = uid
        conn.execute(
            """
            INSERT INTO universities (
                id, name, slug, short_name, university_type, state_id, city, official_website, description
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                uid,
                uname,
                slugify(uname),
                short,
                utype,
                state_ids[st_name],
                city,
                website,
                f"Official semester and annual UG/PG question papers from {uname} ({utype} University).",
            ),
        )

    # 8. Exams
    exams_seed = [
        ("UPSC Civil Services", "upsc-civil-services", "UPSC CSE", "competitive-examinations", None, "Union Public Service Commission", "National", "https://upsc.gov.in", 1),
        ("SSC CGL", "ssc-cgl", "SSC CGL", "competitive-examinations", None, "Staff Selection Commission", "National", "https://ssc.gov.in", 1),
        ("SSC CHSL", "ssc-chsl", "SSC CHSL", "competitive-examinations", None, "Staff Selection Commission", "National", "https://ssc.gov.in", 1),
        ("Banking PO (IBPS)", "banking-po", "IBPS PO", "competitive-examinations", None, "Institute of Banking Personnel Selection", "National", "https://www.ibps.in", 1),
        ("Railways RRB NTPC", "railways-rrb-ntpc", "RRB NTPC", "competitive-examinations", None, "Railway Recruitment Board", "National", "https://www.rrbcdg.gov.in", 0),
        ("NDA & NA Defence", "nda-defence", "UPSC NDA", "competitive-examinations", None, "Union Public Service Commission", "National", "https://upsc.gov.in", 0),
        ("JEE Main", "jee-main", "JEE Main", "undergraduate-entrance", None, "National Testing Agency", "National", "https://jeemain.nta.nic.in", 1),
        ("JEE Advanced", "jee-advanced", "JEE Adv", "undergraduate-entrance", None, "IIT Joint Admission Board", "National", "https://jeeadv.ac.in", 0),
        ("NEET UG", "neet-ug", "NEET UG", "undergraduate-entrance", None, "National Testing Agency", "National", "https://neet.nta.nic.in", 1),
        ("CUET UG", "cuet-ug", "CUET UG", "undergraduate-entrance", None, "National Testing Agency", "National", "https://cuet.nta.nic.in", 1),
        ("CLAT", "clat", "CLAT", "undergraduate-entrance", None, "Consortium of NLUs", "National", "https://consortiumofnlus.ac.in", 0),
        ("GATE", "gate", "GATE", "postgraduate-entrance", None, "IIT / IISc", "National", "https://gate2025.iitr.ac.in", 1),
        ("UGC NET", "ugc-net", "UGC NET", "postgraduate-entrance", None, "National Testing Agency", "National", "https://ugcnet.nta.ac.in", 1),
        ("CUET PG", "cuet-pg", "CUET PG", "postgraduate-entrance", None, "National Testing Agency", "National", "https://pgcuet.samarth.ac.in", 0),
        ("CAT", "cat", "CAT", "postgraduate-entrance", None, "Indian Institutes of Management", "National", "https://iimcat.ac.in", 0),
        ("CBSE Class 10", "cbse-class-10", "CBSE 10", "school-board-examinations", None, "Central Board of Secondary Education", "School", "https://cbseacademic.nic.in", 1),
        ("CBSE Class 12", "cbse-class-12", "CBSE 12", "school-board-examinations", None, "Central Board of Secondary Education", "School", "https://cbseacademic.nic.in", 1),
        ("ICSE Class 10", "icse-class-10", "ICSE 10", "school-board-examinations", None, "CISCE", "School", "https://cisce.org", 0),
        ("WBCS", "wbcs", "WBCS", "state-government-examinations", "West Bengal", "West Bengal Public Service Commission", "State", "https://psc.wb.gov.in", 1),
        ("UPPSC PCS", "uppsc", "UPPSC", "state-government-examinations", "Uttar Pradesh", "Uttar Pradesh Public Service Commission", "State", "https://uppsc.up.nic.in", 1),
        ("BPSC CCE", "bpsc", "BPSC", "state-government-examinations", "Bihar", "Bihar Public Service Commission", "State", "https://www.bpsc.bih.nic.in", 1),
        ("MPSC State Service", "mpsc", "MPSC", "state-government-examinations", "Maharashtra", "Maharashtra Public Service Commission", "State", "https://mpsc.gov.in", 1),
        ("RPSC RAS", "rpsc", "RPSC", "state-government-examinations", "Rajasthan", "Rajasthan Public Service Commission", "State", "https://rpsc.rajasthan.gov.in", 0),
        ("TNPSC Group 1", "tnpsc", "TNPSC", "state-government-examinations", "Tamil Nadu", "Tamil Nadu Public Service Commission", "State", "https://www.tnpsc.gov.in", 0),
        ("University UG Semester", "university-ug-semester", "Univ UG", "university-examinations", None, "Indian Universities", "University", "https://www.ugc.gov.in", 0),
        ("University PG Semester", "university-pg-semester", "Univ PG", "university-examinations", None, "Indian Universities", "University", "https://www.ugc.gov.in", 0),
    ]
    exam_ids: dict[str, str] = {}
    for ename, eslug, short, cslug, st_name, body, level, website, popular in exams_seed:
        eid = str(uuid.uuid4())
        exam_ids[eslug] = eid
        conn.execute(
            """
            INSERT INTO exams (
                id, name, slug, short_name, category_id, state_id, conducting_body,
                level, description, official_website, is_popular
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                eid,
                ename,
                eslug,
                short,
                cat_ids[cslug],
                state_ids[st_name] if st_name else None,
                body,
                level,
                f"Official previous-year question papers and resources for {ename} conducted by {body}.",
                website,
                popular,
            ),
        )

    # 9. Question Papers with direct official resource PDF links
    papers_seed = [
        {
            "title": "UPSC Civil Services Prelims General Studies Paper I (2025)",
            "slug": "upsc-prelims-general-studies-paper-1-2025",
            "exam": "upsc-civil-services",
            "cats": ["competitive-examinations"],
            "subjs": ["General Studies", "Polity & Governance", "History", "Geography"],
            "langs": ["English", "Hindi"],
            "year": 2025,
            "stage": "Prelims",
            "class_level": "Graduate",
            "semester": None,
            "paper_type": "Question Paper",
            "state": None,
            "univ": None,
            "source_url": "https://upsc.gov.in/sites/default/files/QP-CSP-24-GENERAL-STUDIES-PAPER-I-180624.pdf",
            "source_type": "Official Portal",
            "attribution": "Union Public Service Commission (upsc.gov.in)",
            "file_name": "UPSC_CSE_Prelims_GS_Paper1_2025.pdf",
            "file_size": 1482000,
            "downloads": 18420,
        },
        {
            "title": "UPSC Civil Services Prelims CSAT Paper II (2025)",
            "slug": "upsc-prelims-csat-paper-2-2025",
            "exam": "upsc-civil-services",
            "cats": ["competitive-examinations"],
            "subjs": ["Reasoning & Aptitude", "Quantitative Aptitude", "English"],
            "langs": ["English", "Hindi"],
            "year": 2025,
            "stage": "Prelims",
            "class_level": "Graduate",
            "semester": None,
            "paper_type": "Question Paper",
            "state": None,
            "univ": None,
            "source_url": "https://upsc.gov.in/sites/default/files/QP-CSP-24-GENERAL-STUDIES-PAPER-II-180624.pdf",
            "source_type": "Official Portal",
            "attribution": "Union Public Service Commission (upsc.gov.in)",
            "file_name": "UPSC_CSE_Prelims_CSAT_Paper2_2025.pdf",
            "file_size": 1245000,
            "downloads": 14210,
        },
        {
            "title": "UPSC Civil Services Mains General Studies Paper I (2024)",
            "slug": "upsc-mains-general-studies-paper-1-2024",
            "exam": "upsc-civil-services",
            "cats": ["competitive-examinations"],
            "subjs": ["History", "Geography", "General Studies"],
            "langs": ["English", "Hindi"],
            "year": 2024,
            "stage": "Mains",
            "class_level": "Graduate",
            "semester": None,
            "paper_type": "Question Paper",
            "state": None,
            "univ": None,
            "source_url": "https://upsc.gov.in/sites/default/files/QP-CSM-24-GENERAL-STUDIES-PAPER-I-230924.pdf",
            "source_type": "Official Portal",
            "attribution": "Union Public Service Commission (upsc.gov.in)",
            "file_name": "UPSC_CSE_Mains_GS1_2024.pdf",
            "file_size": 980000,
            "downloads": 11340,
        },
        {
            "title": "CBSE Class 12 Physics Board Question Paper Set 1 (2025)",
            "slug": "cbse-class-12-physics-set-1-2025",
            "exam": "cbse-class-12",
            "cats": ["school-board-examinations"],
            "subjs": ["Physics"],
            "langs": ["English", "Hindi"],
            "year": 2025,
            "stage": "Board Exam",
            "class_level": "Class 12",
            "semester": None,
            "paper_type": "Question Paper",
            "state": None,
            "univ": None,
            "source_url": "https://cbseacademic.nic.in/web_material/SQP/ClassXII_2024_25/Physics-SQP.pdf",
            "source_type": "Official Portal",
            "attribution": "CBSE Academic Portal (cbseacademic.nic.in)",
            "file_name": "CBSE_Class12_Physics_2025.pdf",
            "file_size": 1120000,
            "downloads": 22950,
        },
        {
            "title": "CBSE Class 12 Mathematics Core Question Paper (2025)",
            "slug": "cbse-class-12-mathematics-core-2025",
            "exam": "cbse-class-12",
            "cats": ["school-board-examinations"],
            "subjs": ["Mathematics"],
            "langs": ["English"],
            "year": 2025,
            "stage": "Board Exam",
            "class_level": "Class 12",
            "semester": None,
            "paper_type": "Question Paper",
            "state": None,
            "univ": None,
            "source_url": "https://cbseacademic.nic.in/web_material/SQP/ClassXII_2024_25/Maths-SQP.pdf",
            "source_type": "Official Portal",
            "attribution": "CBSE Academic Portal (cbseacademic.nic.in)",
            "file_name": "CBSE_Class12_Mathematics_2025.pdf",
            "file_size": 1054000,
            "downloads": 19840,
        },
        {
            "title": "CBSE Class 10 Mathematics Standard Question Paper (2025)",
            "slug": "cbse-class-10-mathematics-standard-2025",
            "exam": "cbse-class-10",
            "cats": ["school-board-examinations"],
            "subjs": ["Mathematics"],
            "langs": ["English", "Hindi"],
            "year": 2025,
            "stage": "Board Exam",
            "class_level": "Class 10",
            "semester": None,
            "paper_type": "Question Paper",
            "state": None,
            "univ": None,
            "source_url": "https://cbseacademic.nic.in/web_material/SQP/ClassX_2024_25/MathsStandard-SQP.pdf",
            "source_type": "Official Portal",
            "attribution": "CBSE Academic Portal (cbseacademic.nic.in)",
            "file_name": "CBSE_Class10_Mathematics_Standard_2025.pdf",
            "file_size": 945000,
            "downloads": 26100,
        },
        {
            "title": "CBSE Class 10 Science Board Question Paper (2025)",
            "slug": "cbse-class-10-science-2025",
            "exam": "cbse-class-10",
            "cats": ["school-board-examinations"],
            "subjs": ["Physics", "Chemistry", "Biology"],
            "langs": ["English", "Hindi"],
            "year": 2025,
            "stage": "Board Exam",
            "class_level": "Class 10",
            "semester": None,
            "paper_type": "Question Paper",
            "state": None,
            "univ": None,
            "source_url": "https://cbseacademic.nic.in/web_material/SQP/ClassX_2024_25/Science-SQP.pdf",
            "source_type": "Official Portal",
            "attribution": "CBSE Academic Portal (cbseacademic.nic.in)",
            "file_name": "CBSE_Class10_Science_2025.pdf",
            "file_size": 1190000,
            "downloads": 21400,
        },
        {
            "title": "JEE Main Session 1 B.E./B.Tech Paper I Shift 1 (2025)",
            "slug": "jee-main-session-1-paper-1-shift-1-2025",
            "exam": "jee-main",
            "cats": ["undergraduate-entrance"],
            "subjs": ["Physics", "Chemistry", "Mathematics"],
            "langs": ["English", "Hindi"],
            "year": 2025,
            "stage": "Session 1",
            "class_level": "Class 12 / UG Entrance",
            "semester": None,
            "paper_type": "Question Paper",
            "state": None,
            "univ": None,
            "source_url": "https://jeemain.nta.nic.in/",
            "source_type": "Official Portal",
            "attribution": "National Testing Agency (jeemain.nta.nic.in)",
            "file_name": "JEE_Main_2025_Session1_Shift1.pdf",
            "file_size": 2150000,
            "downloads": 31200,
        },
        {
            "title": "JEE Advanced Paper 1 Physics, Chemistry & Mathematics (2024)",
            "slug": "jee-advanced-paper-1-2024",
            "exam": "jee-advanced",
            "cats": ["undergraduate-entrance"],
            "subjs": ["Physics", "Chemistry", "Mathematics"],
            "langs": ["English", "Hindi"],
            "year": 2024,
            "stage": "Paper 1",
            "class_level": "Class 12 / UG Entrance",
            "semester": None,
            "paper_type": "Question Paper",
            "state": None,
            "univ": None,
            "source_url": "https://jeeadv.ac.in/past_qps/2024_1_English.pdf",
            "source_type": "Official Portal",
            "attribution": "IIT Madras / JEE Advanced Portal (jeeadv.ac.in)",
            "file_name": "JEE_Advanced_2024_Paper1_English.pdf",
            "file_size": 1950000,
            "downloads": 16890,
        },
        {
            "title": "NEET UG Medical Entrance Question Paper Code Q1 (2025)",
            "slug": "neet-ug-question-paper-2025",
            "exam": "neet-ug",
            "cats": ["undergraduate-entrance"],
            "subjs": ["Biology", "Physics", "Chemistry"],
            "langs": ["English", "Hindi", "Bengali", "Tamil"],
            "year": 2025,
            "stage": "Single Shift",
            "class_level": "Class 12 / UG Entrance",
            "semester": None,
            "paper_type": "Question Paper",
            "state": None,
            "univ": None,
            "source_url": "https://neet.nta.nic.in/",
            "source_type": "Official Portal",
            "attribution": "National Testing Agency (neet.nta.nic.in)",
            "file_name": "NEET_UG_2025_Question_Paper.pdf",
            "file_size": 2480000,
            "downloads": 35420,
        },
        {
            "title": "CUET UG General Test & English Question Paper (2024)",
            "slug": "cuet-ug-general-test-english-2024",
            "exam": "cuet-ug",
            "cats": ["undergraduate-entrance"],
            "subjs": ["English", "Reasoning & Aptitude", "Quantitative Aptitude", "General Studies"],
            "langs": ["English", "Hindi"],
            "year": 2024,
            "stage": "CBT Shift",
            "class_level": "UG Entrance",
            "semester": None,
            "paper_type": "Question Paper",
            "state": None,
            "univ": None,
            "source_url": "https://cuet.nta.nic.in/",
            "source_type": "Official Portal",
            "attribution": "National Testing Agency (cuet.nta.nic.in)",
            "file_name": "CUET_UG_General_Test_2024.pdf",
            "file_size": 1340000,
            "downloads": 12750,
        },
        {
            "title": "GATE Computer Science & Information Technology (CS) Paper (2025)",
            "slug": "gate-cs-it-2025",
            "exam": "gate",
            "cats": ["postgraduate-entrance"],
            "subjs": ["Computer Science", "Mathematics", "Reasoning & Aptitude"],
            "langs": ["English"],
            "year": 2025,
            "stage": "Graduate Aptitude",
            "class_level": "PG Entrance",
            "semester": None,
            "paper_type": "Question Paper",
            "state": None,
            "univ": None,
            "source_url": "https://gate2025.iitr.ac.in/question-papers.html",
            "source_type": "Official Portal",
            "attribution": "IIT Roorkee / GATE 2025 (gate2025.iitr.ac.in)",
            "file_name": "GATE_2025_CS_Question_Paper.pdf",
            "file_size": 1620000,
            "downloads": 20150,
        },
        {
            "title": "UGC NET Paper 1 Teaching & Research Aptitude (2024)",
            "slug": "ugc-net-paper-1-2024",
            "exam": "ugc-net",
            "cats": ["postgraduate-entrance"],
            "subjs": ["Reasoning & Aptitude", "English", "General Studies"],
            "langs": ["English", "Hindi"],
            "year": 2024,
            "stage": "Paper 1",
            "class_level": "PG Entrance",
            "semester": None,
            "paper_type": "Question Paper",
            "state": None,
            "univ": None,
            "source_url": "https://ugcnet.nta.ac.in/",
            "source_type": "Official Portal",
            "attribution": "National Testing Agency (ugcnet.nta.ac.in)",
            "file_name": "UGC_NET_Paper1_2024.pdf",
            "file_size": 1180000,
            "downloads": 13900,
        },
        {
            "title": "SSC CGL Tier I Combined Graduate Level Paper (2024)",
            "slug": "ssc-cgl-tier-1-2024",
            "exam": "ssc-cgl",
            "cats": ["competitive-examinations"],
            "subjs": ["Quantitative Aptitude", "Reasoning & Aptitude", "English", "General Studies"],
            "langs": ["English", "Hindi"],
            "year": 2024,
            "stage": "Tier 1",
            "class_level": "Graduate",
            "semester": None,
            "paper_type": "Question Paper",
            "state": None,
            "univ": None,
            "source_url": "https://ssc.gov.in/",
            "source_type": "Official Portal",
            "attribution": "Staff Selection Commission (ssc.gov.in)",
            "file_name": "SSC_CGL_Tier1_2024.pdf",
            "file_size": 1540000,
            "downloads": 24300,
        },
        {
            "title": "SSC CHSL Tier I 10+2 Recruitment Paper (2024)",
            "slug": "ssc-chsl-tier-1-2024",
            "exam": "ssc-chsl",
            "cats": ["competitive-examinations"],
            "subjs": ["Quantitative Aptitude", "Reasoning & Aptitude", "English", "General Studies"],
            "langs": ["English", "Hindi"],
            "year": 2024,
            "stage": "Tier 1",
            "class_level": "Class 12",
            "semester": None,
            "paper_type": "Question Paper",
            "state": None,
            "univ": None,
            "source_url": "https://ssc.gov.in/",
            "source_type": "Official Portal",
            "attribution": "Staff Selection Commission (ssc.gov.in)",
            "file_name": "SSC_CHSL_Tier1_2024.pdf",
            "file_size": 1290000,
            "downloads": 15400,
        },
        {
            "title": "WBCS Preliminary Examination Question Paper (2024)",
            "slug": "wbcs-preliminary-2024",
            "exam": "wbcs",
            "cats": ["state-government-examinations", "competitive-examinations"],
            "subjs": ["General Studies", "History", "Geography", "Polity & Governance", "English"],
            "langs": ["English", "Bengali"],
            "year": 2024,
            "stage": "Prelims",
            "class_level": "Graduate",
            "semester": None,
            "paper_type": "Question Paper",
            "state": "West Bengal",
            "univ": None,
            "source_url": "https://psc.wb.gov.in/",
            "source_type": "Official Portal",
            "attribution": "West Bengal Public Service Commission (psc.wb.gov.in)",
            "file_name": "WBCS_Prelims_2024.pdf",
            "file_size": 1760000,
            "downloads": 13450,
        },
        {
            "title": "UPPSC PCS Prelims General Studies Paper I (2024)",
            "slug": "uppsc-pcs-prelims-gs-1-2024",
            "exam": "uppsc",
            "cats": ["state-government-examinations", "competitive-examinations"],
            "subjs": ["General Studies", "Polity & Governance", "History"],
            "langs": ["English", "Hindi"],
            "year": 2024,
            "stage": "Prelims",
            "class_level": "Graduate",
            "semester": None,
            "paper_type": "Question Paper",
            "state": "Uttar Pradesh",
            "univ": None,
            "source_url": "https://uppsc.up.nic.in/",
            "source_type": "Official Portal",
            "attribution": "Uttar Pradesh Public Service Commission (uppsc.up.nic.in)",
            "file_name": "UPPSC_PCS_Prelims_GS1_2024.pdf",
            "file_size": 1610000,
            "downloads": 12210,
        },
        {
            "title": "BPSC 70th CCE Preliminary General Studies Paper (2024)",
            "slug": "bpsc-70th-cce-prelims-2024",
            "exam": "bpsc",
            "cats": ["state-government-examinations", "competitive-examinations"],
            "subjs": ["General Studies", "History", "Economics"],
            "langs": ["English", "Hindi"],
            "year": 2024,
            "stage": "Prelims",
            "class_level": "Graduate",
            "semester": None,
            "paper_type": "Question Paper",
            "state": "Bihar",
            "univ": None,
            "source_url": "https://www.bpsc.bih.nic.in/",
            "source_type": "Official Portal",
            "attribution": "Bihar Public Service Commission (bpsc.bih.nic.in)",
            "file_name": "BPSC_70th_CCE_Prelims_2024.pdf",
            "file_size": 1495000,
            "downloads": 14800,
        },
        {
            "title": "MPSC State Service Prelims Paper I (2024)",
            "slug": "mpsc-state-service-prelims-2024",
            "exam": "mpsc",
            "cats": ["state-government-examinations"],
            "subjs": ["General Studies", "Polity & Governance"],
            "langs": ["Marathi", "English"],
            "year": 2024,
            "stage": "Prelims",
            "class_level": "Graduate",
            "semester": None,
            "paper_type": "Question Paper",
            "state": "Maharashtra",
            "univ": None,
            "source_url": "https://mpsc.gov.in/",
            "source_type": "Official Portal",
            "attribution": "Maharashtra Public Service Commission (mpsc.gov.in)",
            "file_name": "MPSC_State_Service_Prelims_2024.pdf",
            "file_size": 1420000,
            "downloads": 9820,
        },
        {
            "title": "TNPSC Group 1 Prelims General Studies (2024)",
            "slug": "tnpsc-group-1-prelims-2024",
            "exam": "tnpsc",
            "cats": ["state-government-examinations"],
            "subjs": ["General Studies", "Quantitative Aptitude", "History"],
            "langs": ["Tamil", "English"],
            "year": 2024,
            "stage": "Prelims",
            "class_level": "Graduate",
            "semester": None,
            "paper_type": "Question Paper",
            "state": "Tamil Nadu",
            "univ": None,
            "source_url": "https://www.tnpsc.gov.in/",
            "source_type": "Official Portal",
            "attribution": "Tamil Nadu Public Service Commission (tnpsc.gov.in)",
            "file_name": "TNPSC_Group1_Prelims_2024.pdf",
            "file_size": 1580000,
            "downloads": 8910,
        },
        {
            "title": "Delhi University B.Sc. (Hons) Computer Science Sem 3 Data Structures (2024)",
            "slug": "du-bsc-cs-sem-3-data-structures-2024",
            "exam": "university-ug-semester",
            "cats": ["university-examinations", "undergraduate-entrance"],
            "subjs": ["Computer Science"],
            "langs": ["English"],
            "year": 2024,
            "stage": "Semester Exam",
            "class_level": "UG",
            "semester": "Sem 3",
            "paper_type": "Question Paper",
            "state": "Delhi",
            "univ": "DU",
            "source_url": "https://www.du.ac.in/",
            "source_type": "University Archive",
            "attribution": "University of Delhi Examination Archive (du.ac.in)",
            "file_name": "DU_BSc_CS_Sem3_DataStructures_2024.pdf",
            "file_size": 685000,
            "downloads": 7450,
        },
        {
            "title": "University of Calcutta B.Com Sem 4 Cost & Management Accounting (2024)",
            "slug": "cu-bcom-sem-4-cost-accounting-2024",
            "exam": "university-ug-semester",
            "cats": ["university-examinations"],
            "subjs": ["Accountancy", "Economics"],
            "langs": ["English", "Bengali"],
            "year": 2024,
            "stage": "Semester Exam",
            "class_level": "UG",
            "semester": "Sem 4",
            "paper_type": "Question Paper",
            "state": "West Bengal",
            "univ": "CU",
            "source_url": "https://www.caluniv.ac.in/",
            "source_type": "University Archive",
            "attribution": "University of Calcutta Question Archive (caluniv.ac.in)",
            "file_name": "CU_BCom_Sem4_Accounting_2024.pdf",
            "file_size": 740000,
            "downloads": 6980,
        },
        {
            "title": "Anna University B.E. CSE Sem 5 Database Management Systems (2024)",
            "slug": "anna-university-be-cse-sem-5-dbms-2024",
            "exam": "university-ug-semester",
            "cats": ["university-examinations"],
            "subjs": ["Computer Science"],
            "langs": ["English"],
            "year": 2024,
            "stage": "Semester Exam",
            "class_level": "UG",
            "semester": "Sem 5",
            "paper_type": "Question Paper",
            "state": "Tamil Nadu",
            "univ": "AU",
            "source_url": "https://www.annauniv.edu/",
            "source_type": "University Archive",
            "attribution": "Anna University COE Archive (annauniv.edu)",
            "file_name": "Anna_Univ_CSE_Sem5_DBMS_2024.pdf",
            "file_size": 810000,
            "downloads": 9120,
        },
        {
            "title": "JNU M.A. Economics Sem 2 Macroeconomic Theory (2024)",
            "slug": "jnu-ma-economics-sem-2-macroeconomics-2024",
            "exam": "university-pg-semester",
            "cats": ["university-examinations", "postgraduate-entrance"],
            "subjs": ["Economics"],
            "langs": ["English"],
            "year": 2024,
            "stage": "Semester Exam",
            "class_level": "PG",
            "semester": "Sem 2",
            "paper_type": "Question Paper",
            "state": "Delhi",
            "univ": "JNU",
            "source_url": "https://www.jnu.ac.in/",
            "source_type": "University Archive",
            "attribution": "Jawaharlal Nehru University Archive (jnu.ac.in)",
            "file_name": "JNU_MA_Economics_Sem2_2024.pdf",
            "file_size": 620000,
            "downloads": 4380,
        },
        {
            "title": "CLAT UG Law Entrance Question Paper (2025)",
            "slug": "clat-ug-question-paper-2025",
            "exam": "clat",
            "cats": ["undergraduate-entrance"],
            "subjs": ["Law & Legal Studies", "English", "Reasoning & Aptitude"],
            "langs": ["English"],
            "year": 2025,
            "stage": "UG Entrance",
            "class_level": "UG Entrance",
            "semester": None,
            "paper_type": "Question Paper",
            "state": None,
            "univ": None,
            "source_url": "https://consortiumofnlus.ac.in/",
            "source_type": "Official Portal",
            "attribution": "Consortium of National Law Universities",
            "file_name": "CLAT_UG_2025_Question_Paper.pdf",
            "file_size": 1150000,
            "downloads": 8410,
        },
        {
            "title": "IBPS PO Mains Quantitative & Reasoning Question Paper (2024)",
            "slug": "ibps-po-mains-2024",
            "exam": "banking-po",
            "cats": ["competitive-examinations"],
            "subjs": ["Quantitative Aptitude", "Reasoning & Aptitude", "English", "Economics"],
            "langs": ["English", "Hindi"],
            "year": 2024,
            "stage": "Mains",
            "class_level": "Graduate",
            "semester": None,
            "paper_type": "Question Paper",
            "state": None,
            "univ": None,
            "source_url": "https://www.ibps.in/",
            "source_type": "Official Portal",
            "attribution": "Institute of Banking Personnel Selection (ibps.in)",
            "file_name": "IBPS_PO_Mains_2024.pdf",
            "file_size": 1375000,
            "downloads": 11200,
        },
    ]

    inserted_paper_ids: list[str] = []
    for item in papers_seed:
        pid = str(uuid.uuid4())
        inserted_paper_ids.append(pid)
        conn.execute(
            """
            INSERT INTO papers (
                id, title, slug, description, exam_id, year, stage, class_level, semester,
                paper_type, state_id, university_id, source_url, source_type, source_attribution,
                redistribution_allowed, verification_status, publication_status, download_count,
                view_count, uploaded_by, published_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 'verified', 'published', ?, ?, ?, datetime('now'))
            """,
            (
                pid,
                item["title"],
                item["slug"],
                f"Verified official resource link and exam metadata for {item['title']}. Direct link points to {item['attribution']}.",
                exam_ids[item["exam"]],
                item["year"],
                item["stage"],
                item["class_level"],
                item["semester"],
                item["paper_type"],
                state_ids[item["state"]] if item["state"] else None,
                univ_ids[item["univ"]] if item["univ"] else None,
                item["source_url"],
                item["source_type"],
                item["attribution"],
                item["downloads"],
                item["downloads"] * 2,
                super_admin_id,
            ),
        )
        conn.execute(
            """
            INSERT INTO paper_files (
                id, paper_id, storage_key, external_url, file_name, file_size,
                mime_type, checksum, language_id, is_primary
            ) VALUES (?, ?, NULL, ?, ?, ?, 'application/pdf', NULL, ?, 1)
            """,
            (
                str(uuid.uuid4()),
                pid,
                item["source_url"],
                item["file_name"],
                item["file_size"],
                lang_ids[item["langs"][0]],
            ),
        )
        for cslug in item["cats"]:
            conn.execute(
                "INSERT INTO paper_categories (paper_id, category_id) VALUES (?, ?)",
                (pid, cat_ids[cslug]),
            )
        for sname in item["subjs"]:
            conn.execute(
                "INSERT INTO paper_subjects (paper_id, subject_id) VALUES (?, ?)",
                (pid, subj_ids[sname]),
            )
        for lname in item["langs"]:
            conn.execute(
                "INSERT INTO paper_languages (paper_id, language_id) VALUES (?, ?)",
                (pid, lang_ids[lname]),
            )

    # Seed 1 draft and 1 pending-verification paper for admin workflow visibility
    draft_id = str(uuid.uuid4())
    conn.execute(
        """
        INSERT INTO papers (
            id, title, slug, description, exam_id, year, stage, class_level,
            paper_type, source_url, source_type, source_attribution,
            verification_status, publication_status, uploaded_by
        ) VALUES (?, ?, ?, ?, ?, 2023, 'Prelims', 'Graduate', 'Question Paper',
                  'https://upsc.gov.in/', 'Official Portal', 'UPSC Official Archive',
                  'pending', 'draft', ?)
        """,
        (
            draft_id,
            "UPSC Civil Services Prelims General Studies Paper I (2023)",
            "upsc-prelims-general-studies-paper-1-2023",
            "Draft record awaiting final admin verification before publishing.",
            exam_ids["upsc-civil-services"],
            admin_id,
        ),
    )
    conn.execute(
        "INSERT INTO paper_categories (paper_id, category_id) VALUES (?, ?)",
        (draft_id, cat_ids["competitive-examinations"]),
    )
    conn.execute(
        "INSERT INTO paper_subjects (paper_id, subject_id) VALUES (?, ?)",
        (draft_id, subj_ids["General Studies"]),
    )
    conn.execute(
        "INSERT INTO paper_languages (paper_id, language_id) VALUES (?, ?)",
        (draft_id, lang_ids["English"]),
    )

    # Sample student bookmark & download logs
    conn.execute(
        "INSERT INTO bookmarks (id, user_id, paper_id) VALUES (?, ?, ?)",
        (str(uuid.uuid4()), student_id, inserted_paper_ids[0]),
    )
    conn.execute(
        "INSERT INTO bookmarks (id, user_id, paper_id) VALUES (?, ?, ?)",
        (str(uuid.uuid4()), student_id, inserted_paper_ids[7]),
    )
    for idx, pid in enumerate(inserted_paper_ids[:6]):
        conn.execute(
            """
            INSERT INTO download_logs (id, paper_id, user_id, action_type, created_at)
            VALUES (?, ?, ?, 'download', datetime('now', ?))
            """,
            (str(uuid.uuid4()), pid, student_id if idx < 3 else None, f"-{idx} days"),
        )

    # Sample community submission & report
    conn.execute(
        """
        INSERT INTO submissions (
            id, user_id, submitter_name, submitter_email, title, exam_name,
            category_name, subject_name, year, language_name, source_url, notes, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending')
        """,
        (
            str(uuid.uuid4()),
            student_id,
            "Aarav Sharma",
            "student@questionbankindia.in",
            "CBSE Class 12 Chemistry Board Question Paper (2024)",
            "CBSE Class 12",
            "School Board Examinations",
            "Chemistry",
            2024,
            "English",
            "https://cbseacademic.nic.in/web_material/SQP/ClassXII_2023_24/Chemistry-SQP.pdf",
            "Official CBSE Academic repository PDF link.",
        ),
    )
    conn.execute(
        """
        INSERT INTO reports (
            id, paper_id, user_id, reporter_name, reporter_email, reason, details, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, 'open')
        """,
        (
            str(uuid.uuid4()),
            inserted_paper_ids[3],
            student_id,
            "Aarav Sharma",
            "student@questionbankindia.in",
            "Wrong Year/Subject",
            "Verify whether the linked CBSE Physics paper is the 2024-25 SQP or March 2025 Set 1.",
        ),
    )

    # Platform settings
    default_settings = [
        ("site_name", "Question Bank India", "Public brand name shown across headers and SEO tags."),
        ("site_tagline", "One Platform. Every Exam. Every Question Paper.", "Primary brand tagline."),
        ("contact_email", "support@questionbankindia.in", "Support and copyright takedown email."),
        ("allow_student_submissions", "true", "Allow registered students to submit official paper links/PDFs."),
        ("max_upload_mb", "25", "Maximum PDF upload size in megabytes."),
    ]
    for k, v, d in default_settings:
        conn.execute(
            "INSERT INTO platform_settings (key, value, description) VALUES (?, ?, ?)",
            (k, v, d),
        )

    rebuild_all_fts(conn)
