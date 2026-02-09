import concurrent.futures
import csv
import json
import os
import time
from datetime import datetime
from typing import Dict, List

import boto3
import mysql.connector
from botocore.config import Config
from tqdm import tqdm

# AI Model imports (install with: pip install openai anthropic)
try:
    import openai
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False
    print("OpenAI not available. Install with: pip install openai")

try:
    import anthropic
    ANTHROPIC_AVAILABLE = True
except ImportError:
    ANTHROPIC_AVAILABLE = False
    print("Anthropic not available. Install with: pip install anthropic")


def load_validation_prompt(prompt_file: str = "validation_prompt.txt") -> str:
    """Load validation prompt from local file"""
    try:
        with open(prompt_file, 'r', encoding='utf-8') as f:
            return f.read()
    except FileNotFoundError:
        print(f"Warning: Prompt file '{prompt_file}' not found. Using default prompt.")
        return "You are an expert content validator for educational questions."


def validate_with_openai(content_json: dict, prompt: str, model: str = "gpt-4") -> dict:
    """Validate content using OpenAI models"""
    if not OPENAI_AVAILABLE:
        return {"error": "OpenAI not available. Install with: pip install openai"}
    
    try:
        client = openai.OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
        
        # Prepare the content for validation
        content_text = json.dumps(content_json, indent=2)
        
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": prompt},
                {"role": "user", "content": f"Please validate this content:\n\n{content_text}"}
            ],
            temperature=0.1,
            max_tokens=1000
        )
        
        return {
            "model_used": model,
            "response": response.choices[0].message.content,
            "success": True
        }
    except Exception as e:
        return {"error": f"OpenAI validation failed: {str(e)}", "success": False}


def validate_with_claude(content_json: dict, prompt: str, model: str = "claude-3-sonnet-20240229") -> dict:
    """Validate content using Anthropic Claude models"""
    if not ANTHROPIC_AVAILABLE:
        return {"error": "Anthropic not available. Install with: pip install anthropic"}
    
    try:
        client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
        
        # Prepare the content for validation
        content_text = json.dumps(content_json, indent=2)
        
        response = client.messages.create(
            model=model,
            max_tokens=1000,
            temperature=0.1,
            messages=[
                {"role": "user", "content": f"{prompt}\n\nContent to validate:\n{content_text}"}
            ]
        )
        
        return {
            "model_used": model,
            "response": response.content[0].text,
            "success": True
        }
    except Exception as e:
        return {"error": f"Claude validation failed: {str(e)}", "success": False}


def connect_to_db():
    """Connect to the database using credentials from .streamlit/secrets.toml"""
    from db_config import get_db_config  # single source of truth
    db_config = get_db_config()
    
    print(f"Attempting to connect to database:")
    print(f"  Host: {db_config['host']}")
    print(f"  User: {db_config['user']}")
    print(f"  Database: {db_config['database']}")

    try:
        connection = mysql.connector.connect(**db_config)
        print("✅ Successfully connected to database")
        return connection
    except mysql.connector.Error as err:
        print(f"❌ Error connecting to database: {err}")
        print(f"Error code: {err.errno}")
        print(f"Error message: {err.msg}")
        raise


def get_content_ids_to_validate(connection) -> List[str]:
    """Query the database to get content IDs that need validation"""
    cursor = connection.cursor(dictionary=True)
    results = []

    try:
        
        query = """
SELECT
    t2.id AS generated_content_id
FROM 
    alphacoachbot.content_gen_generated_content AS t2
JOIN
    alphacoachbot.content_gen_content_generator_configs AS t3
ON
    t2.content_generator_config_id = t3.id
JOIN
    alphacoachbot.content_gen_content_types AS t4	
ON
    t3.content_type_id = t4.id
WHERE
    t2.standard_id IN (
        select id from alphacoachbot.standards where external_id = 'CCSS.MATH.CONTENT.6.NS.C.6.C+2'
    )
    AND t2.status = 'active'
    #AND t4.external_id IN ('Multi Select Question','MCQ','Text Entry Question','Number Line Question','Drag and Drop Question','Graph Plot Points Question','Graph Based Question','Graph Line Inequality Question');

        """

        # First, let's check what content types exist for this standard
        test_query = """
        SELECT DISTINCT t4.external_id, COUNT(*) as count
        FROM alphacoachbot.content_gen_generated_content AS t2
        JOIN alphacoachbot.content_gen_content_generator_configs AS t3 ON t2.content_generator_config_id = t3.id
        JOIN alphacoachbot.content_gen_content_types AS t4 ON t3.content_type_id = t4.id
        WHERE t2.standard_id IN (
            select id from standards where external_id = 'CCSS.MATH.CONTENT.6.NS.C.6.C+2'
        )
        AND t2.status = 'active'
        GROUP BY t4.external_id
        ORDER BY count DESC
        """
        cursor.execute(test_query)
        test_results = cursor.fetchall()
        print(f"🔍 Available content types for CCSS.MATH.CONTENT.6.NS.C.6.C+2:")
        for row in test_results:
            print(f"   - {row['external_id']}: {row['count']} items")
        
        cursor.execute(query)
        results = cursor.fetchall()
        print(f"🔍 Main query returned {len(results)} rows")
        if results:
            print(f"First row keys: {list(results[0].keys())}")
    finally:
        cursor.close()

    return [row["generated_content_id"] for row in results]


def get_content_data(connection, content_ids: List[str]) -> List[Dict]:
    """Get the actual content data for validation"""
    cursor = connection.cursor(dictionary=True)
    results = []
    
    try:
        # Create placeholders for the IN clause
        placeholders = ','.join(['%s'] * len(content_ids))
        
        query = f"""
            SELECT 
                t2.id,
                t2.content,
                t4.external_id as content_type
            FROM 
                alphacoachbot.content_gen_generated_content AS t2
            JOIN
                alphacoachbot.content_gen_content_generator_configs AS t3
            ON
                t2.content_generator_config_id = t3.id
            JOIN
                alphacoachbot.content_gen_content_types AS t4	
            ON
                t3.content_type_id = t4.id
            WHERE
                t2.id IN ({placeholders})
        """
        
        cursor.execute(query, content_ids)
        results = cursor.fetchall()
    finally:
        cursor.close()
    
    return results


def validate_content_locally(content_data: List[Dict], prompt: str) -> List[Dict]:
    """Perform local validation using the provided prompt"""
    validation_results = []
    
    for content in content_data:
        try:
            # Parse the content JSON
            content_json = json.loads(content["content"]) if content["content"] else {}
            
            # Basic validation logic (you can enhance this)
            validation_passed = True
            validation_notes = []
            
            # Check if content has required fields for MCQ
            if content.get("content_type") == "MCQ":
                if not content_json.get("question"):
                    validation_passed = False
                    validation_notes.append("Missing question text")
                
                if not content_json.get("options") or len(content_json.get("options", [])) < 2:
                    validation_passed = False
                    validation_notes.append("Missing or insufficient answer options")
                
                if not content_json.get("correct_answer"):
                    validation_passed = False
                    validation_notes.append("Missing correct answer")
            
            # Create validation result
            validation_result = {
                "contentId": content["id"],
                "passed": validation_passed,
                "validatorId": "Local_MCQ_Validator",
                "validatorResponse": {
                    "content_id": content["id"],
                    "content_type": content.get("content_type", ""),
                    "validation_notes": validation_notes if validation_notes else ["Content structure is valid"],
                    "question_preview": content_json.get("question", "")[:100] + "..." if content_json.get("question") else "No question found",
                    "options_count": len(content_json.get("options", [])),
                    "has_correct_answer": bool(content_json.get("correct_answer")),
                    "prompt_used": prompt[:100] + "..." if len(prompt) > 100 else prompt
                }
            }
            validation_results.append(validation_result)
            
        except json.JSONDecodeError as e:
            # Handle invalid JSON
            validation_result = {
                "contentId": content["id"],
                "passed": False,
                "validatorId": "Local_MCQ_Validator",
                "validatorResponse": {
                    "content_id": content["id"],
                    "content_type": content.get("content_type", ""),
                    "validation_notes": [f"Invalid JSON content: {str(e)}"],
                    "prompt_used": prompt[:100] + "..." if len(prompt) > 100 else prompt
                }
            }
            validation_results.append(validation_result)
    
    return validation_results


def validate_content_with_ai(content_data: List[Dict], prompt: str, ai_model: str = "local") -> List[Dict]:
    """Validate content using AI models"""
    validation_results = []
    
    for content in content_data:
        try:
            # Parse the content JSON
            content_json = json.loads(content["content"]) if content["content"] else {}
            
            # Call appropriate AI model
            if ai_model.startswith("gpt"):
                ai_response = validate_with_openai(content_json, prompt, ai_model)
            elif ai_model.startswith("claude"):
                ai_response = validate_with_claude(content_json, prompt, ai_model)
            else:
                # Fallback to local validation
                ai_response = {"error": f"Unknown model: {ai_model}", "success": False}
            
            # Process AI response
            if ai_response.get("success"):
                # Parse AI response to determine if content matches criteria
                response_text = ai_response.get("response", "").lower()
                
                # Check if AI found matching content (basic keyword matching)
                # You can enhance this logic based on your specific prompt
                validation_passed = "answer" in response_text and "no" in response_text and "correct" in response_text and "true" in response_text
                
                validation_result = {
                    "contentId": content["id"],
                    "passed": validation_passed,
                    "validatorId": f"AI_Validator_{ai_model}",
                    "validatorResponse": {
                        "content_id": content["id"],
                        "content_type": content.get("content_type", ""),
                        "ai_model": ai_response.get("model_used", ai_model),
                        "ai_response": ai_response.get("response", ""),
                        "validation_notes": ["AI validation completed"] if validation_passed else ["Content does not match criteria"],
                        "prompt_used": prompt[:100] + "..." if len(prompt) > 100 else prompt
                    }
                }
            else:
                # AI validation failed
                validation_result = {
                    "contentId": content["id"],
                    "passed": False,
                    "validatorId": f"AI_Validator_{ai_model}",
                    "validatorResponse": {
                        "content_id": content["id"],
                        "content_type": content.get("content_type", ""),
                        "ai_model": ai_model,
                        "error": ai_response.get("error", "Unknown error"),
                        "validation_notes": ["AI validation failed"],
                        "prompt_used": prompt[:100] + "..." if len(prompt) > 100 else prompt
                    }
                }
            
            validation_results.append(validation_result)
            
        except json.JSONDecodeError as e:
            # Handle invalid JSON
            validation_result = {
                "contentId": content["id"],
                "passed": False,
                "validatorId": f"AI_Validator_{ai_model}",
                "validatorResponse": {
                    "content_id": content["id"],
                    "content_type": content.get("content_type", ""),
                    "ai_model": ai_model,
                    "error": f"Invalid JSON content: {str(e)}",
                    "validation_notes": ["Invalid JSON content"],
                    "prompt_used": prompt[:100] + "..." if len(prompt) > 100 else prompt
                }
            }
            validation_results.append(validation_result)
    
    return validation_results


def get_lambda_function_info(lambda_client, function_name: str):
    """Get information about the Lambda function including model details"""
    try:
        response = lambda_client.get_function(FunctionName=function_name)
        function_info = response.get('Configuration', {})
        
        print(f"🔍 Lambda Function Information:")
        print(f"   Function Name: {function_info.get('FunctionName', 'Unknown')}")
        print(f"   Runtime: {function_info.get('Runtime', 'Unknown')}")
        print(f"   Last Modified: {function_info.get('LastModified', 'Unknown')}")
        print(f"   Description: {function_info.get('Description', 'No description')}")
        
        # Check environment variables for model info
        env_vars = function_info.get('Environment', {}).get('Variables', {})
        if env_vars:
            print(f"   Environment Variables:")
            for key, value in env_vars.items():
                print(f"     {key}: {value}")
                if 'model' in key.lower() or 'version' in key.lower() or 'llm' in key.lower():
                    print(f"       ⭐ MODEL-RELATED: {key} = {value}")
        
        # Try to get recent logs to see which model is actually being used
        try:
            print(f"\n🔍 Checking recent Lambda logs for model usage...")
            log_response = lambda_client.get_function_logs(
                FunctionName=function_name,
                MaxItems=10
            )
            if 'logEvents' in log_response:
                print(f"   Recent log events found: {len(log_response['logEvents'])}")
                for i, event in enumerate(log_response['logEvents'][:5]):  # Show first 5
                    message = event.get('message', '')
                    if any(keyword in message.lower() for keyword in ['model', 'gpt', 'claude', 'openai', 'anthropic']):
                        print(f"     📝 Log {i+1}: {message[:200]}...")
            else:
                print("   No recent logs found")
        except Exception as log_error:
            print(f"   ⚠️  Could not fetch logs: {log_error}")
        
        return function_info
    except Exception as e:
        print(f"❌ Could not get Lambda function info: {e}")
        return None


def invoke_lambda_with_batch(
    lambda_client, content_ids: List[str], validators: List[str], max_retries=3
):
    """Invoke AWS Lambda function with a batch of content IDs and retry on failure"""
    event = {
        "validatorType": "Single",
        "contentIds": content_ids,
        "validators": validators,
    }
    print(f"📤 Sending to Lambda: {event}")

    retry_count = 0
    while retry_count <= max_retries:
        try:
            response = lambda_client.invoke(
                FunctionName="coach-bot-production-external-content-validator",
                InvocationType="RequestResponse",
                Payload=json.dumps(event),
            )

            # Properly read and close the payload stream
            with response["Payload"] as payload_stream:
                payload_data = payload_stream.read()
                payload = json.loads(payload_data.decode())
            return payload
        except Exception as e:
            retry_count += 1
            if retry_count <= max_retries:
                # Exponential backoff: 2^retry_count seconds (2, 4, 8...)
                wait_time = 2**retry_count
                print(
                    f"Attempt {retry_count} failed with error: {e}. Retrying in {wait_time} seconds..."
                )
                time.sleep(wait_time)
            else:
                print(f"All {max_retries} retry attempts failed.")
                raise


def extract_validation_results(response_data):
    """Extract validation results from the Lambda response"""
    # If response is a string, try to parse it as JSON
    if isinstance(response_data, str):
        try:
            response_data = json.loads(response_data)
        except json.JSONDecodeError:
            print(f"Failed to parse response as JSON: {response_data[:100]}...")
            return []

    # Print detailed response for debugging
    print(f"🔍 Lambda Response Debug:")
    print(f"   Response type: {type(response_data)}")
    if isinstance(response_data, dict):
        print(f"   Response keys: {list(response_data.keys())}")
        
        # Look for model information in various possible locations
        model_info_found = False
        
        # Check for model info in response metadata
        if "model_info" in response_data:
            print(f"   📱 Model info: {response_data['model_info']}")
            model_info_found = True
            
        if "validator_info" in response_data:
            print(f"   🔧 Validator info: {response_data['validator_info']}")
            
        if "metadata" in response_data:
            metadata = response_data["metadata"]
            print(f"   📊 Metadata: {metadata}")
            if isinstance(metadata, dict):
                for key, value in metadata.items():
                    if 'model' in key.lower() or 'version' in key.lower():
                        print(f"     {key}: {value}")
                        model_info_found = True
        
        # Check for model info in contentValidationResults
        if "contentValidationResults" in response_data:
            results = response_data["contentValidationResults"]
            if isinstance(results, list) and len(results) > 0:
                first_result = results[0]
                print(f"   📋 First result keys: {list(first_result.keys()) if isinstance(first_result, dict) else 'Not a dict'}")
                
                # Look for model info in individual results
                for key, value in first_result.items():
                    if 'model' in key.lower() or 'version' in key.lower() or 'ai' in key.lower():
                        print(f"     {key}: {value}")
                        model_info_found = True
                
                # Check if there's model info in the reason field
                if "reason" in first_result:
                    reason = first_result["reason"]
                    if isinstance(reason, str) and ('model' in reason.lower() or 'gpt' in reason.lower() or 'claude' in reason.lower()):
                        print(f"   🤖 Model info in reason: {reason}")
                        model_info_found = True
        
        # Check for any other potential model indicators
        for key, value in response_data.items():
            if isinstance(value, (str, dict)) and ('model' in key.lower() or 'ai' in key.lower() or 'llm' in key.lower()):
                print(f"   🔍 {key}: {value}")
                model_info_found = True
        
        if not model_info_found:
            print("   ⚠️  No explicit model information found in response")
    
    print(f"   📄 Full response (first 800 chars): {json.dumps(response_data, indent=2)[:800]}...")
    print("=" * 60)

    # Extract contentValidationResults array if present
    if isinstance(response_data, dict) and "contentValidationResults" in response_data:
        return response_data["contentValidationResults"]

    return response_data


def write_results_to_csv(results: List[Dict], output_file: str, append_mode=False):
    """Write validation results to a CSV file

    Args:
        results: List of result dictionaries to write
        output_file: Path to output CSV file
        append_mode: Whether to append to existing file (True) or create new file (False)
    """
    if not results:
        print("No results to write to CSV")
        return

    # Determine mode - append or write
    mode = "a" if append_mode else "w"

    # Check if file exists to determine if we need to write headers
    file_exists = os.path.isfile(output_file) and append_mode

    # Ensure output directory exists
    os.makedirs(os.path.dirname(output_file), exist_ok=True)

    # Determine fields based on the first result structure
    if "contentId" in results[0] and "passed" in results[0]:
        # Format for contentValidationResults
        fieldnames = ["contentId", "passed", "validatorId", "validatorResponse"]

        with open(output_file, mode, newline="") as csvfile:
            writer = csv.DictWriter(
                csvfile, fieldnames=fieldnames, extrasaction="ignore"
            )
            if not file_exists:
                writer.writeheader()

            # Process each row to convert objects to JSON strings
            for row in results:
                # Extract only essential fields to reduce memory usage
                response_data = {
                    key: row.get(key, "")
                    for key in row
                    if key not in ["contentId", "passed", "validatorId"]
                }
                processed_row = {
                    "contentId": row.get("contentId", ""),
                    "passed": row.get("passed", ""),
                    "validatorId": row.get("validatorId", ""),
                    "validatorResponse": json.dumps(response_data),
                }
                writer.writerow(processed_row)
                # Free up memory by clearing references
                del processed_row
                del response_data

    elif isinstance(results[0], dict):
        # Extract all field names from the results
        all_fields = set()
        for row in results:
            all_fields.update(row.keys())

        # Sort field names for consistent order
        fieldnames = sorted(list(all_fields))

        with open(output_file, mode, newline="") as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            if not file_exists:
                writer.writeheader()

            # Write rows directly without creating duplicate data
            for row in results:
                writer.writerow(row)
    else:
        # Fallback for other formats
        with open(output_file, mode, newline="") as csvfile:
            writer = csv.writer(csvfile)
            if not file_exists:
                writer.writerow(["result"])
            for result in results:
                writer.writerow([str(result)])

        print("Results were in an unexpected format. Created simple CSV output.")


def main():
    # Load configuration
    try:
        from config import VALIDATION_MODE, AI_MODEL, PROMPT_FILE, AVAILABLE_MODELS
    except ImportError:
        # Fallback configuration if config.py doesn't exist
        VALIDATION_MODE = "local"
        AI_MODEL = "gpt-4"
        PROMPT_FILE = "validation_prompt.txt"
        AVAILABLE_MODELS = {
            "openai": ["gpt-4", "gpt-4-turbo", "gpt-3.5-turbo", "gpt-3.5-turbo-16k"],
            "anthropic": ["claude-3-sonnet-20240229", "claude-3-haiku-20240307", "claude-3-opus-20240229"]
        }
    
    print("=== AI Model Validation System ===")
    print(f"Validation Mode: {VALIDATION_MODE}")
    if VALIDATION_MODE == "ai":
        print(f"AI Model: {AI_MODEL}")
        print(f"OpenAI Available: {OPENAI_AVAILABLE}")
        print(f"Anthropic Available: {ANTHROPIC_AVAILABLE}")
    print("=" * 40)
    
    # Load validation prompt
    validation_prompt = load_validation_prompt(PROMPT_FILE)
    print(f"Loaded validation prompt from {PROMPT_FILE}")
    
    # Connect to database
    connection = connect_to_db()

    try:
        # Get content IDs to validate
        all_content_ids = get_content_ids_to_validate(connection)
        print(f"Found {len(all_content_ids)} content items to validate")

        if VALIDATION_MODE == "local":
            print("Using local validation with custom prompt")
            process_content_locally(connection, all_content_ids, validation_prompt)
        elif VALIDATION_MODE == "ai":
            print(f"Using AI validation with {AI_MODEL}")
            process_content_with_ai(connection, all_content_ids, validation_prompt, AI_MODEL)
        else:
            print("Using AWS Lambda validation")
            # Configure AWS Lambda client with increased timeouts
            lambda_config = Config(
                connect_timeout=30,  # 30 seconds connection timeout
                read_timeout=120,  # 2 minutes to read response
                retries={
                    "max_attempts": 2
                },  # Built-in retries (in addition to our custom retries)
            )

            # Set up AWS Lambda client with our custom config
            lambda_client = boto3.client(
                "lambda", region_name="us-east-1", config=lambda_config
            )
            
            # Define validators to use
            validators = ["DuplicatesValidator-Test Copy"]
            process_content_with_lambda(lambda_client, all_content_ids, validators)

    finally:
        # Close database connection
        connection.close()


def process_content_locally(connection, all_content_ids: List[str], validation_prompt: str):
    """Process content using local validation"""
    # Get the directory of the current script for the output file
    script_dir = os.path.dirname(os.path.abspath(__file__))

    # Generate output filename with timestamp
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_file = os.path.join(
        script_dir, f"outputs/validation_results_local_{timestamp}.csv"
    )
    print(f"Results will be written to {output_file}")

    # Process in batches
    batch_size = 10  # Larger batch size for local processing
    processed_count = 0

    for i in range(0, len(all_content_ids), batch_size):
        batch_content_ids = all_content_ids[i:i + batch_size]
        print(f"Processing batch {i//batch_size + 1}: {len(batch_content_ids)} items")
        
        # Get content data for this batch
        content_data = get_content_data(connection, batch_content_ids)
        
        # Validate content locally
        batch_results = validate_content_locally(content_data, validation_prompt)
        
        # Write results to CSV
        if batch_results:
            append_mode = processed_count > 0
            write_results_to_csv(batch_results, output_file, append_mode)
            processed_count += len(batch_results)
            print(f"Processed and saved {processed_count}/{len(all_content_ids)} items")

    print(f"Local validation complete. Processed {processed_count}/{len(all_content_ids)} items.")
    print(f"Results written to {output_file}")


def process_content_with_ai(connection, all_content_ids: List[str], validation_prompt: str, ai_model: str):
    """Process content using AI validation"""
    # Get the directory of the current script for the output file
    script_dir = os.path.dirname(os.path.abspath(__file__))

    # Generate output filename with timestamp
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_file = os.path.join(
        script_dir, f"outputs/validation_results_ai_{ai_model}_{timestamp}.csv"
    )
    print(f"Results will be written to {output_file}")

    # Process in batches
    batch_size = 5  # Smaller batch size for AI processing
    processed_count = 0

    for i in range(0, len(all_content_ids), batch_size):
        batch_content_ids = all_content_ids[i:i + batch_size]
        print(f"Processing batch {i//batch_size + 1}: {len(batch_content_ids)} items with {ai_model}")
        
        # Get content data for this batch
        content_data = get_content_data(connection, batch_content_ids)
        
        # Validate content with AI
        batch_results = validate_content_with_ai(content_data, validation_prompt, ai_model)
        
        # Write results to CSV
        if batch_results:
            append_mode = processed_count > 0
            write_results_to_csv(batch_results, output_file, append_mode)
            processed_count += len(batch_results)
            print(f"Processed and saved {processed_count}/{len(all_content_ids)} items")

    print(f"AI validation complete. Processed {processed_count}/{len(all_content_ids)} items.")
    print(f"Results written to {output_file}")


def process_content_with_lambda(lambda_client, all_content_ids: List[str], validators: List[str]):
    """Process content using AWS Lambda validation"""
    # Get Lambda function information first
    function_name = "coach-bot-production-external-content-validator"
    print(f"🔍 Getting Lambda function information...")
    get_lambda_function_info(lambda_client, function_name)
    
    # Process in batches of 5
    batch_size = 5

    # Get the directory of the current script for the output file
    script_dir = os.path.dirname(os.path.abspath(__file__))

    # Generate output filename with timestamp
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_file = os.path.join(
        script_dir, f"outputs/validation_results_{timestamp}.csv"
    )
    print(f"Results will be written to {output_file}")

    # Track number of processed items for status updates
    processed_count = 0

    # Maximum number of concurrent executions
    max_workers = 5  # Reduced to prevent timeouts

    # Set future timeout (seconds)
    future_timeout = 180  # 3 minutes timeout per future

    # To avoid loading everything at once, process content in chunks
    max_chunk_size = (
        100  # Process at most 100 items at a time to avoid memory issues
    )

    # Process in chunks to prevent memory buildup
    for chunk_start in range(0, len(all_content_ids), max_chunk_size):
        chunk_end = min(chunk_start + max_chunk_size, len(all_content_ids))
        current_chunk = all_content_ids[chunk_start:chunk_end]

        # Create batches for current chunk
        batches = [
            current_chunk[i : i + batch_size]
            for i in range(0, len(current_chunk), batch_size)
        ]
        print(
            f"Processing chunk {chunk_start+1}-{chunk_end} of {len(all_content_ids)} items ({len(batches)} batches)"
        )

        # Process batches in parallel
        with concurrent.futures.ThreadPoolExecutor(
            max_workers=max_workers
        ) as executor:
            # Create a map of futures to their batch index
            future_to_batch = {
                executor.submit(
                    invoke_lambda_with_batch, lambda_client, batch, validators
                ): i
                for i, batch in enumerate(batches)
            }

            # Process completed futures as they complete
            for future in tqdm(
                concurrent.futures.as_completed(future_to_batch),
                total=len(batches),
                desc="Processing batches",
            ):
                batch_idx = future_to_batch[future]
                try:
                    # Get result with timeout to prevent hanging futures
                    batch_response = future.result(timeout=future_timeout)
                    batch_results = extract_validation_results(batch_response)

                    # Check if we have results to write
                    if batch_results:
                        # Write batch results to CSV immediately, appending after first batch
                        append_mode = processed_count > 0
                        if isinstance(batch_results, list):
                            write_results_to_csv(
                                batch_results, output_file, append_mode
                            )
                            processed_count += len(batch_results)
                        else:
                            # Handle single result case
                            write_results_to_csv(
                                [batch_results], output_file, append_mode
                            )
                            processed_count += 1

                        # Print progress update
                        print(
                            f"Processed and saved {processed_count}/{len(all_content_ids)} items"
                        )

                except concurrent.futures.TimeoutError:
                    print(
                        f"Batch {batch_idx} timed out after {future_timeout} seconds"
                    )
                    # Cancel the future if possible
                    future.cancel()
                except Exception as e:
                    print(f"Error processing batch {batch_idx}: {e}")

        # Explicitly perform garbage collection after each chunk
        import gc
        gc.collect()

    print(
        f"Lambda validation complete. Processed {processed_count}/{len(all_content_ids)} items."
    )
    print(f"Results written to {output_file}")


if __name__ == "__main__":
    main()
