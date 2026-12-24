"""Small, source-verified historical reference seed set.

Profiles are intentionally conservative and idempotent. They are context for research,
not a substitute for jurisdiction-specific legal advice or a complete case archive.
"""
import json
from datetime import datetime, timezone


SEED_CASES = [
    {
        "title": "Mohammed Ajmal Mohammad Amir Kasab v. State of Maharashtra",
        "jurisdiction": "India; Maharashtra; Indian subcontinent",
        "case_year": 2012,
        "category": "Criminal proceedings; digital and electronic evidence",
        "procedural_status": "Supreme Court of India judgment, 29 August 2012; reported as 2012 INSC 357",
        "summary": (
            "Supreme Court of India appellate judgment concerning criminal proceedings arising from "
            "the 2008 Mumbai attacks. This profile is restricted to the court record and broad "
            "forensic-evidence lessons; it does not reproduce operational details of the attacks."
        ),
        "narrative": (
            "The Supreme Court considered the evidentiary record and appellate challenges in "
            "Mohammed Ajmal Mohammad Amir Kasab v. State of Maharashtra. The judgment discusses "
            "electronic and documentary evidence among the wider trial record. The case is useful "
            "for studying how digital records must be authenticated, connected to witnesses and "
            "provenance, and assessed within the applicable rules of evidence. This short profile "
            "does not purport to summarize every finding or the full procedural history."
        ),
        "source_refs": [
            {"label": "Supreme Court of India judgment (NIA-hosted official PDF)", "url": "https://nia.gov.in/writereaddata/Portal/LawReference/32_1_Ajmal_Kasab_-_Supreme_Court_Judgment.pdf"},
        ],
        "profile": {
            "background": "Appellate criminal proceedings concerning the 2008 Mumbai attacks. Operational details are deliberately omitted.",
            "people_roles": [
                {"name": "Mohammed Ajmal Mohammad Amir Kasab", "role": "appellant/accused; conviction considered by the Supreme Court"},
                {"name": "Fahim Ansari", "role": "co-accused; acquittal upheld"},
                {"name": "Sabauddin Ahamed", "role": "co-accused; acquittal upheld"},
            ],
            "agencies": ["Mumbai Police", "Central Bureau of Investigation", "Federal Bureau of Investigation (as referenced in the court record)"],
            "evidence_categories": ["electronic records", "CCTV records", "GPS-related records", "DNA evidence", "witness testimony", "documentary evidence"],
            "chronology": [
                {"year": 2008, "event": "Underlying criminal investigation and trial proceedings began."},
                {"date": "2012-08-29", "event": "Supreme Court of India delivered its appellate judgment (2012 INSC 357)."},
            ],
            "court_proceedings": [
                {"court": "Supreme Court of India", "date": "2012-08-29", "reference": "2012 INSC 357", "outcome": "Appellate judgment; consult the primary judgment for counts, findings and procedural detail."},
            ],
            "outcome": "The Supreme Court judgment records the conviction of Kasab and upholds the acquittals of Fahim Ansari and Sabauddin Ahamed. Consult the judgment itself for the precise legal holdings.",
            "forensic_lessons": [
                "Document the provenance and acquisition context of electronic records.",
                "Preserve original media and maintain reproducible examination notes.",
                "Corroborate technical records with admissible evidence and witness testimony.",
                "Keep allegations, evidence, judicial findings and acquittals distinct.",
            ],
            "unresolved_questions": [
                "This abbreviated profile does not catalogue every evidentiary dispute or subsequent procedural matter.",
                "The source judgment should be read directly before relying on any individual forensic proposition.",
            ],
        },
    },
    {
        "title": "Riley v. California",
        "jurisdiction": "United States; global digital-forensics reference",
        "case_year": 2014,
        "category": "Constitutional law; mobile-device digital evidence",
        "procedural_status": "United States Supreme Court decision, 25 June 2014; 573 U.S. 373",
        "summary": (
            "United States Supreme Court decision holding that, as a general rule, police must obtain "
            "a warrant before searching digital information on a mobile phone seized incident to arrest, "
            "subject to case-specific exceptions."
        ),
        "narrative": (
            "The Court considered the privacy interests implicated by the volume and breadth of "
            "personal information stored on modern mobile phones. It distinguished securing a device "
            "from searching its digital contents and explained why ordinary search-incident-to-arrest "
            "rules do not generally authorize a warrantless phone-data search. The opinion is a core "
            "comparative reference for lawful authority, scope limitation, and documentation of mobile "
            "device examinations."
        ),
        "source_refs": [
            {"label": "United States Supreme Court opinion, bound volume 573 U.S. 373", "url": "https://www.supremecourt.gov/opinions/boundvolumes/573BV.pdf#page=431"},
            {"label": "United States Supreme Court docket No. 13-132", "url": "https://www.supremecourt.gov/search.aspx?FileName=%2Fdocketfiles%2F13-132.htm"},
        ],
        "profile": {
            "background": "Consolidated with United States v. Wurie for the Supreme Court's consideration of searches of mobile-phone data incident to arrest.",
            "people_roles": [
                {"name": "David Leon Riley", "role": "petitioner"},
                {"name": "State of California", "role": "respondent"},
                {"name": "Chief Justice John G. Roberts Jr.", "role": "author of the Court's opinion"},
            ],
            "agencies": ["California law-enforcement agencies", "United States Supreme Court"],
            "evidence_categories": ["mobile-phone digital contents", "photographs", "call records", "device-stored personal information"],
            "chronology": [
                {"date": "2013-07-31", "event": "Supreme Court docketed petition No. 13-132."},
                {"date": "2014-01-17", "event": "Certiorari granted on the stated Fourth Amendment question."},
                {"date": "2014-04-29", "event": "Oral argument."},
                {"date": "2014-06-25", "event": "Judgment reversing and remanding the California decision."},
            ],
            "court_proceedings": [
                {"court": "United States Supreme Court", "date": "2014-06-25", "citation": "573 U.S. 373", "outcome": "Reversed and remanded; warrant generally required for search of digital phone contents incident to arrest."},
            ],
            "outcome": "The Court's general rule requires a warrant to search digital information on a seized phone, subject to recognized case-specific exceptions.",
            "forensic_lessons": [
                "Separate lawful seizure and preservation from authority to examine digital contents.",
                "Record legal authority, scope, examiner actions and time of access.",
                "Minimize examination to the authorized scope and preserve reproducible logs.",
                "Treat jurisdiction and case-specific exceptions as essential context.",
            ],
            "unresolved_questions": [
                "The opinion does not resolve every later question involving cloud data, compelled decryption, or other digital-search contexts.",
                "Apply current local law and subsequent precedent before relying on this comparative reference.",
            ],
        },
    },
]


def seed_historical_cases(db):
    """Insert verified seed records once; never overwrite investigator-curated records."""
    now = datetime.now(timezone.utc).isoformat()
    inserted = 0
    for item in SEED_CASES:
        exists = db.execute(
            "SELECT id FROM historical_cases WHERE title=? AND jurisdiction=?",
            (item["title"], item["jurisdiction"]),
        ).fetchone()
        if exists:
            continue
        db.execute(
            """INSERT INTO historical_cases
               (title, jurisdiction, case_year, category, procedural_status, summary, narrative,
                source_refs_json, profile_json, created_at, created_by)
               VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            (
                item["title"], item["jurisdiction"], item["case_year"], item["category"],
                item["procedural_status"], item["summary"], item["narrative"],
                json.dumps(item["source_refs"], sort_keys=True),
                json.dumps(item["profile"], sort_keys=True), now, "trace-df-curated-seed",
            ),
        )
        inserted += 1
    if inserted:
        db.commit()
    return inserted
