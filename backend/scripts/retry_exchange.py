"""Retry pending transactional notices. Invitation retries rotate tokens in the manager UI."""

from app.api.exchange import deliver
from app.db.database import SessionLocal
from app.db.models import ExchangeMail

if __name__ == "__main__":
    with SessionLocal() as db:
        ids = [
            row.id
            for row in db.query(ExchangeMail.id)
            .filter(ExchangeMail.sent.is_(False), ExchangeMail.attempts < 5)
            .order_by(ExchangeMail.id)
            .limit(100)
        ]
    for mid in ids:
        deliver(mid)
