-- CISE Project v8.0.0 Migration: Label confidence, evidence provenance,
-- manual annotation queue, and manual academic evaluation tables.
-- Preserves all existing v5.0.0, v6.0.0, and v7.0.0 tables and rows.

ALTER TABLE dataset_samples ADD COLUMN label_confidence TEXT NOT NULL DEFAULT 'standard';
ALTER TABLE dataset_samples ADD COLUMN evidence_summary_json TEXT NOT NULL DEFAULT '{}';
ALTER TABLE dataset_samples ADD COLUMN manual_verification_status TEXT NOT NULL DEFAULT 'pending';
ALTER TABLE dataset_samples ADD COLUMN commit_message TEXT;

CREATE TABLE IF NOT EXISTS manual_annotations (
    annotation_id INTEGER PRIMARY KEY AUTOINCREMENT,
    sample_id TEXT NOT NULL REFERENCES dataset_samples(sample_id) ON DELETE CASCADE,
    dataset_version TEXT NOT NULL,
    reviewer_name TEXT NOT NULL,
    verdict TEXT NOT NULL CHECK (verdict IN ('CONFIRMED_BUG', 'CONFIRMED_CLEAN', 'REJECTED_NOISE', 'OUT_OF_SCOPE', 'PENDING')),
    notes TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    UNIQUE (sample_id, reviewer_name)
);

CREATE TABLE IF NOT EXISTS manual_evaluations (
    eval_id INTEGER PRIMARY KEY AUTOINCREMENT,
    eval_pack_id TEXT NOT NULL,
    sample_id TEXT,
    run_id TEXT,
    model_version TEXT NOT NULL,
    split_name TEXT NOT NULL,
    repository_id TEXT,
    file_path TEXT NOT NULL,
    class_name TEXT NOT NULL,
    method_name TEXT NOT NULL,
    start_line INTEGER,
    end_line INTEGER,
    source_code TEXT NOT NULL,
    predicted_label TEXT NOT NULL CHECK (predicted_label IN ('BUG', 'CLEAN')),
    bug_probability REAL,
    confidence REAL,
    decision_threshold REAL,
    provenance_json TEXT NOT NULL DEFAULT '{}',
    evidence_json TEXT NOT NULL DEFAULT '{}',
    ground_truth_label INTEGER,
    evaluator_verdict TEXT NOT NULL DEFAULT 'PENDING' CHECK (evaluator_verdict IN ('PENDING', 'CORRECT', 'INCORRECT', 'UNCLEAR')),
    evaluator_name TEXT,
    evaluator_notes TEXT,
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_manual_ann_sample ON manual_annotations(sample_id, dataset_version);
CREATE INDEX IF NOT EXISTS idx_manual_eval_pack ON manual_evaluations(eval_pack_id, predicted_label);
CREATE INDEX IF NOT EXISTS idx_manual_eval_verdict ON manual_evaluations(eval_pack_id, evaluator_verdict);
