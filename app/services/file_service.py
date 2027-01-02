"""Supabase file storage: upload, delete, dedup via file_hash."""

from __future__ import annotations

import hashlib
import logging
import os

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Client singleton
# ---------------------------------------------------------------------------
SUPABASE_URL: str | None = os.environ.get("SUPABASE_URL") or os.environ.get(
    "NEXT_PUBLIC_SUPABASE_URL"
)
SUPABASE_KEY: str | None = (
    os.environ.get("SUPABASE_SERVICE_KEY")
    or os.environ.get("SUPABASE_KEY")
    or os.environ.get("NEXT_PUBLIC_SUPABASE_ANON_KEY")
)
SUPABASE_HOMEWORK_BUCKET: str = os.environ.get(
    "SUPABASE_HOMEWORK_BUCKET", "homework-materials"
)

supabase_client = None

if SUPABASE_URL and SUPABASE_KEY:
    try:
        from supabase import create_client

        supabase_client = create_client(SUPABASE_URL, SUPABASE_KEY)
        # Ensure homework storage bucket exists
        try:
            buckets = supabase_client.storage.list_buckets()
            if not any(b.name == SUPABASE_HOMEWORK_BUCKET for b in buckets):
                supabase_client.storage.create_bucket(
                    SUPABASE_HOMEWORK_BUCKET, options={"public": False}
                )
        except Exception as exc:
            log.warning("[SUPABASE] Could not verify/create bucket: %s", exc)
    except Exception as exc:
        log.warning("[SUPABASE] Failed to initialise client: %s", exc)


# ---------------------------------------------------------------------------
# Public helpers
# ---------------------------------------------------------------------------

LINK_SECONDS = 24 * 60 * 60  # long enough for WhatsApp to fetch the file


def compute_file_hash(file_bytes: bytes) -> str:
    """Return SHA-256 hex digest for dedup checks."""
    return hashlib.sha256(file_bytes).hexdigest()


def upload_file(
    file_bytes: bytes,
    destination_path: str,
    *,
    bucket: str | None = None,
    content_type: str = "application/octet-stream",
) -> str | None:
    """Upload *file_bytes* to Supabase Storage.

    Returns a link that works for LINK_SECONDS, ``None`` on failure.
    """
    if supabase_client is None:
        log.error("Supabase client not configured — cannot upload.")
        return None
    bucket = bucket or SUPABASE_HOMEWORK_BUCKET
    try:
        supabase_client.storage.from_(bucket).upload(
            destination_path,
            file_bytes,
            {"content-type": content_type},
        )
        signed = supabase_client.storage.from_(bucket).create_signed_url(destination_path, LINK_SECONDS)
        return signed.get("signedURL") or signed.get("signedUrl")
    except Exception as exc:
        log.error("Supabase upload failed for %s: %s", destination_path, exc)
        return None


def delete_file(
    destination_path: str, *, bucket: str | None = None
) -> bool:
    """Delete a file from Supabase Storage. Returns ``True`` on success."""
    if supabase_client is None:
        return False
    bucket = bucket or SUPABASE_HOMEWORK_BUCKET
    try:
        supabase_client.storage.from_(bucket).remove([destination_path])
        return True
    except Exception as exc:
        log.error("Supabase delete failed for %s: %s", destination_path, exc)
        return False


def delete_student_reports(profile_ids, *, bucket: str | None = None) -> bool:
    """Delete the monthly report PDFs of these children, from every year."""
    if supabase_client is None or not profile_ids:
        return True
    store = supabase_client.storage.from_(bucket or SUPABASE_HOMEWORK_BUCKET)
    try:
        for year in store.list("monthly_reports"):
            folder = f"monthly_reports/{year['name']}"
            for profile_id in profile_ids:
                found = store.list(folder, {"search": f"{profile_id}_", "limit": 1000})
                paths = [f"{folder}/{x['name']}" for x in found if x["name"].startswith(f"{profile_id}_")]
                if paths:
                    store.remove(paths)
        return True
    except Exception as exc:
        log.error("Reports of deleted students %s are still stored: %s", profile_ids, exc)
        return False
