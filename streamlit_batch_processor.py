import streamlit as st
import pandas as pd
import json
import os
from datetime import datetime
import mysql.connector
import boto3
from botocore.config import Config
import uuid
import time
import webbrowser
import base64
import concurrent.futures
import re

# Page configuration
st.set_page_config(
    page_title="Content Batch Processor",
    page_icon="🚀",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS
st.markdown("""
    <style>
    .main {
        padding: 0rem 1rem;
    }
    .stButton>button {
        width: 100%;
    }
    .success-box {
        padding: 1rem;
        border-radius: 0.5rem;
        background-color: #d4edda;
        border: 1px solid #c3e6cb;
        color: #155724;
    }
    .error-box {
        padding: 1rem;
        border-radius: 0.5rem;
        background-color: #f8d7da;
        border: 1px solid #f5c6cb;
        color: #721c24;
    }
    .info-box {
        padding: 1rem;
        border-radius: 0.5rem;
        background-color: #d1ecf1;
        border: 1px solid #bee5eb;
        color: #0c5460;
    }
    </style>
    """, unsafe_allow_html=True)


# Database connection function — reads from .streamlit/secrets.toml via db_config
from db_config import get_db_config  # single source of truth


def connect_to_db():
    """Connect to the database - creates fresh connection each time"""
    try:
        db_config = get_db_config()
        connection = mysql.connector.connect(**db_config)
        # Test the connection
        if connection.is_connected():
            return connection
        else:
            st.error("❌ Database connection failed - connection not active")
            return None
    except mysql.connector.Error as err:
        st.error(f"❌ MySQL Error ({err.errno}): {err.msg}")
        return None
    except Exception as e:
        st.error(f"❌ Database connection error: {e}")
        return None


def query_content_by_external_id(connection, external_id: str):
    """Query content from database using external_id (Query 1)"""
    query = """
    SELECT
        t2.id AS generated_content_id,
        t3.content_type_id,
        t4.external_id AS content_type_name,
        COALESCE(t1.attribute_value, 'unknown') AS difficulty,
        t2.standard_id,
        t5.external_id AS standards_external_id,
        t2.created_on,
        t2.status
    FROM
        content_gen_generated_content AS t2
    JOIN
        content_gen_content_generator_configs AS t3
        ON t2.content_generator_config_id = t3.id
    JOIN
        content_gen_content_types AS t4
        ON t3.content_type_id = t4.id
    JOIN
        standards AS t5
        ON t2.standard_id = t5.id
    LEFT JOIN
        content_gen_generated_content_attributes AS t1
        ON t1.generated_content_id = t2.id AND t1.attribute_name = 'difficulty'
    WHERE
        t2.standard_id IN (
            SELECT id FROM standards WHERE (external_id = %s OR name = %s)
        )
        AND t2.status = 'active'
    ORDER BY
        t4.external_id, t1.attribute_value, t2.created_on DESC
    """
    
    cursor = connection.cursor(dictionary=True)
    cursor.execute(query, (external_id, external_id))
    results = cursor.fetchall()
    cursor.close()
    
    return results


def query_content_summary(connection, external_id: str):
    """Query content summary by difficulty (Query 2)"""
    query = """
    SELECT
        t2.standard_id,
        t5.external_id AS standards_external_id,
        t4.external_id AS content_type,
        COUNT(CASE WHEN t1.attribute_value = 'easy' THEN 1 END) AS Easy,
        COUNT(CASE WHEN t1.attribute_value = 'medium' THEN 1 END) AS Medium,
        COUNT(CASE WHEN t1.attribute_value = 'hard' THEN 1 END) AS Hard
    FROM
        content_gen_generated_content_attributes AS t1
    JOIN
        content_gen_generated_content AS t2
        ON t1.generated_content_id = t2.id
    JOIN
        content_gen_content_generator_configs AS t3
        ON t2.content_generator_config_id = t3.id
    JOIN
        content_gen_content_types AS t4
        ON t3.content_type_id = t4.id
    JOIN
        standards AS t5
        ON t2.standard_id = t5.id
    WHERE
        t2.standard_id IN (
            SELECT id FROM standards WHERE (external_id = %s OR name = %s)
        )
        AND t2.status = 'active'
        AND t1.attribute_name = 'difficulty'
        AND t1.attribute_value IN ('easy', 'medium', 'hard')
    GROUP BY
        t2.standard_id,
        t5.external_id,
        t4.external_id
    ORDER BY
        t2.standard_id,
        content_type
    """
    
    cursor = None
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(query, (external_id, external_id))
        results = cursor.fetchall()
        return results
    except Exception as e:
        st.error(f"Summary query error: {e}")
        return []
    finally:
        if cursor:
            cursor.close()


def query_detailed_content(connection, content_ids: list):
    """Query detailed content including actual content data (Query 3)"""
    if not content_ids:
        return []
    
    placeholders = ','.join(['%s'] * len(content_ids))
    
    query = f"""
    SELECT
        t2.id AS generated_content_id,
        t3.content_type_id,
        t4.external_id AS content_type_name,
        COALESCE(t1.attribute_value, 'unknown') AS difficulty,
        t2.standard_id,
        t2.created_on,
        t2.content,
        t2.status,
        t5.external_id AS standards_external_id
    FROM
        content_gen_generated_content AS t2
    JOIN
        content_gen_content_generator_configs AS t3
        ON t2.content_generator_config_id = t3.id
    JOIN
        content_gen_content_types AS t4
        ON t3.content_type_id = t4.id
    LEFT JOIN
        content_gen_generated_content_attributes AS t1
        ON t1.generated_content_id = t2.id AND t1.attribute_name = 'difficulty'
    LEFT JOIN
        standards AS t5
        ON t2.standard_id = t5.id
    WHERE
        t2.id IN ({placeholders})
        AND t2.status = 'active'
    ORDER BY
        t4.external_id, t2.created_on
    """
    
    cursor = None
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(query, content_ids)
        results = cursor.fetchall()
        return results
    except Exception as e:
        st.error(f"Detailed query error: {e}")
        return []
    finally:
        if cursor:
            cursor.close()


def start_state_machine_execution(sfn_client, state_machine_arn: str, execution_input: dict, execution_name: str = None):
    """Start an AWS Step Functions state machine execution"""
    if execution_name is None:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        execution_name = f"execution_{timestamp}_{str(uuid.uuid4())[:8]}"
    
    try:
        response = sfn_client.start_execution(
            stateMachineArn=state_machine_arn,
            name=execution_name,
            input=json.dumps(execution_input)
        )
        
        return {
            "success": True,
            "executionArn": response["executionArn"],
            "startDate": response["startDate"].isoformat(),
            "executionName": execution_name
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e)
        }


def check_execution_status(sfn_client, execution_arn: str):
    """Check the status of a Step Functions execution"""
    try:
        response = sfn_client.describe_execution(executionArn=execution_arn)
        
        return {
            "success": True,
            "executionArn": response["executionArn"],
            "status": response["status"],
            "startDate": response["startDate"].isoformat(),
            "stopDate": response.get("stopDate", datetime.now()).isoformat() if response.get("stopDate") else None,
            "output": response.get("output"),
            "error": response.get("error"),
            "cause": response.get("cause")
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e)
        }


def get_standard_domain_cluster_by_key(connection, standard_external_id: str):
    """Query standard, domain, and cluster details by standard external_id or name"""
    query = """
    SELECT s.cluster_id, s.external_id AS standard_external_id,
           sc.external_id AS cluster_external_id,
           sd.id AS domain_id, sd.external_id AS domain_external_id,
           sd.name AS domain_name
    FROM standards AS s
    JOIN standard_clusters AS sc ON sc.id = s.cluster_id
    JOIN standard_domains AS sd ON sd.id = sc.domain_id
    WHERE s.external_id = %s OR s.name = %s
    LIMIT 1
    """
    
    cursor = None
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(query, (standard_external_id, standard_external_id))
        result = cursor.fetchone()
        return result
    except Exception as e:
        st.error(f"Error querying standard/domain/cluster: {e}")
        return None
    finally:
        if cursor:
            cursor.close()


def get_content_type_by_generator_config(connection, config_external_id: str):
    """Get content type external_id by generator config external_id"""
    query = """
    SELECT ctype.external_id AS content_type_external_id
    FROM content_gen_content_generator_configs AS cfg
    JOIN content_gen_content_types AS ctype ON ctype.id = cfg.content_type_id
    WHERE cfg.external_id = %s
    LIMIT 1
    """
    
    cursor = None
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(query, (config_external_id,))
        result = cursor.fetchone()
        return result.get('content_type_external_id') if result else None
    except Exception as e:
        st.error(f"Error querying content type: {e}")
        return None
    finally:
        if cursor:
            cursor.close()


def invoke_lambda_generate_content(lambda_client, payload: dict):
    """Invoke AWS Lambda function for content generation"""
    try:
        # Log the payload being sent (for debugging)
        print(f"📤 Sending payload to Lambda: {json.dumps(payload, indent=2)}")
        
        response = lambda_client.invoke(
            FunctionName="alphacoachbot-production-generateContentWithAI",
            InvocationType="RequestResponse",
            Payload=json.dumps(payload)
        )
        
        # Read response payload
        with response["Payload"] as payload_stream:
            payload_data = payload_stream.read()
            response_payload = json.loads(payload_data.decode())
        
        # Check if Lambda returned an error in the response
        # Lambda functions can return 200 status but have error in the response body
        if isinstance(response_payload, dict):
            # Check for errorType/errorMessage (Lambda error format)
            if "errorType" in response_payload or "errorMessage" in response_payload:
                error_msg = response_payload.get("errorMessage", "Unknown error")
                error_type = response_payload.get("errorType", "Error")
                # Include trace if available
                trace = response_payload.get("trace", [])
                if trace:
                    error_msg += f"\n\nTrace:\n" + "\n".join([f"  {i}: {line}" for i, line in enumerate(trace[:10])])
                return {
                    "success": False,
                    "error": f"{error_type}: {error_msg}",
                    "response": response_payload,
                    "status_code": response.get("StatusCode", 200)
                }
            # Check if response is missing required fields (like "content")
            # This might indicate a generation failure even if no explicit error
            if "content" not in response_payload and "contentId" not in response_payload:
                # Check if there's an error message elsewhere
                if "error" in response_payload or "errorMessage" in response_payload:
                    error_msg = response_payload.get("errorMessage") or response_payload.get("error", "Content generation failed - missing 'content' field")
                    return {
                        "success": False,
                        "error": error_msg,
                        "response": response_payload,
                        "status_code": response.get("StatusCode", 200)
                    }
            # Check for FunctionError in response metadata
            if response.get("FunctionError"):
                error_msg = response_payload.get("errorMessage", "Lambda function error")
                return {
                    "success": False,
                    "error": error_msg,
                    "response": response_payload,
                    "status_code": response.get("StatusCode", 200)
                }
        
        # If we get here, assume success (even if content might be missing - let caller handle it)
        return {
            "success": True,
            "response": response_payload,
            "status_code": response.get("StatusCode", 200)
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
            "status_code": None,
            "response": None
        }


def open_content_previews(content_ids: list, base_url: str = "https://app.athena.learnwith.ai/quiz-preview?contentId="):
    """Open content items in external preview system"""
    if not content_ids:
        st.warning("No content IDs to preview")
        return
    
    progress_bar = st.progress(0)
    status_text = st.empty()
    
    for i, content_id in enumerate(content_ids):
        try:
            url = f"{base_url}{content_id}"
            webbrowser.open_new_tab(url)
            
            # Update progress
            progress = (i + 1) / len(content_ids)
            progress_bar.progress(progress)
            status_text.text(f"Opening content {i + 1} of {len(content_ids)}: {content_id}")
            
            # Add delay to prevent browser blocking
            if i < len(content_ids) - 1:  # Don't delay after the last one
                time.sleep(0.5)
                
        except Exception as e:
            st.error(f"Failed to open content {content_id}: {e}")
    
    progress_bar.empty()
    status_text.empty()
    st.success(f"✅ Successfully opened {len(content_ids)} content items in new browser tabs!")


# Initialize session state
if 'queried_data' not in st.session_state:
    st.session_state.queried_data = None
if 'summary_data' not in st.session_state:
    st.session_state.summary_data = None
if 'selected_ids' not in st.session_state:
    st.session_state.selected_ids = []
if 'execution_results' not in st.session_state:
    st.session_state.execution_results = []
if 'stimulus_execution_results' not in st.session_state:
    st.session_state.stimulus_execution_results = []
if 'stimulus_content_ids' not in st.session_state:
    st.session_state.stimulus_content_ids = []
if 'stimulus_content_type_id' not in st.session_state:
    st.session_state.stimulus_content_type_id = None
if 'stimulus_content_type_name' not in st.session_state:
    st.session_state.stimulus_content_type_name = None
if 'stimulus_content_types' not in st.session_state:
    st.session_state.stimulus_content_types = {}  # Dict of {id: name}
if 'deactivate_content_ids' not in st.session_state:
    st.session_state.deactivate_content_ids = []
if 'deactivate_execution_results' not in st.session_state:
    st.session_state.deactivate_execution_results = []
if 'we_image_nsb_content_ids' not in st.session_state:
    st.session_state.we_image_nsb_content_ids = []
if 'we_image_nsb_execution_results' not in st.session_state:
    st.session_state.we_image_nsb_execution_results = []
if 'we_image_nsb_content_type_id' not in st.session_state:
    st.session_state.we_image_nsb_content_type_id = None
if 'we_image_nsb_content_type_name' not in st.session_state:
    st.session_state.we_image_nsb_content_type_name = None
if 'we_image_nsb_content_types' not in st.session_state:
    st.session_state.we_image_nsb_content_types = {}
if 'we_image_sb_content_ids' not in st.session_state:
    st.session_state.we_image_sb_content_ids = []
if 'we_image_sb_execution_results' not in st.session_state:
    st.session_state.we_image_sb_execution_results = []
if 'we_image_sb_content_type_id' not in st.session_state:
    st.session_state.we_image_sb_content_type_id = None
if 'we_image_sb_content_type_name' not in st.session_state:
    st.session_state.we_image_sb_content_type_name = None
if 'we_image_sb_content_types' not in st.session_state:
    st.session_state.we_image_sb_content_types = {}
if 'validate_content_ids' not in st.session_state:
    st.session_state.validate_content_ids = []
if 'validate_batches' not in st.session_state:
    st.session_state.validate_batches = []
if 'article_execution_results' not in st.session_state:
    st.session_state.article_execution_results = []
if 'generate_content_execution_results' not in st.session_state:
    st.session_state.generate_content_execution_results = []
if 'generate_content_payload' not in st.session_state:
    st.session_state.generate_content_payload = None
if 'difficulty_re_content_ids' not in st.session_state:
    st.session_state.difficulty_re_content_ids = []
if 'difficulty_re_execution_results' not in st.session_state:
    st.session_state.difficulty_re_execution_results = []
if 'explanation_re_content_ids' not in st.session_state:
    st.session_state.explanation_re_content_ids = []
if 'explanation_re_execution_results' not in st.session_state:
    st.session_state.explanation_re_execution_results = []
if 'explanation_re_content_type_id' not in st.session_state:
    st.session_state.explanation_re_content_type_id = None
if 'explanation_re_content_type_name' not in st.session_state:
    st.session_state.explanation_re_content_type_name = None
if 'explanation_re_content_types' not in st.session_state:
    st.session_state.explanation_re_content_types = {}  # Dict of {id: name}
if 'explanation_re_content_id_to_type_map' not in st.session_state:
    st.session_state.explanation_re_content_id_to_type_map = {}  # Dict of {content_id: content_type_id}
if 'explanation_re_all_content_ids' not in st.session_state:
    st.session_state.explanation_re_all_content_ids = []  # All loaded content IDs before filtering
if 'remove_exp_content_ids' not in st.session_state:
    st.session_state.remove_exp_content_ids = []
if 'remove_exp_execution_results' not in st.session_state:
    st.session_state.remove_exp_execution_results = []


# Main app
def main():
    st.title("🚀 Content Batch Processor")
    st.markdown("Query MySQL database, create batches, and run AWS Step Functions")
    
    # Sidebar configuration
    with st.sidebar:
        st.header("⚙️ Configuration")
        
        # Database section
        st.subheader("📊 Database Query")
        
        # Query method selection
        query_method = st.radio(
            "Query Method",
            ["By External ID", "Direct Content IDs"],
            help="Choose how to query content"
        )
        
        if query_method == "By External ID":
            external_id = st.text_input(
                "External ID / Standard Name",
                placeholder="e.g., CCSS.MATH.CONTENT.6.NS.C.6.C+2",
                help="Enter the external_id or name of the standard"
            )
            query_button = st.button("🔍 Query Database", type="primary")
        else:
            content_ids_input = st.text_area(
                "Content IDs (one per line)",
                placeholder="Enter content IDs:\nabc-123-def\nghi-456-jkl\nmno-789-pqr",
                height=150,
                help="Enter content IDs, one per line or comma-separated"
            )
            query_button = st.button("🔍 Load Content IDs", type="primary")
        
        st.divider()
        
        # State Machine section
        st.subheader("🔧 Step Functions Config")
        
        # Generator Name selector with predefined options and custom option
        generator_name_options = [
            "Math - WorkedExamples - Generator",
            "Math - WorkedExamples - Tables",
            "Custom"
        ]
        
        generator_name_selection = st.selectbox(
            "Generator Name",
            options=generator_name_options,
            index=0,
            help="Select a predefined generator name or choose Custom to enter your own"
        )
        
        # Show custom input if "Custom" is selected
        if generator_name_selection == "Custom":
            generator_name = st.text_input(
                "Custom Generator Name",
                placeholder="Enter custom generator name",
                help="Enter your custom generator name"
            )
        else:
            generator_name = generator_name_selection
        
        update_type = st.selectbox(
            "Update Type",
            ["fields_regeneration", "full_regeneration", "validation"],
            help="Type of update to perform"
        )
        
        batch_size = st.number_input(
            "Batch Size",
            min_value=1,
            max_value=50,
            value=5,
            help="Number of items per batch"
        )
        
        dry_run = st.checkbox(
            "Dry Run",
            value=False,
            help="Test without making actual changes"
        )
        
        target_fields = st.text_input(
            "Target Fields (comma-separated)",
            value="worked_example",
            help="Fields to regenerate (if applicable)"
        )
        
        st.info("ℹ️ Content Type ID will be automatically extracted from selected content")
        
        st.divider()
        
        # AWS Configuration
        st.subheader("☁️ AWS Configuration")
        aws_region = st.text_input("AWS Region", value="us-east-1")
        state_machine_name = st.text_input(
            "State Machine Name",
            value="coach-bot-production-content-updater-state-machine"
        )
        aws_account_id = st.text_input(
            "AWS Account ID",
            value="515451715086",
            help="Your AWS Account ID"
        )
    
    # Main content area - Build tab titles dynamically with status
    def get_tab_title_with_status(base_title, execution_results_key):
        """Helper function to add status to tab title"""
        if execution_results_key in st.session_state and st.session_state[execution_results_key]:
            results = st.session_state[execution_results_key]
            if results:
                # Count statuses
                succeeded = sum(1 for r in results if r.get('current_status') == 'SUCCEEDED' or r.get('status') == 'SUCCEEDED')
                running = sum(1 for r in results if r.get('current_status') == 'RUNNING' or r.get('status') == 'RUNNING')
                failed = sum(1 for r in results if r.get('current_status') == 'FAILED' or r.get('status') == 'FAILED')
                total = len(results)
                
                # Build status string
                status_parts = []
                if succeeded > 0:
                    status_parts.append(f"✅{succeeded}")
                if running > 0:
                    status_parts.append(f"⏳{running}")
                if failed > 0:
                    status_parts.append(f"❌{failed}")
                
                if status_parts:
                    status_str = f" ({'/'.join(status_parts)}/{total})"
                    return f"{base_title}{status_str}"
        return base_title
    
    # Build tab titles
    tab_titles = [
        "📊 Data Query",
        "📋 Batch Creation",
        "🚀 Execution",
        "📈 Results",
        "⚡ Stimulus",
        "🔴 Deactivate",
        "🎯 Difficulty-Re",
        "📝 Explanation-Re",
        "🖼️ WE Image NSB",
        "🖼️ WE Image SB",
        "✅ Validate",
        "📄 Article",
        "🤖 Generate Content",
        "🗑️ Remove-Exp"
    ]
    
    tab1, tab2, tab3, tab4, tab5, tab6, tab7, tab8, tab9, tab10, tab11, tab12, tab13, tab14 = st.tabs(tab_titles)
    
    # Tab 1: Data Query
    with tab1:
        st.header("Query Database")
        
        if query_button:
            if query_method == "By External ID":
                if external_id:
                    with st.spinner("Querying database..."):
                        connection = connect_to_db()
                        
                        if connection:
                            try:
                                # Query main data
                                data = query_content_by_external_id(connection, external_id)
                                st.session_state.queried_data = data
                                
                                # Query summary
                                summary = query_content_summary(connection, external_id)
                                st.session_state.summary_data = summary
                                
                                connection.close()
                                
                                st.success(f"✅ Found {len(data)} records!")
                            except Exception as e:
                                st.error(f"❌ Query error: {e}")
                        else:
                            st.error("❌ Could not connect to database")
                else:
                    st.warning("⚠️ Please enter an External ID")
            else:  # Direct Content IDs
                if content_ids_input:
                    with st.spinner("Loading content IDs..."):
                        # Parse content IDs (support both newline and comma-separated)
                        content_ids = []
                        for line in content_ids_input.split('\n'):
                            # Split by comma as well
                            ids = [id.strip() for id in line.split(',') if id.strip()]
                            content_ids.extend(ids)
                        
                        if content_ids:
                            connection = connect_to_db()
                            
                            if connection:
                                try:
                                    # Query detailed content for these IDs
                                    data = query_detailed_content(connection, content_ids)
                                    
                                    # Convert to format compatible with rest of app
                                    formatted_data = []
                                    for row in data:
                                        formatted_data.append({
                                            'generated_content_id': row['generated_content_id'],
                                            'content_type_id': row['content_type_id'],
                                            'content_type_name': row['content_type_name'],
                                            'difficulty': row['difficulty'],
                                            'standard_id': row['standard_id'],
                                            'standards_external_id': row.get('standards_external_id', 'N/A'),
                                            'created_on': row['created_on'],
                                            'status': row['status']
                                        })
                                    
                                    st.session_state.queried_data = formatted_data
                                    st.session_state.summary_data = None  # No summary for direct IDs
                                    
                                    connection.close()
                                    
                                    found_count = len(formatted_data)
                                    st.success(f"✅ Found {found_count} out of {len(content_ids)} content IDs!")
                                    
                                    if found_count < len(content_ids):
                                        st.warning(f"⚠️ {len(content_ids) - found_count} content IDs were not found or are not active")
                                    
                                except Exception as e:
                                    st.error(f"❌ Query error: {e}")
                            else:
                                st.error("❌ Could not connect to database")
                        else:
                            st.warning("⚠️ No valid content IDs found in input")
                else:
                    st.warning("⚠️ Please enter content IDs")
        
        if st.session_state.queried_data:
            # Show summary only if available (from external_id query)
            if st.session_state.summary_data:
                st.subheader("📊 Summary by Content Type & Difficulty")
                df_summary = pd.DataFrame(st.session_state.summary_data)
                st.dataframe(df_summary, use_container_width=True)
            
            st.subheader("📋 Detailed Records")
            df = pd.DataFrame(st.session_state.queried_data)
            st.dataframe(df, use_container_width=True)
            
            # Export option - generate filename based on query method
            if query_method == "By External ID" and 'external_id' in locals():
                filename = f"content_data_{external_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
            else:
                filename = f"content_data_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
            
            csv = df.to_csv(index=False)
            st.download_button(
                label="📥 Download Data as CSV",
                data=csv,
                file_name=filename,
                mime="text/csv"
            )
        else:
            st.info("👆 Choose a query method in the sidebar and click the query button to get started")
            
            # Show helpful examples
            col1, col2 = st.columns(2)
            
            with col1:
                st.markdown("**Method 1: By External ID**")
                st.markdown("""
                - Query all content for a standard
                - Get summary by difficulty
                - Example: `CCSS.MATH.CONTENT.6.NS.C.6.C+2`
                """)
            
            with col2:
                st.markdown("**Method 2: Direct Content IDs**")
                st.markdown("""
                - Process specific content IDs
                - Skip external_id query
                - Enter one per line or comma-separated
                """)
    
    # Tab 2: Batch Creation
    with tab2:
        st.header("Create Batches")
        
        if st.session_state.queried_data:
            df = pd.DataFrame(st.session_state.queried_data)
            
            col1, col2 = st.columns([2, 1])
            
            with col1:
                st.subheader("Filter Content")
                
                # Filters
                content_types = ['All'] + list(df['content_type_name'].unique())
                selected_content_type = st.selectbox("Content Type", content_types)
                
                difficulties = ['All'] + list(df['difficulty'].unique())
                selected_difficulty = st.selectbox("Difficulty", difficulties)
                
                # Apply filters
                filtered_df = df.copy()
                if selected_content_type != 'All':
                    filtered_df = filtered_df[filtered_df['content_type_name'] == selected_content_type]
                if selected_difficulty != 'All':
                    filtered_df = filtered_df[filtered_df['difficulty'] == selected_difficulty]
                
                st.info(f"📊 Filtered: {len(filtered_df)} records")
                st.dataframe(filtered_df, use_container_width=True)
            
            with col2:
                st.subheader("Selection")
                
                selection_method = st.radio(
                    "Select Method",
                    ["All Filtered", "First N", "Manual Selection"]
                )
                
                if selection_method == "First N":
                    n = st.number_input("Number of records", min_value=1, max_value=len(filtered_df), value=min(10, len(filtered_df)))
                    selected_ids = filtered_df.head(n)['generated_content_id'].tolist()
                elif selection_method == "Manual Selection":
                    selected_indices = st.multiselect(
                        "Select Records",
                        options=range(len(filtered_df)),
                        format_func=lambda x: f"ID: {filtered_df.iloc[x]['generated_content_id']}"
                    )
                    selected_ids = [filtered_df.iloc[i]['generated_content_id'] for i in selected_indices]
                else:
                    selected_ids = filtered_df['generated_content_id'].tolist()
                
                st.metric("Selected Records", len(selected_ids))
                
                if st.button("✅ Confirm Selection", type="primary"):
                    st.session_state.selected_ids = selected_ids
                    st.success(f"✅ Selected {len(selected_ids)} content IDs")
        else:
            st.warning("⚠️ Please query data first in the 'Data Query' tab")
    
    # Tab 3: Execution
    with tab3:
        st.header("Execute Batches")
        
        if st.session_state.selected_ids:
            st.success(f"✅ Ready to process {len(st.session_state.selected_ids)} content IDs")
            
            # Extract content_type_id from selected content
            selected_ids = st.session_state.selected_ids
            
            # Get content type IDs for selected content
            if st.session_state.queried_data:
                df_queried = pd.DataFrame(st.session_state.queried_data)
                selected_df = df_queried[df_queried['generated_content_id'].isin(selected_ids)]
                
                # Get unique content type IDs
                unique_content_types = selected_df[['content_type_id', 'content_type_name']].drop_duplicates()
                
                if len(unique_content_types) > 1:
                    st.warning(f"⚠️ Multiple content types selected: {', '.join(unique_content_types['content_type_name'].tolist())}")
                    st.info("💡 The first content type will be used for execution")
                
                # Use the first (or only) content_type_id
                content_type_id = unique_content_types.iloc[0]['content_type_id']
                content_type_name = unique_content_types.iloc[0]['content_type_name']
                
                st.success(f"📋 Content Type: **{content_type_name}** (ID: `{content_type_id}`)")
            else:
                st.error("❌ No content data available. Please query data first.")
                content_type_id = None
            
            if content_type_id:
                # Show batch preview
                num_batches = (len(selected_ids) + batch_size - 1) // batch_size
                
                st.info(f"📦 Will create {num_batches} batches of up to {batch_size} items each")
                
                # Batch preview
                with st.expander("👀 Preview Batches"):
                    for i in range(0, len(selected_ids), batch_size):
                        batch = selected_ids[i:i + batch_size]
                        st.write(f"**Batch {i//batch_size + 1}**: {len(batch)} items")
                        st.code(', '.join(map(str, batch)))
                
                # Execution configuration summary
                st.subheader("🔧 Execution Configuration")
                config_data = {
                    "Generator Name": generator_name,
                    "Content Type ID": content_type_id,
                    "Content Type Name": content_type_name,
                    "Update Type": update_type,
                    "Batch Size": batch_size,
                    "Dry Run": dry_run,
                    "Target Fields": target_fields.split(',') if target_fields else [],
                    "Total Batches": num_batches,
                    "Total Items": len(selected_ids)
                }
                st.json(config_data)
                
                st.divider()
                
                # Execute button
                col1, col2, col3 = st.columns([1, 1, 1])
                with col2:
                    execute_button = st.button("🚀 Execute All Batches", type="primary", use_container_width=True)
                
                if execute_button:
                    # Configure AWS Step Functions client
                    try:
                        sfn_config = Config(
                            connect_timeout=30,
                            read_timeout=120,
                            retries={"max_attempts": 2}
                        )
                        
                        # Use trilogy profile from saml2aws
                        session = boto3.Session(profile_name='trilogy')
                        sfn_client = session.client(
                            "stepfunctions",
                            region_name=aws_region,
                            config=sfn_config
                        )
                        
                        state_machine_arn = f"arn:aws:states:{aws_region}:{aws_account_id}:stateMachine:{state_machine_name}"
                        
                        st.info(f"📡 Using State Machine: {state_machine_arn}")
                        
                        # Execute batches
                        execution_results = []
                        progress_bar = st.progress(0)
                        status_text = st.empty()
                        
                        for batch_idx in range(0, len(selected_ids), batch_size):
                            batch = selected_ids[batch_idx:batch_idx + batch_size]
                            batch_num = batch_idx // batch_size + 1
                            
                            status_text.text(f"Processing batch {batch_num}/{num_batches}...")
                            
                            # Prepare execution input
                            execution_input = {
                                "content_ids": batch,
                                "update_type": update_type,
                                "content_type_id": content_type_id,
                                "dry_run": dry_run,
                                "generator_name": generator_name,
                                "batch_size": batch_size,
                                "target_fields": target_fields.split(',') if target_fields else []
                            }
                            
                            # Start execution
                            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                            result = start_state_machine_execution(
                                sfn_client,
                                state_machine_arn,
                                execution_input,
                                execution_name=f"streamlit_batch_{timestamp}_{batch_num}"
                            )
                            
                            result['batch_number'] = batch_num
                            result['batch_size'] = len(batch)
                            result['content_ids'] = batch
                            # Store execution parameters for potential rerun
                            result['execution_params'] = {
                                'update_type': update_type,
                                'content_type_id': content_type_id,
                                'dry_run': dry_run,
                                'generator_name': generator_name,
                                'target_fields': target_fields,
                                'state_machine_arn': state_machine_arn,
                                'aws_region': aws_region
                            }
                            execution_results.append(result)
                            
                            # Update progress
                            progress_bar.progress(batch_num / num_batches)
                            
                            # Small delay between batches
                            time.sleep(1)
                        
                        st.session_state.execution_results = execution_results
                        status_text.text("✅ All batches submitted!")
                        progress_bar.progress(1.0)
                        
                        st.success(f"✅ Successfully submitted {len(execution_results)} batches!")
                        
                    except Exception as e:
                        st.error(f"❌ Execution error: {e}")
            else:
                st.error("❌ Could not determine content type. Please ensure content data is loaded.")
        else:
            st.warning("⚠️ Please select content IDs in the 'Batch Creation' tab")
    
    # Tab 4: Results
    with tab4:
        st.header("Execution Results")
        
        if st.session_state.execution_results:
            st.success(f"📊 Showing results for {len(st.session_state.execution_results)} batches")
            
            # Summary metrics
            col1, col2, col3 = st.columns(3)
            
            successful = sum(1 for r in st.session_state.execution_results if r.get('success'))
            failed = len(st.session_state.execution_results) - successful
            total_items = sum(r.get('batch_size', 0) for r in st.session_state.execution_results)
            
            col1.metric("Total Batches", len(st.session_state.execution_results))
            col2.metric("Successful", successful, delta=f"{successful}")
            col3.metric("Total Items", total_items)
            
            st.divider()
            
            # Check status button
            if st.button("🔄 Refresh Status for All Executions"):
                try:
                    sfn_config = Config(
                        connect_timeout=30,
                        read_timeout=120,
                        retries={"max_attempts": 2}
                    )
                    
                    # Use trilogy profile from saml2aws
                    session = boto3.Session(profile_name='trilogy')
                    sfn_client = session.client(
                        "stepfunctions",
                        region_name=aws_region,
                        config=sfn_config
                    )
                    
                    with st.spinner("Checking execution status..."):
                        for result in st.session_state.execution_results:
                            if result.get('success') and 'executionArn' in result:
                                status = check_execution_status(sfn_client, result['executionArn'])
                                result['current_status'] = status.get('status', 'UNKNOWN')
                                result['last_checked'] = datetime.now().isoformat()
                        
                        st.success("✅ Status updated!")
                except Exception as e:
                    st.error(f"❌ Error checking status: {e}")
            
            # Detailed results
            st.subheader("📋 Detailed Execution Results")
            
            for idx, result in enumerate(st.session_state.execution_results):
                with st.expander(f"Batch {result.get('batch_number', idx+1)} - Status: {result.get('current_status', 'SUBMITTED')}"):
                    if result.get('success'):
                        st.success("✅ Execution submitted successfully")
                        st.write(f"**Execution Name:** {result.get('executionName')}")
                        st.write(f"**Execution ARN:** {result.get('executionArn')}")
                        st.write(f"**Start Date:** {result.get('startDate')}")
                        st.write(f"**Batch Size:** {result.get('batch_size')}")
                        st.write(f"**Current Status:** {result.get('current_status', 'RUNNING')}")
                        if result.get('rerun_count'):
                            st.write(f"**🔄 Rerun Count:** {result.get('rerun_count')}")
                        
                        if result.get('content_ids'):
                            with st.expander("View Content IDs"):
                                st.write(result['content_ids'])
                            
                            # Preview button - show when execution succeeded
                            current_status = result.get('current_status', 'RUNNING')
                            if current_status == 'SUCCEEDED':
                                col_preview, col_rerun = st.columns(2)
                                with col_preview:
                                    if st.button(f"🔍 Preview Content", key=f"preview_batch_{idx}"):
                                        open_content_previews(result['content_ids'])
                                with col_rerun:
                                    if st.button(f"🔄 Rerun Batch", key=f"rerun_batch_{idx}"):
                                        st.session_state[f'rerun_batch_{idx}'] = True
                                        st.rerun()
                            elif current_status == 'RUNNING':
                                st.info("⏳ Execution still running. Preview will be available after completion.")
                            elif current_status == 'FAILED':
                                if st.button(f"🔄 Rerun Failed Batch", key=f"rerun_batch_{idx}", type="primary"):
                                    st.session_state[f'rerun_batch_{idx}'] = True
                                    st.rerun()
                            
                            # Handle rerun action
                            if st.session_state.get(f'rerun_batch_{idx}'):
                                st.session_state[f'rerun_batch_{idx}'] = False
                                with st.spinner(f"🔄 Rerunning batch {result.get('batch_number')}..."):
                                    try:
                                        params = result.get('execution_params', {})
                                        sfn_config = Config(
                                            connect_timeout=30,
                                            read_timeout=120,
                                            retries={"max_attempts": 2}
                                        )
                                        session = boto3.Session(profile_name='trilogy')
                                        sfn_client = session.client(
                                            "stepfunctions",
                                            region_name=params.get('aws_region', 'us-east-1'),
                                            config=sfn_config
                                        )
                                        
                                        execution_input = {
                                            "content_ids": result['content_ids'],
                                            "update_type": params.get('update_type', 'fields_regeneration'),
                                            "content_type_id": params.get('content_type_id', ''),
                                            "dry_run": params.get('dry_run', False),
                                            "generator_name": params.get('generator_name', ''),
                                            "batch_size": len(result['content_ids']),
                                            "target_fields": params.get('target_fields', '').split(',') if params.get('target_fields') else []
                                        }
                                        
                                        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                                        new_result = start_state_machine_execution(
                                            sfn_client,
                                            params.get('state_machine_arn', ''),
                                            execution_input,
                                            execution_name=f"rerun_batch_{timestamp}_{result.get('batch_number')}"
                                        )
                                        
                                        if new_result.get('success'):
                                            # Update the existing result with new execution info
                                            result['executionArn'] = new_result['executionArn']
                                            result['executionName'] = new_result['executionName']
                                            result['startDate'] = new_result['startDate']
                                            result['current_status'] = 'SUBMITTED'
                                            result['rerun_count'] = result.get('rerun_count', 0) + 1
                                            st.success(f"✅ Batch {result.get('batch_number')} resubmitted successfully!")
                                            st.rerun()
                                        else:
                                            st.error(f"❌ Rerun failed: {new_result.get('error')}")
                                    except Exception as e:
                                        st.error(f"❌ Rerun error: {e}")
                    else:
                        st.error("❌ Execution failed")
                        st.write(f"**Error:** {result.get('error')}")
                        
                        # Rerun button for failed submissions
                        if result.get('content_ids') and result.get('execution_params'):
                            if st.button(f"🔄 Retry Batch", key=f"retry_batch_{idx}", type="primary"):
                                st.session_state[f'rerun_batch_{idx}'] = True
                                st.rerun()
            
            # Export results
            st.divider()
            results_df = pd.DataFrame([
                {
                    'Batch Number': r.get('batch_number'),
                    'Success': r.get('success'),
                    'Execution Name': r.get('executionName'),
                    'Status': r.get('current_status', 'SUBMITTED'),
                    'Batch Size': r.get('batch_size'),
                    'Start Date': r.get('startDate'),
                    'Error': r.get('error', '')
                }
                for r in st.session_state.execution_results
            ])
            
            csv = results_df.to_csv(index=False)
            st.download_button(
                label="📥 Download Results as CSV",
                data=csv,
                file_name=f"execution_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
                mime="text/csv"
            )
        else:
            st.info("ℹ️ No execution results yet. Execute batches in the 'Execution' tab to see results here.")
    
    # Tab 5: Stimulus
    with tab5:
        st.header("⚡ Stimulus Image Regeneration")
        st.markdown("Regenerate stimulus images for specific content IDs with a custom stimulus function")
        
        st.divider()
        
        # Input Section
        col_left, col_right = st.columns([2, 1])
        
        with col_left:
            st.subheader("📥 Content Input")
            
            stimulus_input_method = st.radio(
                "Input Method",
                ["Direct Content IDs", "By External ID"],
                key="stimulus_input_method",
                horizontal=True
            )
            
            if stimulus_input_method == "Direct Content IDs":
                stimulus_content_ids_input = st.text_area(
                    "Content IDs (one per line or comma-separated)",
                    placeholder="Enter content IDs:\n85a86be0-dcee-4969-ae99-4218f88abbb9\nabc-123-def-456\nghi-789-jkl-012",
                    height=200,
                    key="stimulus_content_ids_input",
                    help="Enter content IDs, one per line or comma-separated"
                )
            else:
                stimulus_external_id = st.text_input(
                    "External ID / Standard Name",
                    placeholder="e.g., CCSS.MATH.CONTENT.6.NS.C.6.C+2",
                    key="stimulus_external_id",
                    help="Enter the external_id or name of the standard to fetch content IDs"
                )
            
            # Load/Parse Content IDs button
            if st.button("📋 Load Content IDs", key="stimulus_load_btn", type="secondary"):
                if stimulus_input_method == "Direct Content IDs":
                    if stimulus_content_ids_input:
                        # Parse content IDs (support both newline and comma-separated)
                        parsed_ids = []
                        for line in stimulus_content_ids_input.split('\n'):
                            ids = [id.strip() for id in line.split(',') if id.strip()]
                            parsed_ids.extend(ids)
                        
                        if parsed_ids:
                            # Query database to get content_type_id for these IDs
                            with st.spinner("Fetching content type information..."):
                                connection = connect_to_db()
                                if connection:
                                    try:
                                        data = query_detailed_content(connection, parsed_ids)
                                        connection.close()
                                        
                                        if data:
                                            # Extract unique content types
                                            content_types = {}
                                            for row in data:
                                                ct_id = row.get('content_type_id')
                                                ct_name = row.get('content_type_name')
                                                if ct_id and ct_id not in content_types:
                                                    content_types[ct_id] = ct_name
                                            
                                            # Store all content types for dropdown selection
                                            st.session_state.stimulus_content_types = content_types
                                            
                                            if content_types:
                                                # Auto-select first content type (user can change via dropdown)
                                                first_ct_id = list(content_types.keys())[0]
                                                first_ct_name = content_types[first_ct_id]
                                                st.session_state.stimulus_content_type_id = first_ct_id
                                                st.session_state.stimulus_content_type_name = first_ct_name
                                                
                                                if len(content_types) > 1:
                                                    st.info(f"ℹ️ Multiple content types detected ({len(content_types)}). Select from dropdown in configuration.")
                                            
                                            st.session_state.stimulus_content_ids = parsed_ids
                                            st.success(f"✅ Loaded {len(parsed_ids)} content IDs (found {len(data)} in database)")
                                        else:
                                            # Still load IDs but warn about missing content type
                                            st.session_state.stimulus_content_ids = parsed_ids
                                            st.session_state.stimulus_content_type_id = None
                                            st.session_state.stimulus_content_type_name = None
                                            st.session_state.stimulus_content_types = {}
                                            st.warning(f"⚠️ Loaded {len(parsed_ids)} content IDs but could not find content type info in database")
                                    except Exception as e:
                                        st.error(f"❌ Database query error: {e}")
                                        st.session_state.stimulus_content_ids = parsed_ids
                                else:
                                    st.error("❌ Could not connect to database")
                                    st.session_state.stimulus_content_ids = parsed_ids
                        else:
                            st.warning("⚠️ No valid content IDs found")
                    else:
                        st.warning("⚠️ Please enter content IDs")
                else:
                    if stimulus_external_id:
                        with st.spinner("Querying database for content IDs..."):
                            connection = connect_to_db()
                            if connection:
                                try:
                                    data = query_content_by_external_id(connection, stimulus_external_id)
                                    connection.close()
                                    
                                    if data:
                                        fetched_ids = [row['generated_content_id'] for row in data]
                                        
                                        # Extract content type info from query results
                                        content_types = {}
                                        for row in data:
                                            ct_id = row.get('content_type_id')
                                            ct_name = row.get('content_type_name')
                                            if ct_id and ct_id not in content_types:
                                                content_types[ct_id] = ct_name
                                        
                                        # Store all content types for dropdown selection
                                        st.session_state.stimulus_content_types = content_types
                                        
                                        if content_types:
                                            first_ct_id = list(content_types.keys())[0]
                                            first_ct_name = content_types[first_ct_id]
                                            st.session_state.stimulus_content_type_id = first_ct_id
                                            st.session_state.stimulus_content_type_name = first_ct_name
                                            
                                            if len(content_types) > 1:
                                                st.info(f"ℹ️ Multiple content types detected ({len(content_types)}). Select from dropdown in configuration.")
                                        
                                        st.session_state.stimulus_content_ids = fetched_ids
                                        st.success(f"✅ Found {len(fetched_ids)} content IDs for '{stimulus_external_id}'")
                                    else:
                                        st.warning("⚠️ No content IDs found for this external ID")
                                except Exception as e:
                                    st.error(f"❌ Query error: {e}")
                            else:
                                st.error("❌ Could not connect to database")
                    else:
                        st.warning("⚠️ Please enter an External ID")
            
            # Show loaded content IDs
            if st.session_state.stimulus_content_ids:
                st.info(f"📊 **{len(st.session_state.stimulus_content_ids)}** content IDs loaded")
                with st.expander("👀 View Content IDs"):
                    for i, cid in enumerate(st.session_state.stimulus_content_ids, 1):
                        st.text(f"{i}. {cid}")
        
        with col_right:
            st.subheader("⚙️ Stimulus Configuration")
            
            stimulus_function = st.text_input(
                "Stimulus Function *",
                placeholder="e.g., create_multi_extended_unit_fraction_number_line_with_bar",
                key="stimulus_function_input",
                help="Enter the name of the stimulus function to use for regeneration"
            )
            
            # Display auto-fetched content type with dropdown if multiple
            st.markdown("**Content Type** *(auto-detected)*")
            
            content_types = st.session_state.stimulus_content_types
            
            if content_types:
                if len(content_types) > 1:
                    # Multiple content types - show dropdown
                    # Create options list with format: "Name (ID)"
                    ct_options = {f"{name}": ct_id for ct_id, name in content_types.items()}
                    
                    selected_name = st.selectbox(
                        "Select Content Type",
                        options=list(ct_options.keys()),
                        key="stimulus_content_type_selector",
                        help="Multiple content types detected. Select the one to use for stimulus regeneration."
                    )
                    
                    stimulus_content_type_id = ct_options[selected_name]
                    st.session_state.stimulus_content_type_id = stimulus_content_type_id
                    st.session_state.stimulus_content_type_name = selected_name
                    
                    st.code(stimulus_content_type_id, language=None)
                else:
                    # Single content type - just display it
                    ct_id = list(content_types.keys())[0]
                    ct_name = content_types[ct_id]
                    st.success(f"📋 **{ct_name}**")
                    st.code(ct_id, language=None)
                    stimulus_content_type_id = ct_id
            else:
                st.warning("⚠️ Load content IDs to auto-detect content type")
                stimulus_content_type_id = None
            
            stimulus_batch_size = st.number_input(
                "Batch Size",
                min_value=1,
                max_value=50,
                value=5,
                key="stimulus_batch_size",
                help="Number of content IDs per batch (default: 5)"
            )
            
            stimulus_max_workers = st.number_input(
                "Max Workers",
                min_value=1,
                max_value=10,
                value=1,
                key="stimulus_max_workers",
                help="Maximum number of parallel workers"
            )
            
            stimulus_dry_run = st.checkbox(
                "Dry Run",
                value=False,
                key="stimulus_dry_run",
                help="Test without making actual changes"
            )
            
            # Clear button
            if st.button("🗑️ Clear All", key="stimulus_clear_btn"):
                st.session_state.stimulus_content_ids = []
                st.session_state.stimulus_execution_results = []
                st.session_state.stimulus_content_type_id = None
                st.session_state.stimulus_content_type_name = None
                st.session_state.stimulus_content_types = {}
                st.rerun()
        
        st.divider()
        
        # Execution Section
        if st.session_state.stimulus_content_ids:
            st.subheader("🚀 Execute Stimulus Regeneration")
            
            content_ids = st.session_state.stimulus_content_ids
            num_batches = (len(content_ids) + stimulus_batch_size - 1) // stimulus_batch_size
            
            # Preview payload
            st.markdown("**📦 Payload Preview (First Batch):**")
            first_batch = content_ids[:stimulus_batch_size]
            preview_payload = {
                "content_ids": first_batch,
                "update_type": "stimulus_image_regeneration",
                "content_type_id": stimulus_content_type_id,
                "dry_run": stimulus_dry_run,
                "max_workers": stimulus_max_workers,
                "batch_size": stimulus_batch_size,
                "stimulus_function": stimulus_function
            }
            st.json(preview_payload)
            
            st.info(f"📦 Will create **{num_batches}** batches of up to **{stimulus_batch_size}** items each")
            
            # Batch preview
            with st.expander("👀 Preview All Batches"):
                for i in range(0, len(content_ids), stimulus_batch_size):
                    batch = content_ids[i:i + stimulus_batch_size]
                    st.write(f"**Batch {i//stimulus_batch_size + 1}**: {len(batch)} items")
                    st.code(', '.join(batch))
            
            # Validation
            can_execute = True
            validation_messages = []
            
            if not stimulus_function:
                can_execute = False
                validation_messages.append("⚠️ Stimulus function is required")
            
            if not stimulus_content_type_id:
                can_execute = False
                validation_messages.append("⚠️ Content Type ID not detected - ensure content IDs are valid and exist in database")
            
            if validation_messages:
                for msg in validation_messages:
                    st.warning(msg)
            
            # Execute button
            col1, col2, col3 = st.columns([1, 1, 1])
            with col2:
                execute_stimulus_btn = st.button(
                    "⚡ Execute Stimulus Regeneration",
                    type="primary",
                    use_container_width=True,
                    disabled=not can_execute,
                    key="execute_stimulus_btn"
                )
            
            if execute_stimulus_btn and can_execute:
                try:
                    # Configure AWS Step Functions client
                    sfn_config = Config(
                        connect_timeout=30,
                        read_timeout=120,
                        retries={"max_attempts": 2}
                    )
                    
                    # Use trilogy profile from saml2aws
                    session = boto3.Session(profile_name='trilogy')
                    sfn_client = session.client(
                        "stepfunctions",
                        region_name=aws_region,
                        config=sfn_config
                    )
                    
                    state_machine_arn = f"arn:aws:states:{aws_region}:{aws_account_id}:stateMachine:{state_machine_name}"
                    
                    st.info(f"📡 Using State Machine: {state_machine_arn}")
                    
                    # Execute batches
                    execution_results = []
                    progress_bar = st.progress(0)
                    status_text = st.empty()
                    
                    for batch_idx in range(0, len(content_ids), stimulus_batch_size):
                        batch = content_ids[batch_idx:batch_idx + stimulus_batch_size]
                        batch_num = batch_idx // stimulus_batch_size + 1
                        
                        status_text.text(f"Processing batch {batch_num}/{num_batches}...")
                        
                        # Prepare execution input for stimulus
                        execution_input = {
                            "content_ids": batch,
                            "update_type": "stimulus_image_regeneration",
                            "content_type_id": stimulus_content_type_id,
                            "dry_run": stimulus_dry_run,
                            "max_workers": stimulus_max_workers,
                            "batch_size": stimulus_batch_size,
                            "stimulus_function": stimulus_function
                        }
                        
                        # Start execution
                        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                        result = start_state_machine_execution(
                            sfn_client,
                            state_machine_arn,
                            execution_input,
                            execution_name=f"stimulus_{timestamp}_{batch_num}"
                        )
                        
                        result['batch_number'] = batch_num
                        result['batch_size'] = len(batch)
                        result['content_ids'] = batch
                        result['stimulus_function'] = stimulus_function
                        result['execution_params'] = {
                            'update_type': 'stimulus_image_regeneration',
                            'content_type_id': stimulus_content_type_id,
                            'dry_run': stimulus_dry_run,
                            'max_workers': stimulus_max_workers,
                            'stimulus_function': stimulus_function,
                            'state_machine_arn': state_machine_arn,
                            'aws_region': aws_region
                        }
                        execution_results.append(result)
                        
                        # Update progress
                        progress_bar.progress(batch_num / num_batches)
                        
                        # Small delay between batches
                        time.sleep(1)
                    
                    st.session_state.stimulus_execution_results = execution_results
                    status_text.text("✅ All batches submitted!")
                    progress_bar.progress(1.0)
                    
                    st.success(f"✅ Successfully submitted {len(execution_results)} stimulus batches!")
                    
                except Exception as e:
                    st.error(f"❌ Execution error: {e}")
        
        # Results Section
        st.divider()
        st.subheader("📈 Stimulus Execution Results")
        
        if st.session_state.stimulus_execution_results:
            results = st.session_state.stimulus_execution_results
            
            # Summary metrics
            col1, col2, col3, col4 = st.columns(4)
            
            successful = sum(1 for r in results if r.get('success'))
            failed = len(results) - successful
            total_items = sum(r.get('batch_size', 0) for r in results)
            
            col1.metric("Total Batches", len(results))
            col2.metric("Successful", successful)
            col3.metric("Failed", failed)
            col4.metric("Total Items", total_items)
            
            # Refresh status button
            if st.button("🔄 Refresh Status", key="stimulus_refresh_status"):
                try:
                    sfn_config = Config(
                        connect_timeout=30,
                        read_timeout=120,
                        retries={"max_attempts": 2}
                    )
                    
                    session = boto3.Session(profile_name='trilogy')
                    sfn_client = session.client(
                        "stepfunctions",
                        region_name=aws_region,
                        config=sfn_config
                    )
                    
                    with st.spinner("Checking execution status..."):
                        for result in results:
                            if result.get('success') and 'executionArn' in result:
                                status = check_execution_status(sfn_client, result['executionArn'])
                                result['current_status'] = status.get('status', 'UNKNOWN')
                                result['last_checked'] = datetime.now().isoformat()
                        
                        st.success("✅ Status updated!")
                        st.rerun()
                except Exception as e:
                    st.error(f"❌ Error checking status: {e}")
            
            # Detailed results
            for idx, result in enumerate(results):
                status_icon = "✅" if result.get('current_status') == 'SUCCEEDED' else "⏳" if result.get('current_status') == 'RUNNING' else "❌" if result.get('current_status') == 'FAILED' else "📤"
                with st.expander(f"{status_icon} Batch {result.get('batch_number', idx+1)} - {result.get('current_status', 'SUBMITTED')} ({result.get('batch_size', 0)} items)"):
                    if result.get('success'):
                        st.write(f"**Execution Name:** {result.get('executionName')}")
                        st.write(f"**Execution ARN:** `{result.get('executionArn')}`")
                        st.write(f"**Stimulus Function:** `{result.get('stimulus_function')}`")
                        st.write(f"**Start Date:** {result.get('startDate')}")
                        st.write(f"**Current Status:** {result.get('current_status', 'SUBMITTED')}")
                        
                        with st.expander("View Content IDs"):
                            st.write(result.get('content_ids', []))
                        
                        # Preview button for succeeded executions
                        if result.get('current_status') == 'SUCCEEDED':
                            if st.button(f"🔍 Preview Content", key=f"stimulus_preview_{idx}"):
                                open_content_previews(result.get('content_ids', []))
                    else:
                        st.error(f"❌ Execution failed: {result.get('error')}")
            
            # Export results
            st.divider()
            results_df = pd.DataFrame([
                {
                    'Batch Number': r.get('batch_number'),
                    'Success': r.get('success'),
                    'Execution Name': r.get('executionName'),
                    'Stimulus Function': r.get('stimulus_function'),
                    'Status': r.get('current_status', 'SUBMITTED'),
                    'Batch Size': r.get('batch_size'),
                    'Start Date': r.get('startDate'),
                    'Error': r.get('error', '')
                }
                for r in results
            ])
            
            csv = results_df.to_csv(index=False)
            st.download_button(
                label="📥 Download Stimulus Results as CSV",
                data=csv,
                file_name=f"stimulus_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
                mime="text/csv",
                key="stimulus_download_csv"
            )
        else:
            st.info("ℹ️ No stimulus execution results yet. Load content IDs and execute to see results here.")
    
    # Tab 6: Deactivate
    with tab6:
        st.header("🔴 Deactivate / Activate Content")
        st.markdown("Deactivate or activate content by changing their status in the database")
        
        st.divider()
        
        # Input Section
        col_left, col_right = st.columns([2, 1])
        
        with col_left:
            st.subheader("📥 Content IDs Input")
            
            deactivate_content_ids_input = st.text_area(
                "Content IDs (one per line or comma-separated)",
                placeholder="Enter content IDs:\n85a86be0-dcee-4969-ae99-4218f88abbb9\nabc-123-def-456\nghi-789-jkl-012",
                height=250,
                key="deactivate_content_ids_input",
                help="Enter content IDs, one per line or comma-separated"
            )
            
            # Load/Parse Content IDs button
            if st.button("📋 Load Content IDs", key="deactivate_load_btn", type="secondary"):
                if deactivate_content_ids_input:
                    # Parse content IDs (support both newline and comma-separated)
                    parsed_ids = []
                    for line in deactivate_content_ids_input.split('\n'):
                        ids = [id.strip() for id in line.split(',') if id.strip()]
                        parsed_ids.extend(ids)
                    
                    if parsed_ids:
                        st.session_state.deactivate_content_ids = parsed_ids
                        st.success(f"✅ Loaded {len(parsed_ids)} content IDs")
                    else:
                        st.warning("⚠️ No valid content IDs found")
                else:
                    st.warning("⚠️ Please enter content IDs")
            
            # Show loaded content IDs
            if st.session_state.deactivate_content_ids:
                st.info(f"📊 **{len(st.session_state.deactivate_content_ids)}** content IDs loaded")
                with st.expander("👀 View Content IDs"):
                    for i, cid in enumerate(st.session_state.deactivate_content_ids, 1):
                        st.text(f"{i}. {cid}")
        
        with col_right:
            st.subheader("⚙️ Configuration")
            
            # Radio button for deactivate/activate
            status_action = st.radio(
                "Action",
                ["Deactivate", "Activate"],
                index=0,  # Default to Deactivate
                key="deactivate_status_action",
                help="Choose whether to deactivate (set status='inactive') or activate (set status='active') the content"
            )
            
            # Map action to status value
            status_value = "inactive" if status_action == "Deactivate" else "active"
            
            st.markdown(f"**Status will be set to:** `{status_value}`")
            
            deactivate_batch_size = st.number_input(
                "Batch Size",
                min_value=1,
                max_value=50,
                value=50,
                key="deactivate_batch_size",
                help="Number of content IDs per batch (max: 50)"
            )
            
            deactivate_dry_run = st.checkbox(
                "Dry Run",
                value=False,
                key="deactivate_dry_run",
                help="Test without making actual changes"
            )
            
            # Clear button
            if st.button("🗑️ Clear All", key="deactivate_clear_btn"):
                st.session_state.deactivate_content_ids = []
                st.session_state.deactivate_execution_results = []
                st.rerun()
        
        st.divider()
        
        # Execution Section
        if st.session_state.deactivate_content_ids:
            st.subheader("🚀 Execute Status Update")
            
            content_ids = st.session_state.deactivate_content_ids
            num_batches = (len(content_ids) + deactivate_batch_size - 1) // deactivate_batch_size
            
            # Build SQL statement for preview
            first_batch = content_ids[:deactivate_batch_size]
            first_batch_ids_str = "', '".join(first_batch)
            preview_sql = f"UPDATE alphacoachbot.content_gen_generated_content SET status = '{status_value}' WHERE id IN ('{first_batch_ids_str}');"
            
            # Preview payload
            st.markdown("**📦 Payload Preview (First Batch):**")
            preview_payload = {
                "content_ids": first_batch,
                "update_type": "sql_update",
                "content_type_id": "",
                "max_workers": 1,
                "dry_run": deactivate_dry_run,
                "sql_statement": preview_sql
            }
            st.json(preview_payload)
            
            st.info(f"📦 Will create **{num_batches}** batches of up to **{deactivate_batch_size}** items each")
            
            # Batch preview
            with st.expander("👀 Preview All Batches"):
                for i in range(0, len(content_ids), deactivate_batch_size):
                    batch = content_ids[i:i + deactivate_batch_size]
                    batch_ids_str = "', '".join(batch)
                    batch_sql = f"UPDATE alphacoachbot.content_gen_generated_content SET status = '{status_value}' WHERE id IN ('{batch_ids_str}');"
                    st.write(f"**Batch {i//deactivate_batch_size + 1}**: {len(batch)} items")
                    st.code(batch_sql, language="sql")
            
            # Execute button
            col1, col2, col3 = st.columns([1, 1, 1])
            with col2:
                action_label = "Deactivate" if status_action == "Deactivate" else "Activate"
                execute_deactivate_btn = st.button(
                    f"⚡ Execute {action_label}",
                    type="primary",
                    use_container_width=True,
                    key="execute_deactivate_btn"
                )
            
            if execute_deactivate_btn:
                try:
                    # Configure AWS Step Functions client
                    sfn_config = Config(
                        connect_timeout=30,
                        read_timeout=120,
                        retries={"max_attempts": 2}
                    )
                    
                    # Use trilogy profile from saml2aws
                    session = boto3.Session(profile_name='trilogy')
                    sfn_client = session.client(
                        "stepfunctions",
                        region_name=aws_region,
                        config=sfn_config
                    )
                    
                    state_machine_arn = f"arn:aws:states:{aws_region}:{aws_account_id}:stateMachine:{state_machine_name}"
                    
                    st.info(f"📡 Using State Machine: {state_machine_arn}")
                    
                    # Execute batches
                    execution_results = []
                    progress_bar = st.progress(0)
                    status_text = st.empty()
                    
                    for batch_idx in range(0, len(content_ids), deactivate_batch_size):
                        batch = content_ids[batch_idx:batch_idx + deactivate_batch_size]
                        batch_num = batch_idx // deactivate_batch_size + 1
                        
                        status_text.text(f"Processing batch {batch_num}/{num_batches}...")
                        
                        # Build SQL statement for this batch
                        batch_ids_str = "', '".join(batch)
                        sql_statement = f"UPDATE alphacoachbot.content_gen_generated_content SET status = '{status_value}' WHERE id IN ('{batch_ids_str}');"
                        
                        # Prepare execution input
                        execution_input = {
                            "content_ids": batch,
                            "update_type": "sql_update",
                            "content_type_id": "",
                            "max_workers": 1,
                            "dry_run": deactivate_dry_run,
                            "sql_statement": sql_statement
                        }
                        
                        # Start execution
                        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                        result = start_state_machine_execution(
                            sfn_client,
                            state_machine_arn,
                            execution_input,
                            execution_name=f"{status_action.lower()}_{timestamp}_{batch_num}"
                        )
                        
                        result['batch_number'] = batch_num
                        result['batch_size'] = len(batch)
                        result['content_ids'] = batch
                        result['action'] = status_action
                        result['status_value'] = status_value
                        result['sql_statement'] = sql_statement
                        result['execution_params'] = {
                            'update_type': 'sql_update',
                            'dry_run': deactivate_dry_run,
                            'state_machine_arn': state_machine_arn,
                            'aws_region': aws_region
                        }
                        execution_results.append(result)
                        
                        # Update progress
                        progress_bar.progress(batch_num / num_batches)
                        
                        # Small delay between batches
                        time.sleep(1)
                    
                    st.session_state.deactivate_execution_results = execution_results
                    status_text.text("✅ All batches submitted!")
                    progress_bar.progress(1.0)
                    
                    st.success(f"✅ Successfully submitted {len(execution_results)} {status_action.lower()} batches!")
                    
                except Exception as e:
                    st.error(f"❌ Execution error: {e}")
        
        # Results Section
        st.divider()
        st.subheader("📈 Deactivate/Activate Execution Results")
        
        if st.session_state.deactivate_execution_results:
            results = st.session_state.deactivate_execution_results
            
            # Summary metrics
            col1, col2, col3, col4 = st.columns(4)
            
            successful = sum(1 for r in results if r.get('success'))
            failed = len(results) - successful
            total_items = sum(r.get('batch_size', 0) for r in results)
            
            col1.metric("Total Batches", len(results))
            col2.metric("Successful", successful)
            col3.metric("Failed", failed)
            col4.metric("Total Items", total_items)
            
            # Refresh status button
            if st.button("🔄 Refresh Status", key="deactivate_refresh_status"):
                try:
                    sfn_config = Config(
                        connect_timeout=30,
                        read_timeout=120,
                        retries={"max_attempts": 2}
                    )
                    
                    session = boto3.Session(profile_name='trilogy')
                    sfn_client = session.client(
                        "stepfunctions",
                        region_name=aws_region,
                        config=sfn_config
                    )
                    
                    with st.spinner("Checking execution status..."):
                        for result in results:
                            if result.get('success') and 'executionArn' in result:
                                status = check_execution_status(sfn_client, result['executionArn'])
                                result['current_status'] = status.get('status', 'UNKNOWN')
                                result['last_checked'] = datetime.now().isoformat()
                        
                        st.success("✅ Status updated!")
                        st.rerun()
                except Exception as e:
                    st.error(f"❌ Error checking status: {e}")
            
            # Detailed results
            for idx, result in enumerate(results):
                status_icon = "✅" if result.get('current_status') == 'SUCCEEDED' else "⏳" if result.get('current_status') == 'RUNNING' else "❌" if result.get('current_status') == 'FAILED' else "📤"
                action_label = result.get('action', 'Deactivate')
                with st.expander(f"{status_icon} Batch {result.get('batch_number', idx+1)} - {action_label} - {result.get('current_status', 'SUBMITTED')} ({result.get('batch_size', 0)} items)"):
                    if result.get('success'):
                        st.write(f"**Execution Name:** {result.get('executionName')}")
                        st.write(f"**Execution ARN:** `{result.get('executionArn')}`")
                        st.write(f"**Action:** {result.get('action', 'Deactivate')} (status = `{result.get('status_value', 'inactive')}`)")
                        st.write(f"**Start Date:** {result.get('startDate')}")
                        st.write(f"**Current Status:** {result.get('current_status', 'SUBMITTED')}")
                        
                        with st.expander("View SQL Statement"):
                            st.code(result.get('sql_statement', ''), language="sql")
                        
                        with st.expander("View Content IDs"):
                            st.write(result.get('content_ids', []))
                    else:
                        st.error(f"❌ Execution failed: {result.get('error')}")
            
            # Export results
            st.divider()
            results_df = pd.DataFrame([
                {
                    'Batch Number': r.get('batch_number'),
                    'Action': r.get('action', 'Deactivate'),
                    'Success': r.get('success'),
                    'Execution Name': r.get('executionName'),
                    'Status': r.get('current_status', 'SUBMITTED'),
                    'Batch Size': r.get('batch_size'),
                    'Start Date': r.get('startDate'),
                    'Error': r.get('error', '')
                }
                for r in results
            ])
            
            csv = results_df.to_csv(index=False)
            st.download_button(
                label="📥 Download Results as CSV",
                data=csv,
                file_name=f"deactivate_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
                mime="text/csv",
                key="deactivate_download_csv"
            )
        else:
            st.info("ℹ️ No execution results yet. Load content IDs and execute to see results here.")
    
    # Tab 7: Difficulty-Re
    with tab7:
        st.header("🎯 Difficulty-Re - Update Content Difficulty")
        st.markdown("Update the difficulty attribute (easy, medium, hard) for content items")
        
        st.divider()
        
        # Input Section
        col_left, col_right = st.columns([2, 1])
        
        with col_left:
            st.subheader("📥 Content IDs Input")
            
            difficulty_re_content_ids_input = st.text_area(
                "Content IDs (one per line or comma-separated)",
                placeholder="Enter content IDs:\n011eda9e-70c0-4e0d-bdb1-2180d5d8a12c\nabc-123-def-456\nghi-789-jkl-012",
                height=250,
                key="difficulty_re_content_ids_input",
                help="Enter content IDs, one per line or comma-separated"
            )
            
            # Load/Parse Content IDs button
            if st.button("📋 Load Content IDs", key="difficulty_re_load_btn", type="secondary"):
                if difficulty_re_content_ids_input:
                    # Parse content IDs (support both newline and comma-separated)
                    parsed_ids = []
                    for line in difficulty_re_content_ids_input.split('\n'):
                        ids = [id.strip() for id in line.split(',') if id.strip()]
                        parsed_ids.extend(ids)
                    
                    if parsed_ids:
                        st.session_state.difficulty_re_content_ids = parsed_ids
                        st.success(f"✅ Loaded {len(parsed_ids)} content IDs")
                    else:
                        st.warning("⚠️ No valid content IDs found")
                else:
                    st.warning("⚠️ Please enter content IDs")
            
            # Show loaded content IDs
            if st.session_state.difficulty_re_content_ids:
                st.info(f"📊 **{len(st.session_state.difficulty_re_content_ids)}** content IDs loaded")
                with st.expander("👀 View Content IDs"):
                    for i, cid in enumerate(st.session_state.difficulty_re_content_ids, 1):
                        st.text(f"{i}. {cid}")
        
        with col_right:
            st.subheader("⚙️ Configuration")
            
            # Radio button for difficulty selection
            difficulty_option = st.radio(
                "Difficulty",
                ["easy", "medium", "hard"],
                index=0,  # Default to easy
                key="difficulty_re_option",
                help="Select the difficulty level to set for the content"
            )
            
            st.markdown(f"**Difficulty will be set to:** `{difficulty_option}`")
            
            difficulty_re_batch_size = st.number_input(
                "Batch Size",
                min_value=1,
                max_value=50,
                value=50,
                key="difficulty_re_batch_size",
                help="Number of content IDs per batch (max: 50)"
            )
            
            difficulty_re_dry_run = st.checkbox(
                "Dry Run",
                value=False,
                key="difficulty_re_dry_run",
                help="Test without making actual changes"
            )
            
            # Clear button
            if st.button("🗑️ Clear All", key="difficulty_re_clear_btn"):
                st.session_state.difficulty_re_content_ids = []
                st.session_state.difficulty_re_execution_results = []
                st.rerun()
        
        st.divider()
        
        # Execution Section
        if st.session_state.difficulty_re_content_ids:
            st.subheader("🚀 Execute Difficulty Update")
            
            content_ids = st.session_state.difficulty_re_content_ids
            num_batches = (len(content_ids) + difficulty_re_batch_size - 1) // difficulty_re_batch_size
            
            # Build SQL statement for preview
            first_batch = content_ids[:difficulty_re_batch_size]
            first_batch_ids_str = "', '".join(first_batch)
            preview_sql = f"UPDATE alphacoachbot.content_gen_generated_content_attributes SET attribute_value = '{difficulty_option}' WHERE generated_content_id IN ('{first_batch_ids_str}') AND attribute_name = 'difficulty';"
            
            # Preview payload
            st.markdown("**📦 Payload Preview (First Batch):**")
            preview_payload = {
                "content_ids": first_batch,
                "update_type": "sql_update",
                "content_type_id": "",
                "max_workers": 1,
                "dry_run": difficulty_re_dry_run,
                "sql_statement": preview_sql
            }
            st.json(preview_payload)
            
            st.info(f"📦 Will create **{num_batches}** batches of up to **{difficulty_re_batch_size}** items each")
            
            # Batch preview
            with st.expander("👀 Preview All Batches"):
                for i in range(0, len(content_ids), difficulty_re_batch_size):
                    batch = content_ids[i:i + difficulty_re_batch_size]
                    batch_ids_str = "', '".join(batch)
                    batch_sql = f"UPDATE alphacoachbot.content_gen_generated_content_attributes SET attribute_value = '{difficulty_option}' WHERE generated_content_id IN ('{batch_ids_str}') AND attribute_name = 'difficulty';"
                    st.write(f"**Batch {i//difficulty_re_batch_size + 1}**: {len(batch)} items")
                    st.code(batch_sql, language="sql")
            
            # Execute button
            col1, col2, col3 = st.columns([1, 1, 1])
            with col2:
                execute_difficulty_re_btn = st.button(
                    f"⚡ Execute Difficulty Update ({difficulty_option})",
                    type="primary",
                    use_container_width=True,
                    key="execute_difficulty_re_btn"
                )
            
            if execute_difficulty_re_btn:
                try:
                    # Configure AWS Step Functions client
                    sfn_config = Config(
                        connect_timeout=30,
                        read_timeout=120,
                        retries={"max_attempts": 2}
                    )
                    
                    # Use trilogy profile from saml2aws
                    session = boto3.Session(profile_name='trilogy')
                    sfn_client = session.client(
                        "stepfunctions",
                        region_name=aws_region,
                        config=sfn_config
                    )
                    
                    state_machine_arn = f"arn:aws:states:{aws_region}:{aws_account_id}:stateMachine:{state_machine_name}"
                    
                    st.info(f"📡 Using State Machine: {state_machine_arn}")
                    
                    # Execute batches
                    execution_results = []
                    progress_bar = st.progress(0)
                    status_text = st.empty()
                    
                    for batch_idx in range(0, len(content_ids), difficulty_re_batch_size):
                        batch = content_ids[batch_idx:batch_idx + difficulty_re_batch_size]
                        batch_num = batch_idx // difficulty_re_batch_size + 1
                        
                        status_text.text(f"Processing batch {batch_num}/{num_batches}...")
                        
                        # Build SQL statement for this batch
                        batch_ids_str = "', '".join(batch)
                        sql_statement = f"UPDATE alphacoachbot.content_gen_generated_content_attributes SET attribute_value = '{difficulty_option}' WHERE generated_content_id IN ('{batch_ids_str}') AND attribute_name = 'difficulty';"
                        
                        # Prepare execution input
                        execution_input = {
                            "content_ids": batch,
                            "update_type": "sql_update",
                            "content_type_id": "",
                            "max_workers": 1,
                            "dry_run": difficulty_re_dry_run,
                            "sql_statement": sql_statement
                        }
                        
                        # Start execution
                        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                        result = start_state_machine_execution(
                            sfn_client,
                            state_machine_arn,
                            execution_input,
                            execution_name=f"difficulty_re_{difficulty_option}_{timestamp}_{batch_num}"
                        )
                        
                        result['batch_number'] = batch_num
                        result['batch_size'] = len(batch)
                        result['content_ids'] = batch
                        result['difficulty'] = difficulty_option
                        result['sql_statement'] = sql_statement
                        result['current_status'] = 'SUBMITTED'  # Initial status
                        result['execution_params'] = {
                            'update_type': 'sql_update',
                            'dry_run': difficulty_re_dry_run,
                            'state_machine_arn': state_machine_arn,
                            'aws_region': aws_region
                        }
                        execution_results.append(result)
                        
                        # Update progress
                        progress_bar.progress(batch_num / num_batches)
                        
                        # Small delay between batches
                        time.sleep(1)
                    
                    st.session_state.difficulty_re_execution_results = execution_results
                    status_text.text("✅ All batches submitted!")
                    progress_bar.progress(1.0)
                    
                    st.success(f"✅ Successfully submitted {len(execution_results)} difficulty update batches!")
                    
                except Exception as e:
                    st.error(f"❌ Execution error: {e}")
        
        # Results Section
        st.divider()
        st.subheader("📈 Difficulty Update Execution Results")
        
        if st.session_state.difficulty_re_execution_results:
            results = st.session_state.difficulty_re_execution_results
            
            # Summary metrics
            col1, col2, col3, col4 = st.columns(4)
            
            successful = sum(1 for r in results if r.get('success'))
            failed = len(results) - successful
            total_items = sum(r.get('batch_size', 0) for r in results)
            
            col1.metric("Total Batches", len(results))
            col2.metric("Successful", successful)
            col3.metric("Failed", failed)
            col4.metric("Total Items", total_items)
            
            # Refresh status button
            if st.button("🔄 Refresh Status", key="difficulty_re_refresh_status"):
                try:
                    sfn_config = Config(
                        connect_timeout=30,
                        read_timeout=120,
                        retries={"max_attempts": 2}
                    )
                    
                    session = boto3.Session(profile_name='trilogy')
                    sfn_client = session.client(
                        "stepfunctions",
                        region_name=aws_region,
                        config=sfn_config
                    )
                    
                    updated_results = []
                    for result in results:
                        if result.get('success') and result.get('executionArn'):
                            status_info = check_execution_status(sfn_client, result['executionArn'])
                            result['current_status'] = status_info.get('status', 'UNKNOWN')
                            result['startDate'] = status_info.get('startDate')
                            result['stopDate'] = status_info.get('stopDate')
                            result['output'] = status_info.get('output')
                            result['error'] = status_info.get('error')
                            result['cause'] = status_info.get('cause')
                        updated_results.append(result)
                    
                    st.session_state.difficulty_re_execution_results = updated_results
                    st.success("✅ Status refreshed!")
                    st.rerun()
                except Exception as e:
                    st.error(f"❌ Error refreshing status: {e}")
            
            # Results table
            st.markdown("**📋 Execution Details:**")
            for idx, result in enumerate(results):
                if result.get('success'):
                    # Get status and determine icon
                    current_status = result.get('current_status', 'SUBMITTED')
                    status_icon = "✅" if current_status == "SUCCEEDED" else "⏳" if current_status == "RUNNING" else "❌" if current_status == "FAILED" else "📤"
                    
                    with st.expander(f"{status_icon} Batch {result.get('batch_number', idx+1)} - {result.get('executionName', 'N/A')} - Status: {current_status}"):
                        st.write(f"**Execution ARN:** {result.get('executionArn')}")
                        st.write(f"**Difficulty:** {result.get('difficulty')}")
                        st.write(f"**Batch Size:** {result.get('batch_size')}")
                        st.write(f"**Start Date:** {result.get('startDate')}")
                        st.write(f"**Current Status:** {current_status}")
                        
                        with st.expander("View SQL Statement"):
                            st.code(result.get('sql_statement', ''), language="sql")
                        
                        with st.expander("View Content IDs"):
                            st.write(result.get('content_ids', []))
                else:
                    st.error(f"❌ Execution failed: {result.get('error')}")
            
            # Export results
            st.divider()
            results_df = pd.DataFrame([
                {
                    'Batch Number': r.get('batch_number'),
                    'Difficulty': r.get('difficulty', 'N/A'),
                    'Success': r.get('success'),
                    'Execution Name': r.get('executionName'),
                    'Status': r.get('current_status', 'SUBMITTED'),
                    'Batch Size': r.get('batch_size'),
                    'Start Date': r.get('startDate'),
                    'Error': r.get('error', '')
                }
                for r in results
            ])
            
            csv = results_df.to_csv(index=False)
            st.download_button(
                label="📥 Download Results as CSV",
                data=csv,
                file_name=f"difficulty_re_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
                mime="text/csv",
                key="difficulty_re_download_csv"
            )
        else:
            st.info("ℹ️ No execution results yet. Load content IDs and execute to see results here.")
    
    # Tab 8: Explanation-Re
    with tab8:
        st.header("📝 Explanation-Re - Regenerate Answer Explanations")
        st.markdown("Regenerate answer explanations for MCQ content using fields_regeneration")
        
        st.divider()
        
        # Input Section
        col_left, col_right = st.columns([2, 1])
        
        with col_left:
            st.subheader("📥 Content Input")
            
            explanation_re_input_method = st.radio(
                "Input Method",
                ["Direct Content IDs", "By External ID"],
                key="explanation_re_input_method",
                horizontal=True
            )
            
            if explanation_re_input_method == "Direct Content IDs":
                explanation_re_content_ids_input = st.text_area(
                    "Content IDs (one per line or comma-separated)",
                    placeholder="Enter content IDs:\n6a0827a1-50ed-4601-881a-d5317943577d\nabc-123-def-456\nghi-789-jkl-012",
                    height=200,
                    key="explanation_re_content_ids_input",
                    help="Enter content IDs, one per line or comma-separated"
                )
            else:
                explanation_re_external_id = st.text_input(
                    "External ID / Standard Name",
                    placeholder="e.g., CCSS.MATH.CONTENT.6.NS.C.6.C+2",
                    key="explanation_re_external_id",
                    help="Enter the external_id or name of the standard to fetch content IDs"
                )
            
            # Load/Parse Content IDs button
            if st.button("📋 Load Content IDs", key="explanation_re_load_btn", type="secondary"):
                if explanation_re_input_method == "Direct Content IDs":
                    if explanation_re_content_ids_input:
                        # Parse content IDs (support both newline and comma-separated)
                        parsed_ids = []
                        for line in explanation_re_content_ids_input.split('\n'):
                            ids = [id.strip() for id in line.split(',') if id.strip()]
                            parsed_ids.extend(ids)
                        
                        if parsed_ids:
                            # Query database to get content_type_id for these IDs
                            with st.spinner("Fetching content type information..."):
                                connection = connect_to_db()
                                if connection:
                                    try:
                                        data = query_detailed_content(connection, parsed_ids)
                                        connection.close()
                                        
                                        if data:
                                            # Extract unique content types and create mapping
                                            content_types = {}
                                            content_id_to_type_map = {}
                                            for row in data:
                                                content_id = row.get('generated_content_id')
                                                ct_id = row.get('content_type_id')
                                                ct_name = row.get('content_type_name')
                                                if ct_id and ct_id not in content_types:
                                                    content_types[ct_id] = ct_name
                                                if content_id and ct_id:
                                                    content_id_to_type_map[content_id] = ct_id
                                            
                                            # Store all content types for dropdown selection
                                            st.session_state.explanation_re_content_types = content_types
                                            st.session_state.explanation_re_content_id_to_type_map = content_id_to_type_map
                                            st.session_state.explanation_re_all_content_ids = parsed_ids
                                            
                                            if content_types:
                                                # Auto-select first content type (user can change via dropdown)
                                                first_ct_id = list(content_types.keys())[0]
                                                first_ct_name = content_types[first_ct_id]
                                                st.session_state.explanation_re_content_type_id = first_ct_id
                                                st.session_state.explanation_re_content_type_name = first_ct_name
                                                
                                                # Filter content IDs by selected content type
                                                filtered_ids = [
                                                    cid for cid in parsed_ids 
                                                    if content_id_to_type_map.get(cid) == first_ct_id
                                                ]
                                                st.session_state.explanation_re_content_ids = filtered_ids
                                                
                                                if len(content_types) > 1:
                                                    st.info(f"ℹ️ Multiple content types detected ({len(content_types)}). Select from dropdown in configuration.")
                                                    st.info(f"📋 Filtered to {len(filtered_ids)} content IDs matching '{first_ct_name}'")
                                            
                                            st.success(f"✅ Loaded {len(parsed_ids)} content IDs (found {len(data)} in database)")
                                        else:
                                            # Still load IDs but warn about missing content type
                                            st.session_state.explanation_re_content_ids = parsed_ids
                                            st.session_state.explanation_re_content_type_id = None
                                            st.session_state.explanation_re_content_type_name = None
                                            st.session_state.explanation_re_content_types = {}
                                            st.warning(f"⚠️ Loaded {len(parsed_ids)} content IDs but could not find content type info in database")
                                    except Exception as e:
                                        st.error(f"❌ Database query error: {e}")
                                        st.session_state.explanation_re_content_ids = parsed_ids
                                else:
                                    st.error("❌ Could not connect to database")
                                    st.session_state.explanation_re_content_ids = parsed_ids
                        else:
                            st.warning("⚠️ No valid content IDs found")
                    else:
                        st.warning("⚠️ Please enter content IDs")
                else:
                    if explanation_re_external_id:
                        with st.spinner("Querying database for content IDs..."):
                            connection = connect_to_db()
                            if connection:
                                try:
                                    data = query_content_by_external_id(connection, explanation_re_external_id)
                                    connection.close()
                                    
                                    if data:
                                        fetched_ids = [row['generated_content_id'] for row in data]
                                        
                                        # Extract content type info from query results and create mapping
                                        content_types = {}
                                        content_id_to_type_map = {}
                                        for row in data:
                                            content_id = row.get('generated_content_id')
                                            ct_id = row.get('content_type_id')
                                            ct_name = row.get('content_type_name')
                                            if ct_id and ct_id not in content_types:
                                                content_types[ct_id] = ct_name
                                            if content_id and ct_id:
                                                content_id_to_type_map[content_id] = ct_id
                                        
                                        # Store all content types for dropdown selection
                                        st.session_state.explanation_re_content_types = content_types
                                        st.session_state.explanation_re_content_id_to_type_map = content_id_to_type_map
                                        st.session_state.explanation_re_all_content_ids = fetched_ids
                                        
                                        if content_types:
                                            first_ct_id = list(content_types.keys())[0]
                                            first_ct_name = content_types[first_ct_id]
                                            st.session_state.explanation_re_content_type_id = first_ct_id
                                            st.session_state.explanation_re_content_type_name = first_ct_name
                                            
                                            # Filter content IDs by selected content type
                                            filtered_ids = [
                                                cid for cid in fetched_ids 
                                                if content_id_to_type_map.get(cid) == first_ct_id
                                            ]
                                            st.session_state.explanation_re_content_ids = filtered_ids
                                            
                                            if len(content_types) > 1:
                                                st.info(f"ℹ️ Multiple content types detected ({len(content_types)}). Select from dropdown in configuration.")
                                                st.info(f"📋 Filtered to {len(filtered_ids)} content IDs matching '{first_ct_name}'")
                                        
                                        st.success(f"✅ Found {len(fetched_ids)} content IDs for '{explanation_re_external_id}'")
                                    else:
                                        st.warning("⚠️ No content IDs found for this external ID")
                                except Exception as e:
                                    st.error(f"❌ Query error: {e}")
                            else:
                                st.error("❌ Could not connect to database")
                    else:
                        st.warning("⚠️ Please enter an External ID")
            
            # Show loaded content IDs (filtered by selected content type)
            if st.session_state.explanation_re_content_ids:
                total_loaded = len(st.session_state.explanation_re_all_content_ids) if st.session_state.explanation_re_all_content_ids else len(st.session_state.explanation_re_content_ids)
                filtered_count = len(st.session_state.explanation_re_content_ids)
                
                if total_loaded > filtered_count:
                    st.info(f"📊 **{filtered_count}** content IDs loaded (filtered from {total_loaded} total)")
                else:
                    st.info(f"📊 **{filtered_count}** content IDs loaded")
                
                with st.expander("👀 View Content IDs"):
                    for i, cid in enumerate(st.session_state.explanation_re_content_ids, 1):
                        st.text(f"{i}. {cid}")
        
        with col_right:
            st.subheader("⚙️ Configuration")
            
            # Generator name selection
            generator_option = st.radio(
                "Generator Name",
                ["MCQ-rewrite-answer-explanations-copy", "MCQ-rewrite-answer-explanations-copy@3-options", "Custom"],
                index=1,  # Default to @3-options
                key="explanation_re_generator_option",
                help="Select the generator name to use"
            )
            
            if generator_option == "Custom":
                explanation_re_generator_name = st.text_input(
                    "Custom Generator Name *",
                    placeholder="e.g., MCQ-rewrite-answer-explanations-copy@custom",
                    key="explanation_re_custom_generator",
                    help="Enter custom generator name"
                )
            else:
                explanation_re_generator_name = generator_option
            
            # Display auto-fetched content type with dropdown if multiple
            st.markdown("**Content Type** *(auto-detected)*")
            
            content_types = st.session_state.explanation_re_content_types
            
            if content_types:
                if len(content_types) > 1:
                    # Multiple content types - show dropdown
                    ct_options = {f"{name}": ct_id for ct_id, name in content_types.items()}
                    
                    # Get current selection or default to first
                    current_selection = st.session_state.get('explanation_re_content_type_selector', list(ct_options.keys())[0])
                    if current_selection not in ct_options.keys():
                        current_selection = list(ct_options.keys())[0]
                    
                    selected_name = st.selectbox(
                        "Select Content Type",
                        options=list(ct_options.keys()),
                        index=list(ct_options.keys()).index(current_selection) if current_selection in ct_options.keys() else 0,
                        key="explanation_re_content_type_selector",
                        help="Multiple content types detected. Select the one to use."
                    )
                    
                    explanation_re_content_type_id = ct_options[selected_name]
                    
                    # Always filter content IDs based on currently selected content type
                    if st.session_state.explanation_re_all_content_ids and st.session_state.explanation_re_content_id_to_type_map:
                        filtered_ids = [
                            cid for cid in st.session_state.explanation_re_all_content_ids
                            if st.session_state.explanation_re_content_id_to_type_map.get(cid) == explanation_re_content_type_id
                        ]
                        st.session_state.explanation_re_content_ids = filtered_ids
                        st.session_state.explanation_re_content_type_id = explanation_re_content_type_id
                        st.session_state.explanation_re_content_type_name = selected_name
                        
                        # Show filtered count
                        total_count = len(st.session_state.explanation_re_all_content_ids)
                        filtered_count = len(filtered_ids)
                        if filtered_count < total_count:
                            st.info(f"📋 Showing {filtered_count} of {total_count} content IDs matching '{selected_name}'")
                    else:
                        st.session_state.explanation_re_content_type_id = explanation_re_content_type_id
                        st.session_state.explanation_re_content_type_name = selected_name
                    
                    st.code(explanation_re_content_type_id, language=None)
                else:
                    # Single content type - just display it
                    ct_id = list(content_types.keys())[0]
                    ct_name = content_types[ct_id]
                    
                    # Filter content IDs by this content type (should match all, but filter for consistency)
                    if st.session_state.explanation_re_all_content_ids and st.session_state.explanation_re_content_id_to_type_map:
                        filtered_ids = [
                            cid for cid in st.session_state.explanation_re_all_content_ids
                            if st.session_state.explanation_re_content_id_to_type_map.get(cid) == ct_id
                        ]
                        st.session_state.explanation_re_content_ids = filtered_ids
                    
                    st.session_state.explanation_re_content_type_id = ct_id
                    st.session_state.explanation_re_content_type_name = ct_name
                    st.success(f"📋 **{ct_name}**")
                    st.code(ct_id, language=None)
                    explanation_re_content_type_id = ct_id
            else:
                st.warning("⚠️ Load content IDs to auto-detect content type")
                explanation_re_content_type_id = None
            
            explanation_re_batch_size = st.number_input(
                "Batch Size",
                min_value=1,
                max_value=5,
                value=5,
                key="explanation_re_batch_size",
                help="Number of content IDs per batch (default: 5, max: 5)"
            )
            
            explanation_re_max_workers = st.number_input(
                "Max Workers",
                min_value=1,
                max_value=10,
                value=10,
                key="explanation_re_max_workers",
                help="Maximum number of parallel workers"
            )
            
            explanation_re_dry_run = st.checkbox(
                "Dry Run",
                value=False,
                key="explanation_re_dry_run",
                help="Test without making actual changes"
            )
            
            # Clear button
            if st.button("🗑️ Clear All", key="explanation_re_clear_btn"):
                st.session_state.explanation_re_content_ids = []
                st.session_state.explanation_re_all_content_ids = []
                st.session_state.explanation_re_execution_results = []
                st.session_state.explanation_re_content_type_id = None
                st.session_state.explanation_re_content_type_name = None
                st.session_state.explanation_re_content_types = {}
                st.session_state.explanation_re_content_id_to_type_map = {}
                st.rerun()
        
        st.divider()
        
        # Execution Section
        if st.session_state.explanation_re_content_ids:
            st.subheader("🚀 Execute Explanation Regeneration")
            
            content_ids = st.session_state.explanation_re_content_ids
            
            # Get configuration values from session state
            explanation_re_batch_size = st.session_state.get('explanation_re_batch_size', 5)
            explanation_re_max_workers = st.session_state.get('explanation_re_max_workers', 10)
            explanation_re_dry_run = st.session_state.get('explanation_re_dry_run', False)
            explanation_re_content_type_id = st.session_state.get('explanation_re_content_type_id')
            
            num_batches = (len(content_ids) + explanation_re_batch_size - 1) // explanation_re_batch_size
            
            # Determine generator name based on selection
            generator_option = st.session_state.get('explanation_re_generator_option', 'MCQ-rewrite-answer-explanations-copy@3-options')
            if generator_option == "Custom":
                final_generator_name = st.session_state.get('explanation_re_custom_generator', '')
            else:
                final_generator_name = generator_option
            
            # Preview payload
            st.markdown("**📦 Payload Preview (First Batch):**")
            first_batch = content_ids[:explanation_re_batch_size]
            preview_payload = {
                "content_ids": first_batch,
                "update_type": "fields_regeneration",
                "content_type_id": explanation_re_content_type_id or "",
                "dry_run": explanation_re_dry_run,
                "generator_name": final_generator_name,
                "max_workers": explanation_re_max_workers,
                "batch_size": 100,  # Internal batch size (user's batch_size is for grouping)
                "target_fields": {
                    "answer_options": "answer_options"
                }
            }
            st.json(preview_payload)
            
            st.info(f"📦 Will create **{num_batches}** batches of up to **{explanation_re_batch_size}** items each")
            
            # Batch preview
            with st.expander("👀 Preview All Batches"):
                for i in range(0, len(content_ids), explanation_re_batch_size):
                    batch = content_ids[i:i + explanation_re_batch_size]
                    st.write(f"**Batch {i//explanation_re_batch_size + 1}**: {len(batch)} items")
                    st.code(', '.join(batch))
            
            # Validation
            can_execute = True
            validation_messages = []
            
            if not final_generator_name:
                can_execute = False
                validation_messages.append("⚠️ Generator name is required")
            
            if not explanation_re_content_type_id:
                can_execute = False
                validation_messages.append("⚠️ Content Type ID not detected - ensure content IDs are valid and exist in database")
            
            if validation_messages:
                for msg in validation_messages:
                    st.warning(msg)
            
            # Execute button
            col1, col2, col3 = st.columns([1, 1, 1])
            with col2:
                execute_explanation_re_btn = st.button(
                    "⚡ Execute Explanation Regeneration",
                    type="primary",
                    use_container_width=True,
                    disabled=not can_execute,
                    key="execute_explanation_re_btn"
                )
            
            if execute_explanation_re_btn and can_execute:
                try:
                    # Configure AWS Step Functions client
                    sfn_config = Config(
                        connect_timeout=30,
                        read_timeout=120,
                        retries={"max_attempts": 2}
                    )
                    
                    # Use trilogy profile from saml2aws
                    session = boto3.Session(profile_name='trilogy')
                    sfn_client = session.client(
                        "stepfunctions",
                        region_name=aws_region,
                        config=sfn_config
                    )
                    
                    state_machine_arn = f"arn:aws:states:{aws_region}:{aws_account_id}:stateMachine:{state_machine_name}"
                    
                    st.info(f"📡 Using State Machine: {state_machine_arn}")
                    
                    # Execute batches
                    execution_results = []
                    progress_bar = st.progress(0)
                    status_text = st.empty()
                    
                    for batch_idx in range(0, len(content_ids), explanation_re_batch_size):
                        batch = content_ids[batch_idx:batch_idx + explanation_re_batch_size]
                        batch_num = batch_idx // explanation_re_batch_size + 1
                        
                        status_text.text(f"Processing batch {batch_num}/{num_batches}...")
                        
                        # Prepare execution input
                        execution_input = {
                            "content_ids": batch,
                            "update_type": "fields_regeneration",
                            "content_type_id": explanation_re_content_type_id,
                            "dry_run": explanation_re_dry_run,
                            "generator_name": final_generator_name,
                            "max_workers": explanation_re_max_workers,
                            "batch_size": 100,  # Internal batch size
                            "target_fields": {
                                "answer_options": "answer_options"
                            }
                        }
                        
                        # Start execution
                        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                        result = start_state_machine_execution(
                            sfn_client,
                            state_machine_arn,
                            execution_input,
                            execution_name=f"explanation_re_{timestamp}_{batch_num}"
                        )
                        
                        result['batch_number'] = batch_num
                        result['batch_size'] = len(batch)
                        result['content_ids'] = batch
                        result['generator_name'] = final_generator_name
                        result['current_status'] = 'SUBMITTED'  # Initial status
                        result['execution_params'] = {
                            'update_type': 'fields_regeneration',
                            'content_type_id': explanation_re_content_type_id,
                            'dry_run': explanation_re_dry_run,
                            'generator_name': final_generator_name,
                            'max_workers': explanation_re_max_workers,
                            'target_fields': {'answer_options': 'answer_options'},
                            'state_machine_arn': state_machine_arn,
                            'aws_region': aws_region
                        }
                        execution_results.append(result)
                        
                        # Update progress
                        progress_bar.progress(batch_num / num_batches)
                        
                        # Small delay between batches
                        time.sleep(1)
                    
                    st.session_state.explanation_re_execution_results = execution_results
                    status_text.text("✅ All batches submitted!")
                    progress_bar.progress(1.0)
                    
                    st.success(f"✅ Successfully submitted {len(execution_results)} explanation regeneration batches!")
                    st.rerun()  # Rerun to update tab title with status
                    
                except Exception as e:
                    st.error(f"❌ Execution error: {e}")
        
        # Results Section
        st.divider()
        st.subheader("📈 Explanation Regeneration Execution Results")
        
        if st.session_state.explanation_re_execution_results:
            results = st.session_state.explanation_re_execution_results
            
            # Summary metrics
            col1, col2, col3, col4 = st.columns(4)
            
            successful = sum(1 for r in results if r.get('success'))
            failed = len(results) - successful
            total_items = sum(r.get('batch_size', 0) for r in results)
            
            col1.metric("Total Batches", len(results))
            col2.metric("Successful", successful)
            col3.metric("Failed", failed)
            col4.metric("Total Items", total_items)
            
            # Refresh status button
            if st.button("🔄 Refresh Status", key="explanation_re_refresh_status"):
                try:
                    sfn_config = Config(
                        connect_timeout=30,
                        read_timeout=120,
                        retries={"max_attempts": 2}
                    )
                    
                    session = boto3.Session(profile_name='trilogy')
                    sfn_client = session.client(
                        "stepfunctions",
                        region_name=aws_region,
                        config=sfn_config
                    )
                    
                    updated_results = []
                    with st.spinner("Checking execution status..."):
                        for result in results:
                            if result.get('success') and result.get('executionArn'):
                                status_info = check_execution_status(sfn_client, result['executionArn'])
                                result['current_status'] = status_info.get('status', 'UNKNOWN')
                                result['startDate'] = status_info.get('startDate')
                                result['stopDate'] = status_info.get('stopDate')
                                result['output'] = status_info.get('output')
                                result['error'] = status_info.get('error')
                                result['cause'] = status_info.get('cause')
                            updated_results.append(result)
                    
                    st.session_state.explanation_re_execution_results = updated_results
                    st.success("✅ Status refreshed!")
                    st.rerun()
                except Exception as e:
                    st.error(f"❌ Error checking status: {e}")
            
            # Detailed results
            for idx, result in enumerate(results):
                status_icon = "✅" if result.get('current_status') == 'SUCCEEDED' else "⏳" if result.get('current_status') == 'RUNNING' else "❌" if result.get('current_status') == 'FAILED' else "📤"
                with st.expander(f"{status_icon} Batch {result.get('batch_number', idx+1)} - {result.get('current_status', 'SUBMITTED')} ({result.get('batch_size', 0)} items)"):
                    if result.get('success'):
                        st.write(f"**Execution Name:** {result.get('executionName')}")
                        st.write(f"**Execution ARN:** `{result.get('executionArn')}`")
                        st.write(f"**Generator Name:** `{result.get('generator_name')}`")
                        st.write(f"**Start Date:** {result.get('startDate')}")
                        st.write(f"**Current Status:** {result.get('current_status', 'SUBMITTED')}")
                        
                        with st.expander("View Content IDs"):
                            st.write(result.get('content_ids', []))
                        
                        # Preview button for succeeded executions (per batch)
                        current_status = result.get('current_status', 'SUBMITTED')
                        if current_status == 'SUCCEEDED':
                            batch_content_ids = result.get('content_ids', [])
                            if batch_content_ids:
                                if st.button(f"🔍 Preview Batch {result.get('batch_number', idx+1)} Content ({len(batch_content_ids)} items)", key=f"explanation_re_preview_{idx}"):
                                    open_content_previews(batch_content_ids)
                        
                        # Show output if available
                        if result.get('output'):
                            with st.expander("View Output"):
                                st.json(result.get('output'))
                        
                        # Show error if failed
                        if current_status == 'FAILED':
                            if result.get('error'):
                                st.error(f"**Error:** {result.get('error')}")
                            if result.get('cause'):
                                st.error(f"**Cause:** {result.get('cause')}")
                    else:
                        st.error(f"❌ Execution failed: {result.get('error')}")
            
            # Export results
            st.divider()
            results_df = pd.DataFrame([
                {
                    'Batch Number': r.get('batch_number'),
                    'Generator Name': r.get('generator_name', 'N/A'),
                    'Success': r.get('success'),
                    'Execution Name': r.get('executionName'),
                    'Status': r.get('current_status', 'SUBMITTED'),
                    'Batch Size': r.get('batch_size'),
                    'Start Date': r.get('startDate'),
                    'Error': r.get('error', '')
                }
                for r in results
            ])
            
            csv = results_df.to_csv(index=False)
            st.download_button(
                label="📥 Download Results as CSV",
                data=csv,
                file_name=f"explanation_re_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
                mime="text/csv",
                key="explanation_re_download_csv"
            )
        else:
            st.info("ℹ️ No execution results yet. Load content IDs and execute to see results here.")
    
    # Tab 9: WE Image NSB
    with tab9:
        st.header("🖼️ WE Image NSB - Worked Examples Image Regeneration")
        st.markdown("Regenerate worked examples with images using the NSB generator for specific content IDs")
        
        st.divider()
        
        # Input Section
        col_left, col_right = st.columns([2, 1])
        
        with col_left:
            st.subheader("📥 Content Input")
            
            we_nsb_content_ids_input = st.text_area(
                "Content IDs (one per line or comma-separated)",
                placeholder="Enter content IDs:\nb1283ba8-ec56-440f-a161-acbd7552e3c6\nabc-123-def-456\nghi-789-jkl-012",
                height=200,
                key="we_nsb_content_ids_input",
                help="Enter content IDs, one per line or comma-separated"
            )
            
            # Load/Parse Content IDs button
            if st.button("📋 Load Content IDs", key="we_nsb_load_btn", type="secondary"):
                if we_nsb_content_ids_input:
                    # Parse content IDs (support both newline and comma-separated)
                    parsed_ids = []
                    for line in we_nsb_content_ids_input.split('\n'):
                        ids = [id.strip() for id in line.split(',') if id.strip()]
                        parsed_ids.extend(ids)
                    
                    if parsed_ids:
                        # Query database to get content_type_id for these IDs
                        with st.spinner("Fetching content type information..."):
                            connection = connect_to_db()
                            if connection:
                                try:
                                    data = query_detailed_content(connection, parsed_ids)
                                    connection.close()
                                    
                                    if data:
                                        # Extract unique content types
                                        content_types = {}
                                        for row in data:
                                            ct_id = row.get('content_type_id')
                                            ct_name = row.get('content_type_name')
                                            if ct_id and ct_id not in content_types:
                                                content_types[ct_id] = ct_name
                                        
                                        # Store all content types for dropdown selection
                                        st.session_state.we_image_nsb_content_types = content_types
                                        
                                        if content_types:
                                            # Auto-select first content type (user can change via dropdown)
                                            first_ct_id = list(content_types.keys())[0]
                                            first_ct_name = content_types[first_ct_id]
                                            st.session_state.we_image_nsb_content_type_id = first_ct_id
                                            st.session_state.we_image_nsb_content_type_name = first_ct_name
                                            
                                            if len(content_types) > 1:
                                                st.info(f"ℹ️ Multiple content types detected ({len(content_types)}). Select from dropdown in configuration.")
                                        
                                        st.session_state.we_image_nsb_content_ids = parsed_ids
                                        st.success(f"✅ Loaded {len(parsed_ids)} content IDs (found {len(data)} in database)")
                                    else:
                                        # Still load IDs but warn about missing content type
                                        st.session_state.we_image_nsb_content_ids = parsed_ids
                                        st.session_state.we_image_nsb_content_type_id = None
                                        st.session_state.we_image_nsb_content_type_name = None
                                        st.session_state.we_image_nsb_content_types = {}
                                        st.warning(f"⚠️ Loaded {len(parsed_ids)} content IDs but could not find content type info in database")
                                except Exception as e:
                                    st.error(f"❌ Database query error: {e}")
                                    st.session_state.we_image_nsb_content_ids = parsed_ids
                            else:
                                st.error("❌ Could not connect to database")
                                st.session_state.we_image_nsb_content_ids = parsed_ids
                    else:
                        st.warning("⚠️ No valid content IDs found")
                else:
                    st.warning("⚠️ Please enter content IDs")
            
            # Show loaded content IDs
            if st.session_state.we_image_nsb_content_ids:
                st.info(f"📊 **{len(st.session_state.we_image_nsb_content_ids)}** content IDs loaded")
                with st.expander("👀 View Content IDs"):
                    for i, cid in enumerate(st.session_state.we_image_nsb_content_ids, 1):
                        st.text(f"{i}. {cid}")
        
        with col_right:
            st.subheader("⚙️ WE Image NSB Configuration")
            
            # Generator Name selector with predefined options and custom option
            generator_name_options = [
                "Math - WorkedExamples - Generator-HTML Step With Images",
                "MCQ_for_Testing",
                "Custom"
            ]
            
            we_nsb_generator_name_selection = st.selectbox(
                "Generator Name *",
                options=generator_name_options,
                index=0,
                key="we_nsb_generator_name_selection",
                help="Select a predefined generator name or choose Custom to enter your own"
            )
            
            # Show custom input if "Custom" is selected
            we_nsb_generator_name = None
            if we_nsb_generator_name_selection == "Custom":
                we_nsb_generator_name = st.text_input(
                    "Custom Generator Name *",
                    placeholder="Enter custom generator name",
                    key="we_nsb_generator_name_custom_input",
                    help="Enter your custom generator name"
                )
            else:
                we_nsb_generator_name = we_nsb_generator_name_selection
            
            we_nsb_stimulus_function = st.text_input(
                "Stimulus Function *",
                placeholder="e.g., draw_box_plots_WE",
                key="we_nsb_stimulus_function_input",
                help="Enter the name of the stimulus function to use (e.g., draw_box_plots_WE)"
            )
            
            # Display auto-fetched content type with dropdown if multiple
            st.markdown("**Content Type** *(auto-detected)*")
            
            we_nsb_content_types = st.session_state.we_image_nsb_content_types
            
            if we_nsb_content_types:
                if len(we_nsb_content_types) > 1:
                    # Multiple content types - show dropdown
                    ct_options = {f"{name}": ct_id for ct_id, name in we_nsb_content_types.items()}
                    
                    selected_name = st.selectbox(
                        "Select Content Type",
                        options=list(ct_options.keys()),
                        key="we_nsb_content_type_selector",
                        help="Multiple content types detected. Select the one to use."
                    )
                    
                    we_nsb_content_type_id = ct_options[selected_name]
                    st.session_state.we_image_nsb_content_type_id = we_nsb_content_type_id
                    st.session_state.we_image_nsb_content_type_name = selected_name
                    
                    st.code(we_nsb_content_type_id, language=None)
                else:
                    # Single content type - just display it
                    ct_id = list(we_nsb_content_types.keys())[0]
                    ct_name = we_nsb_content_types[ct_id]
                    st.success(f"📋 **{ct_name}**")
                    st.code(ct_id, language=None)
                    we_nsb_content_type_id = ct_id
            else:
                st.warning("⚠️ Load content IDs to auto-detect content type")
                we_nsb_content_type_id = None
            
            # Fixed configuration values (shown for reference)
            st.markdown("---")
            st.markdown("**Fixed Parameters:**")
            st.caption("Stimulus Description Generator:")
            st.code("Math - WorkedExamples - Generator - HTML Step With Images - NSB", language=None)
            st.caption("Target Fields:")
            st.code('["worked_example"]', language=None)
            
            st.markdown("---")
            
            we_nsb_batch_size = st.number_input(
                "Batch Size",
                min_value=1,
                max_value=50,
                value=1,
                key="we_nsb_batch_size",
                help="Number of content IDs per batch (default: 1)"
            )
            
            we_nsb_max_workers = st.number_input(
                "Max Workers",
                min_value=1,
                max_value=10,
                value=1,
                key="we_nsb_max_workers",
                help="Maximum number of parallel workers"
            )
            
            we_nsb_dry_run = st.checkbox(
                "Dry Run",
                value=False,
                key="we_nsb_dry_run",
                help="Test without making actual changes"
            )
            
            # Clear button
            if st.button("🗑️ Clear All", key="we_nsb_clear_btn"):
                st.session_state.we_image_nsb_content_ids = []
                st.session_state.we_image_nsb_execution_results = []
                st.session_state.we_image_nsb_content_type_id = None
                st.session_state.we_image_nsb_content_type_name = None
                st.session_state.we_image_nsb_content_types = {}
                st.rerun()
        
        st.divider()
        
        # Execution Section
        if st.session_state.we_image_nsb_content_ids:
            st.subheader("🚀 Execute WE Image NSB Regeneration")
            
            content_ids = st.session_state.we_image_nsb_content_ids
            num_batches = (len(content_ids) + we_nsb_batch_size - 1) // we_nsb_batch_size
            
            # Preview payload
            st.markdown("**📦 Payload Preview (First Batch):**")
            first_batch = content_ids[:we_nsb_batch_size]
            preview_payload = {
                "content_ids": first_batch,
                "update_type": "fields_regeneration",
                "content_type_id": we_nsb_content_type_id,
                "dry_run": we_nsb_dry_run,
                "generator_name": we_nsb_generator_name,
                "stimulus_function": we_nsb_stimulus_function,
                "stimulus_description_generator": "Math - WorkedExamples - Generator - HTML Step With Images - NSB",
                "max_workers": we_nsb_max_workers,
                "batch_size": we_nsb_batch_size,
                "target_fields": ["worked_example"]
            }
            st.json(preview_payload)
            
            st.info(f"📦 Will create **{num_batches}** batches of up to **{we_nsb_batch_size}** items each")
            
            # Batch preview
            with st.expander("👀 Preview All Batches"):
                for i in range(0, len(content_ids), we_nsb_batch_size):
                    batch = content_ids[i:i + we_nsb_batch_size]
                    st.write(f"**Batch {i//we_nsb_batch_size + 1}**: {len(batch)} items")
                    st.code(', '.join(batch))
            
            # Validation
            can_execute = True
            validation_messages = []
            
            if not we_nsb_generator_name:
                can_execute = False
                validation_messages.append("⚠️ Generator name is required")
            
            if not we_nsb_stimulus_function:
                can_execute = False
                validation_messages.append("⚠️ Stimulus function is required")
            
            if not we_nsb_content_type_id:
                can_execute = False
                validation_messages.append("⚠️ Content Type ID not detected - ensure content IDs are valid and exist in database")
            
            if validation_messages:
                for msg in validation_messages:
                    st.warning(msg)
            
            # Execute button
            col1, col2, col3 = st.columns([1, 1, 1])
            with col2:
                execute_we_nsb_btn = st.button(
                    "🖼️ Execute WE Image NSB Regeneration",
                    type="primary",
                    use_container_width=True,
                    disabled=not can_execute,
                    key="execute_we_nsb_btn"
                )
            
            if execute_we_nsb_btn and can_execute:
                try:
                    # Configure AWS Step Functions client
                    sfn_config = Config(
                        connect_timeout=30,
                        read_timeout=120,
                        retries={"max_attempts": 2}
                    )
                    
                    # Use trilogy profile from saml2aws
                    session = boto3.Session(profile_name='trilogy')
                    sfn_client = session.client(
                        "stepfunctions",
                        region_name=aws_region,
                        config=sfn_config
                    )
                    
                    state_machine_arn = f"arn:aws:states:{aws_region}:{aws_account_id}:stateMachine:{state_machine_name}"
                    
                    st.info(f"📡 Using State Machine: {state_machine_arn}")
                    
                    # Execute batches
                    execution_results = []
                    progress_bar = st.progress(0)
                    status_text = st.empty()
                    
                    for batch_idx in range(0, len(content_ids), we_nsb_batch_size):
                        batch = content_ids[batch_idx:batch_idx + we_nsb_batch_size]
                        batch_num = batch_idx // we_nsb_batch_size + 1
                        
                        status_text.text(f"Processing batch {batch_num}/{num_batches}...")
                        
                        # Prepare execution input for WE Image NSB
                        execution_input = {
                            "content_ids": batch,
                            "update_type": "fields_regeneration",
                            "content_type_id": we_nsb_content_type_id,
                            "dry_run": we_nsb_dry_run,
                            "generator_name": we_nsb_generator_name,
                            "stimulus_function": we_nsb_stimulus_function,
                            "stimulus_description_generator": "Math - WorkedExamples - Generator - HTML Step With Images - NSB",
                            "max_workers": we_nsb_max_workers,
                            "batch_size": we_nsb_batch_size,
                            "target_fields": ["worked_example"]
                        }
                        
                        # Start execution
                        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                        result = start_state_machine_execution(
                            sfn_client,
                            state_machine_arn,
                            execution_input,
                            execution_name=f"we_nsb_{timestamp}_{batch_num}"
                        )
                        
                        result['batch_number'] = batch_num
                        result['batch_size'] = len(batch)
                        result['content_ids'] = batch
                        result['stimulus_function'] = we_nsb_stimulus_function
                        result['execution_params'] = {
                            'update_type': 'fields_regeneration',
                            'content_type_id': we_nsb_content_type_id,
                            'dry_run': we_nsb_dry_run,
                            'max_workers': we_nsb_max_workers,
                            'stimulus_function': we_nsb_stimulus_function,
                            'generator_name': we_nsb_generator_name,
                            'stimulus_description_generator': 'Math - WorkedExamples - Generator - HTML Step With Images - NSB',
                            'target_fields': ['worked_example'],
                            'state_machine_arn': state_machine_arn,
                            'aws_region': aws_region
                        }
                        execution_results.append(result)
                        
                        # Update progress
                        progress_bar.progress(batch_num / num_batches)
                        
                        # Small delay between batches
                        time.sleep(1)
                    
                    st.session_state.we_image_nsb_execution_results = execution_results
                    status_text.text("✅ All batches submitted!")
                    progress_bar.progress(1.0)
                    
                    st.success(f"✅ Successfully submitted {len(execution_results)} WE Image NSB batches!")
                    
                except Exception as e:
                    st.error(f"❌ Execution error: {e}")
        
        # Results Section
        st.divider()
        st.subheader("📈 WE Image NSB Execution Results")
        
        if st.session_state.we_image_nsb_execution_results:
            results = st.session_state.we_image_nsb_execution_results
            
            # Summary metrics
            col1, col2, col3, col4 = st.columns(4)
            
            successful = sum(1 for r in results if r.get('success'))
            failed = len(results) - successful
            total_items = sum(r.get('batch_size', 0) for r in results)
            
            col1.metric("Total Batches", len(results))
            col2.metric("Successful", successful)
            col3.metric("Failed", failed)
            col4.metric("Total Items", total_items)
            
            # Refresh status button
            if st.button("🔄 Refresh Status", key="we_nsb_refresh_status"):
                try:
                    sfn_config = Config(
                        connect_timeout=30,
                        read_timeout=120,
                        retries={"max_attempts": 2}
                    )
                    
                    session = boto3.Session(profile_name='trilogy')
                    sfn_client = session.client(
                        "stepfunctions",
                        region_name=aws_region,
                        config=sfn_config
                    )
                    
                    with st.spinner("Checking execution status..."):
                        for result in results:
                            if result.get('success') and 'executionArn' in result:
                                status = check_execution_status(sfn_client, result['executionArn'])
                                result['current_status'] = status.get('status', 'UNKNOWN')
                                result['last_checked'] = datetime.now().isoformat()
                        
                        st.success("✅ Status updated!")
                        st.rerun()
                except Exception as e:
                    st.error(f"❌ Error checking status: {e}")
            
            # Detailed results
            for idx, result in enumerate(results):
                status_icon = "✅" if result.get('current_status') == 'SUCCEEDED' else "⏳" if result.get('current_status') == 'RUNNING' else "❌" if result.get('current_status') == 'FAILED' else "📤"
                with st.expander(f"{status_icon} Batch {result.get('batch_number', idx+1)} - {result.get('current_status', 'SUBMITTED')} ({result.get('batch_size', 0)} items)"):
                    if result.get('success'):
                        st.write(f"**Execution Name:** {result.get('executionName')}")
                        st.write(f"**Execution ARN:** `{result.get('executionArn')}`")
                        st.write(f"**Stimulus Function:** `{result.get('stimulus_function')}`")
                        st.write(f"**Start Date:** {result.get('startDate')}")
                        st.write(f"**Current Status:** {result.get('current_status', 'SUBMITTED')}")
                        if result.get('rerun_count'):
                            st.write(f"**🔄 Rerun Count:** {result.get('rerun_count')}")
                        
                        with st.expander("View Content IDs"):
                            st.write(result.get('content_ids', []))
                        
                        # Preview and Rerun buttons for succeeded executions
                        current_status = result.get('current_status', 'SUBMITTED')
                        if current_status == 'SUCCEEDED':
                            col_preview, col_rerun = st.columns(2)
                            with col_preview:
                                if st.button(f"🔍 Preview Content", key=f"we_nsb_preview_{idx}"):
                                    open_content_previews(result.get('content_ids', []))
                            with col_rerun:
                                if st.button(f"🔄 Rerun Batch", key=f"we_nsb_rerun_{idx}"):
                                    st.session_state[f'we_nsb_rerun_batch_{idx}'] = True
                                    st.rerun()
                        elif current_status == 'RUNNING':
                            st.info("⏳ Execution still running. Preview will be available after completion.")
                        elif current_status == 'FAILED':
                            if st.button(f"🔄 Rerun Failed Batch", key=f"we_nsb_rerun_{idx}", type="primary"):
                                st.session_state[f'we_nsb_rerun_batch_{idx}'] = True
                                st.rerun()
                        
                        # Handle rerun action
                        if st.session_state.get(f'we_nsb_rerun_batch_{idx}'):
                            st.session_state[f'we_nsb_rerun_batch_{idx}'] = False
                            with st.spinner(f"🔄 Rerunning batch {result.get('batch_number')}..."):
                                try:
                                    params = result.get('execution_params', {})
                                    sfn_config = Config(
                                        connect_timeout=30,
                                        read_timeout=120,
                                        retries={"max_attempts": 2}
                                    )
                                    session = boto3.Session(profile_name='trilogy')
                                    sfn_client = session.client(
                                        "stepfunctions",
                                        region_name=params.get('aws_region', 'us-east-1'),
                                        config=sfn_config
                                    )
                                    
                                    execution_input = {
                                        "content_ids": result['content_ids'],
                                        "update_type": "fields_regeneration",
                                        "content_type_id": params.get('content_type_id', ''),
                                        "dry_run": params.get('dry_run', False),
                                        "generator_name": params.get('generator_name', ''),
                                        "stimulus_function": params.get('stimulus_function', ''),
                                        "stimulus_description_generator": params.get('stimulus_description_generator', 'Math - WorkedExamples - Generator - HTML Step With Images - NSB'),
                                        "max_workers": params.get('max_workers', 1),
                                        "batch_size": len(result['content_ids']),
                                        "target_fields": params.get('target_fields', ['worked_example'])
                                    }
                                    
                                    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                                    new_result = start_state_machine_execution(
                                        sfn_client,
                                        params.get('state_machine_arn', ''),
                                        execution_input,
                                        execution_name=f"we_nsb_rerun_{timestamp}_{result.get('batch_number')}"
                                    )
                                    
                                    if new_result.get('success'):
                                        # Update the existing result with new execution info
                                        result['executionArn'] = new_result['executionArn']
                                        result['executionName'] = new_result['executionName']
                                        result['startDate'] = new_result['startDate']
                                        result['current_status'] = 'SUBMITTED'
                                        result['rerun_count'] = result.get('rerun_count', 0) + 1
                                        st.success(f"✅ Batch {result.get('batch_number')} resubmitted successfully!")
                                        st.rerun()
                                    else:
                                        st.error(f"❌ Rerun failed: {new_result.get('error')}")
                                except Exception as e:
                                    st.error(f"❌ Rerun error: {e}")
                    else:
                        st.error(f"❌ Execution failed: {result.get('error')}")
                        
                        # Rerun button for failed submissions
                        if result.get('content_ids') and result.get('execution_params'):
                            if st.button(f"🔄 Retry Batch", key=f"we_nsb_retry_{idx}", type="primary"):
                                st.session_state[f'we_nsb_rerun_batch_{idx}'] = True
                                st.rerun()
            
            # Export results
            st.divider()
            results_df = pd.DataFrame([
                {
                    'Batch Number': r.get('batch_number'),
                    'Success': r.get('success'),
                    'Execution Name': r.get('executionName'),
                    'Stimulus Function': r.get('stimulus_function'),
                    'Status': r.get('current_status', 'SUBMITTED'),
                    'Batch Size': r.get('batch_size'),
                    'Start Date': r.get('startDate'),
                    'Error': r.get('error', '')
                }
                for r in results
            ])
            
            csv = results_df.to_csv(index=False)
            st.download_button(
                label="📥 Download WE Image NSB Results as CSV",
                data=csv,
                file_name=f"we_image_nsb_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
                mime="text/csv",
                key="we_nsb_download_csv"
            )
        else:
            st.info("ℹ️ No WE Image NSB execution results yet. Load content IDs, enter stimulus function, and execute to see results here.")
    
    # Tab 10: WE Image SB
    with tab10:
        st.header("🖼️ WE Image SB - Worked Examples Image Regeneration")
        st.markdown("Regenerate worked examples with images using the SB generator for specific content IDs")
        
        st.divider()
        
        # Input Section
        col_left, col_right = st.columns([2, 1])
        
        with col_left:
            st.subheader("📥 Content Input")
            
            we_sb_content_ids_input = st.text_area(
                "Content IDs (one per line or comma-separated)",
                placeholder="Enter content IDs:\nabd10091-c3c7-4295-b543-4e3c61e97499\nabc-123-def-456\nghi-789-jkl-012",
                height=200,
                key="we_sb_content_ids_input",
                help="Enter content IDs, one per line or comma-separated"
            )
            
            # Load/Parse Content IDs button
            if st.button("📋 Load Content IDs", key="we_sb_load_btn", type="secondary"):
                if we_sb_content_ids_input:
                    # Parse content IDs (support both newline and comma-separated)
                    parsed_ids = []
                    for line in we_sb_content_ids_input.split('\n'):
                        ids = [id.strip() for id in line.split(',') if id.strip()]
                        parsed_ids.extend(ids)
                    
                    if parsed_ids:
                        # Query database to get content_type_id for these IDs
                        with st.spinner("Fetching content type information..."):
                            connection = connect_to_db()
                            if connection:
                                try:
                                    data = query_detailed_content(connection, parsed_ids)
                                    connection.close()
                                    
                                    if data:
                                        # Extract unique content types
                                        content_types = {}
                                        for row in data:
                                            ct_id = row.get('content_type_id')
                                            ct_name = row.get('content_type_name')
                                            if ct_id and ct_id not in content_types:
                                                content_types[ct_id] = ct_name
                                        
                                        # Store all content types for dropdown selection
                                        st.session_state.we_image_sb_content_types = content_types
                                        
                                        if content_types:
                                            # Auto-select first content type (user can change via dropdown)
                                            first_ct_id = list(content_types.keys())[0]
                                            first_ct_name = content_types[first_ct_id]
                                            st.session_state.we_image_sb_content_type_id = first_ct_id
                                            st.session_state.we_image_sb_content_type_name = first_ct_name
                                            
                                            if len(content_types) > 1:
                                                st.info(f"ℹ️ Multiple content types detected ({len(content_types)}). Select from dropdown in configuration.")
                                        
                                        st.session_state.we_image_sb_content_ids = parsed_ids
                                        st.success(f"✅ Loaded {len(parsed_ids)} content IDs (found {len(data)} in database)")
                                    else:
                                        # Still load IDs but warn about missing content type
                                        st.session_state.we_image_sb_content_ids = parsed_ids
                                        st.session_state.we_image_sb_content_type_id = None
                                        st.session_state.we_image_sb_content_type_name = None
                                        st.session_state.we_image_sb_content_types = {}
                                        st.warning(f"⚠️ Loaded {len(parsed_ids)} content IDs but could not find content type info in database")
                                except Exception as e:
                                    st.error(f"❌ Database query error: {e}")
                                    st.session_state.we_image_sb_content_ids = parsed_ids
                            else:
                                st.error("❌ Could not connect to database")
                                st.session_state.we_image_sb_content_ids = parsed_ids
                    else:
                        st.warning("⚠️ No valid content IDs found")
                else:
                    st.warning("⚠️ Please enter content IDs")
            
            # Show loaded content IDs
            if st.session_state.we_image_sb_content_ids:
                st.info(f"📊 **{len(st.session_state.we_image_sb_content_ids)}** content IDs loaded")
                with st.expander("👀 View Content IDs"):
                    for i, cid in enumerate(st.session_state.we_image_sb_content_ids, 1):
                        st.text(f"{i}. {cid}")
        
        with col_right:
            st.subheader("⚙️ WE Image SB Configuration")
            
            we_sb_generator_name = st.text_input(
                "Generator Name *",
                value="MCQ_for_Testing",
                placeholder="e.g., MCQ_for_Testing",
                key="we_sb_generator_name_input",
                help="Enter the generator name to use"
            )
            
            we_sb_stimulus_function = st.text_input(
                "Stimulus Function *",
                placeholder="e.g., draw_fraction_strips_new_WE",
                key="we_sb_stimulus_function_input",
                help="Enter the name of the stimulus function to use (e.g., draw_fraction_strips_new_WE)"
            )
            
            # Toggle for with/without description
            we_sb_use_description = st.checkbox(
                "Use Stimulus Description Generator",
                value=False,
                key="we_sb_use_description",
                help="Check to include stimulus_description_generator in payload (default: unchecked)"
            )
            
            # Display auto-fetched content type with dropdown if multiple
            st.markdown("**Content Type** *(auto-detected)*")
            
            we_sb_content_types = st.session_state.we_image_sb_content_types
            
            if we_sb_content_types:
                if len(we_sb_content_types) > 1:
                    # Multiple content types - show dropdown
                    ct_options = {f"{name}": ct_id for ct_id, name in we_sb_content_types.items()}
                    
                    selected_name = st.selectbox(
                        "Select Content Type",
                        options=list(ct_options.keys()),
                        key="we_sb_content_type_selector",
                        help="Multiple content types detected. Select the one to use."
                    )
                    
                    we_sb_content_type_id = ct_options[selected_name]
                    st.session_state.we_image_sb_content_type_id = we_sb_content_type_id
                    st.session_state.we_image_sb_content_type_name = selected_name
                    
                    st.code(we_sb_content_type_id, language=None)
                else:
                    # Single content type - just display it
                    ct_id = list(we_sb_content_types.keys())[0]
                    ct_name = we_sb_content_types[ct_id]
                    st.success(f"📋 **{ct_name}**")
                    st.code(ct_id, language=None)
                    we_sb_content_type_id = ct_id
            else:
                st.warning("⚠️ Load content IDs to auto-detect content type")
                we_sb_content_type_id = None
            
            # Fixed configuration values (shown for reference)
            st.markdown("---")
            st.markdown("**Fixed Parameters:**")
            if we_sb_use_description:
                st.caption("Stimulus Description Generator:")
                st.code("WorkedExample_Stimulus_Description_Test", language=None)
            st.caption("Target Fields:")
            st.code('["worked_example"]', language=None)
            
            st.markdown("---")
            
            we_sb_batch_size = st.number_input(
                "Batch Size",
                min_value=1,
                max_value=50,
                value=1,
                key="we_sb_batch_size",
                help="Number of content IDs per batch (default: 1)"
            )
            
            we_sb_max_workers = st.number_input(
                "Max Workers",
                min_value=1,
                max_value=10,
                value=1,
                key="we_sb_max_workers",
                help="Maximum number of parallel workers"
            )
            
            we_sb_dry_run = st.checkbox(
                "Dry Run",
                value=False,
                key="we_sb_dry_run",
                help="Test without making actual changes"
            )
            
            # Clear button
            if st.button("🗑️ Clear All", key="we_sb_clear_btn"):
                st.session_state.we_image_sb_content_ids = []
                st.session_state.we_image_sb_execution_results = []
                st.session_state.we_image_sb_content_type_id = None
                st.session_state.we_image_sb_content_type_name = None
                st.session_state.we_image_sb_content_types = {}
                st.rerun()
        
        st.divider()
        
        # Execution Section
        if st.session_state.we_image_sb_content_ids:
            st.subheader("🚀 Execute WE Image SB Regeneration")
            
            content_ids = st.session_state.we_image_sb_content_ids
            num_batches = (len(content_ids) + we_sb_batch_size - 1) // we_sb_batch_size
            
            # Preview payload
            st.markdown("**📦 Payload Preview (First Batch):**")
            first_batch = content_ids[:we_sb_batch_size]
            preview_payload = {
                "content_ids": first_batch,
                "update_type": "fields_regeneration",
                "content_type_id": we_sb_content_type_id,
                "dry_run": we_sb_dry_run,
                "generator_name": we_sb_generator_name,
                "stimulus_function": we_sb_stimulus_function,
                "max_workers": we_sb_max_workers,
                "batch_size": we_sb_batch_size,
                "target_fields": ["worked_example"]
            }
            
            # Add stimulus_description_generator only if checkbox is checked
            if we_sb_use_description:
                preview_payload["stimulus_description_generator"] = "WorkedExample_Stimulus_Description_Test"
            
            st.json(preview_payload)
            
            st.info(f"📦 Will create **{num_batches}** batches of up to **{we_sb_batch_size}** items each")
            
            # Batch preview
            with st.expander("👀 Preview All Batches"):
                for i in range(0, len(content_ids), we_sb_batch_size):
                    batch = content_ids[i:i + we_sb_batch_size]
                    st.write(f"**Batch {i//we_sb_batch_size + 1}**: {len(batch)} items")
                    st.code(', '.join(batch))
            
            # Validation
            can_execute = True
            validation_messages = []
            
            if not we_sb_generator_name:
                can_execute = False
                validation_messages.append("⚠️ Generator name is required")
            
            if not we_sb_stimulus_function:
                can_execute = False
                validation_messages.append("⚠️ Stimulus function is required")
            
            if not we_sb_content_type_id:
                can_execute = False
                validation_messages.append("⚠️ Content Type ID not detected - ensure content IDs are valid and exist in database")
            
            if validation_messages:
                for msg in validation_messages:
                    st.warning(msg)
            
            # Execute button
            col1, col2, col3 = st.columns([1, 1, 1])
            with col2:
                execute_we_sb_btn = st.button(
                    "🖼️ Execute WE Image SB Regeneration",
                    type="primary",
                    use_container_width=True,
                    disabled=not can_execute,
                    key="execute_we_sb_btn"
                )
            
            if execute_we_sb_btn and can_execute:
                try:
                    # Configure AWS Step Functions client
                    sfn_config = Config(
                        connect_timeout=30,
                        read_timeout=120,
                        retries={"max_attempts": 2}
                    )
                    
                    # Use trilogy profile from saml2aws
                    session = boto3.Session(profile_name='trilogy')
                    sfn_client = session.client(
                        "stepfunctions",
                        region_name=aws_region,
                        config=sfn_config
                    )
                    
                    state_machine_arn = f"arn:aws:states:{aws_region}:{aws_account_id}:stateMachine:{state_machine_name}"
                    
                    st.info(f"📡 Using State Machine: {state_machine_arn}")
                    
                    # Execute batches
                    execution_results = []
                    progress_bar = st.progress(0)
                    status_text = st.empty()
                    
                    for batch_idx in range(0, len(content_ids), we_sb_batch_size):
                        batch = content_ids[batch_idx:batch_idx + we_sb_batch_size]
                        batch_num = batch_idx // we_sb_batch_size + 1
                        
                        status_text.text(f"Processing batch {batch_num}/{num_batches}...")
                        
                        # Prepare execution input for WE Image SB
                        execution_input = {
                            "content_ids": batch,
                            "update_type": "fields_regeneration",
                            "content_type_id": we_sb_content_type_id,
                            "dry_run": we_sb_dry_run,
                            "generator_name": we_sb_generator_name,
                            "stimulus_function": we_sb_stimulus_function,
                            "max_workers": we_sb_max_workers,
                            "batch_size": we_sb_batch_size,
                            "target_fields": ["worked_example"]
                        }
                        
                        # Add stimulus_description_generator only if checkbox is checked
                        if we_sb_use_description:
                            execution_input["stimulus_description_generator"] = "WorkedExample_Stimulus_Description_Test"
                        
                        # Start execution
                        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                        result = start_state_machine_execution(
                            sfn_client,
                            state_machine_arn,
                            execution_input,
                            execution_name=f"we_sb_{timestamp}_{batch_num}"
                        )
                        
                        result['batch_number'] = batch_num
                        result['batch_size'] = len(batch)
                        result['content_ids'] = batch
                        result['stimulus_function'] = we_sb_stimulus_function
                        result['execution_params'] = {
                            'update_type': 'fields_regeneration',
                            'content_type_id': we_sb_content_type_id,
                            'dry_run': we_sb_dry_run,
                            'max_workers': we_sb_max_workers,
                            'stimulus_function': we_sb_stimulus_function,
                            'generator_name': we_sb_generator_name,
                            'use_description': we_sb_use_description,
                            'stimulus_description_generator': 'Math - WorkedExamples - Generator - HTML Step With Images - SB' if we_sb_use_description else None,
                            'target_fields': ['worked_example'],
                            'state_machine_arn': state_machine_arn,
                            'aws_region': aws_region
                        }
                        execution_results.append(result)
                        
                        # Update progress
                        progress_bar.progress(batch_num / num_batches)
                        
                        # Small delay between batches
                        time.sleep(1)
                    
                    st.session_state.we_image_sb_execution_results = execution_results
                    status_text.text("✅ All batches submitted!")
                    progress_bar.progress(1.0)
                    
                    st.success(f"✅ Successfully submitted {len(execution_results)} WE Image SB batches!")
                    
                except Exception as e:
                    st.error(f"❌ Execution error: {e}")
        
        # Results Section
        st.divider()
        st.subheader("📈 WE Image SB Execution Results")
        
        if st.session_state.we_image_sb_execution_results:
            results = st.session_state.we_image_sb_execution_results
            
            # Summary metrics
            col1, col2, col3, col4 = st.columns(4)
            
            successful = sum(1 for r in results if r.get('success'))
            failed = len(results) - successful
            total_items = sum(r.get('batch_size', 0) for r in results)
            
            col1.metric("Total Batches", len(results))
            col2.metric("Successful", successful)
            col3.metric("Failed", failed)
            col4.metric("Total Items", total_items)
            
            # Refresh status button
            if st.button("🔄 Refresh Status", key="we_sb_refresh_status"):
                try:
                    sfn_config = Config(
                        connect_timeout=30,
                        read_timeout=120,
                        retries={"max_attempts": 2}
                    )
                    
                    session = boto3.Session(profile_name='trilogy')
                    sfn_client = session.client(
                        "stepfunctions",
                        region_name=aws_region,
                        config=sfn_config
                    )
                    
                    with st.spinner("Checking execution status..."):
                        for result in results:
                            if result.get('success') and 'executionArn' in result:
                                status = check_execution_status(sfn_client, result['executionArn'])
                                result['current_status'] = status.get('status', 'UNKNOWN')
                                result['last_checked'] = datetime.now().isoformat()
                        
                        st.success("✅ Status updated!")
                        st.rerun()
                except Exception as e:
                    st.error(f"❌ Error checking status: {e}")
            
            # Detailed results
            for idx, result in enumerate(results):
                status_icon = "✅" if result.get('current_status') == 'SUCCEEDED' else "⏳" if result.get('current_status') == 'RUNNING' else "❌" if result.get('current_status') == 'FAILED' else "📤"
                with st.expander(f"{status_icon} Batch {result.get('batch_number', idx+1)} - {result.get('current_status', 'SUBMITTED')} ({result.get('batch_size', 0)} items)"):
                    if result.get('success'):
                        st.write(f"**Execution Name:** {result.get('executionName')}")
                        st.write(f"**Execution ARN:** `{result.get('executionArn')}`")
                        st.write(f"**Stimulus Function:** `{result.get('stimulus_function')}`")
                        st.write(f"**Start Date:** {result.get('startDate')}")
                        st.write(f"**Current Status:** {result.get('current_status', 'SUBMITTED')}")
                        if result.get('rerun_count'):
                            st.write(f"**🔄 Rerun Count:** {result.get('rerun_count')}")
                        
                        with st.expander("View Content IDs"):
                            st.write(result.get('content_ids', []))
                        
                        # Preview and Rerun buttons for succeeded executions
                        current_status = result.get('current_status', 'SUBMITTED')
                        if current_status == 'SUCCEEDED':
                            col_preview, col_rerun = st.columns(2)
                            with col_preview:
                                if st.button(f"🔍 Preview Content", key=f"we_sb_preview_{idx}"):
                                    open_content_previews(result.get('content_ids', []))
                            with col_rerun:
                                if st.button(f"🔄 Rerun Batch", key=f"we_sb_rerun_{idx}"):
                                    st.session_state[f'we_sb_rerun_batch_{idx}'] = True
                                    st.rerun()
                        elif current_status == 'RUNNING':
                            st.info("⏳ Execution still running. Preview will be available after completion.")
                        elif current_status == 'FAILED':
                            if st.button(f"🔄 Rerun Failed Batch", key=f"we_sb_rerun_failed_{idx}", type="primary"):
                                st.session_state[f'we_sb_rerun_batch_{idx}'] = True
                                st.rerun()
                        
                        # Handle rerun action
                        if st.session_state.get(f'we_sb_rerun_batch_{idx}'):
                            st.session_state[f'we_sb_rerun_batch_{idx}'] = False
                            with st.spinner(f"🔄 Rerunning batch {result.get('batch_number')}..."):
                                try:
                                    params = result.get('execution_params', {})
                                    sfn_config = Config(
                                        connect_timeout=30,
                                        read_timeout=120,
                                        retries={"max_attempts": 2}
                                    )
                                    session = boto3.Session(profile_name='trilogy')
                                    sfn_client = session.client(
                                        "stepfunctions",
                                        region_name=params.get('aws_region', 'us-east-1'),
                                        config=sfn_config
                                    )
                                    
                                    execution_input = {
                                        "content_ids": result['content_ids'],
                                        "update_type": "fields_regeneration",
                                        "content_type_id": params.get('content_type_id', ''),
                                        "dry_run": params.get('dry_run', False),
                                        "generator_name": params.get('generator_name', ''),
                                        "stimulus_function": params.get('stimulus_function', ''),
                                        "max_workers": params.get('max_workers', 1),
                                        "batch_size": len(result['content_ids']),
                                        "target_fields": params.get('target_fields', ['worked_example'])
                                    }
                                    
                                    # Add stimulus_description_generator only if it was used originally
                                    if params.get('use_description'):
                                        execution_input["stimulus_description_generator"] = params.get('stimulus_description_generator', 'Math - WorkedExamples - Generator - HTML Step With Images - SB')
                                    
                                    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                                    new_result = start_state_machine_execution(
                                        sfn_client,
                                        params.get('state_machine_arn', ''),
                                        execution_input,
                                        execution_name=f"we_sb_rerun_{timestamp}_{result.get('batch_number')}"
                                    )
                                    
                                    if new_result.get('success'):
                                        # Update the existing result with new execution info
                                        result['executionArn'] = new_result['executionArn']
                                        result['executionName'] = new_result['executionName']
                                        result['startDate'] = new_result['startDate']
                                        result['current_status'] = 'SUBMITTED'
                                        result['rerun_count'] = result.get('rerun_count', 0) + 1
                                        st.success(f"✅ Batch {result.get('batch_number')} resubmitted successfully!")
                                        st.rerun()
                                    else:
                                        st.error(f"❌ Rerun failed: {new_result.get('error')}")
                                except Exception as e:
                                    st.error(f"❌ Rerun error: {e}")
                    else:
                        st.error(f"❌ Execution failed: {result.get('error')}")
                        
                        # Rerun button for failed submissions
                        if result.get('content_ids') and result.get('execution_params'):
                            if st.button(f"🔄 Retry Batch", key=f"we_sb_retry_{idx}", type="primary"):
                                st.session_state[f'we_sb_rerun_batch_{idx}'] = True
                                st.rerun()
            
            # Export results
            st.divider()
            results_df = pd.DataFrame([
                {
                    'Batch Number': r.get('batch_number'),
                    'Success': r.get('success'),
                    'Execution Name': r.get('executionName'),
                    'Stimulus Function': r.get('stimulus_function'),
                    'Status': r.get('current_status', 'SUBMITTED'),
                    'Batch Size': r.get('batch_size'),
                    'Start Date': r.get('startDate'),
                    'Error': r.get('error', '')
                }
                for r in results
            ])
            
            csv = results_df.to_csv(index=False)
            st.download_button(
                label="📥 Download WE Image SB Results as CSV",
                data=csv,
                file_name=f"we_image_sb_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
                mime="text/csv",
                key="we_sb_download_csv"
            )
        else:
            st.info("ℹ️ No WE Image SB execution results yet. Load content IDs, enter stimulus function, and execute to see results here.")
    
    # Tab 11: Validate
    with tab11:
        st.header("✅ Validate - Content Preview")
        st.markdown("Enter content IDs to create batches and preview them")
        
        st.divider()
        
        # Input Section
        col_left, col_right = st.columns([2, 1])
        
        with col_left:
            st.subheader("📥 Content Input")
            
            validate_content_ids_input = st.text_area(
                "Content IDs (one per line or comma-separated)",
                placeholder="Enter content IDs:\nabd10091-c3c7-4295-b543-4e3c61e97499\nabc-123-def-456\nghi-789-jkl-012",
                height=200,
                key="validate_content_ids_input",
                help="Enter content IDs, one per line or comma-separated"
            )
            
            # Submit button to create batches
            if st.button("📋 Create Batches", key="validate_create_batches_btn", type="primary"):
                if validate_content_ids_input:
                    # Parse content IDs (support both newline and comma-separated)
                    parsed_ids = []
                    for line in validate_content_ids_input.split('\n'):
                        ids = [id.strip() for id in line.split(',') if id.strip()]
                        parsed_ids.extend(ids)
                    
                    if parsed_ids:
                        st.session_state.validate_content_ids = parsed_ids
                        # Get current batch size from session state
                        current_batch_size = st.session_state.get('validate_batch_size', 5)
                        # Create batches immediately
                        batches = []
                        for i in range(0, len(parsed_ids), current_batch_size):
                            batch = parsed_ids[i:i + current_batch_size]
                            batches.append({
                                'batch_number': len(batches) + 1,
                                'content_ids': batch,
                                'batch_size': len(batch)
                            })
                        st.session_state.validate_batches = batches
                        st.success(f"✅ Loaded {len(parsed_ids)} content IDs and created {len(batches)} batches")
                    else:
                        st.warning("⚠️ No valid content IDs found")
                else:
                    st.warning("⚠️ Please enter content IDs")
            
            # Show loaded content IDs
            if st.session_state.validate_content_ids:
                st.info(f"📊 **{len(st.session_state.validate_content_ids)}** content IDs loaded")
                with st.expander("👀 View Content IDs"):
                    for i, cid in enumerate(st.session_state.validate_content_ids, 1):
                        st.text(f"{i}. {cid}")
        
        with col_right:
            st.subheader("⚙️ Batch Configuration")
            
            validate_batch_size = st.number_input(
                "Batch Size",
                min_value=1,
                max_value=50,
                value=5,
                key="validate_batch_size",
                help="Number of content IDs per batch (default: 5)"
            )
            
            # Clear button
            if st.button("🗑️ Clear All", key="validate_clear_btn"):
                st.session_state.validate_content_ids = []
                st.session_state.validate_batches = []
                st.rerun()
        
        st.divider()
        
        # Batch Creation and Display Section
        if st.session_state.validate_content_ids:
            content_ids = st.session_state.validate_content_ids
            batches = st.session_state.validate_batches
            
            if batches and len(batches) > 0:
                num_batches = len(batches)
                
                st.subheader("📦 Batches Created")
                st.info(f"📦 Created **{num_batches}** batches of up to **{validate_batch_size}** items each")
                
                # Display batches with preview buttons
                for idx, batch in enumerate(batches):
                    with st.expander(f"📦 Batch {batch['batch_number']} - {batch['batch_size']} items"):
                        st.write(f"**Batch Size:** {batch['batch_size']}")
                        
                        with st.expander("View Content IDs"):
                            for i, cid in enumerate(batch['content_ids'], 1):
                                st.text(f"{i}. {cid}")
                        
                        # Preview button
                        if st.button(f"🔍 Preview Batch {batch['batch_number']}", key=f"validate_preview_batch_{idx}"):
                            open_content_previews(batch['content_ids'])
            else:
                st.info("ℹ️ Click 'Create Batches' button to create batches from the loaded content IDs")
        else:
            st.info("ℹ️ Enter content IDs and click 'Create Batches' to start")
    
    # Tab 12: Article
    with tab12:
        st.header("📄 Article - HTML Content Update")
        st.markdown("Enter content ID and HTML code to update content with Base64 encoded HTML")
        
        st.divider()
        
        # Input Section
        col_left, col_right = st.columns([2, 1])
        
        with col_left:
            st.subheader("📥 Content Input")
            
            article_content_id = st.text_input(
                "Content ID",
                placeholder="Enter content ID (e.g., abc-123-def-456)",
                help="Enter the content ID to update"
            )
            
            article_html_content = st.text_area(
                "HTML Content",
                placeholder="Enter HTML code here...",
                height=400,
                help="Enter the HTML content to be Base64 encoded and stored"
            )
            
            # Submit button
            if st.button("🚀 Submit", key="article_submit_btn", type="primary"):
                if article_content_id and article_html_content:
                    try:
                        # Encode HTML to Base64 with UTF-8
                        html_bytes = article_html_content.encode('utf-8')
                        base64_encoded = base64.b64encode(html_bytes).decode('utf-8')
                        
                        # Build SQL statement
                        sql_statement = f"UPDATE content_gen_generated_content SET content = JSON_OBJECT('htmlContent', CAST(FROM_BASE64('{base64_encoded}') AS CHAR CHARACTER SET utf8mb4)) WHERE id IN ('{article_content_id}');"
                        
                        # Store in session state for preview (using different keys to avoid conflict)
                        st.session_state.article_preview_sql = sql_statement
                        st.session_state.article_base64_encoded = base64_encoded
                        st.session_state.article_saved_content_id = article_content_id
                        st.session_state.article_saved_html_content = article_html_content
                        
                        st.success("✅ HTML content encoded successfully! Review the preview below and click 'Execute' to run.")
                    except Exception as e:
                        st.error(f"❌ Error encoding HTML: {e}")
                else:
                    st.warning("⚠️ Please enter both Content ID and HTML Content")
        
        with col_right:
            st.subheader("⚙️ Configuration")
            
            article_dry_run = st.checkbox(
                "Dry Run",
                value=False,
                key="article_dry_run",
                help="Test without making actual changes"
            )
            
            # Clear button
            if st.button("🗑️ Clear", key="article_clear_btn"):
                if 'article_preview_sql' in st.session_state:
                    del st.session_state.article_preview_sql
                if 'article_base64_encoded' in st.session_state:
                    del st.session_state.article_base64_encoded
                if 'article_saved_content_id' in st.session_state:
                    del st.session_state.article_saved_content_id
                if 'article_saved_html_content' in st.session_state:
                    del st.session_state.article_saved_html_content
                st.rerun()
        
        st.divider()
        
        # Preview Section
        if 'article_preview_sql' in st.session_state and st.session_state.article_preview_sql:
            st.subheader("📋 Preview")
            
            st.markdown("**Base64 Encoded Content (first 100 chars):**")
            base64_preview = st.session_state.article_base64_encoded[:100] + "..." if len(st.session_state.article_base64_encoded) > 100 else st.session_state.article_base64_encoded
            st.code(base64_preview, language="text")
            
            st.markdown("**SQL Statement:**")
            st.code(st.session_state.article_preview_sql, language="sql")
            
            # Payload Preview
            st.markdown("**Payload Preview:**")
            preview_payload = {
                "content_ids": [st.session_state.article_saved_content_id],
                "update_type": "sql_update",
                "content_type_id": "",
                "max_workers": 1,
                "dry_run": st.session_state.get('article_dry_run', False),
                "sql_statement": st.session_state.article_preview_sql
            }
            st.json(preview_payload)
            
            st.divider()
            
            # Execute button
            col1, col2, col3 = st.columns([1, 1, 1])
            with col2:
                execute_article_btn = st.button(
                    "⚡ Execute",
                    type="primary",
                    use_container_width=True,
                    key="execute_article_btn"
                )
            
            if execute_article_btn:
                try:
                    # Configure AWS Step Functions client
                    sfn_config = Config(
                        connect_timeout=30,
                        read_timeout=120,
                        retries={"max_attempts": 2}
                    )
                    
                    # Use trilogy profile from saml2aws
                    session = boto3.Session(profile_name='trilogy')
                    sfn_client = session.client(
                        "stepfunctions",
                        region_name=aws_region,
                        config=sfn_config
                    )
                    
                    state_machine_arn = f"arn:aws:states:{aws_region}:{aws_account_id}:stateMachine:{state_machine_name}"
                    
                    st.info(f"📡 Using State Machine: {state_machine_arn}")
                    
                    # Prepare execution input
                    execution_input = {
                        "content_ids": [st.session_state.article_saved_content_id],
                        "update_type": "sql_update",
                        "content_type_id": "",
                        "max_workers": 1,
                        "dry_run": st.session_state.get('article_dry_run', False),
                        "sql_statement": st.session_state.article_preview_sql
                    }
                    
                    # Start execution
                    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                    result = start_state_machine_execution(
                        sfn_client,
                        state_machine_arn,
                        execution_input,
                        execution_name=f"article_update_{timestamp}_{str(uuid.uuid4())[:8]}"
                    )
                    
                    result['content_id'] = st.session_state.article_saved_content_id
                    result['sql_statement'] = st.session_state.article_preview_sql
                    result['base64_preview'] = st.session_state.article_base64_encoded[:100] + "..." if len(st.session_state.article_base64_encoded) > 100 else st.session_state.article_base64_encoded
                    result['execution_params'] = {
                        'update_type': 'sql_update',
                        'dry_run': st.session_state.get('article_dry_run', False),
                        'state_machine_arn': state_machine_arn,
                        'aws_region': aws_region
                    }
                    
                    # Add to execution results
                    if 'article_execution_results' not in st.session_state:
                        st.session_state.article_execution_results = []
                    st.session_state.article_execution_results.append(result)
                    
                    st.success("✅ Execution submitted successfully!")
                    st.rerun()
                    
                except Exception as e:
                    st.error(f"❌ Execution error: {e}")
        
        # Results Section
        st.divider()
        st.subheader("📈 Article Update Execution Results")
        
        if st.session_state.article_execution_results:
            results = st.session_state.article_execution_results
            
            # Summary metrics
            col1, col2, col3 = st.columns(3)
            
            successful = sum(1 for r in results if r.get('success'))
            failed = len(results) - successful
            
            col1.metric("Total Executions", len(results))
            col2.metric("Successful", successful)
            col3.metric("Failed", failed)
            
            # Refresh status button
            if st.button("🔄 Refresh Status", key="article_refresh_status"):
                try:
                    sfn_config = Config(
                        connect_timeout=30,
                        read_timeout=120,
                        retries={"max_attempts": 2}
                    )
                    
                    session = boto3.Session(profile_name='trilogy')
                    sfn_client = session.client(
                        "stepfunctions",
                        region_name=aws_region,
                        config=sfn_config
                    )
                    
                    with st.spinner("Checking execution status..."):
                        for result in results:
                            if result.get('success') and 'executionArn' in result:
                                status = check_execution_status(sfn_client, result['executionArn'])
                                result['current_status'] = status.get('status', 'UNKNOWN')
                                result['last_checked'] = datetime.now().isoformat()
                        
                        st.success("✅ Status updated!")
                        st.rerun()
                except Exception as e:
                    st.error(f"❌ Error checking status: {e}")
            
            # Detailed results
            for idx, result in enumerate(results):
                status_icon = "✅" if result.get('current_status') == 'SUCCEEDED' else "⏳" if result.get('current_status') == 'RUNNING' else "❌" if result.get('current_status') == 'FAILED' else "📤"
                with st.expander(f"{status_icon} Execution {idx + 1} - {result.get('current_status', 'SUBMITTED')}"):
                    if result.get('success'):
                        st.write(f"**Execution Name:** {result.get('executionName')}")
                        st.write(f"**Execution ARN:** `{result.get('executionArn')}`")
                        st.write(f"**Content ID:** `{result.get('content_id')}`")
                        st.write(f"**Start Date:** {result.get('startDate')}")
                        st.write(f"**Current Status:** {result.get('current_status', 'SUBMITTED')}")
                        
                        with st.expander("View Base64 Encoded Content (Preview)"):
                            st.code(result.get('base64_preview', ''), language="text")
                        
                        with st.expander("View SQL Statement"):
                            st.code(result.get('sql_statement', ''), language="sql")
                    else:
                        st.error(f"❌ Execution failed: {result.get('error')}")
            
            # Export results
            st.divider()
            results_df = pd.DataFrame([
                {
                    'Execution Number': idx + 1,
                    'Content ID': r.get('content_id', ''),
                    'Success': r.get('success'),
                    'Execution Name': r.get('executionName', ''),
                    'Status': r.get('current_status', 'SUBMITTED'),
                    'Start Date': r.get('startDate', ''),
                    'Error': r.get('error', '')
                }
                for idx, r in enumerate(results)
            ])
            
            csv = results_df.to_csv(index=False)
            st.download_button(
                label="📥 Download Results as CSV",
                data=csv,
                file_name=f"article_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
                mime="text/csv",
                key="article_download_csv"
            )
        else:
            st.info("ℹ️ No Article execution results yet. Enter content ID and HTML, then execute to see results here.")
    
    # Tab 13: Generate Content
    with tab13:
        st.header("🤖 Generate Content with AI")
        st.markdown("Enter standard external ID and generator configuration to generate content via AWS Lambda")
        
        st.divider()
        
        # Input Section
        col_left, col_right = st.columns([2, 1])
        
        with col_left:
            st.subheader("📥 Input Parameters")
            
            generate_standard_external_id = st.text_input(
                "Standard External ID",
                placeholder="e.g., TEKS.MATH.CONTENT.4.8.B+1",
                help="Enter the standard external_id or name"
            )
            
            generate_config_external_id = st.text_input(
                "Generator Configuration External ID",
                placeholder="e.g., MCQ - Math - Grade 3-8 - SB QnA - 3 - Options",
                help="Enter the content generator configuration external_id"
            )
            
            generate_num_runs = st.number_input(
                "Number of Runs",
                min_value=1,
                max_value=10,
                value=1,
                help="Number of parallel runs to execute (each run generates one question)"
            )
            
            # Query button
            if st.button("🔍 Query Database", key="generate_query_btn", type="primary"):
                if generate_standard_external_id and generate_config_external_id:
                    try:
                        connection = connect_to_db()
                        if connection:
                            # Query standard/domain/cluster
                            std_domain_cluster = get_standard_domain_cluster_by_key(connection, generate_standard_external_id)
                            
                            if not std_domain_cluster:
                                st.error("❌ Standard not found. Please check the standard external ID.")
                            else:
                                # Query content type
                                content_type_ext_id = get_content_type_by_generator_config(connection, generate_config_external_id)
                                
                                if not content_type_ext_id:
                                    st.error("❌ Generator configuration not found. Please check the configuration external ID.")
                                else:
                                    # Extract subject and grade from clusterId/standardId and domain name
                                    domain_name = std_domain_cluster.get('domain_name', '')
                                    domain_external_id = std_domain_cluster.get('domain_external_id', '')
                                    cluster_external_id = std_domain_cluster.get('cluster_external_id', '')
                                    standard_external_id = std_domain_cluster.get('standard_external_id', '')
                                    
                                    # Extract subject from clusterId or standardId (they contain MATH, ELA, etc.)
                                    # Example: "TEKS.MATH.CONTENT.4.8" -> subject="Math"
                                    subject = "Math"  # Default
                                    grade = None
                                    
                                    # Try to extract subject from clusterId or standardId
                                    # Look for MATH, ELA, SCIENCE, etc. in the external IDs
                                    subject_patterns = {
                                        'MATH': 'Math',
                                        'ELA': 'ELA',
                                        'ENGLISH': 'English',
                                        'SCIENCE': 'Science',
                                        'SOCIAL': 'Social Studies',
                                        'HISTORY': 'History'
                                    }
                                    
                                    # Check clusterId first, then standardId
                                    for pattern, subject_value in subject_patterns.items():
                                        if cluster_external_id and pattern in cluster_external_id.upper():
                                            subject = subject_value
                                            break
                                        elif standard_external_id and pattern in standard_external_id.upper():
                                            subject = subject_value
                                            break
                                    
                                    # Try to extract grade from domain name
                                    if domain_name:
                                        # Look for pattern like "Math Grade 4" or "Math 4"
                                        grade_match = re.search(r'Grade\s+(\d+)', domain_name, re.IGNORECASE)
                                        if grade_match:
                                            grade = grade_match.group(1)
                                        else:
                                            grade_match = re.search(r'\b(\d+)\b', domain_name)
                                            if grade_match:
                                                grade = grade_match.group(1)
                                    
                                    # If grade not found, try to extract from standard external_id or clusterId
                                    if not grade:
                                        # Look for pattern like .4. in TEKS.MATH.CONTENT.4.8
                                        grade_match = re.search(r'\.(\d+)\.', standard_external_id or cluster_external_id or '')
                                        if grade_match:
                                            grade = grade_match.group(1)
                                    
                                    # Default to empty string if grade still not found
                                    if not grade:
                                        grade = ""
                                    
                                    grade = str(grade)
                                    
                                    # Try to construct default domainId format
                                    # Format: "Math Grade 4 Unit X" where X comes from clusterId
                                    default_domain_id = ""
                                    if subject and grade:
                                        # Extract unit number from clusterId (e.g., TEKS.MATH.CONTENT.4.8 -> unit 8)
                                        cluster_id = std_domain_cluster.get('cluster_external_id', '')
                                        unit_match = re.search(r'\.(\d+)$', cluster_id)
                                        if unit_match:
                                            unit_num = unit_match.group(1)
                                            default_domain_id = f"{subject} Grade {grade} Unit {unit_num}"
                                        else:
                                            # Fallback to domain name
                                            default_domain_id = std_domain_cluster.get('domain_name', '')
                                    else:
                                        default_domain_id = std_domain_cluster.get('domain_name', '')
                                    
                                    # Store extracted values in session state first
                                    st.session_state.generate_content_std_info = std_domain_cluster
                                    st.session_state.generate_content_content_type = content_type_ext_id
                                    st.session_state.generate_content_subject = subject
                                    st.session_state.generate_content_grade = grade
                                    st.session_state.generate_content_config_id = generate_config_external_id
                                    st.session_state.generate_content_domain_id = default_domain_id
                                    
                                    st.success("✅ Database query successful! Review and adjust parameters below, then click 'Execute' to run.")
                            
                            connection.close()
                    except Exception as e:
                        st.error(f"❌ Error querying database: {e}")
                else:
                    st.warning("⚠️ Please enter both Standard External ID and Generator Configuration External ID")
        
        with col_right:
            st.subheader("⚙️ Configuration")
            
            # Clear button
            if st.button("🗑️ Clear", key="generate_clear_btn"):
                if 'generate_content_payload' in st.session_state:
                    del st.session_state.generate_content_payload
                if 'generate_content_std_info' in st.session_state:
                    del st.session_state.generate_content_std_info
                if 'generate_content_content_type' in st.session_state:
                    del st.session_state.generate_content_content_type
                if 'generate_content_subject' in st.session_state:
                    del st.session_state.generate_content_subject
                if 'generate_content_grade' in st.session_state:
                    del st.session_state.generate_content_grade
                if 'generate_content_config_id' in st.session_state:
                    del st.session_state.generate_content_config_id
                if 'generate_content_domain_id' in st.session_state:
                    del st.session_state.generate_content_domain_id
                st.rerun()
        
        st.divider()
        
        # Preview Section
        if 'generate_content_std_info' in st.session_state and st.session_state.generate_content_std_info:
            st.subheader("📋 Preview & Configuration")
            
            st.markdown("**Standard/Domain/Cluster Info:**")
            std_info = st.session_state.generate_content_std_info
            info_data = {
                "Standard External ID": std_info.get('standard_external_id'),
                "Cluster External ID": std_info.get('cluster_external_id'),
                "Domain External ID": std_info.get('domain_external_id'),
                "Domain Name": std_info.get('domain_name')
            }
            st.json(info_data)
            
            st.markdown("**Content Type:**")
            st.code(st.session_state.generate_content_content_type, language="text")
            
            # Allow editing subject, grade, and domainId if needed
            col_subj, col_grade = st.columns(2)
            with col_subj:
                edited_subject = st.text_input(
                    "Subject",
                    value=st.session_state.get('generate_content_subject', 'Math'),
                    key="generate_edit_subject"
                )
            with col_grade:
                edited_grade = st.text_input(
                    "Grade",
                    value=st.session_state.get('generate_content_grade', ''),
                    key="generate_edit_grade",
                    help="Enter grade (e.g., '4')"
                )
            
            # Domain ID field - editable
            # Try to construct default domainId format: "Math Grade 4 Unit X" or use domain name
            default_domain_id = st.session_state.get('generate_content_domain_id', '')
            if not default_domain_id:
                # Try to construct from subject and grade
                if edited_subject and edited_grade:
                    # Extract unit number from clusterId if possible (e.g., TEKS.MATH.CONTENT.4.8 -> unit 8)
                    cluster_id = std_info.get('cluster_external_id', '')
                    unit_match = re.search(r'\.(\d+)$', cluster_id)
                    if unit_match:
                        unit_num = unit_match.group(1)
                        default_domain_id = f"{edited_subject} Grade {edited_grade} Unit {unit_num}"
                    else:
                        # Fallback to domain name from database
                        default_domain_id = std_info.get('domain_name', '')
                else:
                    default_domain_id = std_info.get('domain_name', '')
            
            edited_domain_id = st.text_input(
                "Domain ID",
                value=default_domain_id,
                key="generate_edit_domain_id",
                help="Enter domainId (e.g., 'Math Grade 4 Unit 16')",
                placeholder="e.g., Math Grade 4 Unit 16"
            )
            
            # Build payload with edited values
            if edited_subject and edited_grade and edited_domain_id:
                # Get generator config from session state
                generator_config_id = st.session_state.get('generate_content_config_id', '')
                if not generator_config_id:
                    st.warning("⚠️ Generator configuration ID not found. Please query database again.")
                    st.session_state.generate_content_payload = None
                else:
                    payload = {
                        "forceContentGeneration": True,
                        "subject": edited_subject,
                        "grade": edited_grade,
                        "domainId": edited_domain_id,  # Use edited domainId
                        "clusterId": std_info.get('cluster_external_id'),
                        "standardId": std_info.get('standard_external_id'),
                        "contentTypeId": st.session_state.generate_content_content_type,
                        "contentGeneratorId": generator_config_id
                    }
                    
                    # Validate payload fields
                    validation_errors = []
                    if not payload.get('domainId') or not payload.get('domainId').strip():
                        validation_errors.append("domainId is missing or empty")
                    if not payload.get('clusterId'):
                        validation_errors.append("clusterId is missing or empty")
                    if not payload.get('standardId'):
                        validation_errors.append("standardId is missing or empty")
                    if not payload.get('contentTypeId'):
                        validation_errors.append("contentTypeId is missing or empty")
                    if not payload.get('contentGeneratorId'):
                        validation_errors.append("contentGeneratorId is missing or empty")
                    if not payload.get('subject'):
                        validation_errors.append("subject is missing or empty")
                    if not payload.get('grade'):
                        validation_errors.append("grade is missing or empty")
                    
                    if validation_errors:
                        st.error("❌ Payload validation errors:")
                        for error in validation_errors:
                            st.error(f"  - {error}")
                        st.session_state.generate_content_payload = None
                    else:
                        # Store updated payload
                        st.session_state.generate_content_payload = payload
                        
                        st.markdown("**Payload Preview:**")
                        st.json(payload)
                        
                        # Show example payload for comparison
                        example_payload = {
                            "forceContentGeneration": True,
                            "subject": "Math",
                            "grade": "4",
                            "domainId": "Math Grade 4 Unit 16",
                            "clusterId": "TEKS.MATH.CONTENT.4.8",
                            "standardId": "TEKS.MATH.CONTENT.4.8.B+1",
                            "contentTypeId": "MCQ",
                            "contentGeneratorId": "MCQ - Math - Grade 3-8 - SB QnA - 3 - Options"
                        }
                        
                        with st.expander("📋 Compare with Example Payload"):
                            col1, col2 = st.columns(2)
                            with col1:
                                st.markdown("**Your Payload:**")
                                st.json(payload)
                            with col2:
                                st.markdown("**Example Payload:**")
                                st.json(example_payload)
                        
                        # Show debug info
                        with st.expander("🔍 Debug Info"):
                            st.write("**Domain Name:**", std_info.get('domain_name'))
                            st.write("**Domain External ID:**", std_info.get('domain_external_id'))
                            st.write("**Using domainId:**", edited_domain_id)
                            st.write("**Cluster External ID:**", std_info.get('cluster_external_id'))
                            st.write("**Standard External ID:**", std_info.get('standard_external_id'))
                            st.write("**Content Type:**", st.session_state.generate_content_content_type)
                            st.write("**Generator Config:**", generator_config_id)
            else:
                st.warning("⚠️ Please enter both Subject and Grade to proceed.")
                st.session_state.generate_content_payload = None
            
            st.divider()
            
            # Execute button
            col1, col2, col3 = st.columns([1, 1, 1])
            with col2:
                execute_generate_btn = st.button(
                    f"⚡ Execute ({generate_num_runs} run{'s' if generate_num_runs > 1 else ''})",
                    type="primary",
                    use_container_width=True,
                    key="execute_generate_btn"
                )
            
            if execute_generate_btn:
                if 'generate_content_payload' not in st.session_state or not st.session_state.generate_content_payload:
                    st.error("❌ Please query database first and ensure Subject and Grade are filled.")
                else:
                    try:
                        # Configure AWS Lambda client
                        lambda_config = Config(
                            connect_timeout=30,
                            read_timeout=300,  # 5 minutes timeout for Lambda
                            retries={"max_attempts": 2}
                        )
                        
                        # Use trilogy profile from saml2aws
                        session = boto3.Session(profile_name='trilogy')
                        lambda_client = session.client(
                            "lambda",
                            region_name=aws_region,
                            config=lambda_config
                        )
                        
                        st.info(f"📡 Using Lambda Function: alphacoachbot-production-generateContentWithAI")
                        
                        payload = st.session_state.generate_content_payload.copy()  # Make a copy to avoid mutations
                        num_runs = int(generate_num_runs)
                        
                        # Show the exact payload being sent
                        st.json(payload)
                        st.caption("📋 Payload being sent to Lambda")
                        
                        # Execute in parallel
                        results = []
                        with st.spinner(f"🚀 Executing {num_runs} parallel run{'s' if num_runs > 1 else ''}..."):
                            with concurrent.futures.ThreadPoolExecutor(max_workers=num_runs) as executor:
                                # Submit all tasks
                                future_to_run = {
                                    executor.submit(invoke_lambda_generate_content, lambda_client, payload): i
                                    for i in range(num_runs)
                                }
                                
                                # Collect results as they complete
                                for future in concurrent.futures.as_completed(future_to_run):
                                    run_idx = future_to_run[future]
                                    try:
                                        result = future.result(timeout=300)  # 5 minute timeout per run
                                        
                                        # Extract error message from response if available
                                        error_msg = result.get("error")
                                        if not error_msg and result.get("response"):
                                            resp = result.get("response", {})
                                            if isinstance(resp, dict):
                                                if "errorMessage" in resp:
                                                    error_msg = resp.get("errorMessage", "")
                                                    if "errorType" in resp:
                                                        error_msg = f"{resp.get('errorType')}: {error_msg}"
                                        
                                        result_record = {
                                            "run_number": run_idx + 1,
                                            "success": result.get("success", False),
                                            "status_code": result.get("status_code"),
                                            "response": result.get("response"),
                                            "error": error_msg or result.get("error"),
                                            "payload": payload.copy(),
                                            "timestamp": datetime.now().isoformat(),
                                            "status": "SUCCEEDED" if result.get("success") else "FAILED"
                                        }
                                        
                                        results.append(result_record)
                                        
                                    except concurrent.futures.TimeoutError:
                                        result_record = {
                                            "run_number": run_idx + 1,
                                            "success": False,
                                            "error": "Timeout after 5 minutes",
                                            "payload": payload,
                                            "timestamp": datetime.now().isoformat(),
                                            "status": "TIMED_OUT"
                                        }
                                        results.append(result_record)
                                    except Exception as e:
                                        result_record = {
                                            "run_number": run_idx + 1,
                                            "success": False,
                                            "error": str(e),
                                            "payload": payload,
                                            "timestamp": datetime.now().isoformat(),
                                            "status": "FAILED"
                                        }
                                        results.append(result_record)
                        
                        # Add to execution results
                        if 'generate_content_execution_results' not in st.session_state:
                            st.session_state.generate_content_execution_results = []
                        
                        st.session_state.generate_content_execution_results.extend(results)
                        
                        successful = sum(1 for r in results if r.get('success'))
                        st.success(f"✅ Execution completed! {successful}/{num_runs} run{'s' if num_runs > 1 else ''} succeeded.")
                        st.rerun()
                        
                    except Exception as e:
                        st.error(f"❌ Execution error: {e}")
        
        # Results Section
        st.divider()
        st.subheader("📈 Generate Content Execution Results")
        
        if st.session_state.generate_content_execution_results:
            results = st.session_state.generate_content_execution_results
            
            # Summary metrics
            col1, col2, col3, col4 = st.columns(4)
            
            successful = sum(1 for r in results if r.get('success') or r.get('status') == 'SUCCEEDED')
            failed = sum(1 for r in results if not r.get('success') and r.get('status') != 'SUCCEEDED')
            running = sum(1 for r in results if r.get('status') == 'RUNNING')
            
            col1.metric("Total Runs", len(results))
            col2.metric("Successful", successful)
            col3.metric("Failed", failed)
            col4.metric("Running", running)
            
            # Refresh status button
            if st.button("🔄 Refresh Status", key="generate_refresh_status"):
                st.info("ℹ️ Lambda executions are synchronous. Status is already final.")
                st.rerun()
            
            # Detailed results
            for idx, result in enumerate(results):
                status_icon = "✅" if result.get('success') or result.get('status') == 'SUCCEEDED' else "⏳" if result.get('status') == 'RUNNING' else "❌"
                status_text = result.get('status', 'UNKNOWN')
                
                with st.expander(f"{status_icon} Run {result.get('run_number', idx + 1)} - {status_text}"):
                    st.write(f"**Run Number:** {result.get('run_number', idx + 1)}")
                    st.write(f"**Status:** {status_text}")
                    st.write(f"**Timestamp:** {result.get('timestamp', 'N/A')}")
                    
                    if result.get('success'):
                        st.success("✅ Execution succeeded!")
                        st.write(f"**Status Code:** {result.get('status_code', 'N/A')}")
                        
                        # Show response
                        if result.get('response'):
                            with st.expander("View Response"):
                                st.json(result.get('response'))
                        
                        # Extract content ID from response if available
                        response_data = result.get('response', {})
                        content_id = None
                        if isinstance(response_data, dict):
                            # Try different possible keys for content ID
                            content_id = response_data.get('contentId') or response_data.get('content_id') or response_data.get('id')
                        
                        if content_id:
                            st.write(f"**Generated Content ID:** `{content_id}`")
                            # Preview button
                            if st.button(f"🔍 Preview Content", key=f"generate_preview_{idx}"):
                                open_content_previews([content_id])
                    else:
                        error_msg = result.get('error', 'Unknown error')
                        
                        # Format error message better
                        st.error(f"❌ Execution failed")
                        st.error(f"**Error:** {error_msg}")
                        
                        # Show full error response if available
                        if result.get('response'):
                            response_data = result.get('response', {})
                            if isinstance(response_data, dict):
                                with st.expander("🔍 View Full Error Details"):
                                    st.json(response_data)
                                    
                                    # Extract and display trace if available
                                    if 'trace' in response_data:
                                        st.markdown("**Stack Trace:**")
                                        trace = response_data.get('trace', [])
                                        if isinstance(trace, list):
                                            for i, line in enumerate(trace[:20]):  # Limit to first 20 lines
                                                st.code(f"{i}: {line}", language="text")
                                    
                                    # Show error type and message separately
                                    if 'errorType' in response_data:
                                        st.markdown(f"**Error Type:** `{response_data.get('errorType')}`")
                                    if 'errorMessage' in response_data:
                                        st.markdown(f"**Error Message:**")
                                        st.code(response_data.get('errorMessage'), language="text")
                                        
                                        # Parse validation errors if present
                                        error_msg_text = response_data.get('errorMessage', '')
                                        if 'invalid_type' in error_msg_text or 'Required' in error_msg_text:
                                            st.warning("""
                                            **Possible Issue:** 
                                            The Lambda function is calling an external content generator that is not returning 
                                            the expected 'content' field. This could be due to:
                                            - The content generator Lambda failing or timing out
                                            - The content generator returning an invalid response format
                                            - Configuration issues with the content generator
                                            - API rate limits or quota issues
                                            
                                            **Suggested Actions:**
                                            1. Check AWS CloudWatch logs for the Lambda function
                                            2. Verify the content generator configuration is correct
                                            3. Check if there are any API dependencies that might be failing
                                            4. Verify the content generator Lambda has proper permissions
                                            """)
                    
                    # Show payload that was sent
                    with st.expander("View Payload Sent"):
                        st.json(result.get('payload', {}))
            
            # Export results
            st.divider()
            results_df = pd.DataFrame([
                {
                    'Run Number': r.get('run_number', idx + 1),
                    'Status': r.get('status', 'UNKNOWN'),
                    'Success': r.get('success', False),
                    'Status Code': r.get('status_code', ''),
                    'Error': r.get('error', ''),
                    'Timestamp': r.get('timestamp', '')
                }
                for idx, r in enumerate(results)
            ])
            
            csv = results_df.to_csv(index=False)
            st.download_button(
                label="📥 Download Results as CSV",
                data=csv,
                file_name=f"generate_content_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
                mime="text/csv",
                key="generate_download_csv"
            )
        else:
            st.info("ℹ️ No Generate Content execution results yet. Enter parameters, query database, then execute to see results here.")
    
    # Tab 14: Remove-Exp
    with tab14:
        st.header("🗑️ Remove-Exp - Remove Explanations from Content")
        st.markdown("Remove explanation fields from answer_options in content JSON")
        
        st.divider()
        
        # Input Section
        col_left, col_right = st.columns([2, 1])
        
        with col_left:
            st.subheader("📥 Content IDs Input")
            
            remove_exp_content_ids_input = st.text_area(
                "Content IDs (one per line or comma-separated)",
                placeholder="Enter content IDs:\n011eda9e-70c0-4e0d-bdb1-2180d5d8a12c\nabc-123-def-456\nghi-789-jkl-012",
                height=250,
                key="remove_exp_content_ids_input",
                help="Enter content IDs, one per line or comma-separated"
            )
            
            # Load/Parse Content IDs button
            if st.button("📋 Load Content IDs", key="remove_exp_load_btn", type="secondary"):
                if remove_exp_content_ids_input:
                    # Parse content IDs (support both newline and comma-separated)
                    parsed_ids = []
                    for line in remove_exp_content_ids_input.split('\n'):
                        ids = [id.strip() for id in line.split(',') if id.strip()]
                        parsed_ids.extend(ids)
                    
                    if parsed_ids:
                        st.session_state.remove_exp_content_ids = parsed_ids
                        st.success(f"✅ Loaded {len(parsed_ids)} content IDs")
                    else:
                        st.warning("⚠️ No valid content IDs found")
                else:
                    st.warning("⚠️ Please enter content IDs")
        
        with col_right:
            st.subheader("⚙️ Configuration")
            
            remove_exp_batch_size = st.number_input(
                "Batch Size",
                min_value=1,
                max_value=50,
                value=50,
                key="remove_exp_batch_size",
                help="Number of content IDs per batch (max: 50)"
            )
            
            remove_exp_dry_run = st.checkbox(
                "Dry Run",
                value=False,
                key="remove_exp_dry_run",
                help="Test without making actual changes"
            )
            
            # Clear button
            if st.button("🗑️ Clear All", key="remove_exp_clear_btn"):
                st.session_state.remove_exp_content_ids = []
                st.session_state.remove_exp_execution_results = []
                st.rerun()
        
        st.divider()
        
        # Execution Section
        if st.session_state.remove_exp_content_ids:
            st.subheader("🚀 Execute Remove Explanations")
            
            content_ids = st.session_state.remove_exp_content_ids
            num_batches = (len(content_ids) + remove_exp_batch_size - 1) // remove_exp_batch_size
            
            # Build SQL statement for preview
            first_batch = content_ids[:remove_exp_batch_size]
            first_batch_ids_str = "', '".join(first_batch)
            preview_sql = f"UPDATE alphacoachbot.content_gen_generated_content SET content = JSON_REMOVE(content, '$.answer_options[0].explanation', '$.answer_options[1].explanation', '$.answer_options[2].explanation', '$.answer_options[3].explanation') WHERE id IN ('{first_batch_ids_str}');"
            
            # Preview payload
            st.markdown("**📦 Payload Preview (First Batch):**")
            preview_payload = {
                "content_ids": first_batch,
                "update_type": "sql_update",
                "content_type_id": "",
                "max_workers": 1,
                "dry_run": remove_exp_dry_run,
                "sql_statement": preview_sql
            }
            st.json(preview_payload)
            
            st.info(f"📦 Will create **{num_batches}** batches of up to **{remove_exp_batch_size}** items each")
            
            # Batch preview
            with st.expander("👀 Preview All Batches"):
                for i in range(0, len(content_ids), remove_exp_batch_size):
                    batch = content_ids[i:i + remove_exp_batch_size]
                    batch_ids_str = "', '".join(batch)
                    batch_sql = f"UPDATE alphacoachbot.content_gen_generated_content SET content = JSON_REMOVE(content, '$.answer_options[0].explanation', '$.answer_options[1].explanation', '$.answer_options[2].explanation', '$.answer_options[3].explanation') WHERE id IN ('{batch_ids_str}');"
                    st.write(f"**Batch {i//remove_exp_batch_size + 1}**: {len(batch)} items")
                    st.code(batch_sql, language="sql")
            
            # Execute button
            col1, col2, col3 = st.columns([1, 1, 1])
            with col2:
                execute_remove_exp_btn = st.button(
                    "⚡ Execute Remove Explanations",
                    type="primary",
                    use_container_width=True,
                    key="execute_remove_exp_btn"
                )
            
            if execute_remove_exp_btn:
                try:
                    # Configure AWS Step Functions client
                    sfn_config = Config(
                        connect_timeout=30,
                        read_timeout=120,
                        retries={"max_attempts": 2}
                    )
                    
                    # Use trilogy profile from saml2aws
                    session = boto3.Session(profile_name='trilogy')
                    sfn_client = session.client(
                        "stepfunctions",
                        region_name=aws_region,
                        config=sfn_config
                    )
                    
                    state_machine_arn = f"arn:aws:states:{aws_region}:{aws_account_id}:stateMachine:{state_machine_name}"
                    
                    st.info(f"📡 Using State Machine: {state_machine_arn}")
                    
                    # Execute batches
                    execution_results = []
                    progress_bar = st.progress(0)
                    status_text = st.empty()
                    
                    for batch_idx in range(0, len(content_ids), remove_exp_batch_size):
                        batch = content_ids[batch_idx:batch_idx + remove_exp_batch_size]
                        batch_num = batch_idx // remove_exp_batch_size + 1
                        
                        status_text.text(f"Processing batch {batch_num}/{num_batches}...")
                        
                        # Build SQL statement for this batch
                        batch_ids_str = "', '".join(batch)
                        sql_statement = f"UPDATE alphacoachbot.content_gen_generated_content SET content = JSON_REMOVE(content, '$.answer_options[0].explanation', '$.answer_options[1].explanation', '$.answer_options[2].explanation', '$.answer_options[3].explanation') WHERE id IN ('{batch_ids_str}');"
                        
                        # Prepare execution input
                        execution_input = {
                            "content_ids": batch,
                            "update_type": "sql_update",
                            "content_type_id": "",
                            "max_workers": 1,
                            "dry_run": remove_exp_dry_run,
                            "sql_statement": sql_statement
                        }
                        
                        # Start execution
                        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                        result = start_state_machine_execution(
                            sfn_client,
                            state_machine_arn,
                            execution_input,
                            execution_name=f"remove_exp_{timestamp}_{batch_num}"
                        )
                        
                        result['batch_number'] = batch_num
                        result['batch_size'] = len(batch)
                        result['content_ids'] = batch
                        result['sql_statement'] = sql_statement
                        result['execution_params'] = {
                            'update_type': 'sql_update',
                            'dry_run': remove_exp_dry_run,
                            'state_machine_arn': state_machine_arn,
                            'aws_region': aws_region
                        }
                        execution_results.append(result)
                        
                        # Update progress
                        progress_bar.progress(batch_num / num_batches)
                        
                        # Small delay between batches
                        time.sleep(1)
                    
                    st.session_state.remove_exp_execution_results = execution_results
                    status_text.text("✅ All batches submitted!")
                    progress_bar.progress(1.0)
                    
                    st.success(f"✅ Successfully submitted {len(execution_results)} remove explanations batches!")
                    
                except Exception as e:
                    st.error(f"❌ Execution error: {e}")
        
        # Results Section
        st.divider()
        st.subheader("📈 Remove-Exp Execution Results")
        
        if st.session_state.remove_exp_execution_results:
            results = st.session_state.remove_exp_execution_results
            
            # Summary metrics
            col1, col2, col3, col4 = st.columns(4)
            
            successful = sum(1 for r in results if r.get('success'))
            failed = len(results) - successful
            total_items = sum(r.get('batch_size', 0) for r in results)
            
            col1.metric("Total Batches", len(results))
            col2.metric("Successful", successful)
            col3.metric("Failed", failed)
            col4.metric("Total Items", total_items)
            
            # Refresh status button
            if st.button("🔄 Refresh Status", key="remove_exp_refresh_status"):
                try:
                    sfn_config = Config(
                        connect_timeout=30,
                        read_timeout=120,
                        retries={"max_attempts": 2}
                    )
                    
                    session = boto3.Session(profile_name='trilogy')
                    sfn_client = session.client(
                        "stepfunctions",
                        region_name=aws_region,
                        config=sfn_config
                    )
                    
                    updated_results = []
                    with st.spinner("Checking execution status..."):
                        for result in results:
                            if result.get('success') and result.get('executionArn'):
                                status_info = check_execution_status(sfn_client, result['executionArn'])
                                result['current_status'] = status_info.get('status', 'UNKNOWN')
                                result['startDate'] = status_info.get('startDate')
                                result['stopDate'] = status_info.get('stopDate')
                                result['output'] = status_info.get('output')
                                result['error'] = status_info.get('error')
                                result['cause'] = status_info.get('cause')
                            updated_results.append(result)
                    
                    st.session_state.remove_exp_execution_results = updated_results
                    st.success("✅ Status refreshed!")
                    st.rerun()
                except Exception as e:
                    st.error(f"❌ Error checking status: {e}")
            
            # Detailed results
            for idx, result in enumerate(results):
                status_icon = "✅" if result.get('current_status') == 'SUCCEEDED' else "⏳" if result.get('current_status') == 'RUNNING' else "❌" if result.get('current_status') == 'FAILED' else "📤"
                with st.expander(f"{status_icon} Batch {result.get('batch_number', idx+1)} - {result.get('current_status', 'SUBMITTED')} ({result.get('batch_size', 0)} items)"):
                    if result.get('success'):
                        st.write(f"**Execution Name:** {result.get('executionName')}")
                        st.write(f"**Execution ARN:** `{result.get('executionArn')}`")
                        st.write(f"**Start Date:** {result.get('startDate')}")
                        st.write(f"**Current Status:** {result.get('current_status', 'SUBMITTED')}")
                        
                        if result.get('stopDate'):
                            st.write(f"**Stop Date:** {result.get('stopDate')}")
                        
                        if result.get('output'):
                            with st.expander("View Output"):
                                st.json(result.get('output'))
                        
                        if result.get('error'):
                            st.error(f"**Error:** {result.get('error')}")
                            if result.get('cause'):
                                with st.expander("View Error Cause"):
                                    st.json(result.get('cause'))
                        
                        with st.expander("View SQL Statement"):
                            st.code(result.get('sql_statement', ''), language="sql")
                        
                        with st.expander("View Content IDs"):
                            st.write(result.get('content_ids', []))
                        
                        # AWS Console link
                        if result.get('executionArn'):
                            execution_arn = result['executionArn']
                            aws_console_url = f"https://{aws_region}.console.aws.amazon.com/states/home?region={aws_region}#/executions/details/{execution_arn}"
                            st.markdown(f"🔗 [View in AWS Console]({aws_console_url})")
                    else:
                        st.error(f"❌ Execution failed: {result.get('error')}")
            
            # Export results
            st.divider()
            results_df = pd.DataFrame([
                {
                    'Batch Number': r.get('batch_number'),
                    'Success': r.get('success'),
                    'Execution Name': r.get('executionName'),
                    'Status': r.get('current_status', 'SUBMITTED'),
                    'Batch Size': r.get('batch_size'),
                    'Start Date': r.get('startDate'),
                    'Stop Date': r.get('stopDate', ''),
                    'Error': r.get('error', '')
                }
                for r in results
            ])
            
            csv = results_df.to_csv(index=False)
            st.download_button(
                label="📥 Download Results as CSV",
                data=csv,
                file_name=f"remove_exp_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
                mime="text/csv",
                key="remove_exp_download_csv"
            )
        else:
            st.info("ℹ️ No execution results yet. Load content IDs and execute to see results here.")


if __name__ == "__main__":
    main()

