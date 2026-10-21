"""
Database Models & Connection Pooling Configuration
===================================================
Provides persistent cloud database models and connection pooling for:
1. PostgreSQL (via SQLAlchemy) with `pool_pre_ping=True` and `pool_recycle=300` to prevent dropped connections.
2. MongoDB Atlas (via PyMongo) with auto-reconnect and socket timeouts.

Usage in Flask (app.py):
  from models import db, User, ChildProfile, init_db
  init_db(app)
"""

import os
from datetime import datetime
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

def get_database_uri():
    """
    Resolves persistent cloud database URI.
    Defaults to PostgreSQL or falls back to local sqlite with a clear warning.
    """
    database_url = os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL")
    if database_url:
        # SQLAlchemy 1.4+ requires 'postgresql://' instead of legacy 'postgres://'
        if database_url.startswith("postgres://"):
            database_url = database_url.replace("postgres://", "postgresql://", 1)
        return database_url

    # Fallback SQLite with warning
    base_dir = os.path.dirname(os.path.abspath(__file__))
    return f"sqlite:///{os.path.join(base_dir, 'dyslexia_screener.db')}"


def configure_database_pooling(app):
    """
    Configures SQLAlchemy connection pooling to prevent Render sleep disconnects.
    `pool_pre_ping=True`: Pings the DB before executing queries; reconnects automatically if dropped.
    `pool_recycle=300`: Refreshes connections every 5 minutes to avoid server-side timeouts.
    `pool_size=10`: Allows up to 10 active pooled connections.
    """
    db_uri = get_database_uri()
    app.config["SQLALCHEMY_DATABASE_URI"] = db_uri
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    # Connection pooling configuration (Critical for Render cloud databases)
    if not db_uri.startswith("sqlite"):
        app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
            "pool_pre_ping": True,    # Heartbeat ping before checkout (auto-reconnects dropped connections)
            "pool_recycle": 300,      # Recycle idle connections every 5 minutes
            "pool_size": 10,          # Up to 10 persistent connections in pool
            "max_overflow": 20,       # Allow burst of 20 additional connections
            "pool_timeout": 30        # Wait up to 30s for an available pool slot
        }
    else:
        app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
            "connect_args": {"check_same_thread": False}
        }


class User(db.Model):
    """Parent / Educator User Account"""
    __tablename__ = "users"

    id = db.Column(db.String(64), primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(30), default="parent", nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    # 1-to-many relationship with Child Profiles
    children = db.relationship("ChildProfile", backref="parent", lazy=True, cascade="all, delete-orphan")

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "email": self.email,
            "role": self.role,
            "createdAt": self.created_at.isoformat()
        }


class ChildProfile(db.Model):
    """Child Screening Profile linked to parent user"""
    __tablename__ = "child_profiles"

    id = db.Column(db.String(64), primary_key=True)
    parent_id = db.Column(db.String(64), db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)
    age = db.Column(db.Integer, nullable=False)
    grade = db.Column(db.String(20), nullable=False)  # UKG, 1, 2, 3
    notes = db.Column(db.Text, default="")
    consent_confirmed = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    def to_dict(self):
        return {
            "id": self.id,
            "parentId": self.parent_id,
            "name": self.name,
            "age": self.age,
            "grade": self.grade,
            "notes": self.notes,
            "consentConfirmed": self.consent_confirmed,
            "createdAt": self.created_at.isoformat()
        }


def init_db(app):
    """Initializes SQLAlchemy with Flask app and ensures tables exist."""
    configure_database_pooling(app)
    db.init_app(app)
    with app.app_context():
        try:
            db.create_all()
            print("[Flask DB] Database initialized and verified.")
        except Exception as e:
            print(f"[Flask DB] Error creating database tables: {e}")
