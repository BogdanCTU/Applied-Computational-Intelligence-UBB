-- CISE Project v7.0.0 Migration: Semantic context, multi-input analysis modes,
-- class-level findings, defect categories, evidence, and source locations.
-- Preserves all existing v5.0.0 and v6.0.0 tables and rows.

ALTER TABLE feature_extractions ADD COLUMN semantic_json TEXT NOT NULL DEFAULT '{}';
ALTER TABLE feature_extractions ADD COLUMN analysis_context_json TEXT NOT NULL DEFAULT '{}';

ALTER TABLE detection_runs ADD COLUMN analysis_mode TEXT NOT NULL DEFAULT 'source_file';
ALTER TABLE detection_runs ADD COLUMN analysis_context_json TEXT NOT NULL DEFAULT '{}';
ALTER TABLE detection_runs ADD COLUMN analyzer_version TEXT NOT NULL DEFAULT 'roslyn-v7.0.0';
ALTER TABLE detection_runs ADD COLUMN class_findings_json TEXT NOT NULL DEFAULT '[]';

ALTER TABLE prediction_results ADD COLUMN defect_category TEXT;
ALTER TABLE prediction_results ADD COLUMN evidence_json TEXT;
ALTER TABLE prediction_results ADD COLUMN source_location_json TEXT;
ALTER TABLE prediction_results ADD COLUMN analysis_mode TEXT;
ALTER TABLE prediction_results ADD COLUMN analysis_context_json TEXT;
ALTER TABLE prediction_results ADD COLUMN analyzer_version TEXT;
ALTER TABLE prediction_results ADD COLUMN member_kind TEXT NOT NULL DEFAULT 'method';
