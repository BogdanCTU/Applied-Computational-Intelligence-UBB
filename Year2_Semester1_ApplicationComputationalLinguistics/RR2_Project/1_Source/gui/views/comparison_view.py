"""Comparison Widget / View — Pair-level alignment diff viewer with optional 17-point JSON."""

from __future__ import annotations

import json
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPlainTextEdit,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..state import WorkbenchState
from ..styles import PALETTE, SPACE_SM
from ..widgets import configure_table, create_button, create_page_header, make_status_item


class ComparisonView(QWidget):
    """Side-by-side comparison across recorded experiment runs."""

    def __init__(
        self,
        state: WorkbenchState,
        embedded: bool = False,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.state = state
        self.embedded = embedded
        self._build_ui()
        self.state.runs_updated.connect(self.refresh_selectors)
        self.refresh_selectors()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        margin = 8 if self.embedded else 16
        root.setContentsMargins(margin, margin, margin, margin)
        root.setSpacing(12)

        if not self.embedded:
            header_w, _ = create_page_header(
                "Comparison",
                "Compare two experiment runs across pair-level alignments and checkpoints.",
            )
            root.addWidget(header_w)

        bar = QHBoxLayout()
        bar.setSpacing(SPACE_SM)
        self.cmb_a = QComboBox()
        self.cmb_a.setAccessibleName("Run A selector")
        self.cmb_b = QComboBox()
        self.cmb_b.setAccessibleName("Run B selector")
        btn_cmp = create_button(
            "Compare Runs",
            role="primary",
            tooltip="Compute pair-level differences between Run A and Run B",
            accessible_name="Compare Runs",
        )
        btn_cmp.clicked.connect(self.run_comparison)
        bar.addWidget(QLabel("Run A:"))
        bar.addWidget(self.cmb_a, stretch=1)
        bar.addWidget(QLabel("Run B:"))
        bar.addWidget(self.cmb_b, stretch=1)
        bar.addWidget(btn_cmp)
        root.addLayout(bar)

        # Clean pair-level diff table
        self.tbl_pairs = QTableWidget(0, 6)
        self.tbl_pairs.setHorizontalHeaderLabels(
            ["Source URI", "Target URI", "In Reference", "In Run A", "In Run B", "Classification"]
        )
        configure_table(self.tbl_pairs, stretch_last=False)
        hh = self.tbl_pairs.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.Stretch)
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        for col in range(2, 6):
            hh.setSectionResizeMode(col, QHeaderView.ResizeToContents)
        root.addWidget(self.tbl_pairs, stretch=2)

        # Collapsible 17-point checkpoint JSON
        self.chk_show_json = QCheckBox("Show 17-point checkpoint JSON")
        self.chk_show_json.setChecked(False)
        root.addWidget(self.chk_show_json)

        self.txt_report = QPlainTextEdit()
        self.txt_report.setReadOnly(True)
        self.txt_report.setVisible(False)
        self.txt_report.setPlaceholderText(
            "Select Run A and Run B above, then click Compare Runs to inspect checkpoints."
        )
        self.chk_show_json.toggled.connect(self.txt_report.setVisible)
        root.addWidget(self.txt_report, stretch=1)

    def refresh_selectors(self) -> None:
        runs = self.state.history_service.list_runs(include_historical=False)
        for cmb in (self.cmb_a, self.cmb_b):
            cmb.blockSignals(True)
            cmb.clear()
            for r in runs:
                cmb.addItem(str(r["display_name"]), userData=str(r["experiment_id"]))
            cmb.blockSignals(False)
        if self.cmb_b.count() > 1:
            self.cmb_b.setCurrentIndex(1)
        if self.cmb_a.count() > 0 and self.cmb_b.count() > 0:
            self.run_comparison()

    def run_comparison(self) -> None:
        id_a = self.cmb_a.currentData()
        id_b = self.cmb_b.currentData()
        if not id_a or not id_b:
            return
        res = self.state.comparison_service.compare_runs(
            run_a_id_or_dir=str(id_a),
            run_a_label=self.cmb_a.currentText(),
            run_b_id_or_dir=str(id_b),
            run_b_label=self.cmb_b.currentText(),
        )

        diff_rows = res["pair_diff_rows"]
        self.tbl_pairs.setRowCount(len(diff_rows))
        cat_level_map = {
            "Shared TP": "success",
            "Shared FP": "error",
            "Only in A (TP)": "info",
            "Only in B (TP)": "info",
            "Only in A (FP)": "warning",
            "Only in B (FP)": "warning",
            "Missed by Both (FN)": "neutral",
        }
        for r_idx, row in enumerate(diff_rows):
            cat = str(row["category"])
            lvl = cat_level_map.get(cat, "neutral")
            src_uri = str(row["source_uri"])
            tgt_uri = str(row["target_uri"])

            it_src = QTableWidgetItem(src_uri)
            it_src.setToolTip(src_uri)
            it_src.setForeground(QColor(PALETTE.text_primary))

            it_tgt = QTableWidgetItem(tgt_uri)
            it_tgt.setToolTip(tgt_uri)
            it_tgt.setForeground(QColor(PALETTE.text_primary))

            it_ref = QTableWidgetItem("Yes" if row["in_reference"] else "No")
            it_ref.setTextAlignment(Qt.AlignCenter)
            it_a = QTableWidgetItem("Yes" if row["in_run_a"] else "No")
            it_a.setTextAlignment(Qt.AlignCenter)
            it_b = QTableWidgetItem("Yes" if row["in_run_b"] else "No")
            it_b.setTextAlignment(Qt.AlignCenter)
            it_cat = make_status_item(cat, level=lvl)

            self.tbl_pairs.setItem(r_idx, 0, it_src)
            self.tbl_pairs.setItem(r_idx, 1, it_tgt)
            self.tbl_pairs.setItem(r_idx, 2, it_ref)
            self.tbl_pairs.setItem(r_idx, 3, it_a)
            self.tbl_pairs.setItem(r_idx, 4, it_b)
            self.tbl_pairs.setItem(r_idx, 5, it_cat)

        self.txt_report.setPlainText(json.dumps(res["report_17"], indent=2))
