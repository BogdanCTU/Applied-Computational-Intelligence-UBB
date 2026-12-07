"""Typed preprocessing data contracts between RoslynPreprocessor and Python (v7.0.0 compatible)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class SyntaxErrorDetail(BaseModel):
    """Single C# compiler syntax diagnostic."""

    id: str = ""
    line: int = 1
    column: int = 1
    message: str = ""


class DeterministicFinding(BaseModel):
    """Single deterministic Roslyn/NetAnalyzers defect finding with location and evidence."""

    rule_id: str
    category: str = ""
    severity: str = "WARNING"
    file_path: str = ""
    line: int = 1
    start_line: int = 1
    end_line: int = 1
    column: int = 1
    message: str = ""
    evidence: str = ""
    analyzer_source: str = "roslyn_syntax_analyzer"
    requires_semantic: bool = False


class AnalysisContext(BaseModel):
    """Explicit analysis mode & compilation context availability metadata."""

    semantic_level: str = "syntax_only"
    semantic_model_available: bool = False
    msbuild_loaded: bool = False
    net_analyzers_available: bool = False
    project_references_resolved: bool = False
    unresolved_symbol_ratio: float = 1.0
    compilation_error_count: int = 0
    synthetic_wrapper_used: bool = False
    project_name: str | None = None
    target_framework: str | None = None
    solution_path: str | None = None
    notes: list[str] = Field(default_factory=list)


class ClassAnalysis(BaseModel):
    """Class-level Roslyn summary including IDisposable lifecycle & cross-method findings."""

    file_path: str = ""
    class_name: str = ""
    type_kind: str = "class"
    start_line: int = 1
    end_line: int = 1
    implements_idisposable: bool = False
    disposable_field_names: list[str] = Field(default_factory=list)
    undisposed_disposable_fields: list[str] = Field(default_factory=list)
    field_count: int = 0
    property_count: int = 0
    method_count: int = 0
    constructor_count: int = 0
    class_findings: list[DeterministicFinding] = Field(default_factory=list)
    class_metrics: dict[str, float] = Field(default_factory=dict)


class MethodAnalysis(BaseModel):
    """Roslyn-extracted C# method/member representation and feature dictionaries."""

    file_path: str = ""
    class_name: str
    type_kind: str = "class"
    member_kind: str = "method"
    method_name: str
    method_signature: str
    start_line: int = 1
    end_line: int = 1
    start_column: int = 1
    end_column: int = 1
    is_constructor: bool = False
    is_static: bool = False
    is_async: bool = False
    is_generic: bool = False
    is_expression_bodied: bool = False
    has_syntax_errors: bool = False
    raw_source: str = ""
    normalized_source: str = ""
    structural_hash: str = ""
    tokens_normalized: list[str] = Field(default_factory=list)
    api_calls: list[str] = Field(default_factory=list)
    ast_patterns: list[str] = Field(default_factory=list)
    lexical_metrics: dict[str, float] = Field(default_factory=dict)
    ast_metrics: dict[str, float] = Field(default_factory=dict)
    cfg_metrics: dict[str, float] = Field(default_factory=dict)
    dfg_metrics: dict[str, float] = Field(default_factory=dict)
    structural_metrics: dict[str, float] = Field(default_factory=dict)
    defect_pattern_metrics: dict[str, float] = Field(default_factory=dict)
    semantic_metrics: dict[str, float] = Field(default_factory=dict)
    deterministic_findings: list[DeterministicFinding] = Field(default_factory=list)
    analysis_context: AnalysisContext | None = None
    extraction_warnings: list[str] = Field(default_factory=list)


class FileAnalysisResult(BaseModel):
    """Complete Roslyn analysis response for a method, class, .cs file, .csproj, or .sln."""

    request_id: str | None = None
    success: bool
    analysis_mode: str = "source_file"
    analyzer_version: str = "roslyn-v7.0.0"
    file_path: str = "Input.cs"
    has_syntax_errors: bool = False
    syntax_error_count: int = 0
    syntax_errors: list[SyntaxErrorDetail] = Field(default_factory=list)
    semantic_model_available: bool = False
    analysis_context: AnalysisContext = Field(default_factory=AnalysisContext)
    classes: list[ClassAnalysis] = Field(default_factory=list)
    methods: list[MethodAnalysis] = Field(default_factory=list)
    analyzed_files: list[str] = Field(default_factory=list)
    project_summaries: list[dict[str, Any]] = Field(default_factory=list)
    error_message: str | None = None
