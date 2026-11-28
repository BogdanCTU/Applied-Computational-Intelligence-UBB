"""Screen 4: Configuration View — Local <=4B agent selection, matching parameters, and collapsible advanced options."""

from __future__ import annotations

import json
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ..services.configuration_service import ConfigurationService
from ..state import WorkbenchState
from ..styles import SPACE_SM
from ..widgets import (
    apply_status_label,
    create_button,
    create_page_header,
    show_error_dialog,
    show_info_dialog,
)


class ConfigurationView(QWidget):
    """Configures local <=4B Ollama agents, matching thresholds, and optional advanced parity settings."""

    def __init__(self, state: WorkbenchState, parent: QWidget | None = None):
        super().__init__(parent)
        self.state = state
        self._syncing = False
        self._build_ui()
        self._populate_model_combos()
        self._load_from_config(self.state.active_config)
        self.state.config_changed.connect(self._on_external_config_changed)
        self.state.models_refreshed.connect(lambda _: self._populate_model_combos())

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 16, 16, 16)
        outer.setSpacing(12)

        btn_refresh = create_button(
            "Refresh Models",
            role="secondary",
            tooltip="Scan local Ollama for installed <=4B chat and embedding models",
            accessible_name="Refresh Local Models",
        )
        btn_refresh.clicked.connect(lambda: self.state.refresh_local_models())

        header_w, _ = create_page_header(
            "Configuration",
            "Configure verified <=4B local Ollama agents, target database, and matching threshold.",
            right_widget=btn_refresh,
        )
        outer.addWidget(header_w)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll_content = QWidget()
        root = QVBoxLayout(scroll_content)
        root.setContentsMargins(0, 0, 4, 0)
        root.setSpacing(14)

        # Local <=4B Agent card
        grp_agent = QGroupBox("Local <=4B Agent")
        grp_agent.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
        lay_agent = QVBoxLayout(grp_agent)
        lay_agent.setSpacing(SPACE_SM)

        form = QFormLayout()
        form.setVerticalSpacing(8)
        form.setHorizontalSpacing(12)

        self.cmb_profile = QComboBox()
        self.cmb_profile.setMinimumHeight(34)
        self.cmb_profile.setAccessibleName("Local <=4B Profile")
        for p in ConfigurationService.LOCAL_4B_PROFILES:
            self.cmb_profile.addItem(p)
        self.cmb_profile.currentTextChanged.connect(self._on_profile_selected)

        self.cmb_llm = QComboBox()
        self.cmb_llm.setMinimumHeight(34)
        self.cmb_llm.setAccessibleName("Local <=4B Chat Agent")

        self.cmb_emb = QComboBox()
        self.cmb_emb.setMinimumHeight(34)
        self.cmb_emb.setAccessibleName("Local <=4B Embedding Model")

        self.txt_db = QLineEdit()
        self.txt_db.setMinimumHeight(34)
        self.txt_db.setPlaceholderText("e.g. agent_om_4b_optimized")
        self.txt_db.setAccessibleName("Target PostgreSQL database")

        form.addRow("Profile:", self.cmb_profile)
        form.addRow("Chat Agent (<=4B):", self.cmb_llm)
        form.addRow("Embedding Model (<=4B):", self.cmb_emb)
        form.addRow("Target Database:", self.txt_db)
        lay_agent.addLayout(form)

        self.lbl_prof_desc = QLabel("")
        self.lbl_prof_desc.setWordWrap(True)
        self.lbl_prof_desc.setProperty("labelRole", "meta")
        lay_agent.addWidget(self.lbl_prof_desc)
        root.addWidget(grp_agent)

        # Matching Parameters card (minimalist single primary row)
        grp_params = QGroupBox("Matching Parameters")
        grp_params.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
        lay_params = QVBoxLayout(grp_params)
        lay_params.setSpacing(10)

        primary_row = QHBoxLayout()
        primary_row.setSpacing(10)

        self.spn_sim = QDoubleSpinBox()
        self.spn_sim.setMinimumHeight(34)
        self.spn_sim.setRange(0.0, 1.0)
        self.spn_sim.setSingleStep(0.05)
        self.spn_sim.setDecimals(2)
        self.spn_sim.setAccessibleName("Similarity Threshold")

        self.spn_topk = QSpinBox()
        self.spn_topk.setMinimumHeight(34)
        self.spn_topk.setRange(1, 20)
        self.spn_topk.setAccessibleName("Top-k candidates")

        self.spn_temp = QDoubleSpinBox()
        self.spn_temp.setMinimumHeight(34)
        self.spn_temp.setRange(0.0, 2.0)
        self.spn_temp.setSingleStep(0.1)
        self.spn_temp.setDecimals(2)
        self.spn_temp.setAccessibleName("LLM Temperature")

        btn_apply = create_button(
            "Apply",
            role="primary",
            tooltip="Validate parameters against <=4B local Ollama guardrails and apply",
            accessible_name="Apply Configuration",
        )
        btn_apply.clicked.connect(self._on_apply)

        primary_row.addWidget(QLabel("Similarity Threshold:"))
        primary_row.addWidget(self.spn_sim)
        primary_row.addWidget(QLabel("Top-k:"))
        primary_row.addWidget(self.spn_topk)
        primary_row.addWidget(QLabel("Temperature:"))
        primary_row.addWidget(self.spn_temp)
        primary_row.addStretch(1)
        primary_row.addWidget(btn_apply)
        lay_params.addLayout(primary_row)

        self.lbl_validation = QLabel("")
        self.lbl_validation.setWordWrap(True)
        lay_params.addWidget(self.lbl_validation)
        root.addWidget(grp_params)

        # Collapsible Advanced Options & JSON Preview
        self.chk_advanced = QCheckBox("Show advanced options & JSON preview")
        self.chk_advanced.setChecked(False)
        root.addWidget(self.chk_advanced)

        self.adv_container = QGroupBox("Advanced Pipeline Options")
        adv_lay = QVBoxLayout(self.adv_container)
        adv_lay.setSpacing(10)

        adv_grid = QGridLayout()
        adv_grid.setVerticalSpacing(8)
        adv_grid.setHorizontalSpacing(10)

        self.spn_rrfk = QSpinBox()
        self.spn_rrfk.setMinimumHeight(34)
        self.spn_rrfk.setRange(0, 100)
        self.spn_rrfk.setAccessibleName("RRF k constant")

        self.spn_seed = QSpinBox()
        self.spn_seed.setMinimumHeight(34)
        self.spn_seed.setRange(0, 999999)
        self.spn_seed.setAccessibleName("Random Seed")

        self.cmb_routing = QComboBox()
        self.cmb_routing.setMinimumHeight(34)
        self.cmb_routing.addItems(["deterministic", "llm_json"])
        self.cmb_routing.setAccessibleName("Tool Routing Mode")

        self.cmb_scope = QComboBox()
        self.cmb_scope.setMinimumHeight(34)
        self.cmb_scope.addItems(["head", "pvl_v1"])
        self.cmb_scope.setAccessibleName("Predicate Scope")

        adv_grid.addWidget(QLabel("RRF k:"), 0, 0)
        adv_grid.addWidget(self.spn_rrfk, 0, 1)
        adv_grid.addWidget(QLabel("Random Seed:"), 0, 2)
        adv_grid.addWidget(self.spn_seed, 0, 3)
        adv_grid.addWidget(QLabel("Tool Routing:"), 1, 0)
        adv_grid.addWidget(self.cmb_routing, 1, 1)
        adv_grid.addWidget(QLabel("Predicate Scope:"), 1, 2)
        adv_grid.addWidget(self.cmb_scope, 1, 3)
        for col in (1, 3):
            adv_grid.setColumnStretch(col, 1)
        adv_lay.addLayout(adv_grid)

        toggles_row = QHBoxLayout()
        toggles_row.setSpacing(14)
        self.chk_skip_empty = QCheckBox("Skip empty chunks")
        self.chk_comb_props = QCheckBox("Combined property sort")
        self.chk_indent = QCheckBox("Indent validation prompt")
        toggles_row.addWidget(self.chk_skip_empty)
        toggles_row.addWidget(self.chk_comb_props)
        toggles_row.addWidget(self.chk_indent)
        toggles_row.addStretch(1)
        adv_lay.addLayout(toggles_row)

        preset_row = QHBoxLayout()
        preset_row.setSpacing(SPACE_SM)
        btn_load = create_button(
            "Import Preset",
            role="secondary",
            tooltip="Load configuration settings from a JSON preset file",
            accessible_name="Import Preset",
        )
        btn_load.clicked.connect(self._on_import_preset)
        btn_save = create_button(
            "Export Preset",
            role="secondary",
            tooltip="Save the active configuration settings to a JSON file",
            accessible_name="Export Preset",
        )
        btn_save.clicked.connect(self._on_export_preset)
        preset_row.addWidget(btn_load)
        preset_row.addWidget(btn_save)
        preset_row.addStretch(1)
        adv_lay.addLayout(preset_row)

        self.txt_json = QPlainTextEdit()
        self.txt_json.setReadOnly(True)
        self.txt_json.setMinimumHeight(140)
        self.txt_json.setAccessibleName("Effective Configuration JSON")
        adv_lay.addWidget(self.txt_json)

        self.adv_container.setVisible(False)
        self.chk_advanced.toggled.connect(self.adv_container.setVisible)
        root.addWidget(self.adv_container)
        root.addStretch(1)

        scroll.setWidget(scroll_content)
        outer.addWidget(scroll, stretch=1)

    def _populate_model_combos(self) -> None:
        inv = self.state.local_models_inventory or self.state.ollama_service.discover_local_4b_agents()
        chat_models = inv.get("chat_models") or []
        emb_models = inv.get("embedding_models") or []

        self.cmb_llm.blockSignals(True)
        self.cmb_llm.clear()
        if chat_models:
            for m in chat_models:
                self.cmb_llm.addItem(m.get("display_label", m["name"]), userData=m["name"])
        else:
            self.cmb_llm.addItem("(No <=4B chat model installed)", userData="")
        self.cmb_llm.blockSignals(False)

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
        self._load_from_config(self.state.active_config)

    def _on_external_config_changed(self, cfg) -> None:
        if not self._syncing:
            self._load_from_config(cfg)

    def _on_profile_selected(self, profile_name: str) -> None:
        if not profile_name or self._syncing:
            return
        cfg = self.state.config_service.build_config(profile_name)
        inv = self.state.local_models_inventory or {}
        if inv.get("reachable"):
            chat_models = inv.get("chat_models") or []
            emb_models = inv.get("embedding_models") or []
            if chat_models and not any(
                self.state.config_service._model_matches(cfg.default_llm, m["name"])
                for m in chat_models
            ):
                cfg.default_llm = str(inv.get("preferred_chat") or chat_models[0]["name"])
            if emb_models and not any(
                self.state.config_service._model_matches(cfg.default_embedding_model, m["name"])
                for m in emb_models
            ):
                cfg.default_embedding_model = str(
                    inv.get("preferred_embedding") or emb_models[0]["name"]
                )
                if inv.get("preferred_embedding_dim"):
                    cfg.embedding_dim = int(inv["preferred_embedding_dim"])
        if self.state.selected_dataset:
            cfg.context = self.state.selected_dataset.context_hint
            cfg.o1_is_code = self.state.selected_dataset.o1_is_code_hint
            cfg.o2_is_code = self.state.selected_dataset.o2_is_code_hint
        self._load_from_config(cfg)
        self._syncing = True
        try:
            self.state.set_config(cfg)
        finally:
            self._syncing = False

    def _load_from_config(self, cfg) -> None:
        self._syncing = True
        try:
            self.cmb_profile.blockSignals(True)
            if self.cmb_profile.findText(cfg.profile_name) >= 0:
                self.cmb_profile.setCurrentText(cfg.profile_name)
            self.cmb_profile.blockSignals(False)

            self.lbl_prof_desc.setText(
                self.state.config_service.PROFILE_DESCRIPTIONS.get(cfg.profile_name, "")
            )
            self.txt_db.setText(cfg.db_name)

            self.cmb_llm.blockSignals(True)
            for idx in range(self.cmb_llm.count()):
                data = self.cmb_llm.itemData(idx)
                if data and self.state.config_service._model_matches(cfg.default_llm, str(data)):
                    self.cmb_llm.setCurrentIndex(idx)
                    break
            self.cmb_llm.blockSignals(False)

            self.cmb_emb.blockSignals(True)
            for idx in range(self.cmb_emb.count()):
                data = self.cmb_emb.itemData(idx)
                if isinstance(data, dict) and self.state.config_service._model_matches(
                    cfg.default_embedding_model, str(data.get("name", ""))
                ):
                    self.cmb_emb.setCurrentIndex(idx)
                    break
            self.cmb_emb.blockSignals(False)

            self.spn_sim.setValue(float(cfg.similarity_threshold))
            self.spn_topk.setValue(int(cfg.top_k))
            self.spn_rrfk.setValue(int(cfg.rrf_k))
            self.spn_temp.setValue(float(cfg.temperature))
            self.spn_seed.setValue(int(cfg.seed or 42))
            self.cmb_routing.setCurrentText(cfg.tool_routing_mode)
            self.cmb_scope.setCurrentText(cfg.predicate_scope)
            self.chk_skip_empty.setChecked(bool(cfg.skip_empty_chunks))
            self.chk_comb_props.setChecked(bool(cfg.combine_properties_sort))
            self.chk_indent.setChecked(bool(cfg.indent_validation_prompt))
            self._refresh_validation_panel(cfg)
        finally:
            self._syncing = False

    def _build_current_from_ui(self):
        prof = self.cmb_profile.currentText() or "local_4b_optimized"
        llm_name = str(self.cmb_llm.currentData() or "").strip() or self.state.active_config.default_llm
        emb_data = self.cmb_emb.currentData()
        if isinstance(emb_data, dict):
            emb_name = str(emb_data.get("name", "")).strip()
            emb_dim = emb_data.get("dim")
        else:
            emb_name = self.state.active_config.default_embedding_model
            emb_dim = self.state.active_config.embedding_dim

        return self.state.config_service.build_config(
            prof,
            db_name=self.txt_db.text().strip(),
            default_llm=llm_name,
            default_embedding_model=emb_name,
            embedding_dim=int(emb_dim) if emb_dim else None,
            similarity_threshold=float(self.spn_sim.value()),
            top_k=int(self.spn_topk.value()),
            rrf_k=int(self.spn_rrfk.value()),
            temperature=float(self.spn_temp.value()),
            seed=int(self.spn_seed.value()),
            tool_routing_mode=self.cmb_routing.currentText(),
            predicate_scope=self.cmb_scope.currentText(),
            skip_empty_chunks=self.chk_skip_empty.isChecked(),
            combine_properties_sort=self.chk_comb_props.isChecked(),
            indent_validation_prompt=self.chk_indent.isChecked(),
            enforce_4b_limit=True,
            max_parameters=4_000_000_000,
        )

    def _on_apply(self) -> None:
        try:
            cfg = self._build_current_from_ui()
            self._syncing = True
            try:
                self.state.set_config(cfg)
            finally:
                self._syncing = False
            self._refresh_validation_panel(cfg)
        except Exception as exc:
            show_error_dialog(
                self,
                "Invalid Configuration",
                exc,
                "Verify the chat model, embedding model, and target database values.",
            )

    def _refresh_validation_panel(self, cfg) -> None:
        res = self.state.config_service.validate_live_local_4b(cfg, self.state.ollama_service)
        if res["valid"]:
            apply_status_label(
                self.lbl_validation,
                f"Valid: <=4B local execution ready ({cfg.default_llm} + {cfg.default_embedding_model}, dim={cfg.vector_length}, DB={cfg.db_name})",
                level="success",
            )
        else:
            apply_status_label(
                self.lbl_validation,
                "Blocked: " + " | ".join(res["issues"]),
                level="warning",
            )
        self.txt_json.setPlainText(json.dumps(res["metadata"], indent=2))

    def _on_export_preset(self) -> None:
        try:
            cfg = self._build_current_from_ui()
        except Exception as exc:
            show_error_dialog(self, "Invalid Configuration", exc)
            return
        default_dir = str(self.state.paths.replication_runs_dir / "configs")
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Configuration Preset", default_dir, "JSON Files (*.json)"
        )
        if path:
            saved = self.state.config_service.save_preset(cfg, path)
            show_info_dialog(self, "Preset Saved", f"Configuration saved to:\n{saved}")

    def _on_import_preset(self) -> None:
        default_dir = str(self.state.paths.replication_runs_dir / "configs")
        path, _ = QFileDialog.getOpenFileName(
            self, "Load Configuration Preset", default_dir, "JSON Files (*.json)"
        )
        if path:
            try:
                cfg = self.state.config_service.load_preset(path)
                self._load_from_config(cfg)
                self._syncing = True
                try:
                    self.state.set_config(cfg)
                finally:
                    self._syncing = False
            except Exception as exc:
                show_error_dialog(
                    self,
                    "Preset Load Error",
                    exc,
                    "Select a valid Agent-OM JSON configuration preset.",
                )
