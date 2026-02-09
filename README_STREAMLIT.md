# Content Batch Processor - Streamlit Application

A comprehensive Streamlit application for querying MySQL database content, creating batches, and executing AWS Step Functions workflows.

## Features

### 📊 Data Query
- Query content from MySQL database using external_id or standard name
- View summary statistics by content type and difficulty
- Filter and explore detailed records
- Export results to CSV

### 📋 Batch Creation
- Filter content by type and difficulty
- Multiple selection methods (All, First N, Manual)
- Preview batches before execution
- Configurable batch sizes

### 🚀 Execution
- Execute AWS Step Functions state machine for batch processing
- Real-time progress tracking
- Configurable execution parameters (generator name, content type, update type)
- Dry run mode for testing
- Support for field-specific regeneration

### 📈 Results
- View execution results and status
- Refresh status for all executions
- Detailed batch information
- Export results to CSV

## Installation

1. **Install required packages:**
```bash
pip install -r requirements_streamlit.txt
```

2. **Set up environment variables:**

Create a `.env` file or set environment variables:

```bash
# Database Configuration
export DB_HOST="your-database-host"
export DB_USER="your-username"
export DB_PASSWORD="your-password"
export DB_NAME="alphacoachbot"

# AWS Configuration
export AWS_ACCESS_KEY_ID="your-aws-access-key"
export AWS_SECRET_ACCESS_KEY="your-aws-secret-key"
export AWS_DEFAULT_REGION="us-east-1"
```

**OR** use Streamlit secrets (recommended):

Create `.streamlit/secrets.toml`:

```toml
[db]
host = "<your-db-host>"
port = 3306
user = "<your-username>"
password = "<your-password>"
name = "alphacoachbot"

[aws]
access_key_id = "your-aws-access-key"
secret_access_key = "your-aws-secret-key"
region = "us-east-1"
```

## Usage

### Running the Application

```bash
streamlit run streamlit_batch_processor.py
```

The application will open in your default web browser at `http://localhost:8501`

### Step-by-Step Workflow

#### 1. **Configure Settings (Sidebar)**
   - Enter the **External ID** (e.g., `CCSS.MATH.CONTENT.6.NS.C.6.C+2`)
   - Set the **Generator Name** (e.g., `Math - WorkedExamples - Generator`)
   - Configure **Content Type ID**
   - Choose **Update Type**: 
     - `fields_regeneration` - Regenerate specific fields
     - `full_regeneration` - Full content regeneration
     - `validation` - Validate content
   - Set **Batch Size** (default: 5)
   - Enable **Dry Run** for testing without making changes
   - Specify **Target Fields** (comma-separated, e.g., `worked_example`)

#### 2. **Query Database (Tab 1)**
   - Click **"🔍 Query Database"** button
   - View summary statistics by content type and difficulty
   - Review detailed records in the table
   - Download data as CSV if needed

#### 3. **Create Batches (Tab 2)**
   - Filter content by:
     - Content Type (e.g., MCQ, Multi Select Question)
     - Difficulty (easy, medium, hard)
   - Choose selection method:
     - **All Filtered**: Select all filtered records
     - **First N**: Select first N records
     - **Manual Selection**: Pick specific records
   - Click **"✅ Confirm Selection"**

#### 4. **Execute Batches (Tab 3)**
   - Review the batch preview and configuration
   - Verify AWS Step Functions settings
   - Click **"🚀 Execute All Batches"**
   - Monitor progress in real-time

#### 5. **View Results (Tab 4)**
   - See execution metrics (total batches, successful, failed)
   - Click **"🔄 Refresh Status"** to check execution status
   - Expand batch details for more information
   - Download results as CSV

## SQL Queries Used

The application uses three main SQL queries:

### Query 1: Main Content Query
Retrieves content records with metadata including content type, difficulty, standard, and status.

### Query 2: Content Summary
Groups content by type and difficulty, showing counts for easy, medium, and hard items.

### Query 3: Detailed Content Query
Fetches full content data including the actual content JSON for selected IDs.

## AWS Step Functions Integration

The application integrates with AWS Step Functions to process content in batches:

- **State Machine**: `coach-bot-production-content-updater-state-machine`
- **Region**: `us-east-1` (configurable)
- **Execution Input**:
  ```json
  {
    "content_ids": ["id1", "id2", ...],
    "update_type": "fields_regeneration",
    "content_type_id": "uuid",
    "dry_run": false,
    "generator_name": "Generator Name",
    "batch_size": 5,
    "target_fields": ["field1", "field2"]
  }
  ```

## Configuration Options

### Update Types
- `fields_regeneration`: Update specific fields in content
- `full_regeneration`: Regenerate entire content
- `validation`: Validate content against criteria

### Generator Names (Examples)
- `Math - WorkedExamples - Generator`
- `Math - MCQ - Generator`
- `Science - Question - Generator`

### Target Fields (Examples)
- `worked_example`
- `hint`
- `explanation`
- `solution_steps`

## Troubleshooting

### Database Connection Issues
- Verify database credentials in environment variables or secrets
- Check network connectivity to database host
- Ensure database user has appropriate permissions

### AWS Execution Failures
- Verify AWS credentials are set correctly
- Check State Machine name and ARN
- Ensure IAM role has permissions to execute Step Functions
- Review AWS CloudWatch logs for detailed error messages

### Performance Tips
- Use smaller batch sizes (5-10) for faster feedback
- Enable dry run mode when testing new configurations
- Filter data before creating batches to reduce processing time
- Download results periodically during long-running executions

## File Structure

```
.
├── streamlit_batch_processor.py   # Main application
├── requirements_streamlit.txt     # Python dependencies
├── README_STREAMLIT.md           # This file
├── .streamlit/
│   └── secrets.toml              # Streamlit secrets (optional)
└── .env                          # Environment variables (optional)
```

## Dependencies

- **streamlit**: Web application framework
- **pandas**: Data manipulation and analysis
- **mysql-connector-python**: MySQL database connector
- **boto3**: AWS SDK for Python
- **botocore**: AWS SDK core functionality
- **python-dotenv**: Environment variable management (optional)

## Security Notes

⚠️ **Important Security Considerations:**

1. **Never commit secrets** to version control
2. Use environment variables or Streamlit secrets for credentials
3. Use IAM roles with least privilege for AWS access
4. Enable dry run mode when testing
5. Review batch content before executing production runs

## Support

For issues or questions:
1. Check AWS CloudWatch logs for execution details
2. Review database query results for data issues
3. Verify configuration parameters in sidebar
4. Test with dry run mode first

## License

This application is for internal use only.

