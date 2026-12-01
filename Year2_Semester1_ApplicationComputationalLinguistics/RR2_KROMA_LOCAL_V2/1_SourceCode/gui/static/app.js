(() => {
  const state = {
    models: [],
    datasets: [],
    currentRunId: null,
    pollTimer: null,
    lastRunData: null,
  };

  const el = (id) => document.getElementById(id);

  async function fetchJson(url, options) {
    const res = await fetch(url, options);
    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.error || `HTTP ${res.status}`);
    }
    return data;
  }

  function updateModelDetails() {
    const sel = el("model-select");
    const found = state.models.find((m) => m.name === sel.value);
    if (!found) {
      el("model-params").textContent = "-";
      return;
    }
    el("model-params").textContent = `${found.parameter_label} | ${found.architecture || "unknown"} | ${found.quantization_level || "n/a"}`;
  }

  async function loadModels() {
    el("ollama-status").textContent = "Checking...";
    try {
      const data = await fetchJson("/api/models");
      if (!data.health.ok) {
        el("ollama-status").textContent = `Unavailable (${data.health.error || data.health.url})`;
        el("model-select").innerHTML = "";
        el("model-params").textContent = "-";
        el("rejected-models-note").textContent = "";
        return;
      }
      el("ollama-status").textContent = `Connected (${data.health.url}, v${data.health.version || "?"})`;
      state.models = data.eligible || [];
      const sel = el("model-select");
      sel.innerHTML = "";
      state.models.forEach((m) => {
        const opt = document.createElement("option");
        opt.value = m.name;
        opt.textContent = `${m.name} (${m.parameter_label})`;
        if (m.name === "qwen2.5:3b") opt.selected = true;
        sel.appendChild(opt);
      });
      updateModelDetails();
      const rejected = (data.rejected || []).map((r) => `${r.name}: ${r.rejection_reason}`);
      el("rejected-models-note").textContent = rejected.length
        ? `Excluded (>4B or non-chat): ${rejected.join("; ")}`
        : "All installed models satisfy the 4B parameter limit.";
    } catch (err) {
      el("ollama-status").textContent = `Error: ${err.message}`;
    }
  }

  function updateDatasetDetails() {
    const sel = el("dataset-select");
    const ds = state.datasets.find((d) => d.key === sel.value);
    if (!ds) return;
    el("ds-source").textContent = `${ds.source_ontology} (${ds.source_concepts} concepts)`;
    el("ds-target").textContent = `${ds.target_ontology} (${ds.target_concepts} concepts)`;
    el("ds-counts").textContent = `${ds.candidate_pairs} candidate pairs | default sample_sz=${ds.sample_sz}`;
    el("ds-knowledge").textContent = (ds.knowledge_resources || []).join(", ") || "none";
  }

  async function loadDatasets() {
    const data = await fetchJson("/api/datasets");
    state.datasets = data.datasets || [];
    const sel = el("dataset-select");
    sel.innerHTML = "";
    state.datasets.forEach((ds) => {
      const opt = document.createElement("option");
      opt.value = ds.key;
      const tag = ds.is_demo ? "[Demo] " : "[OAEI] ";
      const avail = ds.available ? "" : " (unavailable)";
      opt.textContent = `${tag}${ds.key}${avail}`;
      opt.disabled = !ds.available;
      if (ds.key === "demo_small" && ds.available) opt.selected = true;
      sel.appendChild(opt);
    });
    updateDatasetDetails();
  }

  function renderResultsTable(rows) {
    const filter = el("filter-status").value;
    const tbody = el("results-tbody");
    tbody.innerHTML = "";

    const filtered = (rows || []).filter((r) => {
      if (filter === "all") return true;
      if (filter === "expert") return Boolean(r.expert_review);
      return r.decision_status === filter;
    });

    if (!filtered.length) {
      tbody.innerHTML = '<tr><td colspan="9" class="muted">No matching rows.</td></tr>';
      return;
    }

    filtered.forEach((row, idx) => {
      const tr = document.createElement("tr");
      const predTxt = row.pred_relation === 1 ? "Yes (1)" : "No (0)";
      const trueTxt = row.true_relation === 1 ? "Yes (1)" : "No (0)";
      tr.innerHTML = `
        <td>${idx + 1}</td>
        <td>${row.source_label || row.source}</td>
        <td>${row.target_label || row.target}</td>
        <td>${predTxt}</td>
        <td>${trueTxt}</td>
        <td>${row.confidence}</td>
        <td>${row.decision_status} (${row.parse_status})</td>
        <td>${row.expert_review ? "Yes" : "No"}</td>
        <td>${row.refinement_effect || "-"}</td>
      `;
      tr.style.cursor = "pointer";
      const detailTr = document.createElement("tr");
      detailTr.className = "detail-row";
      detailTr.hidden = true;
      const detailTd = document.createElement("td");
      detailTd.colSpan = 9;
      detailTd.textContent = `Source URI: ${row.source_uri}\nTarget URI: ${row.target_uri}\nSimilarity: ${row.similarity}\nModel response:\n${row.raw_response || "(empty)"}`;
      detailTr.appendChild(detailTd);
      tr.addEventListener("click", () => {
        detailTr.hidden = !detailTr.hidden;
      });
      tbody.appendChild(tr);
      tbody.appendChild(detailTr);
    });
  }

  function renderRunState(run) {
    state.lastRunData = run;
    el("run-status-badge").textContent = run.status || "idle";
    el("live-phase").textContent = run.phase || "-";
    el("live-progress").textContent = `${run.processed || 0} / ${run.total || 0}`;
    el("live-elapsed").textContent = `${Number(run.elapsed_seconds || 0).toFixed(2)} s`;
    el("live-log").textContent = (run.messages || []).slice(-25).join("\n") || "Ready.";

    if (run.errors && run.errors.length) {
      el("live-error").hidden = false;
      el("live-error").textContent = run.errors.join("\n");
    } else {
      el("live-error").hidden = true;
    }

    renderResultsTable(run.pair_results || []);

    const summary = run.summary;
    if (summary && summary.metrics) {
      const m = summary.metrics;
      const api = summary.api_metrics || {};
      el("m-precision").textContent = Number(m.precision).toFixed(4);
      el("m-recall").textContent = Number(m.recall).toFixed(4);
      el("m-f1").textContent = Number(m.f1).toFixed(4);
      el("m-counts").textContent = `${m.tp} / ${m.fp} / ${m.fn}`;
      el("m-time").textContent = `${summary.running_time} s`;
      el("m-calls").textContent = String(api.api_call_cnt || 0);
      el("m-tokens").textContent = `${api.input_token || 0} / ${api.output_token || 0}`;
      el("m-reviews").textContent = String(m.expert_review_count || 0);
      el("m-artifact").textContent = (summary.artifacts && summary.artifacts.summary) || "-";
      el("export-csv-btn").disabled = false;
      el("open-folder-btn").disabled = false;
    }

    const running = run.status === "running";
    el("run-btn").disabled = running;
    if (!running && state.pollTimer) {
      clearInterval(state.pollTimer);
      state.pollTimer = null;
    }
  }

  async function pollRun() {
    if (!state.currentRunId) return;
    try {
      const data = await fetchJson(`/api/runs/${state.currentRunId}`);
      renderRunState(data);
    } catch (err) {
      el("live-error").hidden = false;
      el("live-error").textContent = err.message;
    }
  }

  async function startRun() {
    const model = el("model-select").value;
    const dataset = el("dataset-select").value;
    if (!model) {
      alert("No eligible local Ollama model selected.");
      return;
    }
    if (!dataset) {
      alert("No dataset selected.");
      return;
    }
    el("run-btn").disabled = true;
    el("export-csv-btn").disabled = true;
    el("open-folder-btn").disabled = true;
    try {
      const data = await fetchJson("/api/runs", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          model,
          dataset,
          confidence_threshold: parseFloat(el("threshold-input").value || "8.5"),
          n_shot_demo: parseInt(el("nshot-input").value || "5", 10),
          size: el("size-select").value,
          enable_knowledge_retrieval: el("kr-checkbox").checked,
          enable_refinement: el("refinement-checkbox").checked,
        }),
      });
      state.currentRunId = data.run_id;
      renderRunState(data);
      if (state.pollTimer) clearInterval(state.pollTimer);
      state.pollTimer = setInterval(pollRun, 750);
    } catch (err) {
      el("run-btn").disabled = false;
      el("live-error").hidden = false;
      el("live-error").textContent = err.message;
    }
  }

  el("model-select").addEventListener("change", updateModelDetails);
  el("dataset-select").addEventListener("change", updateDatasetDetails);
  el("refresh-models-btn").addEventListener("click", loadModels);
  el("refresh-datasets-btn").addEventListener("click", loadDatasets);
  el("run-btn").addEventListener("click", startRun);
  el("filter-status").addEventListener("change", () => {
    renderResultsTable((state.lastRunData && state.lastRunData.pair_results) || []);
  });
  el("export-csv-btn").addEventListener("click", () => {
    if (state.currentRunId) {
      window.location.href = `/api/runs/${state.currentRunId}/export.csv`;
    }
  });
  el("open-folder-btn").addEventListener("click", async () => {
    if (state.currentRunId) {
      await fetchJson(`/api/runs/${state.currentRunId}/open-folder`, { method: "POST", body: "{}" });
    }
  });

  loadModels();
  loadDatasets();
})();
