using System.Text.Json.Serialization;

namespace RoslynPreprocessor.Models;

public sealed class NormalizationOptions
{
    [JsonPropertyName("strip_comments")]
    public bool StripComments { get; set; } = true;

    [JsonPropertyName("collapse_whitespace")]
    public bool CollapseWhitespace { get; set; } = true;

    [JsonPropertyName("abstract_string_literals")]
    public bool AbstractStringLiterals { get; set; } = true;

    [JsonPropertyName("abstract_numeric_literals")]
    public bool AbstractNumericLiterals { get; set; } = true;

    [JsonPropertyName("preserve_special_literals")]
    public bool PreserveSpecialLiterals { get; set; } = true;

    [JsonPropertyName("preserve_identifiers")]
    public bool PreserveIdentifiers { get; set; } = true;

    [JsonPropertyName("preserve_api_names")]
    public bool PreserveApiNames { get; set; } = true;

    [JsonPropertyName("preserve_type_names")]
    public bool PreserveTypeNames { get; set; } = true;
}

public sealed class FileAnalysisRequest
{
    [JsonPropertyName("request_id")]
    public string? RequestId { get; set; }

    [JsonPropertyName("mode")]
    public string Mode { get; set; } = "file"; // standalone_method | method_snippet | full_class | source_file | file | csproj | sln

    [JsonPropertyName("file_path")]
    public string FilePath { get; set; } = "Input.cs";

    [JsonPropertyName("source_code")]
    public string SourceCode { get; set; } = string.Empty;

    [JsonPropertyName("include_tests")]
    public bool IncludeTests { get; set; } = false;

    [JsonPropertyName("enable_net_analyzers")]
    public bool EnableNetAnalyzers { get; set; } = true;

    [JsonPropertyName("normalization")]
    public NormalizationOptions? Normalization { get; set; }
}

public sealed class SyntaxErrorInfo
{
    [JsonPropertyName("id")]
    public string Id { get; set; } = string.Empty;

    [JsonPropertyName("line")]
    public int Line { get; set; }

    [JsonPropertyName("column")]
    public int Column { get; set; }

    [JsonPropertyName("message")]
    public string Message { get; set; } = string.Empty;
}

public sealed class DeterministicFindingRecord
{
    [JsonPropertyName("rule_id")]
    public string RuleId { get; set; } = string.Empty;

    [JsonPropertyName("category")]
    public string Category { get; set; } = string.Empty;

    [JsonPropertyName("severity")]
    public string Severity { get; set; } = "WARNING";

    [JsonPropertyName("file_path")]
    public string FilePath { get; set; } = string.Empty;

    [JsonPropertyName("line")]
    public int Line { get; set; }

    [JsonPropertyName("start_line")]
    public int StartLine { get; set; }

    [JsonPropertyName("end_line")]
    public int EndLine { get; set; }

    [JsonPropertyName("column")]
    public int Column { get; set; } = 1;

    [JsonPropertyName("message")]
    public string Message { get; set; } = string.Empty;

    [JsonPropertyName("evidence")]
    public string Evidence { get; set; } = string.Empty;

    [JsonPropertyName("analyzer_source")]
    public string AnalyzerSource { get; set; } = "roslyn_syntax_analyzer";

    [JsonPropertyName("requires_semantic")]
    public bool RequiresSemantic { get; set; }
}

public sealed class AnalysisContextInfo
{
    [JsonPropertyName("semantic_level")]
    public string SemanticLevel { get; set; } = "syntax_only";

    [JsonPropertyName("semantic_model_available")]
    public bool SemanticModelAvailable { get; set; }

    [JsonPropertyName("msbuild_loaded")]
    public bool MsbuildLoaded { get; set; }

    [JsonPropertyName("net_analyzers_available")]
    public bool NetAnalyzersAvailable { get; set; }

    [JsonPropertyName("project_references_resolved")]
    public bool ProjectReferencesResolved { get; set; }

    [JsonPropertyName("unresolved_symbol_ratio")]
    public double UnresolvedSymbolRatio { get; set; } = 1.0;

    [JsonPropertyName("compilation_error_count")]
    public int CompilationErrorCount { get; set; }

    [JsonPropertyName("synthetic_wrapper_used")]
    public bool SyntheticWrapperUsed { get; set; }

    [JsonPropertyName("project_name")]
    public string? ProjectName { get; set; }

    [JsonPropertyName("target_framework")]
    public string? TargetFramework { get; set; }

    [JsonPropertyName("solution_path")]
    public string? SolutionPath { get; set; }

    [JsonPropertyName("notes")]
    public List<string> Notes { get; set; } = new();
}

public sealed class ClassAnalysisRecord
{
    [JsonPropertyName("file_path")]
    public string FilePath { get; set; } = string.Empty;

    [JsonPropertyName("class_name")]
    public string ClassName { get; set; } = string.Empty;

    [JsonPropertyName("type_kind")]
    public string TypeKind { get; set; } = "class";

    [JsonPropertyName("start_line")]
    public int StartLine { get; set; }

    [JsonPropertyName("end_line")]
    public int EndLine { get; set; }

    [JsonPropertyName("implements_idisposable")]
    public bool ImplementsIDisposable { get; set; }

    [JsonPropertyName("disposable_field_names")]
    public List<string> DisposableFieldNames { get; set; } = new();

    [JsonPropertyName("undisposed_disposable_fields")]
    public List<string> UndisposedDisposableFields { get; set; } = new();

    [JsonPropertyName("field_count")]
    public int FieldCount { get; set; }

    [JsonPropertyName("property_count")]
    public int PropertyCount { get; set; }

    [JsonPropertyName("method_count")]
    public int MethodCount { get; set; }

    [JsonPropertyName("constructor_count")]
    public int ConstructorCount { get; set; }

    [JsonPropertyName("class_findings")]
    public List<DeterministicFindingRecord> ClassFindings { get; set; } = new();

    [JsonPropertyName("class_metrics")]
    public Dictionary<string, double> ClassMetrics { get; set; } = new();
}

public sealed class MethodAnalysisRecord
{
    [JsonPropertyName("file_path")]
    public string FilePath { get; set; } = string.Empty;

    [JsonPropertyName("class_name")]
    public string ClassName { get; set; } = string.Empty;

    [JsonPropertyName("type_kind")]
    public string TypeKind { get; set; } = "class";

    [JsonPropertyName("member_kind")]
    public string MemberKind { get; set; } = "method";

    [JsonPropertyName("method_name")]
    public string MethodName { get; set; } = string.Empty;

    [JsonPropertyName("method_signature")]
    public string MethodSignature { get; set; } = string.Empty;

    [JsonPropertyName("start_line")]
    public int StartLine { get; set; }

    [JsonPropertyName("end_line")]
    public int EndLine { get; set; }

    [JsonPropertyName("start_column")]
    public int StartColumn { get; set; } = 1;

    [JsonPropertyName("end_column")]
    public int EndColumn { get; set; } = 1;

    [JsonPropertyName("is_constructor")]
    public bool IsConstructor { get; set; }

    [JsonPropertyName("is_static")]
    public bool IsStatic { get; set; }

    [JsonPropertyName("is_async")]
    public bool IsAsync { get; set; }

    [JsonPropertyName("is_generic")]
    public bool IsGeneric { get; set; }

    [JsonPropertyName("is_expression_bodied")]
    public bool IsExpressionBodied { get; set; }

    [JsonPropertyName("has_syntax_errors")]
    public bool HasSyntaxErrors { get; set; }

    [JsonPropertyName("raw_source")]
    public string RawSource { get; set; } = string.Empty;

    [JsonPropertyName("normalized_source")]
    public string NormalizedSource { get; set; } = string.Empty;

    [JsonPropertyName("structural_hash")]
    public string StructuralHash { get; set; } = string.Empty;

    [JsonPropertyName("tokens_normalized")]
    public List<string> TokensNormalized { get; set; } = new();

    [JsonPropertyName("api_calls")]
    public List<string> ApiCalls { get; set; } = new();

    [JsonPropertyName("ast_patterns")]
    public List<string> AstPatterns { get; set; } = new();

    [JsonPropertyName("lexical_metrics")]
    public Dictionary<string, double> LexicalMetrics { get; set; } = new();

    [JsonPropertyName("ast_metrics")]
    public Dictionary<string, double> AstMetrics { get; set; } = new();

    [JsonPropertyName("cfg_metrics")]
    public Dictionary<string, double> CfgMetrics { get; set; } = new();

    [JsonPropertyName("dfg_metrics")]
    public Dictionary<string, double> DfgMetrics { get; set; } = new();

    [JsonPropertyName("structural_metrics")]
    public Dictionary<string, double> StructuralMetrics { get; set; } = new();

    [JsonPropertyName("defect_pattern_metrics")]
    public Dictionary<string, double> DefectPatternMetrics { get; set; } = new();

    [JsonPropertyName("semantic_metrics")]
    public Dictionary<string, double> SemanticMetrics { get; set; } = new();

    [JsonPropertyName("deterministic_findings")]
    public List<DeterministicFindingRecord> DeterministicFindings { get; set; } = new();

    [JsonPropertyName("analysis_context")]
    public AnalysisContextInfo? AnalysisContext { get; set; }

    [JsonPropertyName("extraction_warnings")]
    public List<string> ExtractionWarnings { get; set; } = new();
}

public sealed class FileAnalysisResponse
{
    [JsonPropertyName("request_id")]
    public string? RequestId { get; set; }

    [JsonPropertyName("success")]
    public bool Success { get; set; }

    [JsonPropertyName("analysis_mode")]
    public string AnalysisMode { get; set; } = "source_file";

    [JsonPropertyName("analyzer_version")]
    public string AnalyzerVersion { get; set; } = "roslyn-v7.0.0";

    [JsonPropertyName("file_path")]
    public string FilePath { get; set; } = string.Empty;

    [JsonPropertyName("has_syntax_errors")]
    public bool HasSyntaxErrors { get; set; }

    [JsonPropertyName("syntax_error_count")]
    public int SyntaxErrorCount { get; set; }

    [JsonPropertyName("syntax_errors")]
    public List<SyntaxErrorInfo> SyntaxErrors { get; set; } = new();

    [JsonPropertyName("semantic_model_available")]
    public bool SemanticModelAvailable { get; set; }

    [JsonPropertyName("analysis_context")]
    public AnalysisContextInfo AnalysisContext { get; set; } = new();

    [JsonPropertyName("classes")]
    public List<ClassAnalysisRecord> Classes { get; set; } = new();

    [JsonPropertyName("methods")]
    public List<MethodAnalysisRecord> Methods { get; set; } = new();

    [JsonPropertyName("analyzed_files")]
    public List<string> AnalyzedFiles { get; set; } = new();

    [JsonPropertyName("project_summaries")]
    public List<Dictionary<string, object>> ProjectSummaries { get; set; } = new();

    [JsonPropertyName("error_message")]
    public string? ErrorMessage { get; set; }
}
