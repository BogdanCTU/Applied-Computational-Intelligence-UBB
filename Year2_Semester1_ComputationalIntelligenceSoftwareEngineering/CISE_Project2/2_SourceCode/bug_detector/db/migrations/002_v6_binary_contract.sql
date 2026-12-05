-- CISE Project v6.0.0 Migration: Binary prediction contract & extended Roslyn pattern payloads.
-- Preserves all existing v5.0.0 tables and rows.

ALTER TABLE feature_extractions ADD COLUMN defect_patterns_json TEXT NOT NULL DEFAULT '{}';
ALTER TABLE feature_extractions ADD COLUMN ast_patterns_json TEXT NOT NULL DEFAULT '[]';
ALTER TABLE feature_extractions ADD COLUMN deterministic_findings_json TEXT NOT NULL DEFAULT '[]';

ALTER TABLE prediction_results ADD COLUMN confidence REAL;
ALTER TABLE prediction_results ADD COLUMN decision_threshold REAL;
ALTER TABLE prediction_results ADD COLUMN deterministic_findings_json TEXT;
