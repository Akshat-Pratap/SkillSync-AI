-- ProveYours Database Schema
-- Step 2 Foundation for Postgres on Supabase

-- Extensions
create extension if not exists "pgcrypto";

-- 1. users: Stores authenticated user profile, password hash, and legacy blueprint
create table if not exists users (
    id uuid primary key default gen_random_uuid(),
    email text not null unique,
    password_hash text not null,
    name text not null,
    phone text not null default '',
    college text not null default '',
    job_preference text not null default '',
    blueprint text not null default '',
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

-- 2. claims: Discrete resume claims extracted for future verification pipeline
create table if not exists claims (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references users(id) on delete cascade,
    title text not null,
    claim_type text not null default 'skill', -- skill, project, experience, education
    description text not null default '',
    confidence numeric(4,3) default 1.0,
    created_at timestamptz not null default now()
);

-- 3. evidence: Artifacts, links, or verification proofs supporting candidate claims
create table if not exists evidence (
    id uuid primary key default gen_random_uuid(),
    claim_id uuid not null references claims(id) on delete cascade,
    source_type text not null, -- github, transcript, interview, manual
    source_url text not null default '',
    summary text not null default '',
    verified boolean not null default false,
    created_at timestamptz not null default now()
);

-- 4. audits: Deep verification audit runs per user across GitHub and resume claims
create table if not exists audits (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references users(id) on delete cascade,
    status text not null default 'pending', -- pending, in_progress, completed, failed
    score integer default null,
    summary text not null default '',
    metadata jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now(),
    completed_at timestamptz
);

-- 5. interview_sessions: High-level mock interview sessions per user with status and caps
create table if not exists interview_sessions (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references users(id) on delete cascade,
    role text not null default 'General SWE',
    status text not null default 'active', -- active, completed, cancelled
    turn_count integer not null default 0,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

-- 6. turns: Individual stateless conversation turns rebuilding agent chat history
create table if not exists turns (
    id uuid primary key default gen_random_uuid(),
    session_id uuid not null references interview_sessions(id) on delete cascade,
    role text not null, -- user, model
    content text not null,
    turn_order integer not null,
    created_at timestamptz not null default now()
);

-- 7. reports: Final structured evaluation reports generated from completed interview sessions
create table if not exists reports (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references users(id) on delete cascade,
    session_id uuid references interview_sessions(id) on delete set null,
    title text not null,
    overall_score integer not null,
    content jsonb not null,
    created_at timestamptz not null default now()
);

-- Indexes for fast foreign key lookups and queries
create index if not exists idx_users_email on users(email);
create index if not exists idx_claims_user_id on claims(user_id);
create index if not exists idx_evidence_claim_id on evidence(claim_id);
create index if not exists idx_audits_user_id on audits(user_id);
create index if not exists idx_interview_sessions_user_id on interview_sessions(user_id);
create index if not exists idx_interview_sessions_status on interview_sessions(user_id, status);
create index if not exists idx_turns_session_id_order on turns(session_id, turn_order asc);
create index if not exists idx_reports_user_id on reports(user_id, created_at desc);

-- Row Level Security (RLS) enabled on all tables
-- No public policies are added because only backend (service-role key) accesses database
alter table users enable row level security;
alter table claims enable row level security;
alter table evidence enable row level security;
alter table audits enable row level security;
alter table interview_sessions enable row level security;
alter table turns enable row level security;
alter table reports enable row level security;
