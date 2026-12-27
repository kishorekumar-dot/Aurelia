import shutil
from pathlib import Path

backend_dir = Path(__file__).resolve().parent
src = backend_dir / "academic_review.db"
dst = backend_dir / "academic_review.db.backup"

if src.exists():
    shutil.copy2(src, dst)
    print(f"Database backed up to {dst} ({dst.stat().st_size} bytes)")
else:
    print(f"Source database {src} not found")
