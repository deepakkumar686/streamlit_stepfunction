#!/usr/bin/env python3
"""
Model Switcher for AI Validation
This script helps you easily switch between different AI models and validation modes.
"""

import os
import sys

def show_available_models():
    """Display available models"""
    print("\n=== Available AI Models ===")
    print("\nOpenAI Models:")
    print("  - gpt-4")
    print("  - gpt-4-turbo")
    print("  - gpt-3.5-turbo")
    print("  - gpt-3.5-turbo-16k")
    
    print("\nAnthropic Claude Models:")
    print("  - claude-3-sonnet-20240229")
    print("  - claude-3-haiku-20240307")
    print("  - claude-3-opus-20240229")
    
    print("\nOther Options:")
    print("  - local (no AI model, local validation only)")
    print("  - lambda (AWS Lambda validation)")

def update_config(validation_mode, ai_model):
    """Update the config.py file with new settings"""
    config_content = f'''# AI Model Configuration
# Edit these settings to change the validation behavior

# Validation Mode Options:
# - "local": Use local validation (no AI model)
# - "ai": Use AI model validation
# - "lambda": Use AWS Lambda validation
VALIDATION_MODE = "{validation_mode}"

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

AI_MODEL = "{ai_model}"

# Prompt file location
PROMPT_FILE = "validation_prompt.txt"

# API Keys (set these as environment variables)
# For OpenAI: export OPENAI_API_KEY="your-key-here"
# For Anthropic: export ANTHROPIC_API_KEY="your-key-here"

# Available models by provider
AVAILABLE_MODELS = {{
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
}}'''
    
    with open("config.py", "w") as f:
        f.write(config_content)
    
    print(f"✅ Configuration updated!")
    print(f"   Validation Mode: {validation_mode}")
    print(f"   AI Model: {ai_model}")

def main():
    print("🤖 AI Model Switcher")
    print("=" * 50)
    
    show_available_models()
    
    print("\n" + "=" * 50)
    print("Current Configuration:")
    
    try:
        from config import VALIDATION_MODE, AI_MODEL
        print(f"   Validation Mode: {VALIDATION_MODE}")
        print(f"   AI Model: {AI_MODEL}")
    except ImportError:
        print("   No config.py found - using defaults")
        VALIDATION_MODE = "local"
        AI_MODEL = "gpt-4"
    
    print("\n" + "=" * 50)
    print("Quick Options:")
    print("1. Switch to GPT-4")
    print("2. Switch to Claude-3 Sonnet")
    print("3. Switch to Local validation")
    print("4. Switch to AWS Lambda")
    print("5. Custom configuration")
    print("6. Show current status")
    print("0. Exit")
    
    while True:
        try:
            choice = input("\nEnter your choice (0-6): ").strip()
            
            if choice == "0":
                print("Goodbye! 👋")
                break
            elif choice == "1":
                update_config("ai", "gpt-4")
                break
            elif choice == "2":
                update_config("ai", "claude-3-sonnet-20240229")
                break
            elif choice == "3":
                update_config("local", "local")
                break
            elif choice == "4":
                update_config("lambda", "lambda")
                break
            elif choice == "5":
                print("\nCustom Configuration:")
                validation_mode = input("Enter validation mode (local/ai/lambda): ").strip().lower()
                if validation_mode == "ai":
                    ai_model = input("Enter AI model name: ").strip()
                else:
                    ai_model = validation_mode
                update_config(validation_mode, ai_model)
                break
            elif choice == "6":
                show_available_models()
                print("\nCurrent Configuration:")
                try:
                    from config import VALIDATION_MODE, AI_MODEL
                    print(f"   Validation Mode: {VALIDATION_MODE}")
                    print(f"   AI Model: {AI_MODEL}")
                except ImportError:
                    print("   No config.py found")
            else:
                print("❌ Invalid choice. Please enter 0-6.")
                
        except KeyboardInterrupt:
            print("\n\nGoodbye! 👋")
            break
        except Exception as e:
            print(f"❌ Error: {e}")

if __name__ == "__main__":
    main()
