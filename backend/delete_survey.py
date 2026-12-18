"""Optional local maintenance. Dry run unless --delete and a typed confirmation are supplied."""

from argparse import ArgumentParser
import asyncio
import json

from fastapi import HTTPException
from app.core.config import settings
from app.services import photos


def keys(sid, items):
    result = set()
    for sample in items:
        row = sample.to_dict()
        if row.get("survey_id") != sid:
            raise SystemExit("Unexpected reading. Cancelled.")
        for path in [
            row.get("image_path"),
            row.get("original_image_path"),
            *row.get("photo_versions", []),
        ]:
            if path:
                photos.validate(sid, sample.id, path)
                result.add(path)
    return sorted(result)


async def remove_objects(paths):
    if paths:
        await photos.check_bucket(force=True)
    for n in range(0, len(paths), 100):
        chunk = paths[n : n + 100]
        await photos.call(
            "DELETE",
            "object/" + settings.SUPABASE_BUCKET,
            json.dumps({"prefixes": chunk}).encode(),
            "application/json",
        )


def main():
    parser = ArgumentParser(
        description="Inspect or explicitly delete one inactive survey and its linked photographs. Stop launchers first."
    )
    parser.add_argument("survey")
    parser.add_argument("--delete", action="store_true")
    args = parser.parse_args()
    sid = args.survey
    if settings.DEMO or not photos.ID.fullmatch(sid):
        raise SystemExit("Provide a live survey ID.")
    from app.core.firebase import db

    survey = db.collection("surveys").document(sid)
    execution = db.collection("survey_execution").document(sid)

    def check():
        snap = survey.get()
        if not snap.exists:
            raise SystemExit("Survey not found.")
        if any(
            (doc.to_dict() or {}).get("status") in ("running", "paused")
            for doc in [snap, execution.get()]
        ):
            raise SystemExit("Stop the active run first.")

    check()
    rows = list(db.collection("readings").where("survey_id", "==", sid).stream())
    commands = list(
        db.collection("boat_commands").where("survey_id", "==", sid).stream()
    )
    paths = keys(sid, rows)
    print(
        settings.FIREBASE_PROJECT_ID,
        sid,
        len(rows),
        "samples,",
        len(commands),
        "commands,",
        len(paths),
        "linked photos",
    )
    if not args.delete:
        print("Preview only. No changes made.")
        return
    if input(f"Permanent removal. Type DELETE {sid} to confirm: ") != "DELETE " + sid:
        raise SystemExit("Cancelled.")
    check()
    asyncio.run(remove_objects(paths))
    refs = [item.reference for item in rows + commands] + [
        execution,
        db.collection("boat_status").document(sid),
        survey,
    ]
    for i in range(0, len(refs), 400):
        batch = db.batch()
        for ref in refs[i : i + 400]:
            batch.delete(ref)
        batch.commit()
    print("Survey and linked images removed.")


if __name__ == "__main__":
    try:
        main()
    except HTTPException as err:
        raise SystemExit(err.detail) from None
