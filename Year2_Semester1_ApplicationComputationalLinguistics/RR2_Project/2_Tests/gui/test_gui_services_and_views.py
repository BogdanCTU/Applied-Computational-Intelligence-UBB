"""Automated tests for the GUI services, 8 minimalist PySide6 screens, <=4B local discovery, DB mutex, and cancellation."""

from __future__ import annotations

import os
import time
from pathlib import Path
from unittest.mock import patch

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication

from src.gui.main_window import MainWindow
from src.gui.paths import resolve_project_paths
from src.gui.services import (
    ConfigurationService,
    DatabaseService,
    DatasetService,
    EnvironmentService,
    EvaluationService,
    ExperimentHistoryService,
    ReportGenerationService,
)
from src.gui.state import WorkbenchState


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_project_paths_resolution() -> None:
    paths = resolve_project_paths()
    # Stable project-root verification: must contain src/ and output/ directories
    assert (paths.project_root / "src").is_dir()
    assert (paths.project_root / "output").is_dir()
    assert paths.original_repo_dir.name == "original_repo"


def test_environment_and_dataset_services() -> None:
    paths = resolve_project_paths()
    env_svc = EnvironmentService(paths)
    rt = env_svc.get_runtime_summary()
    assert "python_version" in rt
    orig = env_svc.check_original_repo_status()
    assert orig["exists"] is True

    ds_svc = DatasetService(paths)
    datasets = ds_svc.discover_datasets()
    assert len(datasets) >= 1
    cmt = next((d for d in datasets if "cmt-confof" in d.dataset_id.lower()), datasets[0])
    preview = ds_svc.preview_dataset(cmt)
    assert preview["source"]["classes"] == 29
    assert preview["source"]["total_entities"] == 88
    assert preview["target"]["classes"] == 38
    assert preview["target"]["total_entities"] == 74
    assert preview["reference_count"] == 16


def test_configuration_service_profiles_and_guardrails(tmp_path: Path) -> None:
    cfg_svc = ConfigurationService()
    profiles = cfg_svc.list_profiles()
    profile_names = {p["name"] for p in profiles}
    assert {
        "upstream_product_reference",
        "upstream_lite_parity",
        "local_adapted",
        "experimental",
        "local_4b_baseline",
        "local_4b_optimized",
        "local_4b_reasoning",
    }.issubset(profile_names)

    # Reference profile must be blocked from execution
    ref_cfg = cfg_svc.build_config("upstream_product_reference")
    ref_val = cfg_svc.validate_for_execution(ref_cfg)
    assert ref_val["valid"] is False

    # Protected DB agent_om_local must be blocked from destructive execution
    prot_cfg = cfg_svc.build_config("local_adapted", db_name="agent_om_local")
    prot_val = cfg_svc.validate_for_execution(prot_cfg)
    assert prot_val["valid"] is False

    # Valid isolated parity profile
    par_cfg = cfg_svc.build_config("upstream_lite_parity", similarity_threshold=0.91)
    par_val = cfg_svc.validate_for_execution(par_cfg)
    assert par_val["valid"] is True
    assert par_cfg.vector_length == 4096

    # Preset save/load round-trip
    preset_file = tmp_path / "preset_parity.json"
    cfg_svc.save_preset(par_cfg, preset_file)
    loaded = cfg_svc.load_preset(preset_file)
    assert loaded.profile_name == "upstream_lite_parity"
    assert loaded.similarity_threshold == pytest.approx(0.91)
    assert loaded.vector_length == 4096


def test_database_service_mutex_and_protection() -> None:
    db_svc = DatabaseService()
    # Non-blocking mutex must block concurrent acquisition on the same DB name
    assert DatabaseService.acquire_db_lock("unit_test_mutex_db", blocking=False) is True
    try:
        assert DatabaseService.acquire_db_lock("unit_test_mutex_db", blocking=False) is False
    finally:
        DatabaseService.release_db_lock("unit_test_mutex_db")
    assert DatabaseService.acquire_db_lock("unit_test_mutex_db", blocking=False) is True
    DatabaseService.release_db_lock("unit_test_mutex_db")

    # Protected DB creation/overwrite must raise PermissionError
    with pytest.raises(PermissionError):
        db_svc.create_isolated_database("agent_om_local")


def test_evaluation_and_report_export_services(tmp_path: Path) -> None:
    paths = resolve_project_paths()
    hist_svc = ExperimentHistoryService(paths)
    runs = hist_svc.list_runs(include_historical=True)
    assert any(r["experiment_id"] == "ref_upstream_gpt4o_cmt_confof" for r in runs)

    eval_svc = EvaluationService(paths, hist_svc)
    rows = eval_svc.get_benchmark_comparison_rows()
    assert len(rows) >= 2

    rep_svc = ReportGenerationService(paths, eval_svc)
    bundle = rep_svc.export_full_bundle(
        export_name="pytest_export_bundle",
        target_parent_dir=tmp_path,
    )
    export_dir = Path(bundle["export_dir"])
    assert export_dir.is_dir()
    assert (export_dir / "benchmark_comparison.csv").is_file()
    assert (export_dir / "benchmark_comparison.json").is_file()
    assert (export_dir / "replication_export_report.md").is_file()
    assert len(list((export_dir / "charts").glob("*.png"))) >= 4


def test_main_window_screens_and_navigation(qapp: QApplication) -> None:
    state = WorkbenchState()
    win = MainWindow(state=state)
    win.show()
    qapp.processEvents()

    expected_nav = [
        "Dashboard",
        "Run Matching",
        "Datasets",
        "Configuration",
        "Inspector",
        "Evaluation",
        "Runs & Export",
        "Environment",
    ]
    assert win.NAV_ITEMS == expected_nav
    assert win.nav_list.count() == 8
    assert win.stack.count() == 8
    assert "<=4B Local" in win.lbl_header_status.text()

    for idx in range(8):
        state.navigate_requested.emit(idx)
        qapp.processEvents()
        assert win.nav_list.currentRow() == idx
        assert win.stack.currentIndex() == idx

    win.close()
    qapp.processEvents()


def test_local_4b_agent_discovery_and_validation() -> None:
    state = WorkbenchState()
    inv = state.local_models_inventory
    assert state.active_config.enforce_4b_limit is True
    assert state.active_config.default_llm != "qwen3.5:9b"
    assert state.active_config.default_llm != "llama3:8b"

    if inv.get("reachable"):
        chat_names = [m["name"] for m in inv["chat_models"]]
        emb_names = [m["name"] for m in inv["embedding_models"]]
        assert "qwen2.5:3b" in chat_names
        assert all(m["total_parameter_count"] <= 4_000_000_000 for m in inv["chat_models"])
        assert all(m["total_parameter_count"] <= 4_000_000_000 for m in inv["embedding_models"])
        # 4.54B and 12.38B models must never appear in <=4B selectors
        assert all(not n.startswith("qwen3.5:4b") for n in chat_names)
        assert all(not n.startswith("gemma4:12b") for n in chat_names)
        assert any(n.startswith("nomic-embed-text") for n in emb_names)

        # Live guardrail must reject uninstalled or >4B models and accept qwen2.5:3b
        bad_uninstalled = state.config_service.build_config(
            "local_4b_optimized", default_llm="qwen3.5:9b"
        )
        assert state.config_service.validate_live_local_4b(bad_uninstalled, state.ollama_service)["valid"] is False

        bad_over_4b = state.config_service.build_config(
            "local_4b_optimized", default_llm="qwen3.5:4b"
        )
        assert state.config_service.validate_live_local_4b(bad_over_4b, state.ollama_service)["valid"] is False

        good_cfg = state.config_service.build_config(
            "local_4b_optimized",
            default_llm="qwen2.5:3b",
            default_embedding_model="nomic-embed-text:latest",
            embedding_dim=768,
        )
        assert state.config_service.validate_live_local_4b(good_cfg, state.ollama_service)["valid"] is True


def test_run_matching_view_forwards_selected_4b_models(qapp: QApplication) -> None:
    from src.gui.views.wizard_view import ReplicationWizardView

    state = WorkbenchState()
    view = ReplicationWizardView(state)
    assert view.tbl_stages.rowCount() == 6

    captured: dict = {}

    def _fake_start_local_run(**kwargs):
        captured.update(kwargs)

    with (
        patch.object(
            state.config_service,
            "validate_live_local_4b",
            return_value={"valid": True, "issues": [], "metadata": {}, "inventory": {}},
        ),
        patch.object(state.runner_service, "start_local_run", side_effect=_fake_start_local_run),
    ):
        view.txt_exp_id.setText("pytest_forward_4b")
        view.btn_run_local.click()
        qapp.processEvents()

    assert captured["experiment_id"] == "pytest_forward_4b"
    assert captured["enforce_4b_limit"] is True
    assert captured["llm_model_override"] == state.active_config.default_llm
    assert captured["embedding_model_override"] == state.active_config.default_embedding_model
    assert captured["embedding_dim_override"] == state.active_config.vector_length


def test_runner_service_cooperative_cancellation(qapp: QApplication) -> None:
    state = WorkbenchState()
    runner = state.runner_service

    def _fake_slow_experiment(**kwargs):
        cb = kwargs.get("stage_callback")
        should_cancel = kwargs.get("should_cancel")
        for step in range(20):
            if cb:
                cb("3_source_retrieval", step + 1, 20, f"Simulated step {step + 1}")
            if should_cancel and should_cancel():
                return {"experiment_id": kwargs["experiment_id"], "status": "cancelled"}
            time.sleep(0.03)
        return {"experiment_id": kwargs["experiment_id"], "status": "completed", "total_runtime_s": 0.6}

    loop = QEventLoop()
    outcomes: dict = {}

    runner.run_cancelled.connect(lambda s: (outcomes.setdefault("cancelled", s), loop.quit()))
    runner.run_failed.connect(lambda e: (outcomes.setdefault("failed", e), loop.quit()))
    QTimer.singleShot(80, runner.cancel_active_run)
    QTimer.singleShot(5000, loop.quit)

    with patch("scripts.run_local_replication.run_local_experiment", side_effect=_fake_slow_experiment):
        runner.start_local_run(
            experiment_id="pytest_cancel_check",
            profile_name="local_adapted",
            db_name_override="agent_om_cancel_test",
        )
        loop.exec()
        qapp.processEvents()

    assert "cancelled" in outcomes
    assert outcomes["cancelled"]["status"] == "cancelled"


def test_light_theme_palette_and_accessibility_tokens(qapp: QApplication) -> None:
    from PySide6.QtGui import QPalette
    from src.gui.styles import PALETTE

    state = WorkbenchState()
    win = MainWindow(state=state)
    win.show()
    qapp.processEvents()

    pal = qapp.palette()
    assert pal.color(QPalette.Window).name().upper() == PALETTE.bg_main
    assert pal.color(QPalette.Base).name().upper() == PALETTE.surface_primary
    assert pal.color(QPalette.Text).name().upper() == PALETTE.text_primary
    assert pal.color(QPalette.Highlight).name().upper() == PALETTE.selection_bg

    for idx, expected_title in enumerate(win.NAV_ITEMS):
        win.navigate_to(idx)
        qapp.processEvents()
        assert win.lbl_current_page.text() == expected_title

    win.close()
    qapp.processEvents()
