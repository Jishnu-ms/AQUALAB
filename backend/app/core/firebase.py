from app.core.config import settings


def initialize_firebase():
    if settings.DEMO:
        from .demo import Store

        return Store()
    import firebase_admin
    from firebase_admin import credentials, firestore

    if not firebase_admin._apps:
        import json
        import os

        admin_json = os.environ.get("FIREBASE_ADMIN_JSON")
        credential = credentials.Certificate(
            json.loads(admin_json) if admin_json else settings.GOOGLE_APPLICATION_CREDENTIALS
        )

        if credential.project_id != settings.FIREBASE_PROJECT_ID:
            raise RuntimeError(
                "Firebase Admin credential belongs to a different project"
            )
        firebase_admin.initialize_app(
            credential,
            {
                "projectId": settings.FIREBASE_PROJECT_ID,
            },
        )

    return firestore.client()


db = initialize_firebase()


# Firestore forbids direct arrays of arrays. Keep the public route JSON unchanged.
def encode(data):
    if isinstance(data, dict):
        return {k: encode(v) for k, v in data.items()}
    if isinstance(data, list):
        return [
            {"_boat_line": encode(x)} if isinstance(x, list) else encode(x)
            for x in data
        ]
    return data


def decode(data):
    if isinstance(data, dict):
        if set(data) == {"_boat_line"}:
            return decode(data["_boat_line"])
        return {k: decode(v) for k, v in data.items()}
    if isinstance(data, list):
        return [decode(x) for x in data]
    return data
