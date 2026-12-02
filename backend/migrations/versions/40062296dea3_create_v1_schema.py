"""Create the Twitch Spam Detector V1 schema.

Revision ID: 40062296dea3
Revises:
Create Date: 2026-12-02
"""

from collections.abc import Sequence

from alembic import op

revision: str = "40062296dea3"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
    CREATE TABLE accounts (
        id uuid PRIMARY KEY,
        twitch_user_id varchar(128) NOT NULL UNIQUE,
        login varchar(100) NOT NULL,
        display_name varchar(100) NOT NULL,
        access_token_enc bytea,
        refresh_token_enc bytea,
        token_expires_at timestamptz,
        scopes jsonb NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(scopes)='array'),
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now()
    )
    """)
    op.execute("""
    CREATE TABLE channels (
        id uuid PRIMARY KEY,
        twitch_channel_id varchar(128) NOT NULL UNIQUE,
        login varchar(100) NOT NULL,
        display_name varchar(100) NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now()
    )
    """)
    op.execute("""
    CREATE TABLE channel_settings (
        account_id uuid REFERENCES accounts(id),
        channel_id uuid REFERENCES channels(id),
        moderation_context text NOT NULL DEFAULT '' CHECK (char_length(moderation_context)<=2000),
        contextual_terms jsonb NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(contextual_terms)='array'),
        allowed_domains jsonb NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(allowed_domains)='array'),
        allowed_urls jsonb NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(allowed_urls)='array'),
        updated_at timestamptz NOT NULL DEFAULT now(),
        PRIMARY KEY(account_id, channel_id)
    )
    """)
    op.execute("""
    CREATE TABLE monitoring_sessions (
        id uuid PRIMARY KEY,
        account_id uuid NOT NULL,
        channel_id uuid NOT NULL,
        source varchar(16) NOT NULL CHECK (source IN ('TWITCH','SIMULATED')),
        mode varchar(16) NOT NULL DEFAULT 'OBSERVATION' CHECK (mode IN ('OBSERVATION','ACTIVE')),
        mode_epoch integer NOT NULL DEFAULT 1 CHECK (mode_epoch>=1),
        status varchar(16) NOT NULL CHECK (status IN ('RUNNING','STOPPED','FAILED')),
        connection_status varchar(16) NOT NULL CHECK (connection_status IN ('CONNECTING','CONNECTED','RECONNECTING','DISCONNECTED')),
        started_at timestamptz NOT NULL DEFAULT now(),
        ended_at timestamptz,
        stop_reason varchar(100),
        messages_received bigint NOT NULL DEFAULT 0 CHECK(messages_received>=0),
        duplicate_messages bigint NOT NULL DEFAULT 0 CHECK(duplicate_messages>=0),
        messages_analyzed bigint NOT NULL DEFAULT 0 CHECK(messages_analyzed>=0),
        processing_errors bigint NOT NULL DEFAULT 0 CHECK(processing_errors>=0),
        dropped_messages bigint NOT NULL DEFAULT 0 CHECK(dropped_messages>=0),
        ml_skipped_messages bigint NOT NULL DEFAULT 0 CHECK(ml_skipped_messages>=0),
        FOREIGN KEY(account_id,channel_id) REFERENCES channel_settings(account_id,channel_id),
        UNIQUE(id,account_id,channel_id,source),
        CHECK(source='TWITCH' OR mode='OBSERVATION'),
        CHECK((status='RUNNING' AND ended_at IS NULL) OR (status<>'RUNNING' AND ended_at IS NOT NULL))
    )
    """)
    op.execute(
        "CREATE UNIQUE INDEX one_running_per_account ON monitoring_sessions(account_id) WHERE status='RUNNING'"
    )
    op.execute(
        "CREATE UNIQUE INDEX one_active_per_channel ON monitoring_sessions(channel_id) WHERE status='RUNNING' AND mode='ACTIVE'"
    )
    op.execute(
        "CREATE INDEX sessions_account_started ON monitoring_sessions(account_id,started_at DESC)"
    )
    op.execute("""
    CREATE TABLE rules (
        id smallint PRIMARY KEY CHECK(id>0),
        code varchar(50) NOT NULL UNIQUE,
        name varchar(100) NOT NULL,
        description text NOT NULL,
        timeout_seconds integer NOT NULL CHECK(timeout_seconds BETWEEN 1 AND 1209600),
        enabled boolean NOT NULL DEFAULT true
    )
    """)
    op.execute("""
    INSERT INTO rules(id,code,name,description,timeout_seconds) VALUES
    (1,'UNAUTHORIZED_LINK','Enlaces no autorizados','Publicación de enlaces fuera de la allowlist',900),
    (2,'TOXICITY','Toxicidad','Agresión verbal dirigida',10800),
    (3,'SELF_PROMOTION','Publicidad de canales','Promoción no solicitada de otro canal',1800),
    (4,'MESSAGE_REPETITION','Repetición','Cuarto mensaje idéntico dentro de 60 segundos',300)
    """)
    op.execute("""
    CREATE TABLE moderation_cases (
        id uuid PRIMARY KEY,
        session_id uuid NOT NULL,
        account_id uuid NOT NULL,
        channel_id uuid NOT NULL,
        source varchar(16) NOT NULL CHECK(source IN ('TWITCH','SIMULATED')),
        message_id varchar(128) NOT NULL,
        twitch_user_id varchar(128) NOT NULL,
        username_snapshot varchar(100) NOT NULL,
        message_content text NOT NULL CHECK(char_length(message_content)<=4000),
        context_snapshot jsonb NOT NULL DEFAULT '{}' CHECK(jsonb_typeof(context_snapshot)='object'),
        mode_at_detection varchar(16) NOT NULL CHECK(mode_at_detection IN ('OBSERVATION','ACTIVE')),
        mode_epoch integer NOT NULL CHECK(mode_epoch>=1),
        status varchar(20) NOT NULL CHECK(status IN ('PENDING_REVIEW','CONFIRMED','DISMISSED')),
        received_at timestamptz NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        FOREIGN KEY(session_id,account_id,channel_id,source)
            REFERENCES monitoring_sessions(id,account_id,channel_id,source),
        UNIQUE(account_id,channel_id,source,message_id),
        CHECK(source='TWITCH' OR mode_at_detection='OBSERVATION')
    )
    """)
    op.execute(
        "CREATE INDEX cases_account_channel_date ON moderation_cases(account_id,channel_id,source,received_at DESC)"
    )
    op.execute(
        "CREATE INDEX cases_user_date ON moderation_cases(account_id,channel_id,source,twitch_user_id,received_at DESC)"
    )
    op.execute(
        "CREATE INDEX cases_session_status ON moderation_cases(session_id,status)"
    )
    op.execute(
        "CREATE INDEX cases_login ON moderation_cases(account_id,channel_id,source,lower(username_snapshot))"
    )
    op.execute("""
    CREATE TABLE violations (
        id uuid PRIMARY KEY,
        case_id uuid NOT NULL REFERENCES moderation_cases(id) ON DELETE CASCADE,
        rule_id smallint NOT NULL REFERENCES rules(id),
        status varchar(20) NOT NULL CHECK(status IN ('PENDING_REVIEW','CONFIRMED','DISMISSED')),
        timeout_seconds integer NOT NULL CHECK(timeout_seconds BETWEEN 1 AND 1209600),
        detection_method varchar(20) NOT NULL CHECK(detection_method IN ('DETERMINISTIC','MACHINE_LEARNING')),
        confidence_score double precision CHECK(confidence_score BETWEEN 0 AND 1),
        evidence jsonb NOT NULL DEFAULT '{}' CHECK(jsonb_typeof(evidence)='object'),
        model_version varchar(255),
        reviewed_by uuid REFERENCES accounts(id),
        reviewed_at timestamptz,
        review_reason varchar(500),
        created_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE(case_id,rule_id),
        CHECK((reviewed_by IS NULL AND reviewed_at IS NULL AND review_reason IS NULL) OR
              (reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL AND review_reason IS NOT NULL AND status<>'PENDING_REVIEW'))
    )
    """)
    op.execute("CREATE INDEX violations_rule_status ON violations(rule_id,status)")
    op.execute("""
    CREATE TABLE sanctions (
        id uuid PRIMARY KEY,
        case_id uuid NOT NULL UNIQUE REFERENCES moderation_cases(id) ON DELETE CASCADE,
        type varchar(16) NOT NULL DEFAULT 'TIMEOUT' CHECK(type='TIMEOUT'),
        execution_mode varchar(16) NOT NULL CHECK(execution_mode IN ('OBSERVATION','ACTIVE')),
        duration_seconds integer NOT NULL CHECK(duration_seconds BETWEEN 1 AND 1209600),
        status varchar(16) NOT NULL CHECK(status IN ('SIMULATED','PENDING','APPLIED','FAILED','UNKNOWN','EXPIRED','REVOKED','CANCELLED')),
        reason varchar(500) NOT NULL,
        previous_violations_count integer NOT NULL DEFAULT 0 CHECK(previous_violations_count>=0),
        created_at timestamptz NOT NULL DEFAULT now(),
        dispatched_at timestamptz,
        executed_at timestamptz,
        expires_at timestamptz,
        revoked_at timestamptz,
        error_code varchar(100),
        CHECK((status='SIMULATED' AND execution_mode='OBSERVATION' AND dispatched_at IS NULL AND executed_at IS NULL AND expires_at IS NULL AND revoked_at IS NULL) OR
              (status<>'SIMULATED' AND execution_mode='ACTIVE')),
        CHECK(status NOT IN ('APPLIED','EXPIRED','REVOKED') OR (executed_at IS NOT NULL AND expires_at IS NOT NULL)),
        CHECK(status<>'REVOKED' OR revoked_at IS NOT NULL)
    )
    """)
    op.execute("CREATE INDEX sanctions_status_expiry ON sanctions(status,expires_at)")
    op.execute("""
    CREATE TABLE retention_exclusions (
        account_id uuid NOT NULL,
        channel_id uuid NOT NULL,
        subject_key char(64) NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        PRIMARY KEY(account_id,channel_id,subject_key),
        FOREIGN KEY(account_id,channel_id) REFERENCES channel_settings(account_id,channel_id)
    )
    """)
    op.execute("CREATE INDEX retention_subject ON retention_exclusions(subject_key)")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS retention_exclusions")
    op.execute("DROP TABLE IF EXISTS sanctions")
    op.execute("DROP TABLE IF EXISTS violations")
    op.execute("DROP TABLE IF EXISTS moderation_cases")
    op.execute("DROP TABLE IF EXISTS rules")
    op.execute("DROP TABLE IF EXISTS monitoring_sessions")
    op.execute("DROP TABLE IF EXISTS channel_settings")
    op.execute("DROP TABLE IF EXISTS channels")
    op.execute("DROP TABLE IF EXISTS accounts")
