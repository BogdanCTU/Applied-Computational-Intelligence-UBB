"""Minimal local web GUI for the restored local LLM KROMA ontology matching pipeline."""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import shutil
import subprocess
import sys
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import urlparse

from ..adapters.ollama.metadata import (
    DEFAULT_MAX_PARAMETERS,
    DEFAULT_OLLAMA_ENDPOINT,
    ModelParameterLimitError,
    OllamaConnectionError,
    check_ollama_health,
    fetch_ollama_model_metadata,
    list_verified_local_models,
    verify_model_parameter_limit,
)
from ..application.config import DatasetConfig, EmbeddingConfig, ExperimentConfig, LLMConfig
from ..application.local_pipeline import LocalKromaPipeline


def format_decision_label(row: Dict[str, Any]) -> str:
    """Return an unambiguous human-readable decision label for one prediction row."""
    status = str(row.get("status") or "").strip().lower()
    if status == "accepted":
        return "MATCH"
    if status == "rejected":
        return "NO MATCH"
    if status == "uncertain":
        return "UNCERTAIN — REQUIRES REVIEW"
    if status == "pruned_by_candidate_filter":
        return "PRUNED (NOT EVALUATED)"
    return "MATCH" if int(row.get("pred_relation") or 0) == 1 else "UNCERTAIN — REQUIRES REVIEW"


_HTML_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Local LLM Ontology Matching (Restored KROMA) — Live Demo</title>
  <style>
    * { box-sizing: border-box; }
    body {
      margin: 24px auto;
      max-width: 1180px;
      padding: 0 20px 48px 20px;
      background: #ffffff;
      color: #000000;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif;
      font-size: 14px;
      line-height: 1.5;
    }
    h1 { font-size: 20px; margin: 0 0 4px 0; border-bottom: 1px solid #000000; padding-bottom: 8px; }
    h2 { font-size: 15px; margin: 0 0 12px 0; }
    .subtitle { margin: 4px 0 18px 0; font-size: 13px; }
    .panel { border: 1px solid #000000; padding: 16px 18px; margin-bottom: 16px; background: #ffffff; }
    .row { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 12px; }
    .row:last-child { margin-bottom: 0; }
    label { min-width: 215px; font-weight: 600; flex-shrink: 0; }
    select, input[type="number"], input[type="text"] {
      padding: 6px 10px;
      border: 1px solid #000000;
      background: #ffffff;
      color: #000000;
      font-size: 13px;
      min-width: 340px;
    }
    input[type="number"] { min-width: 110px; }
    input[type="checkbox"] { transform: scale(1.1); margin-right: 4px; }
    button {
      background: #ffffff;
      color: #000000;
      border: 2px solid #000000;
      padding: 6px 14px;
      font-size: 13px;
      font-weight: 600;
      cursor: pointer;
    }
    button:hover:not(:disabled), button.active { background: #000000; color: #ffffff; }
    button:disabled { border-color: #888888; color: #888888; cursor: not-allowed; }
    .mono { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; }
    .badge { border: 1px solid #000000; padding: 3px 8px; font-weight: 600; background: #ffffff; }
    .error-box { border: 1px solid #000000; padding: 8px 10px; margin-top: 8px; font-weight: 600; }
    table { width: 100%; border-collapse: collapse; margin-top: 10px; font-size: 12.5px; }
    #pairs-table { table-layout: fixed; }
    th, td {
      border: 1px solid #000000;
      padding: 7px 9px;
      text-align: left;
      vertical-align: top;
      overflow-wrap: anywhere;
      word-break: break-word;
    }
    th { font-weight: 700; }
    .filter-bar { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin: 12px 0 6px 0; }
    .filter-btn { padding: 4px 10px; font-size: 12px; border-width: 1px; }
    .reason-text { white-space: pre-wrap; line-height: 1.45; }
    .reason-details summary { cursor: pointer; font-weight: 600; line-height: 1.45; }
    .reason-full { margin-top: 6px; padding-top: 6px; border-top: 1px solid #000000; white-space: pre-wrap; line-height: 1.45; }
    .hidden { display: none; }
  </style>
</head>
<body>
  <h1>Local LLM Ontology Matching (Restored KROMA) — Live Interface</h1>
  <p class="subtitle">Python 3.13 + Local Ollama (&le; 4,000,000,000 parameters strictly enforced) | Original KROMA Methodology (&tau; = 8.5, 5-shot independent demos, no top-K pruning)</p>

  <div class="panel">
    <h2>A. Local Ollama Model Configuration</h2>
    <div class="row">
      <label>Ollama Status:</label>
      <span id="ollama-status" class="mono">Checking...</span>
      <button type="button" id="refresh-btn" style="padding:3px 10px;">Refresh</button>
    </div>
    <div class="row">
      <label for="model-select">Local LLM:</label>
      <select id="model-select"></select>
    </div>
    <div class="row">
      <label>Verified Parameter Count:</label>
      <span id="model-params" class="mono">—</span>
    </div>
    <div id="model-warning" class="error-box hidden"></div>
  </div>

  <div class="panel">
    <h2>B. Ontology Benchmark Selection</h2>
    <div class="row">
      <label for="dataset-select">Benchmark Dataset:</label>
      <select id="dataset-select"></select>
    </div>
    <div class="row">
      <label>Source &rarr; Target Ontologies:</label>
      <span id="dataset-ontologies" class="mono">—</span>
    </div>
    <div class="row">
      <label>Dataset Summary:</label>
      <span id="dataset-info" class="mono">—</span>
    </div>
  </div>

  <div class="panel">
    <h2>C. Matching Configuration (Restored KROMA Defaults)</h2>
    <div class="row">
      <label for="enable-retrieval">Knowledge Retrieval:</label>
      <input type="checkbox" id="enable-retrieval" checked>
      <span>Restore KROMA query_engine retrieval (dictionaries, ontology maps, cached SPARQL/ConceptNet) + RAG top-3 neighbors</span>
    </div>
    <div class="row">
      <label for="enable-refinement">Ontology Refinement:</label>
      <input type="checkbox" id="enable-refinement" checked>
      <span>Run offline &amp; online bisimilarity refinement (deferring rank inversions to expert review)</span>
    </div>
    <div class="row">
      <label for="confidence-threshold">Confidence Threshold (0–10):</label>
      <input type="number" id="confidence-threshold" min="0" max="10" step="0.5" value="8.5">
      <span id="threshold-active-badge" class="mono badge">Active threshold: &tau; = 8.5</span>
    </div>
    <div class="row">
      <label>Protocol &amp; Calibration:</label>
      <span id="calibration-note" class="mono" style="flex:1; min-width:300px;">—</span>
    </div>
  </div>

  <div class="panel">
    <h2>D. Execution &amp; Progress</h2>
    <div class="row">
      <button type="button" id="run-btn">Run Matching</button>
      <span id="run-status" class="mono">Idle</span>
    </div>
    <div id="run-error" class="error-box hidden"></div>
  </div>

  <div class="panel" id="results-panel">
    <h2>E. Matching Results &amp; Evaluation</h2>
    <div id="results-empty" class="mono">No matching run completed yet.</div>
    <div id="results-content" class="hidden">
      <div class="row">
        <button type="button" id="export-btn">Export CSV</button>
        <button type="button" id="open-dir-btn">Open Output Folder</button>
      </div>
      <table>
        <tbody>
          <tr>
            <th>Experiment ID</th><td id="res-id" class="mono"></td>
            <th>Execution Time</th><td id="res-time"></td>
          </tr>
          <tr>
            <th>Threshold (&tau;) &amp; Protocol</th><td id="res-threshold" class="mono"></td>
            <th>Candidate Recall@K</th><td id="res-candrec"></td>
          </tr>
          <tr>
            <th>Retrieval &amp; Few-Shot Demos</th><td id="res-retrieval" colspan="3" class="mono"></td>
          </tr>
          <tr>
            <th>Refinement &amp; Expert Reviews</th><td id="res-refinement" colspan="3" class="mono"></td>
          </tr>
          <tr>
            <th>Pair Pipeline Counts</th><td id="res-pipeline" colspan="3" class="mono"></td>
          </tr>
          <tr>
            <th>LLM Decision Breakdown</th><td id="res-decisions" colspan="3" class="mono"></td>
          </tr>
          <tr>
            <th>Precision / Recall / F1</th><td id="res-prf"></td>
            <th>Average Precision (AP)</th><td id="res-ap"></td>
          </tr>
          <tr>
            <th>Predictions &amp; Alignment Artifacts</th><td colspan="3" id="res-path" class="mono"></td>
          </tr>
        </tbody>
      </table>
      <h2 style="margin-top:16px;">Pair Predictions &amp; Explanations</h2>
      <div class="filter-bar" id="pairs-filter-bar"></div>
      <table id="pairs-table">
        <colgroup>
          <col style="width:14%;">
          <col style="width:14%;">
          <col style="width:19%;">
          <col style="width:7%;">
          <col style="width:12%;">
          <col style="width:34%;">
        </colgroup>
        <thead>
          <tr><th>Source</th><th>Target</th><th>Decision</th><th>Conf.</th><th>Status</th><th>Reason</th></tr>
        </thead>
        <tbody id="pairs-tbody"></tbody>
      </table>
    </div>
  </div>

<script>
let stateData = { models: [], datasets: [] };
let pollTimer = null;
let latestRows = [];
let activeFilter = 'evaluated';

function setError(elId, msg) {
  const el = document.getElementById(elId);
  if (msg) {
    el.textContent = msg;
    el.classList.remove('hidden');
  } else {
    el.textContent = '';
    el.classList.add('hidden');
  }
}

function formatDecision(r) {
  const st = String(r.status || '').toLowerCase();
  if (st === 'accepted') return 'MATCH';
  if (st === 'rejected') return 'NO MATCH';
  if (st === 'uncertain') return 'UNCERTAIN — REQUIRES REVIEW';
  if (st === 'pruned_by_candidate_filter') return 'PRUNED (NOT EVALUATED)';
  return r.pred_relation === 1 ? 'MATCH' : 'UNCERTAIN — REQUIRES REVIEW';
}

function updateThresholdDisplay() {
  const raw = document.getElementById('confidence-threshold').value;
  const val = Number.isFinite(parseFloat(raw)) ? parseFloat(raw) : 8.5;
  const isPrimary = Math.abs(val - 8.5) < 1e-9;
  document.getElementById('threshold-active-badge').textContent =
    isPrimary ? `Active threshold: \u03c4 = ${val} (primary KROMA)` : `Active threshold: \u03c4 = ${val} (non-primary diagnostic)`;
  updateDatasetCalibrationText();
}

function updateDatasetCalibrationText() {
  const sel = document.getElementById('dataset-select');
  const d = (stateData.datasets || []).find(x => x.name === sel.value);
  if (!d) return;
  const th = document.getElementById('confidence-threshold').value || '8.5';
  const isPrimary = Math.abs(parseFloat(th) - 8.5) < 1e-9;
  const modeNote = isPrimary ? 'primary restored KROMA' : 'NON-PRIMARY diagnostic threshold';
  document.getElementById('calibration-note').textContent =
    `fixed_reference — 0 calibration pairs; fixed threshold \u03c4=${th} (${modeNote}) across all ${d.pair_count} benchmark pairs with 5-shot independent demos and no top-k pruning.`;
}

function updateModelInfo() {
  const sel = document.getElementById('model-select');
  const m = (stateData.models || []).find(x => x.name === sel.value);
  const runBtn = document.getElementById('run-btn');
  if (!m) {
    document.getElementById('model-params').textContent = 'No Ollama models found';
    setError('model-warning', stateData.ollama_healthy ? 'Install an eligible <=4B model (e.g., qwen2.5:3b).' : 'Ollama is not running at http://localhost:11434.');
    runBtn.disabled = true;
    return;
  }
  const cnt = m.parameter_count ? m.parameter_count.toLocaleString() : 'unknown';
  document.getElementById('model-params').textContent = `${cnt} (${m.parameter_size_label}) — ${m.eligible_under_4b ? 'Eligible (<= 4B)' : 'Rejected (' + (m.is_embedding_only ? 'embedding-only' : '> 4B limit') + ')'}`;
  if (!m.eligible_under_4b) {
    setError('model-warning', `Blocked by strict 4B parameter limit: ${m.eligibility_note}`);
    runBtn.disabled = true;
  } else if (!stateData.ollama_healthy) {
    setError('model-warning', 'Ollama server is unavailable.');
    runBtn.disabled = true;
  } else {
    setError('model-warning', '');
    runBtn.disabled = !!(stateData.job && stateData.job.running);
  }
}

function updateDatasetInfo() {
  const sel = document.getElementById('dataset-select');
  const d = (stateData.datasets || []).find(x => x.name === sel.value);
  if (!d) {
    document.getElementById('dataset-ontologies').textContent = 'None';
    document.getElementById('dataset-info').textContent = 'No datasets found.';
    return;
  }
  document.getElementById('dataset-ontologies').textContent = `${d.source_label}  -->  ${d.target_label}`;
  document.getElementById('dataset-info').textContent = `${d.oaei_track} | ${d.pair_count} benchmark pairs | ${d.summary}`;
  const thInput = document.getElementById('confidence-threshold');
  thInput.value = '8.5';
  updateThresholdDisplay();
}

async function loadState() {
  const resp = await fetch('/api/state');
  stateData = await resp.json();
  const stEl = document.getElementById('ollama-status');
  stEl.textContent = stateData.ollama_healthy ? `Connected (${stateData.endpoint})` : `Unavailable (${stateData.endpoint}) — ${stateData.ollama_error || 'connection failed'}`;

  const mSel = document.getElementById('model-select');
  const prevM = mSel.value;
  mSel.innerHTML = '';
  for (const m of (stateData.models || [])) {
    const opt = document.createElement('option');
    opt.value = m.name;
    const tag = m.eligible_under_4b ? `<=4B eligible` : (m.is_embedding_only ? 'embedding-only' : 'REJECTED >4B');
    opt.textContent = `${m.name} (${m.parameter_size_label}, ${tag})`;
    mSel.appendChild(opt);
  }
  if (prevM && [...mSel.options].some(o => o.value === prevM)) {
    mSel.value = prevM;
  } else {
    const firstOk = (stateData.models || []).find(m => m.eligible_under_4b);
    if (firstOk) mSel.value = firstOk.name;
  }

  const dSel = document.getElementById('dataset-select');
  const prevD = dSel.value;
  dSel.innerHTML = '';
  for (const d of (stateData.datasets || [])) {
    const opt = document.createElement('option');
    opt.value = d.name;
    opt.textContent = `${d.name} (${d.pair_count} pairs)`;
    dSel.appendChild(opt);
  }
  if (prevD && [...dSel.options].some(o => o.value === prevD)) {
    dSel.value = prevD;
  }
  updateModelInfo();
  updateDatasetInfo();
  renderJobStatus(stateData.job);
}

function renderJobStatus(job) {
  if (!job) return;
  const msg = job.total > 0 ? `${job.stage} (${job.current}/${job.total})` : job.stage;
  document.getElementById('run-status').textContent = job.running ? `Running: ${msg}` : (job.status || 'Idle');
  setError('run-error', job.error || '');
  updateModelInfo();
  if (job.result) {
    renderResult(job.result, job.sample_rows || []);
  }
}

function buildReasonCell(td, reason) {
  const fullText = String(reason || '').trim();
  if (!fullText) {
    td.textContent = '—';
    return;
  }
  if (fullText.length <= 140) {
    const div = document.createElement('div');
    div.className = 'reason-text';
    div.textContent = fullText;
    td.appendChild(div);
    return;
  }
  const details = document.createElement('details');
  details.className = 'reason-details';
  const summary = document.createElement('summary');
  summary.textContent = `${fullText.slice(0, 110)}... (expand full explanation)`;
  const fullDiv = document.createElement('div');
  fullDiv.className = 'reason-full';
  fullDiv.textContent = fullText;
  details.appendChild(summary);
  details.appendChild(fullDiv);
  td.appendChild(details);
}

function renderFilteredRows() {
  const counts = {
    evaluated: latestRows.filter(r => r.status !== 'pruned_by_candidate_filter').length,
    accepted: latestRows.filter(r => r.status === 'accepted').length,
    uncertain: latestRows.filter(r => r.status === 'uncertain').length,
    rejected: latestRows.filter(r => r.status === 'rejected').length,
    pruned: latestRows.filter(r => r.status === 'pruned_by_candidate_filter').length,
    all: latestRows.length,
  };
  const filterDefs = [
    ['evaluated', `Evaluated (${counts.evaluated})`],
    ['accepted', `Accepted / MATCH (${counts.accepted})`],
    ['uncertain', `Uncertain (${counts.uncertain})`],
    ['rejected', `Rejected / NO MATCH (${counts.rejected})`],
    ['pruned', `Candidate-Pruned (${counts.pruned})`],
    ['all', `All (${counts.all})`],
  ];
  const bar = document.getElementById('pairs-filter-bar');
  bar.innerHTML = '';
  for (const [key, label] of filterDefs) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = `filter-btn${activeFilter === key ? ' active' : ''}`;
    btn.textContent = label;
    btn.onclick = () => { activeFilter = key; renderFilteredRows(); };
    bar.appendChild(btn);
  }

  const visible = latestRows.filter(r => {
    if (activeFilter === 'evaluated') return r.status !== 'pruned_by_candidate_filter';
    if (activeFilter === 'accepted') return r.status === 'accepted';
    if (activeFilter === 'uncertain') return r.status === 'uncertain';
    if (activeFilter === 'rejected') return r.status === 'rejected';
    if (activeFilter === 'pruned') return r.status === 'pruned_by_candidate_filter';
    return true;
  });

  const tbody = document.getElementById('pairs-tbody');
  tbody.innerHTML = '';
  for (const r of visible) {
    const tr = document.createElement('tr');
    const fixedCells = [
      r.source_label || r.source,
      r.target_label || r.target,
      formatDecision(r),
      r.confidence === null || r.confidence === undefined ? 'N/A' : String(r.confidence),
      r.status || '',
    ];
    for (const c of fixedCells) {
      const td = document.createElement('td');
      td.textContent = c;
      tr.appendChild(td);
    }
    const reasonTd = document.createElement('td');
    buildReasonCell(reasonTd, r.reason);
    tr.appendChild(reasonTd);
    tbody.appendChild(tr);
  }
}

function renderResult(res, rows) {
  document.getElementById('results-empty').classList.add('hidden');
  document.getElementById('results-content').classList.remove('hidden');
  document.getElementById('res-id').textContent = res.experiment_id;
  document.getElementById('res-time').textContent = `${Number(res.total_execution_time_s || 0).toFixed(2)} s`;
  document.getElementById('res-threshold').textContent = `\u03c4 = ${res.confidence_threshold} (${res.calibration_protocol || 'fixed_reference'})`;

  const cs = res.candidate_stage || {};
  const cr = cs.candidate_generation_recall !== undefined ? Number(cs.candidate_generation_recall).toFixed(3) : '—';
  const cov = cs.candidate_positives_covered !== undefined ? `${cs.candidate_positives_covered}/${cs.total_ground_truth_positives} positives, top_k=${cs.top_k}` : '';
  document.getElementById('res-candrec').textContent = cov ? `${cr} (${cov})` : cr;

  const rc = res.retrieval_completeness || {};
  const da = res.demo_audit || {};
  document.getElementById('res-retrieval').textContent =
    `Retrieval coverage: ${rc.coverage_status || 'unknown'} (available: ${(rc.available_sources || []).join(', ') || 'none'}; unavailable: ${(rc.unavailable_sources || []).join(', ') || 'none'}) | Few-shot demos: ${da.actual_count || 0} (${res.demo_provenance || 'none'})`;

  const rf = res.refinement_summary || {};
  const inv = rf.invocations || {};
  document.getElementById('res-refinement').textContent =
    `Enabled: ${rf.enabled} | Offline passes: ${inv.offline || 0} | Online updates: ${inv.online || 0} | Affected pairs: ${rf.affected_pairs || 0} | Deferred conflicts: ${rf.deferred_conflicts || 0}`;

  const calN = (res.split_manifest && res.split_manifest.calibration_count) || 0;
  const evalN = Number(res.evaluated_pair_count || 0);
  const prunedN = Number(res.pruned_pair_count || 0);
  const testN = evalN + prunedN;
  document.getElementById('res-pipeline').textContent =
    `Calibration split: ${calN} | Test split: ${testN} | LLM Evaluated: ${evalN} (${res.llm_calls || 0} calls) | Candidate-Pruned: ${prunedN}`;

  document.getElementById('res-decisions').textContent =
    `Accepted (MATCH): ${res.accepted_matches || 0} | Rejected (NO MATCH): ${res.rejected_matches || 0} | Uncertain (REQUIRES REVIEW): ${res.uncertain_matches || 0} | Invalid: ${res.invalid_responses || 0}`;

  const rawF1 = res.raw_f1 !== undefined ? Number(res.raw_f1).toFixed(3) : '—';
  document.getElementById('res-prf').textContent = `P=${Number(res.precision).toFixed(3)}, R=${Number(res.recall).toFixed(3)}, F1=${Number(res.f1).toFixed(3)} (Raw F1=${rawF1})`;
  document.getElementById('res-ap').textContent = Number(res.average_precision || 0).toFixed(3);
  document.getElementById('res-path').textContent = res.artifacts ? `${res.artifacts.predictions} | ${res.artifacts.final_alignment || ''}` : '';
  document.getElementById('export-btn').onclick = () => {
    window.location.href = `/api/export/${encodeURIComponent(res.experiment_id)}.csv`;
  };

  latestRows = rows || [];
  renderFilteredRows();
}

async function pollStatus() {
  try {
    const resp = await fetch('/api/status');
    const job = await resp.json();
    renderJobStatus(job);
    if (!job.running && pollTimer) {
      clearInterval(pollTimer);
      pollTimer = null;
    }
  } catch (e) {
    setError('run-error', 'Lost connection to local GUI server.');
    if (pollTimer) { clearInterval(pollTimer); pollTimer = null; }
  }
}

document.getElementById('model-select').addEventListener('change', updateModelInfo);
document.getElementById('dataset-select').addEventListener('change', updateDatasetInfo);
document.getElementById('confidence-threshold').addEventListener('input', updateThresholdDisplay);
document.getElementById('confidence-threshold').addEventListener('change', updateThresholdDisplay);
document.getElementById('refresh-btn').addEventListener('click', loadState);
document.getElementById('open-dir-btn').addEventListener('click', async () => {
  await fetch('/api/open-output', { method: 'POST' });
});
document.getElementById('run-btn').addEventListener('click', async () => {
  setError('run-error', '');
  activeFilter = 'evaluated';
  const payload = {
    model: document.getElementById('model-select').value,
    dataset: document.getElementById('dataset-select').value,
    enable_knowledge_retrieval: document.getElementById('enable-retrieval').checked,
    enable_refinement: document.getElementById('enable-refinement').checked,
    confidence_threshold: parseFloat(document.getElementById('confidence-threshold').value || '8.5'),
  };
  const resp = await fetch('/api/run', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  const data = await resp.json();
  if (!resp.ok) {
    setError('run-error', data.error || 'Failed to start matching.');
    return;
  }
  renderJobStatus(data);
  if (pollTimer) clearInterval(pollTimer);
  pollTimer = setInterval(pollStatus, 1000);
});

loadState();
</script>
</body>
</html>
"""


def _scan_dataset_root(droot: Path, dict_base: Path) -> List[Dict[str, Any]]:
    if not droot.exists():
        return []
    found: List[Dict[str, Any]] = []
    for entry in sorted(droot.iterdir(), key=lambda p: p.name):
        if not entry.is_dir() or entry.name == "raw":
            continue
        manifest_path = entry / "dataset_manifest.json"
        if manifest_path.exists():
            m = json.loads(manifest_path.read_text(encoding="utf-8"))
            full = m.get("full_ontology_stats", {})
            scoped = m.get("scoped_export_stats", {})
            bench = m.get("benchmark_pairs_stats", {})
            src_dict = dict_base / entry.name / "source_dict.jsonl"
            tgt_dict = dict_base / entry.name / "target_dict.jsonl"
            bench_csv = entry / "benchmark_pairs_1000.csv"
            if not bench_csv.exists():
                bench_csv = entry / "benchmark_pairs.csv"
            demo_csv = entry / "demonstration_pool.csv"
            ref_csv = entry / "reference_alignments.csv"
            found.append(
                {
                    "name": entry.name,
                    "oaei_track": m.get("oaei_track", entry.name),
                    "source_label": f"source ({scoped.get('source_classes_exported', full.get('source_classes', 0))} classes)",
                    "target_label": f"target ({scoped.get('target_classes_exported', full.get('target_classes', 0))} classes)",
                    "pair_count": bench.get("total_pairs", 0),
                    "summary": f"{bench.get('positives', 0)} positives / {bench.get('negatives', 0)} negatives ({m.get('scoping_mode', 'full_ontology')})",
                    "dataset_type": "generic",
                    "alignment_csv": str(bench_csv),
                    "reference_alignments_csv": str(ref_csv) if ref_csv.exists() else None,
                    "demonstrations_csv": str(demo_csv) if demo_csv.exists() else None,
                    "source_ontology_csv": str(entry / "source_ontology.csv"),
                    "target_ontology_csv": str(entry / "target_ontology.csv"),
                    "dictionaries": {"src": str(src_dict), "tgt": str(tgt_dict)},
                    "query_options": ["src", "tgt", "ontology"],
                }
            )
            continue

        small_csv = entry / "small.csv"
        if small_csv.exists():
            with small_csv.open("r", encoding="utf-8") as h:
                rows = list(csv.DictReader(h))
            pos = sum(1 for r in rows if str(r.get("Relation", "")).strip() == "1")
            neg = len(rows) - pos
            found.append(
                {
                    "name": entry.name,
                    "oaei_track": "Diagnostic Biomedical Mini (Smoke Fixture)",
                    "source_label": "source_ontology.csv (21 biomedical classes)",
                    "target_label": "target_ontology.csv (21 biomedical classes)",
                    "pair_count": len(rows),
                    "summary": f"{pos} positives / {neg} negatives (smoke fixture)",
                    "dataset_type": "bio-mini",
                    "alignment_csv": str(small_csv),
                    "reference_alignments_csv": None,
                    "demonstrations_csv": None,
                    "source_ontology_csv": str(entry / "source_ontology.csv"),
                    "target_ontology_csv": str(entry / "target_ontology.csv"),
                    "dictionaries": {
                        "bio_src": str(dict_base / "bio_src_dict.jsonl"),
                        "bio_tgt": str(dict_base / "bio_tgt_dict.jsonl"),
                    },
                    "query_options": ["bio_src", "bio_tgt", "ontology"],
                }
            )
    return found


def discover_datasets(
    dataset_root: str | Path = "2_Dataset/OAEI_KROMA",
    dict_root: str | Path = "2_Dataset/dictionaries_kroma",
) -> List[Dict[str, Any]]:
    """Inspect restored KROMA OAEI datasets (and mini smoke fixture) without running inference."""
    droot = Path(dataset_root)
    dict_base = Path(dict_root)
    found = _scan_dataset_root(droot, dict_base)
    names = {d["name"] for d in found}

    # Include deterministic_bio_mini smoke fixture if not already inside dataset_root
    if "deterministic_bio_mini" not in names:
        mini_items = _scan_dataset_root(Path("2_Dataset/OAEI"), Path("2_Dataset/dictionaries"))
        for item in mini_items:
            if item["name"] == "deterministic_bio_mini":
                found.append(item)
                break
    return found


class GuiController:
    """Thread-safe controller delegating matching execution to LocalKromaPipeline."""

    def __init__(
        self,
        *,
        endpoint: str = DEFAULT_OLLAMA_ENDPOINT,
        max_parameters: int = DEFAULT_MAX_PARAMETERS,
        dataset_root: str | Path = "2_Dataset/OAEI_KROMA",
        dict_root: str | Path = "2_Dataset/dictionaries_kroma",
        temporal_root: str | Path = "3_Temporal/kroma_restored/gui_demo",
        build_root: str | Path = "4_Build/kroma_restored/gui_demo",
        cache_dir: str | Path = "3_Temporal/kroma_restored/cache/embeddings",
        pipeline_factory: Optional[Callable[..., Any]] = None,
    ) -> None:
        self.endpoint = endpoint
        self.max_parameters = max_parameters
        self.dataset_root = Path(dataset_root)
        self.dict_root = Path(dict_root)
        self.temporal_root = Path(temporal_root)
        self.build_root = Path(build_root)
        self.cache_dir = str(cache_dir)
        self._pipeline_factory = pipeline_factory or LocalKromaPipeline
        self._lock = threading.Lock()
        self._job: Dict[str, Any] = {
            "running": False,
            "status": "Idle",
            "stage": "idle",
            "current": 0,
            "total": 0,
            "error": "",
            "result": None,
            "sample_rows": [],
        }

    def get_state(self) -> Dict[str, Any]:
        healthy = check_ollama_health(self.endpoint, timeout=3)
        models: List[Dict[str, Any]] = []
        ollama_error = ""
        if healthy:
            try:
                models = list_verified_local_models(
                    endpoint=self.endpoint, max_parameters=self.max_parameters, timeout=10
                )
            except Exception as exc:
                ollama_error = str(exc)
        else:
            ollama_error = f"Could not reach Ollama at {self.endpoint}. Run `ollama serve`."

        return {
            "ollama_healthy": healthy,
            "ollama_error": ollama_error,
            "endpoint": self.endpoint,
            "max_parameters": self.max_parameters,
            "models": models,
            "datasets": discover_datasets(self.dataset_root, self.dict_root),
            "job": self.get_status(),
        }

    def get_status(self) -> Dict[str, Any]:
        with self._lock:
            return dict(self._job)

    def start_run(self, payload: Dict[str, Any]) -> tuple[int, Dict[str, Any]]:
        model_name = str(payload.get("model") or "").strip()
        dataset_name = str(payload.get("dataset") or "").strip()
        enable_ret = bool(payload.get("enable_knowledge_retrieval", True))
        enable_ref = bool(payload.get("enable_refinement", True))
        try:
            threshold = float(payload.get("confidence_threshold", 8.5))
        except (TypeError, ValueError):
            return HTTPStatus.BAD_REQUEST, {"error": "Confidence threshold must be numeric (0-10)."}
        if not (0.0 <= threshold <= 10.0):
            return HTTPStatus.BAD_REQUEST, {"error": "Confidence threshold must lie between 0 and 10."}

        if not check_ollama_health(self.endpoint, timeout=3):
            return HTTPStatus.SERVICE_UNAVAILABLE, {
                "error": f"Ollama server is unavailable at {self.endpoint}. Start Ollama and click Refresh."
            }
        if not model_name:
            return HTTPStatus.BAD_REQUEST, {"error": "Please select a local Ollama model."}
        try:
            meta = fetch_ollama_model_metadata(model_name, endpoint=self.endpoint, timeout=10)
            if "embed" in model_name.lower() and "completion" not in meta.capabilities:
                return HTTPStatus.BAD_REQUEST, {"error": f"Model '{model_name}' is embedding-only."}
            verify_model_parameter_limit(meta, max_parameters=self.max_parameters, require_known=True)
        except (OllamaConnectionError, ModelParameterLimitError, ValueError) as exc:
            return HTTPStatus.BAD_REQUEST, {"error": str(exc)}

        datasets = {d["name"]: d for d in discover_datasets(self.dataset_root, self.dict_root)}
        ds_info = datasets.get(dataset_name)
        if not ds_info or not Path(ds_info["alignment_csv"]).exists():
            return HTTPStatus.BAD_REQUEST, {"error": f"Dataset '{dataset_name}' is missing or unavailable."}

        is_mini = dataset_name == "deterministic_bio_mini"
        is_primary_threshold = abs(threshold - 8.5) <= 1e-9
        has_demo_pool = bool(ds_info.get("demonstrations_csv"))

        cfg = ExperimentConfig(
            mode="KROMA_restored_gui" if is_primary_threshold else "diagnostic_gui_custom_threshold",
            reproduction_classification=(
                "kroma_restored_local_llm" if is_primary_threshold else "diagnostic_custom_threshold"
            ),
            enable_knowledge_retrieval=enable_ret,
            enable_refinement=enable_ref,
            enable_external_retrieval=True,
            prompt_variant="kroma_original",
            schema_mode="xml_tags",
            confidence_threshold=threshold,
            allow_non_primary_threshold=(not is_primary_threshold),
            calibration_protocol="fixed_reference",
            train_ratio=0.0 if (has_demo_pool or is_mini) else 0.0,
            calibration_ratio=0.0,
            test_ratio=1.0,
            n_shot_demo=5 if has_demo_pool else (0 if is_mini else 5),
            demonstrations_csv=ds_info.get("demonstrations_csv"),
            temporal_root=str(self.temporal_root),
            build_root=str(self.build_root),
            dataset=DatasetConfig(
                name=ds_info["name"],
                dataset_type=ds_info["dataset_type"],
                benchmark_protocol="kroma_original",
                alignment_csv=ds_info["alignment_csv"],
                reference_alignments_csv=ds_info.get("reference_alignments_csv"),
                source_ontology_csv=ds_info["source_ontology_csv"],
                target_ontology_csv=ds_info["target_ontology_csv"],
                dictionaries=ds_info["dictionaries"],
                query_options=ds_info["query_options"],
                sample_sz=1000,
                top_k=5 if is_mini else 25,
                filter_candidates_by_topk=False,
            ),
            llm=LLMConfig(
                provider="ollama",
                endpoint=self.endpoint,
                model=model_name,
                temperature=0.3,
                max_output_tokens=1024 if "deepseek" in model_name.lower() else 512,
                format_json=False,
                think="deepseek" in model_name.lower(),
                max_parameters=self.max_parameters,
            ),
            embeddings=EmbeddingConfig(
                provider="huggingface",
                model="allenai/scibert_scivocab_uncased",
                cache_dir=self.cache_dir,
                struct_cache_dir="3_Temporal/kroma_restored/cache/node2vec",
                text_input_mode="upstream_label",
                node2vec_dimensions=128,
                node2vec_walk_length=30,
                node2vec_num_walks=200,
                node2vec_workers=1,
            ),
        )

        with self._lock:
            if self._job["running"]:
                return HTTPStatus.CONFLICT, {"error": "A matching run is already in progress."}
            self._job = {
                "running": True,
                "status": f"Running {dataset_name} with {model_name}...",
                "stage": "starting",
                "current": 0,
                "total": 0,
                "error": "",
                "result": None,
                "sample_rows": [],
            }

        def _on_progress(stage: str, current: int, total: int) -> None:
            with self._lock:
                self._job["stage"] = stage
                self._job["current"] = current
                self._job["total"] = total

        def _worker() -> None:
            try:
                pipeline = self._pipeline_factory(cfg, progress_callback=_on_progress)
                result = pipeline.execute()
                pred_path = Path(result["artifacts"]["predictions"])
                rows: List[Dict[str, Any]] = []
                if pred_path.exists():
                    all_rows = [json.loads(l) for l in pred_path.read_text(encoding="utf-8").splitlines() if l.strip()]
                    accepted = [r for r in all_rows if r.get("status") == "accepted"]
                    uncertain = [r for r in all_rows if r.get("status") == "uncertain"]
                    rejected = [r for r in all_rows if r.get("status") == "rejected"]
                    pruned = [r for r in all_rows if r.get("status") == "pruned_by_candidate_filter"]
                    rows = (accepted + uncertain + rejected + pruned)[:250]
                with self._lock:
                    self._job.update(
                        running=False,
                        status="Completed",
                        stage="completed",
                        result=result,
                        sample_rows=rows,
                    )
            except Exception as exc:
                with self._lock:
                    self._job.update(running=False, status="Failed", stage="failed", error=str(exc))

        threading.Thread(target=_worker, daemon=True).start()
        return HTTPStatus.ACCEPTED, self.get_status()

    def export_predictions_csv(self, exp_id: str) -> Optional[str]:
        safe_id = Path(exp_id).name
        pred_path = self.build_root / "predictions" / f"{safe_id}.jsonl"
        if not pred_path.exists():
            return None
        buf = io.StringIO()
        cols = ["source", "source_label", "target", "target_label", "pred_relation", "confidence", "status", "decision", "similarity", "reason"]
        writer = csv.DictWriter(buf, fieldnames=cols)
        writer.writeheader()
        for line in pred_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            row_out = {k: r.get(k, "") for k in cols}
            row_out["decision"] = format_decision_label(r)
            writer.writerow(row_out)
        return buf.getvalue()


def create_gui_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    controller: Optional[GuiController] = None,
) -> tuple[ThreadingHTTPServer, GuiController]:
    """Create the local HTTP GUI server without starting its blocking loop."""
    ctrl = controller or GuiController()

    class _Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _send_json(self, status: int, body: Any) -> None:
            raw = json.dumps(body).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            if parsed.path == "/":
                raw = _HTML_PAGE.encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
            if parsed.path == "/api/state":
                self._send_json(HTTPStatus.OK, ctrl.get_state())
                return
            if parsed.path == "/api/status":
                self._send_json(HTTPStatus.OK, ctrl.get_status())
                return
            if parsed.path.startswith("/api/export/") and parsed.path.endswith(".csv"):
                exp_id = parsed.path[len("/api/export/") : -len(".csv")]
                csv_text = ctrl.export_predictions_csv(exp_id)
                if csv_text is None:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Predictions not found for '{exp_id}'."})
                    return
                raw = csv_text.encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/csv; charset=utf-8")
                self.send_header("Content-Disposition", f'attachment; filename="{Path(exp_id).name}.csv"')
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            if parsed.path == "/api/run":
                length = int(self.headers.get("Content-Length") or "0")
                raw = self.rfile.read(length) if length > 0 else b"{}"
                try:
                    payload = json.loads(raw.decode("utf-8"))
                except Exception:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid JSON body."})
                    return
                code, resp_body = ctrl.start_run(payload)
                self._send_json(int(code), resp_body)
                return
            if parsed.path == "/api/open-output":
                out_dir = (ctrl.build_root / "predictions").resolve()
                out_dir.mkdir(parents=True, exist_ok=True)
                if sys.platform == "darwin":
                    subprocess.Popen(["open", str(out_dir)])
                elif sys.platform == "win32":
                    os.startfile(str(out_dir))
                elif shutil.which("xdg-open"):
                    subprocess.Popen(["xdg-open", str(out_dir)])
                self._send_json(HTTPStatus.OK, {"opened": str(out_dir)})
                return
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})

    server = ThreadingHTTPServer((host, port), _Handler)
    return server, ctrl


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Launch the minimal local LLM ontology matching GUI.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args(argv)

    server, _ = create_gui_server(host=args.host, port=args.port)
    actual_port = server.server_address[1]
    url = f"http://{args.host}:{actual_port}/"
    print(f"Local Ontology Matching GUI listening at {url} (Ctrl+C to stop)")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping Local Ontology Matching GUI.")
    finally:
        server.server_close()
    return 0
