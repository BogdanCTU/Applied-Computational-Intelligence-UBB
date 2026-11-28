"""Screen 7: Runs & Export View — Recorded experiment history browser and non-destructive export."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QGridLayout,
    QGroupBox,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..state import WorkbenchState
from ..styles import SPACE_SM
from ..widgets import (
    apply_status_label,
    configure_table,
    create_button,
    create_page_header,
    make_status_item,
    show_error_dialog,
)


class HistoryLogsView(QWidget):
    """Provides recorded experiment run browsing and timestamped bundle export."""

    def __init__(self, state: WorkbenchState, parent: QWidget | None = None):
        super().__init__(parent)
        self.state = state
        self._runs_cache: list[dict] = []
        self._build_ui()
        self.state.runs_updated.connect(self.refresh_history)
        self.refresh_history()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)

        btn_refresh = create_button(
            "Refresh",
            role="secondary",
            tooltip="Reload the list of recorded experiment runs",
            accessible_name="Refresh Runs",
        )
        btn_refresh.clicked.connect(self.refresh_history)
        header_w, _ = create_page_header(
            "Runs & Export",
            "Browse recorded matching runs and export CSV, JSON, RDF/XML, and PNG bundles.",
            right_widget=btn_refresh,
        )
        root.addWidget(header_w)

        # Recorded Runs table + optional JSON detail toggle
        grp_hist = QGroupBox("Recorded Runs")
        hist_lay = QVBoxLayout(grp_hist)
        hist_lay.setSpacing(SPACE_SM)

        self.tbl_runs = QTableWidget(0, 8)
        self.tbl_runs.setHorizontalHeaderLabels(
            [
                "Experiment ID",
                "Profile",
                "Status",
                "F1 (%)",
                "Precision (%)",
                "Recall (%)",
                "Runtime (s)",
                "LLM Calls",
            ]
        )
        configure_table(self.tbl_runs, stretch_last=False)
        hh = self.tbl_runs.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.Stretch)
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        for col in range(2, 8):
            hh.setSectionResizeMode(col, QHeaderView.ResizeToContents)
        self.tbl_runs.itemSelectionChanged.connect(self._on_run_selected)
        hist_lay.addWidget(self.tbl_runs, stretch=2)

        self.chk_show_json = QCheckBox("Show run JSON details")
        self.chk_show_json.setChecked(False)
        hist_lay.addWidget(self.chk_show_json)

        self.txt_detail = QPlainTextEdit()
        self.txt_detail.setReadOnly(True)
        self.txt_detail.setVisible(False)
        self.txt_detail.setPlaceholderText("Select a run above to inspect its summary and configuration JSON.")
        self.chk_show_json.toggled.connect(self.txt_detail.setVisible)
        hist_lay.addWidget(self.txt_detail, stretch=1)
        root.addWidget(grp_hist, stretch=1)

        # Integrated Export Card
        grp_exp = QGroupBox("Export Results")
        exp_grid = QGridLayout(grp_exp)
        exp_grid.setVerticalSpacing(8)
        exp_grid.setHorizontalSpacing(SPACE_SM)

        self.cmb_export_run = QComboBox()
        self.cmb_export_run.setMinimumHeight(34)
        self.cmb_export_run.setAccessibleName("Experiment run to include in export")

        self.txt_bundle_name = QLineEdit(f"replication_bundle_{datetime.now().strftime('%Y%m%d_%H%M%S')}")
        self.txt_bundle_name.setMinimumHeight(34)
        self.txt_bundle_name.setAccessibleName("Export folder name")

        self.txt_parent_dir = QLineEdit(str(self.state.paths.exports_dir))
        self.txt_parent_dir.setMinimumHeight(34)
        self.txt_parent_dir.setToolTip(str(self.state.paths.exports_dir))
        self.txt_parent_dir.setAccessibleName("Output directory path")

        btn_browse = create_button(
            "Browse",
            role="secondary",
            tooltip="Select destination folder for exported results",
            accessible_name="Browse Output Directory",
        )
        btn_browse.clicked.connect(self._on_browse_dir)

        self.btn_export = create_button(
            "Export Results",
            role="primary",
            tooltip="Create a timestamped export bundle in the output directory",
            accessible_name="Export Results",
        )
        self.btn_export.clicked.connect(self._on_export)

        exp_grid.addWidget(QLabel("Experiment Run:"), 0, 0)
        exp_grid.addWidget(self.cmb_export_run, 0, 1)
        exp_grid.addWidget(QLabel("Folder Name:"), 0, 2)
        exp_grid.addWidget(self.txt_bundle_name, 0, 3)

        exp_grid.addWidget(QLabel("Output Directory:"), 1, 0)
        exp_grid.addWidget(self.txt_parent_dir, 1, 1, 1, 2)
        btn_pair = QWidget()
        from PySide6.QtWidgets import QHBoxLayout

        pair_lay = QHBoxLayout(btn_pair)
        pair_lay.setContentsMargins(0, 0, 0, 0)
        pair_lay.setSpacing(SPACE_SM)
        pair_lay.addWidget(btn_browse)
        pair_lay.addWidget(self.btn_export)
        exp_grid.addWidget(btn_pair, 1, 3)

        self.lbl_export_status = QLabel("Ready to export benchmark summary, charts, and alignments.")
        self.lbl_export_status.setWordWrap(True)
        apply_status_label(
            self.lbl_export_status,
            "Ready to export benchmark summary, charts, and alignments.",
            level="neutral",
            bold=False,
        )
        exp_grid.addWidget(self.lbl_export_status, 2, 0, 1, 4)

        exp_grid.setColumnStretch(1, 1)
        exp_grid.setColumnStretch(3, 1)
        root.addWidget(grp_exp)

    def refresh_history(self) -> None:
        self._runs_cache = self.state.history_service.list_runs(include_historical=True)
        self.tbl_runs.setRowCount(len(self._runs_cache))
        for r_idx, rec in enumerate(self._runs_cache):
            raw_status = str(rec.get("status", "unknown"))
            status_low = raw_status.lower()
            if status_low == "completed":
                status_text, status_lvl = "Completed", "success"
            elif "readonly" in status_low:
                status_text, status_lvl = "Reference", "info"
            elif status_low == "cancelled":
                status_text, status_lvl = "Cancelled", "warning"
            elif status_low == "failed":
                status_text, status_lvl = "Failed", "error"
            else:
                status_text, status_lvl = raw_status, "neutral"

            exp_id = str(rec.get("experiment_id", ""))
            it_exp = QTableWidgetItem(exp_id)
            it_exp.setToolTip(exp_id)
            it_prof = QTableWidgetItem(str(rec.get("profile_name", "")))
            it_status = make_status_item(status_text, level=status_lvl)

            num_vals = [
                f"{float(rec.get('f1_pct', 0.0)):.2f}",
                f"{float(rec.get('precision_pct', 0.0)):.2f}",
                f"{float(rec.get('recall_pct', 0.0)):.2f}",
                f"{float(rec.get('runtime_s', 0.0)):.2f}",
                str(rec.get("llm_calls", 0)),
            ]
            self.tbl_runs.setItem(r_idx, 0, it_exp)
            self.tbl_runs.setItem(r_idx, 1, it_prof)
            self.tbl_runs.setItem(r_idx, 2, it_status)
            for offset, val in enumerate(num_vals):
                it = QTableWidgetItem(val)
                it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.tbl_runs.setItem(r_idx, 3 + offset, it)

        self.cmb_export_run.clear()
        self.cmb_export_run.addItem("(Benchmark summary, charts, and reports only)", "")
        for rec in self.state.history_service.list_runs(include_historical=False):
            exp_id = str(rec.get("experiment_id", ""))
            label = f"{rec.get('display_name', exp_id)} (F1={float(rec.get('f1_pct', 0.0)):.2f}%)"
            self.cmb_export_run.addItem(label, exp_id)
        if self.cmb_export_run.count() > 1:
            self.cmb_export_run.setCurrentIndex(1)

        if self._runs_cache and self.tbl_runs.currentRow() < 0:
            self.tbl_runs.selectRow(0)

    def _on_run_selected(self) -> None:
        row = self.tbl_runs.currentRow()
        if row < 0 or row >= len(self._runs_cache):
            return
        rec = self._runs_cache[row]
        exp_id = str(rec.get("experiment_id", ""))
        full_summary = self.state.history_service.load_run_summary(exp_id)
        payload: dict = {
            "normalized_record": {k: v for k, v in rec.items() if k != "raw"},
        }
        if full_summary is not None:
            payload["run_summary"] = full_summary
        run_dir = Path(str(rec.get("run_dir", "")))
        cfg_snap = run_dir / "config_snapshot.json"
        if cfg_snap.is_file():
            try:
                payload["config_snapshot"] = json.loads(cfg_snap.read_text(encoding="utf-8"))
            except Exception:
                pass
        self.txt_detail.setPlainText(json.dumps(payload, indent=2))

    def _on_browse_dir(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self, "Select Output Directory", self.txt_parent_dir.text()
        )
        if chosen:
            chosen_path = Path(chosen).resolve()
            orig_dir = self.state.paths.original_repo_dir.resolve()
            if chosen_path == orig_dir or orig_dir in chosen_path.parents:
                show_error_dialog(
                    self,
                    "Read-Only Restriction",
                    "Exporting into original_repo/ is not permitted.",
                    "Choose a directory under output/replication_runs/exports/ or another writable location.",
                )
                return
            self.txt_parent_dir.setText(str(chosen_path))

    def _on_export(self) -> None:
        parent_dir = Path(self.txt_parent_dir.text().strip() or str(self.state.paths.exports_dir)).resolve()
        orig_dir = self.state.paths.original_repo_dir.resolve()
        if parent_dir == orig_dir or orig_dir in parent_dir.parents:
            show_error_dialog(
                self,
                "Read-Only Restriction",
                "Exporting into original_repo/ is not permitted.",
                "Choose a directory under output/replication_runs/exports/ or another writable location.",
            )
            return

        bundle_name = self.txt_bundle_name.text().strip() or None
        selected_exp = str(self.cmb_export_run.currentData() or "") or None
        try:
            result = self.state.report_service.export_full_bundle(
                export_name=bundle_name,
                selected_experiment_id=selected_exp,
                target_parent_dir=parent_dir,
            )
            apply_status_label(
                self.lbl_export_status,
                f"Exported {len(result['files'])} files to {result['export_dir']}",
                level="success",
            )
            self.txt_bundle_name.setText(f"replication_bundle_{datetime.now().strftime('%Y%m%d_%H%M%S')}")
        except Exception as exc:
            show_error_dialog(
                self,
                "Export Failed",
                exc,
                "Verify write permissions for the output directory.",
            )
