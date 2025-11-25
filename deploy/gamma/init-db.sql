-- FPL Optimizer - Gamma Database Initialization
-- This script runs on first PostgreSQL container startup

-- Create extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Squads table (stores optimization results)
CREATE TABLE IF NOT EXISTS squads (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    team_id INTEGER NOT NULL,
    gameweek INTEGER NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    config JSONB NOT NULL,
    result JSONB NOT NULL,
    status VARCHAR(50) DEFAULT 'completed',
    UNIQUE(team_id, gameweek)
);

-- Players cache table
CREATE TABLE IF NOT EXISTS players (
    id INTEGER PRIMARY KEY,
    web_name VARCHAR(100) NOT NULL,
    first_name VARCHAR(100),
    second_name VARCHAR(100),
    team_id INTEGER NOT NULL,
    element_type INTEGER NOT NULL,
    now_cost INTEGER NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Optimization history
CREATE TABLE IF NOT EXISTS optimization_history (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    team_id INTEGER NOT NULL,
    gameweek INTEGER NOT NULL,
    timestamp TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    config JSONB NOT NULL,
    squad JSONB NOT NULL,
    transfer_plan JSONB,
    expected_points DECIMAL(10, 2),
    actual_points INTEGER,
    status VARCHAR(50) DEFAULT 'pending'
);

-- Create indexes
CREATE INDEX IF NOT EXISTS idx_squads_team_id ON squads(team_id);
CREATE INDEX IF NOT EXISTS idx_squads_gameweek ON squads(gameweek);
CREATE INDEX IF NOT EXISTS idx_history_team_id ON optimization_history(team_id);
CREATE INDEX IF NOT EXISTS idx_history_gameweek ON optimization_history(gameweek);
CREATE INDEX IF NOT EXISTS idx_players_team ON players(team_id);

-- ML model registry table
CREATE TABLE IF NOT EXISTS ml_models (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    model_name VARCHAR(100) NOT NULL,
    model_version VARCHAR(50) NOT NULL,
    model_path VARCHAR(500) NOT NULL,
    metrics JSONB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    is_active BOOLEAN DEFAULT FALSE,
    UNIQUE(model_name, model_version)
);

-- Scheduled jobs tracking
CREATE TABLE IF NOT EXISTS scheduled_jobs (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    job_type VARCHAR(100) NOT NULL,
    status VARCHAR(50) NOT NULL DEFAULT 'pending',
    scheduled_at TIMESTAMP WITH TIME ZONE NOT NULL,
    started_at TIMESTAMP WITH TIME ZONE,
    completed_at TIMESTAMP WITH TIME ZONE,
    result JSONB,
    error TEXT
);

-- Function to update updated_at timestamp
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ language 'plpgsql';

-- Triggers
CREATE TRIGGER update_squads_updated_at
    BEFORE UPDATE ON squads
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_players_updated_at
    BEFORE UPDATE ON players
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

-- Grant permissions
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO fpl_user;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO fpl_user;

