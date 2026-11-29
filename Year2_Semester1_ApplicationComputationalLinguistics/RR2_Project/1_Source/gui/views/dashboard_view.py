"""Screen 1: Dashboard View — Operational status overview, quick actions, and benchmark summary."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..state import WorkbenchState
from ..styles import PALETTE, SPACE_MD, SPACE_SM
from ..widgets import apply_status_label, configure_table, create_button, create_page_header


class DashboardView(QWidget):
    """Overview screen presenting service status, workflow actions, and benchmark metrics."""

    def __init__(self, state: WorkbenchState, parent: QWidget | None = None):
        super().__init__(parent)
        self.state = state
        self._build_ui()
        self.state.runs_updated.connect(self.refresh)
        self.state.config_changed.connect(lambda _: self._refresh_agent_card())
        self.state.models_refreshed.connect(lambda _: self.refresh())
        self.refresh()

    def _make_status_panel(self, title: str) -> tuple[QFrame, QLabel]:
        frame = QFrame()
        frame.setObjectName("MetricPanel")
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(SPACE_MD, 10, SPACE_MD, 10)
        layout.setSpacing(4)

        lbl_title = QLabel(title)
        lbl_title.setProperty("labelRole", "meta")
        lbl_val = QLabel("-")
        lbl_val.setWordWrap(True)
        lbl_val.setStyleSheet(
            f"color: {PALETTE.text_primary}; font-size: 13px; font-weight: 700; background: transparent;"
        )
        layout.addWidget(lbl_title)
        layout.addWidget(lbl_val)
        return frame, lbl_val

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(16)

        btn_refresh = create_button(
            "Refresh",
            role="secondary",
            tooltip="Refresh database, local <=4B Ollama models, and benchmark status",
            accessible_name="Refresh Dashboard",
        )
        btn_refresh.clicked.connect(self._on_refresh_clicked)
        header_w, _ = create_page_header(
            "Dashboard",
            "Local <=4B ontology matching status, active agents, and benchmark results.",
            right_widget=btn_refresh,
        )
        root.addWidget(header_w)

        # System Status summary panels
        status_grid = QGridLayout()
        status_grid.setSpacing(SPACE_MD)
        p1, self.lbl_pg = self._make_status_panel("PostgreSQL + pgvector")
        p2, self.lbl_ollama = self._make_status_panel("Ollama (<=4B Local)")
        p3, self.lbl_agent = self._make_status_panel("Active Agent")
        p4, self.lbl_runs = self._make_status_panel("Recorded Runs")
        status_grid.addWidget(p1, 0, 0)
        status_grid.addWidget(p2, 0, 1)
        status_grid.addWidget(p3, 0, 2)
        status_grid.addWidget(p4, 0, 3)
        for col in range(4):
            status_grid.setColumnStretch(col, 1)
        root.addLayout(status_grid)

        # Quick Actions (streamlined to 3 primary workflow actions)
        nav_group = QGroupBox("Quick Actions")
        nav_layout = QHBoxLayout(nav_group)
        nav_layout.setSpacing(SPACE_SM)
        shortcuts = [
            ("Run Matching", 1, "primary", "Configure local <=4B agent and run ontology matching"),
            ("Datasets", 2, "secondary", "Select OAEI benchmark or custom OWL/RDF ontology files"),
            ("Environment", 7, "secondary", "Inspect PostgreSQL databases and <=4B Ollama models"),
        ]
        for text, page_idx, role, tip in shortcuts:
            btn = create_button(text, role=role, tooltip=tip, accessible_name=text)
            btn.clicked.connect(lambda _=False, idx=page_idx: self.state.navigate_requested.emit(idx))
            nav_layout.addWidget(btn)
        nav_layout.addStretch(1)
        root.addWidget(nav_group)

        # Benchmark Summary Table
        bench_group = QGroupBox("Benchmark Results (CMT-ConfOf)")
        bench_layout = QVBoxLayout(bench_group)
        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels(
            ["Experiment", "Profile", "TP", "FP", "FN", "Precision (%)", "Recall (%)", "F1 (%)"]
        )
        configure_table(self.table, stretch_last=False)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.Stretch)
        hh.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        for c in range(2, 8):
            hh.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        bench_layout.addWidget(self.table)
        root.addWidget(bench_group, stretch=1)

    def _on_refresh_clicked(self) -> None:
        self.state.refresh_local_models()
        self.refresh()

    def _refresh_agent_card(self) -> None:
        cfg = self.state.active_config
        apply_status_label(
            self.lbl_agent,
            f"{cfg.default_llm} + {cfg.default_embedding_model}",
            level="info",
        )

    def refresh(self) -> None:
        pg = self.state.db_service.check_server_health()
        if pg.get("reachable"):
            pgvec = f"pgvector {pg.get('pgvector_version')}" if pg.get("pgvector_version") else "pgvector"
            apply_status_label(
                self.lbl_pg,
                f"Connected ({pg.get('server_version')}, {pgvec})",
                level="success",
            )
        else:
            apply_status_label(self.lbl_pg, "Disconnected (Check Environment)", level="error")

        inv = self.state.local_models_inventory or self.state.ollama_service.discover_local_4b_agents()
        if inv.get("reachable"):
            n_chat = len(inv.get("chat_models", []))
            n_emb = len(inv.get("embedding_models", []))
            level = "success" if (n_chat > 0 and n_emb > 0) else "warning"
            apply_status_label(
                self.lbl_ollama,
                f"Connected ({n_chat} chat, {n_emb} embed <=4B)",
                level=level,
            )
        else:
            apply_status_label(self.lbl_ollama, "Disconnected (Start Ollama)", level="error")

        self._refresh_agent_card()

        runs = self.state.history_service.list_runs()
        self.lbl_runs.setText(f"{len(runs)} runs available")

        rows = self.state.evaluation_service.get_benchmark_comparison_rows()
        self.table.setRowCount(len(rows))
        for r_idx, row in enumerate(rows):
            exp_id = str(row.get("experiment_id", ""))
            short_lbl = str(row.get("short_label", ""))
            display_exp = (
                exp_id
                if (exp_id and short_lbl == exp_id[:28] and len(exp_id) > 28)
                else (short_lbl or exp_id)
            )
            vals = [
                display_exp,
                str(row["profile"]),
                str(row["tp"]),
                str(row["fp"]),
                str(row["fn"]),
                f"{float(row['precision_pct']):.2f}",
                f"{float(row['recall_pct']):.2f}",
                f"{float(row['f1_pct']):.2f}",
            ]
            for c_idx, val in enumerate(vals):
                item = QTableWidgetItem(val)
                if c_idx in (0, 1):
                    item.setToolTip(val)
                if c_idx >= 2:
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.table.setItem(r_idx, c_idx, item)
