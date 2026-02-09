# AI Model Configuration
# Edit these settings to change the validation behavior

# Validation Mode Options:
# - "local": Use local validation (no AI model)
# - "ai": Use AI model validation
# - "lambda": Use AWS Lambda validation
VALIDATION_MODE = "lambda"

# AI Model Options:
# OpenAI Models:
# - "gpt-4"
# - "gpt-4-turbo" 
# - "gpt-3.5-turbo"
# - "gpt-3.5-turbo-16k"

# Anthropic Claude Models:
# - "claude-3-sonnet-20240229"
# - "claude-3-haiku-20240307"
# - "claude-3-opus-20240229"

AI_MODEL = "lambda"

# Prompt file location
PROMPT_FILE = "validation_prompt.txt"

# API Keys (set these as environment variables)
# For OpenAI: export OPENAI_API_KEY="your-key-here"
# For Anthropic: export ANTHROPIC_API_KEY="your-key-here"

# Available models by provider
AVAILABLE_MODELS = {
    "openai": [
        "gpt-4",
        "gpt-4-turbo", 
        "gpt-3.5-turbo",
        "gpt-3.5-turbo-16k"
    ],
    "anthropic": [
        "claude-3-sonnet-20240229",
        "claude-3-haiku-20240307", 
        "claude-3-opus-20240229"
    ]
}