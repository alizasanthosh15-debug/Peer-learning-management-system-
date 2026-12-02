-- PeerLearn application tables
-- Run this entire file in DB Browser's Execute SQL tab.
-- PRAGMA foreign_keys = ON;  -- Enforces foreign keys in clients that support it.

-- Category: the independent category name, not repeated in every skill row.
-- PRIMARY KEY: id; UNIQUE + NOT NULL: name.
CREATE TABLE IF NOT EXISTS peerlearn_category (
    id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE
);

-- Skill: category_id uses a FOREIGN KEY with RESTRICT so categories with skills cannot be deleted.
CREATE TABLE IF NOT EXISTS peerlearn_skill (
    id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    category_id INTEGER NOT NULL,
    FOREIGN KEY (category_id) REFERENCES peerlearn_category(id) ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_peerlearn_skill_category ON peerlearn_skill(category_id);

-- SkillOffer: junction table between users and skills, with offer details.
-- UNIQUE (teacher_id, skill_id) prevents duplicate offers; level/duration have meaningful CHECK constraints.
CREATE TABLE IF NOT EXISTS peerlearn_skilloffer (
    id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
    teacher_id INTEGER NOT NULL,
    skill_id INTEGER NOT NULL,
    level TEXT NOT NULL DEFAULT 'beginner'
        CHECK (level IN ('beginner', 'intermediate', 'advanced', 'all')),
    duration_minutes INTEGER NOT NULL DEFAULT 60
        CHECK (duration_minutes IN (30, 45, 60, 90)),
    description TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (teacher_id, skill_id),
    FOREIGN KEY (teacher_id) REFERENCES auth_user(id) ON DELETE CASCADE,
    FOREIGN KEY (skill_id) REFERENCES peerlearn_skill(id) ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_peerlearn_skilloffer_teacher ON peerlearn_skilloffer(teacher_id);
CREATE INDEX IF NOT EXISTS idx_peerlearn_skilloffer_skill ON peerlearn_skilloffer(skill_id);

-- SessionRequest: links a learner to an offer.
-- mode/status have CHECK constraints; learner and offer use CASCADE/RESTRICT foreign keys.
CREATE TABLE IF NOT EXISTS peerlearn_sessionrequest (
    id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
    learner_id INTEGER NOT NULL,
    offer_id INTEGER NOT NULL,
    session_date TEXT NOT NULL,
    session_time TEXT NOT NULL,
    mode TEXT NOT NULL DEFAULT 'online'
        CHECK (mode IN ('online', 'in_person')),
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'accepted', 'declined', 'completed', 'cancelled')),
    message TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (learner_id) REFERENCES auth_user(id) ON DELETE CASCADE,
    FOREIGN KEY (offer_id) REFERENCES peerlearn_skilloffer(id) ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_peerlearn_sessionrequest_learner ON peerlearn_sessionrequest(learner_id);
CREATE INDEX IF NOT EXISTS idx_peerlearn_sessionrequest_offer ON peerlearn_sessionrequest(offer_id);

-- SessionMessage: append-only conversation entries for a session request.
CREATE TABLE IF NOT EXISTS peerlearn_sessionmessage (
    id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
    session_request_id INTEGER NOT NULL,
    sender_id INTEGER NOT NULL,
    message TEXT NOT NULL CHECK (length(trim(message)) > 0),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (session_request_id) REFERENCES peerlearn_sessionrequest(id) ON DELETE CASCADE,
    FOREIGN KEY (sender_id) REFERENCES auth_user(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_smsg_req_time
    ON peerlearn_sessionmessage(session_request_id, created_at);
CREATE INDEX IF NOT EXISTS idx_smsg_sender
    ON peerlearn_sessionmessage(sender_id);

-- Review: at most one review per completed session request.
-- UNIQUE and CASCADE enforce the one-to-zero-or-one relationship.
CREATE TABLE IF NOT EXISTS peerlearn_review (
    id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
    session_request_id INTEGER NOT NULL UNIQUE,
    rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    comment TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (session_request_id) REFERENCES peerlearn_sessionrequest(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_peerlearn_review_session ON peerlearn_review(session_request_id);

-- UserFile: owner and optional session link; file size/type use CHECK constraints.
CREATE TABLE IF NOT EXISTS peerlearn_userfile (
    id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
    owner_id INTEGER NOT NULL,
    session_request_id INTEGER NULL,
    file TEXT NOT NULL,
    original_name TEXT NOT NULL,
    file_type TEXT NOT NULL
        CHECK (file_type IN ('PDF', 'DOCX', 'XLSX', 'CSV', 'JPG', 'JPEG', 'PNG')),
    file_size INTEGER NOT NULL CHECK (file_size > 0 AND file_size <= 5242880),
    uploaded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (owner_id) REFERENCES auth_user(id) ON DELETE CASCADE,
    FOREIGN KEY (session_request_id) REFERENCES peerlearn_sessionrequest(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_peerlearn_userfile_owner ON peerlearn_userfile(owner_id);
CREATE INDEX IF NOT EXISTS idx_peerlearn_userfile_session ON peerlearn_userfile(session_request_id);
