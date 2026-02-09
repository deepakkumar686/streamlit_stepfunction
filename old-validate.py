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


def connect_to_db():
    """Connect to the database using credentials from .streamlit/secrets.toml"""
    from db_config import get_db_config  # single source of truth
    db_config = get_db_config()

    try:
        connection = mysql.connector.connect(**db_config)
        return connection
    except mysql.connector.Error as err:
        print(f"Error connecting to database: {err}")
        raise


def get_content_ids_to_validate(connection) -> List[str]:
    """Query the database to get content IDs that need validation"""
    cursor = connection.cursor(dictionary=True)
    results = []

    try:
        # This is a placeholder query - update with the actual query needed to retrieve content IDs
        # with open(
        #     "scripts/validate-existing-content/remaining_apw_items.sql", "r"
        # ) as f:
        #     query = f.read()
        # query = """
        # select id from content_gen_generated_content
        # where standard_id in (
        #     select id from standards
        #     where cluster_id in (
        #         SELECT id
        #         FROM standard_clusters
        #         where external_id like 'AP World Topic %'

        #     )
        #     and use_in_content_generation = 1
        #     and is_active = 1
        #     and external_id like '%+%'
        # )
        # and content_generator_config_id IN (
        #     SELECT id FROM content_gen_content_generator_configs
        #     WHERE external_id LIKE 'MCQ - AP World History -%'
        # )
        # and status = 'active'
        # ;
        # """
        # AND external_id NOT LIKE '%.1'

        query = """
use alphacoachbot;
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
			            select id from standards where external_id in (
                        
         "CCSS.MATH.CONTENT.6.EE.B.7+2"

            )
    	)
    AND t2.status = 'active'
	AND t4.external_id IN ('Multi Select Question','MCQ','Text Entry Question','Number Line Question','Drag and Drop Question','Graph Plot Points Question','Graph Based Question','Graph Line Inequality Question')

        ;
        """

        cursor.execute(query)
        results = cursor.fetchall()
    finally:
        cursor.close()

    return [row["id"] for row in results]


def invoke_lambda_with_batch(
    lambda_client, content_ids: List[str], validators: List[str], max_retries=3
):
    """Invoke AWS Lambda function with a batch of content IDs and retry on failure"""
    event = {
        "validatorType": "Single",
        "contentIds": content_ids,
        "validators": validators,
    }
    print(event)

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

    # Connect to database
    connection = connect_to_db()

    try:
        # Get content IDs to validate
        all_content_ids = get_content_ids_to_validate(connection)
        print(f"Found {len(all_content_ids)} content items to validate")

        # Define validators to use
        # validators = ["APUSH Answer Choice Validator@latest"]
        # validators = ["AP World History Answer Choice Validator@latest"]
        validators = ["WorkedExampleQualityValidator"]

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
            f"Validation complete. Processed {processed_count}/{len(all_content_ids)} items."
        )
        print(f"Results written to {output_file}")

    finally:
        # Close database connection
        connection.close()


if __name__ == "__main__":
    main()
