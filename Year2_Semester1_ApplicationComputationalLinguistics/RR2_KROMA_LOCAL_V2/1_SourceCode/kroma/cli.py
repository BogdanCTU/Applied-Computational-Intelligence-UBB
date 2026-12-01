"""Command line interface for KROMA Local experiments."""

import argparse
import json
import sys

from kroma.config.constants import (
    DEFAULT_CONFIDENCE_THRESHOLD,
    DEFAULT_CONTEXT_LENGTH,
    DEFAULT_MAX_TOKENS,
    DEFAULT_OLLAMA_TIMEOUT,
    DEFAULT_OLLAMA_URL,
    DEFAULT_TEMPERATURE,
    EVAL_SIZE_FRACTIONS,
    N_SHOT_DEMO,
)


def _add_run_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--method_config", required=False, default=None)
    parser.add_argument("--llm", required=False, default=None)
    parser.add_argument("--dataset", required=False, default=None, help="Dataset config key (e.g. demo_small, mouse_human)")
    parser.add_argument("--model", required=False, default=None, help="Local Ollama model name (<=4B parameters)")
    parser.add_argument("--backend", required=False, default=None, help="Chat backend override (default: ollama)")
    parser.add_argument("--ollama-url", dest="ollama_url", default=DEFAULT_OLLAMA_URL)
    parser.add_argument("--size", choices=list(EVAL_SIZE_FRACTIONS), default="full")
    parser.add_argument("--max-pairs", dest="max_pairs", type=int, default=None)
    parser.add_argument("--confidence-threshold", dest="confidence_threshold", type=float, default=DEFAULT_CONFIDENCE_THRESHOLD)
    parser.add_argument("--n-shot", dest="n_shot", type=int, default=N_SHOT_DEMO)
    parser.add_argument("--temperature", type=float, default=DEFAULT_TEMPERATURE)
    parser.add_argument("--context-length", dest="context_length", type=int, default=DEFAULT_CONTEXT_LENGTH)
    parser.add_argument("--max-tokens", dest="max_tokens", type=int, default=DEFAULT_MAX_TOKENS)
    parser.add_argument("--timeout", type=int, default=DEFAULT_OLLAMA_TIMEOUT)
    parser.add_argument("--no-knowledge-retrieval", dest="no_knowledge_retrieval", action="store_true")
    parser.add_argument("--no-refinement", dest="no_refinement", action="store_true")
    parser.add_argument("--no-resume", dest="no_resume", action="store_true")
    parser.add_argument("--online-kb", dest="online_kb", action="store_true", help="Allow live SPARQL/ConceptNet queries if missing locally")
    parser.add_argument("--offline", action="store_true", help="Enforce strictly offline knowledge lookup (default)")
    parser.add_argument("--reasoning", action="store_true")
    parser.add_argument("--baseline", action="store_true")
    parser.add_argument("--active_learning", action="store_true")
    parser.add_argument("--compare_models", action="store_true")
    parser.add_argument("--bisim", action="store_true")
    parser.add_argument("--debate", action="store_true")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="kroma",
        description="Evaluate KROMA Local ontology matching with Ollama",
    )
    sub = parser.add_subparsers(dest="command")

    run = sub.add_parser("run", help="Run an ontology matching experiment")
    _add_run_args(run)

    check = sub.add_parser("check-ollama", help="Verify local Ollama service and eligible <=4B models")
    check.add_argument("--ollama-url", dest="ollama_url", default=DEFAULT_OLLAMA_URL)

    models_cmd = sub.add_parser("list-models", help="List installed Ollama models and parameter eligibility")
    models_cmd.add_argument("--ollama-url", dest="ollama_url", default=DEFAULT_OLLAMA_URL)
    return parser


def build_run_parser() -> argparse.ArgumentParser:
    """Parser used by `kroma run` and by flat original CLI flags."""
    parser = argparse.ArgumentParser(
        prog="kroma",
        description="Evaluate KROMA Local ontology matching with Ollama",
    )
    _add_run_args(parser)
    return parser


class RunCommand:
    """Command that executes one matching experiment."""

    def __init__(self, args):
        self.args = args

    def execute(self) -> dict:
        if not self.args.method_config and not self.args.dataset:
            raise SystemExit("Provide either --method_config and --llm, or --dataset (e.g. --dataset demo_small).")
        from kroma.pipeline import MatchingRun

        result = MatchingRun(self.args).execute()
        print(json.dumps(result["metrics"], indent=2))
        print(f"Summary artifact: {result['artifacts']['summary']}")
        return result


def _cmd_check_ollama(ollama_url: str, verbose: bool = True) -> int:
    from kroma.model_providers.ollama_provider import check_ollama_health, list_ollama_models

    health = check_ollama_health(ollama_url)
    if not health["ok"]:
        print(json.dumps(health, indent=2))
        return 1
    eligible, rejected = list_ollama_models(ollama_url)
    payload = {
        "health": health,
        "eligible_models": [m.to_dict() for m in eligible],
        "rejected_models": [m.to_dict() for m in rejected],
    }
    if verbose:
        print(json.dumps(payload, indent=2))
    return 0


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    if not argv or argv[0] in ("-h", "--help"):
        build_parser().print_help()
        return 0
    if argv[0] == "run":
        args = build_parser().parse_args(argv)
        RunCommand(args).execute()
        return 0
    if argv[0] in ("check-ollama", "list-models"):
        args = build_parser().parse_args(argv)
        return _cmd_check_ollama(args.ollama_url)

    args = build_run_parser().parse_args(argv)
    RunCommand(args).execute()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
