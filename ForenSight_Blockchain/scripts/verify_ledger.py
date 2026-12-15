from app.database.database import SessionLocal
from app.database.init_db import init_db
from app.services.ledger_service import verify_full_ledger

if __name__ == "__main__":
    init_db()
    db = SessionLocal()
    try:
        total, is_valid, errors = verify_full_ledger(db)
        print(f"Total blocks: {total} | Valid: {is_valid} | Errors: {errors}")
    finally:
        db.close()
