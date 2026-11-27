-- WSR Key Activities: in_progress (default) or to_do per track.
ALTER TABLE projects
    ADD COLUMN IF NOT EXISTS key_activities_status_source VARCHAR(20) NOT NULL DEFAULT 'in_progress';