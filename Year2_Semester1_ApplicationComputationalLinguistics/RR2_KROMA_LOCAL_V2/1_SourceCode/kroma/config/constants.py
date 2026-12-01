# Default local models and endpoints
DEFAULT_CHAT_BACKEND = "ollama"
DEFAULT_CHAT_MODEL = "qwen2.5:3b"
DEFAULT_EMBED_MODEL = "allenai/scibert_scivocab_uncased"
DEFAULT_OLLAMA_URL = "http://localhost:11434"

# Strict local parameter limit (4 billion parameters)
MAX_LOCAL_LLM_PARAMETERS = 4_000_000_000

# Confidence threshold from KROMA paper Section 6.1 / Appendix C
DEFAULT_CONFIDENCE_THRESHOLD = 8.5

# Deterministic generation settings from KROMA paper Section 6.1
DEFAULT_TEMPERATURE = 0.3
DEFAULT_CONTEXT_LENGTH = 4096
DEFAULT_MAX_TOKENS = 1024
DEFAULT_OLLAMA_TIMEOUT = 120

# Total number of tokens
TOTAL_TOKENS_LIMIT = 8000
CHARS_PER_TOKEN = 4

RANDOM_SEED = 42
N_SHOT_DEMO = 5
RETRIEVAL_TOP_K = 3
DICT_QUERY_TOP_K = 3
CONCEPTNET_TOP_K = 5
OFFLINE_REFINE_EVERY = 5
RETRY_ATTEMPTS = 3
RETRY_BACKOFF_SECONDS = 0.5

EVAL_SIZE_FRACTIONS = {
    "xsmall": 0.2,
    "small": 0.4,
    "medium": 0.6,
    "large": 0.8,
    "full": 1.0,
}

NODE2VEC_DEFAULTS = {
    "dimensions": 128,
    "walk_length": 30,
    "num_walks": 200,
    "p": 1,
    "q": 1,
    "workers": 4,
    "seed": RANDOM_SEED,
}

# Maximum token budget for cost normalization
N_TOKENS = 1_000_000

# Per-model cost metadata (costs are in $ per token; local Ollama models have 0.0 list cost)
METADATA = {
    "ollama": {},
    "huggingface": {
        "google/flan-t5-xxl": {"cost_per_input_token": 0.0, "cost_per_output_token": 0.0},
        "meta-llama/Llama-2-7b-hf": {"cost_per_input_token": 0.0, "cost_per_output_token": 0.0},
        "mosaicml/mpt-7b": {"cost_per_input_token": 0.0, "cost_per_output_token": 0.0},
    },
    "togetherai": {
        "google/gemma-2b-it": {"cost_per_input_token": 0.1 / N_TOKENS, "cost_per_output_token": 0.1 / N_TOKENS},
        "meta-llama/Llama-3.2-3B-Instruct-Turbo": {"cost_per_input_token": 0.06 / N_TOKENS, "cost_per_output_token": 0.06 / N_TOKENS},
        "mistralai/Mistral-7B-Instruct-v0.3": {"cost_per_input_token": 0.2 / N_TOKENS, "cost_per_output_token": 0.2 / N_TOKENS},
        "meta-llama-llama-2-70b-hf": {"cost_per_input_token": 0.9 / N_TOKENS, "cost_per_output_token": 0.9 / N_TOKENS},
        "meta-llama/Meta-Llama-3.1-70B-Instruct-Turbo": {"cost_per_input_token": 0.88 / N_TOKENS, "cost_per_output_token": 0.88 / N_TOKENS},
        "meta-llama/Llama-3.3-70B-Instruct-Turbo": {"cost_per_input_token": 0.88 / N_TOKENS, "cost_per_output_token": 0.88 / N_TOKENS},
        "meta-llama/Llama-3.3-70B-Instruct-Turbo-Free": {"cost_per_input_token": 0.0, "cost_per_output_token": 0.0},
        "Qwen/Qwen2.5-7B-Instruct-Turbo": {"cost_per_input_token": 0.3 / N_TOKENS, "cost_per_output_token": 0.3 / N_TOKENS},
        "deepseek-ai/DeepSeek-R1-Distill-Qwen-1.5B": {"cost_per_input_token": 0.18 / N_TOKENS, "cost_per_output_token": 0.18 / N_TOKENS},
        "deepseek-ai/DeepSeek-R1-Distill-Llama-70B-free": {"cost_per_input_token": 0.0, "cost_per_output_token": 0.0},
    },
    "openai": {
        "chatgpt-4o-latest": {"cost_per_input_token": 5.0 / N_TOKENS, "cost_per_output_token": 15.0 / N_TOKENS},
        "o3-mini": {"cost_per_input_token": 1.10 / N_TOKENS, "cost_per_output_token": 4.40 / N_TOKENS},
        "o1-mini": {"cost_per_input_token": 1.10 / N_TOKENS, "cost_per_output_token": 4.40 / N_TOKENS},
        "gpt-4o": {"cost_per_input_token": 2.5 / N_TOKENS, "cost_per_output_token": 10.0 / N_TOKENS},
        "gpt-4o-mini": {"cost_per_input_token": 0.15 / N_TOKENS, "cost_per_output_token": 0.6 / N_TOKENS},
        "gpt-3.5-turbo-0125": {"cost_per_input_token": 0.5 / N_TOKENS, "cost_per_output_token": 1.5 / N_TOKENS},
    },
}

SPARQLEndpoints = {
    "nell": "http://nell-ld.telecom-st-etienne.fr/sparql",
    "dbpedia": "https://dbpedia.org/sparql",
    "ncit": "https://shared.semantics.cancer.gov/sparql",
    "doid": "https://sparql.disease-ontology.org/",
    "snomed": "http://purl.bioontology.org/ontology/SNOMEDCT/",
    "fma": "http://bioportal.bioontology.org/ontologies/FMA_RadLex",
    "wikidata": "https://query.wikidata.org/bigdata/namespace/wdq/sparql?query={SPARQL}",
}
