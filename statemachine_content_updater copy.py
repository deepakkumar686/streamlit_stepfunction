import json
import os
import time
import csv
from datetime import datetime
from typing import Dict, List
import uuid

import boto3
import mysql.connector
from botocore.config import Config
from tqdm import tqdm


def load_content_ids_from_file(file_path: str = "content_ids.txt") -> List[str]:
    """
    Load content IDs from a text file (one ID per line)
    
    Args:
        file_path: Path to the text file containing content IDs
    
    Returns:
        List of content IDs
    """
    content_ids = []
    
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            for line in f:
                # Strip whitespace and skip empty lines
                content_id = line.strip()
                if content_id and not content_id.startswith('#'):  # Skip comments
                    content_ids.append(content_id)
        
        print(f"✅ Loaded {len(content_ids)} content IDs from {file_path}")
        return content_ids
    
    except FileNotFoundError:
        print(f"❌ Error: File '{file_path}' not found.")
        print(f"Please create the file and add content IDs (one per line)")
        return []
    except Exception as e:
        print(f"❌ Error reading file '{file_path}': {e}")
        return []


def load_statemachine_config(file_path: str = "statemachine_config.json") -> Dict:
    """
    Load state machine configuration from JSON file
    
    Args:
        file_path: Path to the JSON configuration file
    
    Returns:
        Dictionary containing configuration
    """
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            config = json.load(f)
        
        print(f"✅ Loaded configuration from {file_path}")
        print(f"   Generator: {config.get('generator_name')}")
        print(f"   Content Type ID: {config.get('content_type_id')}")
        print(f"   Update Type: {config.get('update_type')}")
        print(f"   Dry Run: {config.get('dry_run')}")
        print(f"   Batch Size: {config.get('batch_size')}")
        
        return config
    
    except FileNotFoundError:
        print(f"❌ Error: Configuration file '{file_path}' not found.")
        print(f"Using default configuration...")
        return {
            "update_type": "fields_regeneration",
            "content_type_id": "537c4e51-2603-11f0-85fd-0eb28d3c3f3f",
            "dry_run": False,
            "generator_name": "Math - WorkedExamples - Generator",
            "max_workers": 2,
            "batch_size": 5,
            "target_fields": ["worked_example"]
        }
    except json.JSONDecodeError as e:
        print(f"❌ Error parsing JSON file '{file_path}': {e}")
        print(f"Using default configuration...")
        return {
            "update_type": "fields_regeneration",
            "content_type_id": "537c4e51-2603-11f0-85fd-0eb28d3c3f3f",
            "dry_run": False,
            "generator_name": "Math - WorkedExamples - Generator",
            "max_workers": 2,
            "batch_size": 5,
            "target_fields": ["worked_example"]
        }
    except Exception as e:
        print(f"❌ Error loading configuration: {e}")
        return {
            "update_type": "fields_regeneration",
            "content_type_id": "537c4e51-2603-11f0-85fd-0eb28d3c3f3f",
            "dry_run": False,
            "generator_name": "Math - WorkedExamples - Generator",
            "max_workers": 2,
            "batch_size": 5,
            "target_fields": ["worked_example"]
        }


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


def get_content_ids_from_db(connection) -> List[str]:
    """Query the database to get content IDs that need processing"""
    
    # First, try to load from content_ids.txt file
    content_ids = load_content_ids_from_file("content_ids.txt")
    
    if content_ids:
        print(f"📋 Using {len(content_ids)} content IDs from content_ids.txt")
        return content_ids
    
    print("⚠️  No content IDs found in file. Attempting to query database...")
    
    # Fallback to database query if file is empty or not found
    cursor = connection.cursor(dictionary=True)
    results = []
    try:
        # TODO: Replace this with your actual SQL query when needed
        query = """
        SELECT id FROM content_gen_generated_content
        WHERE status = 'active'
        LIMIT 100;
        """
        
        cursor.execute(query)
        results = cursor.fetchall()
        print(f"📋 Found {len(results)} content IDs from database")
    except Exception as e:
        print(f"❌ Database query failed: {e}")
    finally:
        cursor.close()

    return [row["id"] for row in results]


def start_state_machine_execution(
    sfn_client,
    state_machine_arn: str,
    execution_input: Dict,
    execution_name: str = None,
    max_retries: int = 3
) -> Dict:
    """
    Start an AWS Step Functions state machine execution
    
    Args:
        sfn_client: Boto3 Step Functions client
        state_machine_arn: ARN of the state machine
        execution_input: Dictionary containing the input payload
        execution_name: Optional name for the execution (auto-generated if not provided)
        max_retries: Number of retry attempts on failure
    
    Returns:
        Dictionary containing execution ARN and start date
    """
    if execution_name is None:
        # Generate unique execution name with timestamp and UUID
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        execution_name = f"execution_{timestamp}_{str(uuid.uuid4())[:8]}"
    
    retry_count = 0
    while retry_count <= max_retries:
        try:
            response = sfn_client.start_execution(
                stateMachineArn=state_machine_arn,
                name=execution_name,
                input=json.dumps(execution_input)
            )
            
            print(f"Started execution: {execution_name}")
            print(f"Execution ARN: {response['executionArn']}")
            
            return {
                "executionArn": response["executionArn"],
                "startDate": response["startDate"].isoformat(),
                "executionName": execution_name
            }
            
        except Exception as e:
            retry_count += 1
            if retry_count <= max_retries:
                wait_time = 2 ** retry_count
                print(
                    f"Attempt {retry_count} failed with error: {e}. "
                    f"Retrying in {wait_time} seconds..."
                )
                time.sleep(wait_time)
            else:
                print(f"All {max_retries} retry attempts failed.")
                raise


def check_execution_status(sfn_client, execution_arn: str) -> Dict:
    """
    Check the status of a Step Functions execution
    
    Args:
        sfn_client: Boto3 Step Functions client
        execution_arn: ARN of the execution to check
    
    Returns:
        Dictionary containing execution status and details
    """
    try:
        response = sfn_client.describe_execution(executionArn=execution_arn)
        
        return {
            "executionArn": response["executionArn"],
            "status": response["status"],
            "startDate": response["startDate"].isoformat(),
            "stopDate": response.get("stopDate", datetime.now()).isoformat() if response.get("stopDate") else None,
            "output": response.get("output"),
            "error": response.get("error"),
            "cause": response.get("cause")
        }
    except Exception as e:
        print(f"Error checking execution status: {e}")
        raise


def wait_for_execution_completion(
    sfn_client,
    execution_arn: str,
    poll_interval: int = 10,
    timeout: int = 3600
) -> Dict:
    """
    Wait for a Step Functions execution to complete
    
    Args:
        sfn_client: Boto3 Step Functions client
        execution_arn: ARN of the execution to monitor
        poll_interval: Seconds between status checks
        timeout: Maximum time to wait in seconds
    
    Returns:
        Final execution status dictionary
    """
    start_time = time.time()
    
    while True:
        elapsed_time = time.time() - start_time
        
        if elapsed_time > timeout:
            raise TimeoutError(f"Execution timed out after {timeout} seconds")
        
        status_info = check_execution_status(sfn_client, execution_arn)
        current_status = status_info["status"]
        
        print(f"Execution status: {current_status} (elapsed: {int(elapsed_time)}s)")
        
        if current_status in ["SUCCEEDED", "FAILED", "TIMED_OUT", "ABORTED"]:
            return status_info
        
        time.sleep(poll_interval)


def write_results_to_csv(results: List[Dict], output_file: str, append_mode: bool = False):
    """
    Write execution results to a CSV file
    
    Args:
        results: List of result dictionaries to write
        output_file: Path to output CSV file
        append_mode: Whether to append to existing file
    """
    if not results:
        print("No results to write to CSV")
        return

    mode = "a" if append_mode else "w"
    file_exists = os.path.isfile(output_file) and append_mode

    # Ensure output directory exists
    os.makedirs(os.path.dirname(output_file), exist_ok=True)

    # Extract all field names from the results
    all_fields = set()
    for row in results:
        all_fields.update(row.keys())
    
    fieldnames = sorted(list(all_fields))

    with open(output_file, mode, newline="", encoding="utf-8") as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
        if not file_exists:
            writer.writeheader()
        
        for row in results:
            # Convert nested objects to JSON strings
            processed_row = {}
            for key, value in row.items():
                if isinstance(value, (dict, list)):
                    processed_row[key] = json.dumps(value)
                else:
                    processed_row[key] = value
            writer.writerow(processed_row)

    print(f"Results written to {output_file}")


def main():
    # Configure AWS Step Functions client
    sfn_config = Config(
        connect_timeout=30,
        read_timeout=120,
        retries={"max_attempts": 2}
    )

    # Set up AWS Step Functions client
    sfn_client = boto3.client(
        "stepfunctions",
        region_name="us-east-1",
        config=sfn_config
    )

    # State Machine ARN (update with your account ID if needed)
    # Format: arn:aws:states:us-east-1:ACCOUNT_ID:stateMachine:STATE_MACHINE_NAME
    STATE_MACHINE_NAME = "coach-bot-production-content-updater-state-machine"
    
    # You may need to get the full ARN. Uncomment below if you need to construct it:
    # sts_client = boto3.client('sts')
    # account_id = sts_client.get_caller_identity()["Account"]
    # state_machine_arn = f"arn:aws:states:us-east-1:{account_id}:stateMachine:{STATE_MACHINE_NAME}"
    
    # Or use the name directly if you have permissions
    state_machine_arn = f"arn:aws:states:us-east-1:515451715086:stateMachine:{STATE_MACHINE_NAME}"

    # Load configuration from statemachine_config.json
    payload_config = load_statemachine_config("statemachine_config.json")
    
    # Connect to database
    connection = connect_to_db()

    try:
        # Get content IDs from file or database
        all_content_ids = get_content_ids_from_db(connection)
        print(f"Found {len(all_content_ids)} content items to process")

        if not all_content_ids:
            print("❌ No content IDs found. Exiting.")
            print("💡 Add content IDs to 'content_ids.txt' (one per line) or configure database query.")
            return

        # Prepare output file
        script_dir = os.path.dirname(os.path.abspath(__file__))
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_file = os.path.join(
            script_dir, f"outputs/statemachine_results_{timestamp}.csv"
        )
        print(f"Results will be written to {output_file}")

        # Process content IDs in batches
        batch_size = payload_config.get("batch_size", 5)  # Get batch size from config
        all_execution_results = []

        # Create batches
        batches = [
            all_content_ids[i:i + batch_size]
            for i in range(0, len(all_content_ids), batch_size)
        ]
        
        print(f"\n{'='*60}")
        print(f"Processing {len(batches)} batches of up to {batch_size} items each")
        print(f"{'='*60}\n")

        # Process each batch
        for batch_idx, content_id_batch in enumerate(tqdm(batches, desc="Processing batches")):
            # Prepare the execution input
            execution_input = {
                "content_ids": content_id_batch,
                **payload_config
            }

            print(f"\nBatch {batch_idx + 1}/{len(batches)}")
            print(f"Content IDs in batch: {len(content_id_batch)}")

            try:
                # Start the execution
                execution_info = start_state_machine_execution(
                    sfn_client,
                    state_machine_arn,
                    execution_input,
                    execution_name=f"batch_{timestamp}_{batch_idx}"
                )

                # Wait for execution to complete
                print(f"Waiting for execution to complete...")
                final_status = wait_for_execution_completion(
                    sfn_client,
                    execution_info["executionArn"],
                    poll_interval=10,
                    timeout=1800  # 30 minutes timeout
                )

                # Process the result
                result_record = {
                    "batch_index": batch_idx,
                    "execution_name": execution_info["executionName"],
                    "execution_arn": execution_info["executionArn"],
                    "status": final_status["status"],
                    "start_date": final_status["startDate"],
                    "stop_date": final_status.get("stopDate"),
                    "content_ids": ",".join(content_id_batch),
                    "content_count": len(content_id_batch),
                    "output": final_status.get("output"),
                    "error": final_status.get("error"),
                    "cause": final_status.get("cause")
                }

                all_execution_results.append(result_record)

                # Write results incrementally
                append_mode = batch_idx > 0
                write_results_to_csv([result_record], output_file, append_mode)

                print(f"Batch {batch_idx + 1} completed with status: {final_status['status']}")

                # Add a small delay between executions to avoid throttling
                if batch_idx < len(batches) - 1:
                    time.sleep(2)

            except Exception as e:
                print(f"Error processing batch {batch_idx}: {e}")
                error_record = {
                    "batch_index": batch_idx,
                    "status": "ERROR",
                    "content_ids": ",".join(content_id_batch),
                    "content_count": len(content_id_batch),
                    "error": str(e)
                }
                all_execution_results.append(error_record)
                
                # Write error to CSV
                append_mode = batch_idx > 0 or len(all_execution_results) > 1
                write_results_to_csv([error_record], output_file, append_mode)

        print(f"\n{'='*60}")
        print(f"Processing complete!")
        print(f"Total batches: {len(batches)}")
        print(f"Total content IDs processed: {len(all_content_ids)}")
        print(f"Results written to: {output_file}")
        print(f"{'='*60}")

    finally:
        # Close database connection
        connection.close()


if __name__ == "__main__":
    main()

