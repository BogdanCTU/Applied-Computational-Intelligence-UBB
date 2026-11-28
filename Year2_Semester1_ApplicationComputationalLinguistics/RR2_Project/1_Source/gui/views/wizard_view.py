"""Screen 2: Run Matching View — Self-contained local <=4B ontology matching runner."""

from __future__ import annotations

from datetime import datetime
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QProgressBar,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..services.dataset_service import DatasetDescriptor
from ..services.experiment_runner_service import PIPELINE_6_STAGES
from ..state import WorkbenchState
from ..styles import SPACE_SM
from ..widgets import (
    apply_status_label,
    configure_table,
    confirm_destructive_action,
    create_button,
    create_page_header,
    make_status_item,
    show_error_dialog,
    show_warning_dialog,
)


class ReplicationWizardView(QWidget):
    """Self-contained matching runner with live <=4B local Ollama model selection and 6-stage progress."""

    def __init__(self, state: WorkbenchState, parent: QWidget | None = None):
        super().__init__(parent)
        self.state = state
        self._datasets: list[DatasetDescriptor] = []
        self._build_ui()
        self._connect_signals()
        self._populate_datasets()
        self._populate_model_selectors()
        self._sync_from_config()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)

        btn_refresh = create_button(
            "Refresh Models",
            role="secondary",
            tooltip="Scan local Ollama for installed <=4B chat and embedding models",
            accessible_name="Refresh Local Models",
        )
        btn_refresh.clicked.connect(lambda: self.state.refresh_local_models())

        header_w, _ = create_page_header(
            "Run Matching",
            "Select a dataset and local <=4B Ollama models, then run ontology matching.",
            right_widget=btn_refresh,
        )
        root.addWidget(header_w)

        # Matching Setup card
        grp_ctrl = QGroupBox("Matching Setup")
        ctrl_outer = QVBoxLayout(grp_ctrl)
        ctrl_outer.setSpacing(10)

        setup_grid = QGridLayout()
        setup_grid.setVerticalSpacing(8)
        setup_grid.setHorizontalSpacing(10)

        self.cmb_dataset = QComboBox()
        self.cmb_dataset.setMinimumHeight(34)
        self.cmb_dataset.setAccessibleName("Ontology Dataset")
        self.cmb_dataset.currentIndexChanged.connect(self._on_dataset_combo_changed)

        self.cmb_chat = QComboBox()
        self.cmb_chat.setMinimumHeight(34)
        self.cmb_chat.setAccessibleName("Local <=4B Chat Agent")
        self.cmb_chat.currentIndexChanged.connect(self._on_model_combo_changed)

        self.cmb_emb = QComboBox()
        self.cmb_emb.setMinimumHeight(34)
        self.cmb_emb.setAccessibleName("Local <=4B Embedding Model")
        self.cmb_emb.currentIndexChanged.connect(self._on_model_combo_changed)

        setup_grid.addWidget(QLabel("Dataset:"), 0, 0)
        setup_grid.addWidget(self.cmb_dataset, 0, 1)
        setup_grid.addWidget(QLabel("Chat Agent (<=4B):"), 0, 2)
        setup_grid.addWidget(self.cmb_chat, 0, 3)
        setup_grid.addWidget(QLabel("Embedding (<=4B):"), 0, 4)
        setup_grid.addWidget(self.cmb_emb, 0, 5)
        for col in (1, 3, 5):
            setup_grid.setColumnStretch(col, 1)
        ctrl_outer.addLayout(setup_grid)

        row_opts = QHBoxLayout()
        row_opts.setSpacing(SPACE_SM)
        self.txt_exp_id = QLineEdit(f"match_{datetime.now().strftime('%Y%m%d_%H%M%S')}")
        self.txt_exp_id.setMinimumHeight(34)
        self.txt_exp_id.setPlaceholderText("Unique run ID")
        self.txt_exp_id.setAccessibleName("Experiment ID")

        self.spn_sim = QDoubleSpinBox()
        self.spn_sim.setMinimumHeight(34)
        self.spn_sim.setRange(0.0, 1.0)
        self.spn_sim.setSingleStep(0.05)
        self.spn_sim.setDecimals(2)
        self.spn_sim.setAccessibleName("Similarity Threshold")
        self.spn_sim.valueChanged.connect(self._on_threshold_changed)

        self.chk_cap = QCheckBox("Limit entities:")
        self.spn_cap = QSpinBox()
        self.spn_cap.setMinimumHeight(34)
        self.spn_cap.setRange(1, 500)
        self.spn_cap.setValue(4)
        self.spn_cap.setAccessibleName("Maximum entities per side")
        self.chk_skip_ret = QCheckBox("Reuse indexed DB")

        row_opts.addWidget(QLabel("Run ID:"))
        row_opts.addWidget(self.txt_exp_id, stretch=1)
        row_opts.addWidget(QLabel("Threshold:"))
        row_opts.addWidget(self.spn_sim)
        row_opts.addWidget(self.chk_cap)
        row_opts.addWidget(self.spn_cap)
        row_opts.addWidget(self.chk_skip_ret)
        ctrl_outer.addLayout(row_opts)

        row_actions = QHBoxLayout()
        row_actions.setSpacing(SPACE_SM)
        self.btn_run_local = create_button(
            "Run Matching",
            role="primary",
            tooltip="Start the local <=4B Agent-OM ontology matching pipeline",
            accessible_name="Run Matching",
        )
        self.btn_run_local.clicked.connect(self._on_start_local)

        self.btn_cancel = create_button(
            "Cancel",
            role="destructive",
            tooltip="Stop the running experiment at the next safe checkpoint",
            accessible_name="Cancel Active Run",
        )
        self.btn_cancel.setEnabled(False)
        self.btn_cancel.clicked.connect(self._on_cancel_clicked)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setAccessibleName("Pipeline progress")

        self.lbl_status = QLabel("Ready")
        self.lbl_status.setWordWrap(False)

        row_actions.addWidget(self.btn_run_local)
        row_actions.addWidget(self.btn_cancel)
        row_actions.addWidget(self.progress, stretch=1)
        row_actions.addWidget(self.lbl_status)
        ctrl_outer.addLayout(row_actions)
        root.addWidget(grp_ctrl)

        # 6-Stage Pipeline Progress table
        grp_stages = QGroupBox("Pipeline Progress")
        lay_stages = QVBoxLayout(grp_stages)
        self.tbl_stages = QTableWidget(len(PIPELINE_6_STAGES), 3)
        self.tbl_stages.setHorizontalHeaderLabels(["Stage", "Status", "Details"])
        configure_table(self.tbl_stages, stretch_last=False)
        self.tbl_stages.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.tbl_stages.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.tbl_stages.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self._reset_stage_table()
        lay_stages.addWidget(self.tbl_stages)
        root.addWidget(grp_stages, stretch=2)

        # Live execution log
        grp_log = QGroupBox("Execution Log")
        lay_log = QVBoxLayout(grp_log)
        self.txt_log = QPlainTextEdit()
        self.txt_log.setReadOnly(True)
        self.txt_log.setMaximumBlockCount(400)
        self.txt_log.setPlaceholderText("Stage telemetry and progress logs appear here during execution.")
        lay_log.addWidget(self.txt_log)
        root.addWidget(grp_log, stretch=1)

    def _connect_signals(self) -> None:
        self.state.dataset_changed.connect(lambda _: self._sync_dataset_combo())
        self.state.config_changed.connect(lambda _: self._sync_from_config())
        self.state.models_refreshed.connect(lambda _: self._populate_model_selectors())
        r = self.state.runner_service
        r.run_started.connect(self._on_run_started)
        r.stage_updated.connect(self._on_stage_updated)
        r.log_emitted.connect(self.txt_log.appendPlainText)
        r.run_finished.connect(self._on_run_finished)
        r.run_cancelled.connect(self._on_run_cancelled)
        r.run_failed.connect(self._on_run_failed)

    def _populate_datasets(self) -> None:
        self._datasets = self.state.dataset_service.discover_datasets()
        if (
            self.state.selected_dataset is not None
            and all(d.dataset_id != self.state.selected_dataset.dataset_id for d in self._datasets)
        ):
            self._datasets.append(self.state.selected_dataset)
        self.cmb_dataset.blockSignals(True)
        self.cmb_dataset.clear()
        for d in self._datasets:
            self.cmb_dataset.addItem(f"[{d.track}] {d.pair_name}", userData=d.dataset_id)
        self.cmb_dataset.blockSignals(False)
        self._sync_dataset_combo()

    def _sync_dataset_combo(self) -> None:
        sel = self.state.selected_dataset
        if sel is None:
            return
        if all(d.dataset_id != sel.dataset_id for d in self._datasets):
            self._datasets.append(sel)
            self.cmb_dataset.blockSignals(True)
            self.cmb_dataset.addItem(f"[{sel.track}] {sel.pair_name}", userData=sel.dataset_id)
            self.cmb_dataset.blockSignals(False)
        self.cmb_dataset.blockSignals(True)
        for idx, d in enumerate(self._datasets):
            if d.dataset_id == sel.dataset_id:
                self.cmb_dataset.setCurrentIndex(idx)
                break
        self.cmb_dataset.blockSignals(False)

    def _on_dataset_combo_changed(self, idx: int) -> None:
        if 0 <= idx < len(self._datasets):
            self.state.set_dataset(self._datasets[idx])

    def _populate_model_selectors(self) -> None:
        inv = self.state.local_models_inventory or self.state.ollama_service.discover_local_4b_agents()
        chat_models = inv.get("chat_models") or []
        emb_models = inv.get("embedding_models") or []

        self.cmb_chat.blockSignals(True)
        self.cmb_chat.clear()
        if chat_models:
            for m in chat_models:
                self.cmb_chat.addItem(m.get("display_label", m["name"]), userData=m["name"])
        else:
            self.cmb_chat.addItem("(No <=4B chat model installed)", userData="")
        self.cmb_chat.blockSignals(False)

        self.cmb_emb.blockSignals(True)
        self.cmb_emb.clear()
        if emb_models:
            for m in emb_models:
                self.cmb_emb.addItem(
                    m.get("display_label", m["name"]),
                    userData={"name": m["name"], "dim": m.get("embedding_dim")},
                )
        else:
            self.cmb_emb.addItem("(No <=4B embedding model installed)", userData=None)
        self.cmb_emb.blockSignals(False)
        self._sync_from_config()

    def _sync_from_config(self) -> None:
        cfg = self.state.active_config
        self.cmb_chat.blockSignals(True)
        for idx in range(self.cmb_chat.count()):
            data = self.cmb_chat.itemData(idx)
            if data and self.state.config_service._model_matches(cfg.default_llm, str(data)):
                self.cmb_chat.setCurrentIndex(idx)
                break
        self.cmb_chat.blockSignals(False)

        self.cmb_emb.blockSignals(True)
        for idx in range(self.cmb_emb.count()):
            data = self.cmb_emb.itemData(idx)
            if isinstance(data, dict) and self.state.config_service._model_matches(
                cfg.default_embedding_model, str(data.get("name", ""))
            ):
                self.cmb_emb.setCurrentIndex(idx)
                break
        self.cmb_emb.blockSignals(False)

        self.spn_sim.blockSignals(True)
        self.spn_sim.setValue(float(cfg.similarity_threshold))
        self.spn_sim.blockSignals(False)

        self._refresh_ready_status()

    def _refresh_ready_status(self) -> None:
        inv = self.state.local_models_inventory or {}
        if not inv.get("reachable"):
            apply_status_label(self.lbl_status, "Ollama disconnected", level="error")
            return
        if not (inv.get("chat_models") and inv.get("embedding_models")):
            apply_status_label(self.lbl_status, "Missing <=4B model", level="warning")
            return
        cfg = self.state.active_config
        chat_ok = any(
            self.state.config_service._model_matches(cfg.default_llm, m["name"])
            for m in inv.get("chat_models", [])
        )
        emb_ok = any(
            self.state.config_service._model_matches(cfg.default_embedding_model, m["name"])
            for m in inv.get("embedding_models", [])
        )
        if chat_ok and emb_ok:
            apply_status_label(self.lbl_status, "Ready (<=4B verified)", level="success")
        else:
            apply_status_label(self.lbl_status, "Select installed <=4B model", level="warning")

    def _on_model_combo_changed(self) -> None:
        chat_name = str(self.cmb_chat.currentData() or "").strip()
        emb_data = self.cmb_emb.currentData()
        emb_name = str(emb_data.get("name", "")).strip() if isinstance(emb_data, dict) else ""
        emb_dim = emb_data.get("dim") if isinstance(emb_data, dict) else None
        if not chat_name or not emb_name:
            return
        cur = self.state.active_config
        if chat_name.startswith("deepseek-r1"):
            prof = "local_4b_reasoning"
        elif cur.profile_name == "local_4b_baseline":
            prof = "local_4b_baseline"
        else:
            prof = "local_4b_optimized"

        new_cfg = self.state.config_service.build_config(
            prof,
            db_name=cur.db_name if cur.db_name not in ("agent_om_local", "agent_om_adapted") else f"agent_om_{prof.replace('local_', '')}",
            default_llm=chat_name,
            default_embedding_model=emb_name,
            embedding_dim=int(emb_dim) if emb_dim else None,
            similarity_threshold=float(self.spn_sim.value()),
            top_k=cur.top_k,
            rrf_k=cur.rrf_k,
            temperature=cur.temperature,
            seed=cur.seed,
            tool_routing_mode=cur.tool_routing_mode,
            predicate_scope=cur.predicate_scope,
            skip_empty_chunks=cur.skip_empty_chunks,
            combine_properties_sort=cur.combine_properties_sort,
            indent_validation_prompt=cur.indent_validation_prompt,
            context=cur.context,
            o1_is_code=cur.o1_is_code,
            o2_is_code=cur.o2_is_code,
            enforce_4b_limit=True,
            max_parameters=4_000_000_000,
        )
        self.state.set_config(new_cfg)

    def _on_threshold_changed(self, value: float) -> None:
        self.state.active_config.similarity_threshold = float(value)
        self.state.config_changed.emit(self.state.active_config)

    def _reset_stage_table(self) -> None:
        for i, st in enumerate(PIPELINE_6_STAGES):
            it0 = QTableWidgetItem(st["title"])
            it1 = make_status_item("Pending", level="neutral")
            it2 = QTableWidgetItem("-")
            self.tbl_stages.setItem(i, 0, it0)
            self.tbl_stages.setItem(i, 1, it1)
            self.tbl_stages.setItem(i, 2, it2)

    def _set_stage_row(self, row: int, status: str, detail: str) -> None:
        lvl_map = {
            "Ready": "success",
            "Completed": "success",
            "Running": "info",
            "Cancelled": "warning",
            "Failed": "error",
            "Pending": "neutral",
        }
        self.tbl_stages.setItem(row, 1, make_status_item(status, level=lvl_map.get(status, "neutral")))
        if detail:
            it2 = self.tbl_stages.item(row, 2)
            if it2:
                it2.setText(detail)
                it2.setToolTip(detail)

    def _on_cancel_clicked(self) -> None:
        if confirm_destructive_action(
            self,
            "Cancel Experiment",
            "Stop the running experiment at the next safe checkpoint?",
        ):
            self.state.runner_service.cancel_active_run()

    def _on_start_local(self) -> None:
        cfg = self.state.active_config
        cfg.similarity_threshold = float(self.spn_sim.value())
        cfg.enforce_4b_limit = True

        check = self.state.config_service.validate_live_local_4b(cfg, self.state.ollama_service)
        if not check["valid"]:
            show_warning_dialog(self, "Configuration Blocked", "\n".join(check["issues"]))
            return

        ds = self.state.selected_dataset
        if ds is None:
            show_warning_dialog(self, "No Dataset Selected", "Select a dataset before running.")
            return

        exp_id = self.txt_exp_id.text().strip()
        if not exp_id:
            show_warning_dialog(self, "Missing Run ID", "Enter a unique Run ID.")
            return

        if self.chk_skip_ret.isChecked():
            db_info = self.state.db_service.inspect_database(cfg.db_name)
            row_count = (db_info.get("row_counts") or {}).get("ontology_matching", 0)
            vec_type = (db_info.get("vector_types") or {}).get("syntactic_matching")
            expected_vec = f"vector({cfg.vector_length})"
            if not db_info.get("reachable") or row_count == 0 or vec_type != expected_vec:
                show_warning_dialog(
                    self,
                    "Indexed Database Unavailable",
                    f"Database '{cfg.db_name}' does not contain indexed {expected_vec} embeddings yet "
                    f"(found rows={row_count}, vector={vec_type}).\n\n"
                    "Uncheck 'Reuse indexed DB' for the initial run with this database/embedding model.",
                )
                return

        self._reset_stage_table()
        cap = int(self.spn_cap.value()) if self.chk_cap.isChecked() else None
        try:
            self.state.runner_service.start_local_run(
                experiment_id=exp_id,
                profile_name=cfg.profile_name,
                source_ontology_path=ds.source_path,
                target_ontology_path=ds.target_path,
                reference_alignment_path=ds.reference_path,
                db_name_override=cfg.db_name,
                llm_model_override=cfg.default_llm,
                embedding_model_override=cfg.default_embedding_model,
                embedding_dim_override=cfg.vector_length,
                enforce_4b_limit=True,
                max_entities_per_side=cap,
                skip_retrieval=self.chk_skip_ret.isChecked(),
                similarity_threshold=cfg.similarity_threshold,
                top_k=cfg.top_k,
                rrf_k=cfg.rrf_k,
                temperature=cfg.temperature,
                seed=cfg.seed,
                indent_validation_prompt=cfg.indent_validation_prompt,
                skip_empty_chunks=cfg.skip_empty_chunks,
                combine_properties_sort=cfg.combine_properties_sort,
                tool_routing_mode=cfg.tool_routing_mode,
                predicate_scope=cfg.predicate_scope,
                o1_is_code=cfg.o1_is_code,
                o2_is_code=cfg.o2_is_code,
            )
        except Exception as exc:
            show_error_dialog(
                self,
                "Launch Failed",
                exc,
                "Verify that PostgreSQL and Ollama are reachable on 127.0.0.1.",
            )

    def _on_run_started(self, exp_id: str) -> None:
        self.btn_run_local.setEnabled(False)
        self.btn_cancel.setEnabled(True)
        self.progress.setValue(5)
        self._set_stage_row(0, "Running", "Starting...")
        self.txt_log.appendPlainText(f"Started run: {exp_id}")

    def _on_stage_updated(self, stage_key: str, cur: int, tot: int, msg: str) -> None:
        stage_map = {
            "1_ontology_loading": (0, 15),
            "2_entity_extraction": (1, 25),
            "3_source_retrieval": (2, 50),
            "4_target_retrieval": (2, 50),
            "3_feature_generation": (2, 50),
            "5_vector_ingestion": (3, 75),
            "6_matching_validation": (4, 90),
            "7_complete": (5, 100),
        }
        if stage_key in stage_map:
            row_idx, base_pct = stage_map[stage_key]
            for prev in range(0, row_idx):
                self._set_stage_row(prev, "Completed", "")
            self._set_stage_row(row_idx, "Running", f"({cur}/{tot}) {msg}")
            self.progress.setValue(base_pct)

    def _restore_buttons(self) -> None:
        self.btn_run_local.setEnabled(True)
        self.btn_cancel.setEnabled(False)
        self.txt_exp_id.setText(f"match_{datetime.now().strftime('%Y%m%d_%H%M%S')}")

    def _on_run_finished(self, summary: dict) -> None:
        for i in range(len(PIPELINE_6_STAGES)):
            self._set_stage_row(i, "Completed", "")
        fm = summary.get("final_metrics") or {}
        self._set_stage_row(
            len(PIPELINE_6_STAGES) - 1,
            "Completed",
            f"F1={fm.get('f1_pct', 0.0):.2f}% (P={fm.get('precision_pct', 0.0):.2f}%, R={fm.get('recall_pct', 0.0):.2f}%)",
        )
        self.progress.setValue(100)
        self._restore_buttons()

    def _on_run_cancelled(self, summary: dict) -> None:
        self._set_stage_row(len(PIPELINE_6_STAGES) - 1, "Cancelled", "Stopped cleanly by user")
        self._restore_buttons()

    def _on_run_failed(self, err: str) -> None:
        self._set_stage_row(len(PIPELINE_6_STAGES) - 1, "Failed", err)
        self._restore_buttons()
        show_error_dialog(self, "Experiment Failed", err, "Inspect the execution log for details.")
