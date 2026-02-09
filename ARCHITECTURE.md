# System Architecture - Content Batch Processor

## Overview
```
┌─────────────────────────────────────────────────────────────────────────┐
│                         STREAMLIT WEB APPLICATION                       │
│                     (streamlit_batch_processor.py)                      │
└─────────────────────────────────────────────────────────────────────────┘
                                    │
                    ┌───────────────┼───────────────┐
                    ▼               ▼               ▼
            ┌──────────────┐ ┌──────────────┐ ┌──────────────┐
            │   MySQL      │ │     AWS      │ │    Local     │
            │   Database   │ │Step Functions│ │  File Export │
            └──────────────┘ └──────────────┘ └──────────────┘
```

## Data Flow

### 1. Query Phase
```
┌────────────┐      SQL Query 1, 2, 3       ┌──────────────┐
│            │ ───────────────────────────> │              │
│  Streamlit │                              │    MySQL     │
│     App    │ <─────────────────────────── │   Database   │
│            │        Content Data          │              │
└────────────┘                              └──────────────┘
     │
     │ Display in UI
     ▼
┌─────────────────────────────────────────┐
│  Tab 1: Data Query                      │
│  - Summary by difficulty                │
│  - Detailed records table               │
│  - Export to CSV option                 │
└─────────────────────────────────────────┘
```

### 2. Batch Creation Phase
```
┌─────────────────────────────────────────┐
│  Tab 2: Batch Creation                  │
│  - Filter by content type               │
│  - Filter by difficulty                 │
│  - Select content IDs                   │
└─────────────────────────────────────────┘
     │
     │ User selects content
     ▼
┌─────────────────────────────────────────┐
│  Selected Content IDs                   │
│  [123, 456, 789, ...]                   │
│                                         │
│  Split into batches:                    │
│  Batch 1: [123, 456, 789, 101, 112]   │
│  Batch 2: [131, 415, 161, 718, 192]   │
│  ...                                    │
└─────────────────────────────────────────┘
```

### 3. Execution Phase
```
┌─────────────────────────────────────────┐
│  Tab 3: Execution                       │
│  Configuration:                         │
│  - Generator Name: User Input           │
│  - Content Type ID                      │
│  - Update Type                          │
│  - Batch Size                           │
│  - Dry Run                              │
└─────────────────────────────────────────┘
     │
     │ For each batch:
     ▼
┌─────────────────────────────────────────┐
│  Create Execution Payload               │
│  {                                      │
│    "content_ids": [123, 456, ...],     │
│    "generator_name": "...",            │
│    "update_type": "...",               │
│    ...                                  │
│  }                                      │
└─────────────────────────────────────────┘
     │
     │ AWS SDK (boto3)
     ▼
┌─────────────────────────────────────────┐
│  AWS Step Functions                     │
│  State Machine:                         │
│  "coach-bot-production-                 │
│   content-updater-state-machine"        │
│                                         │
│  Executes processing workflow           │
└─────────────────────────────────────────┘
     │
     │ Returns Execution ARN
     ▼
┌─────────────────────────────────────────┐
│  Store Execution Results                │
│  - Execution ARN                        │
│  - Start Date                           │
│  - Status                               │
│  - Batch Info                           │
└─────────────────────────────────────────┘
```

### 4. Results Phase
```
┌─────────────────────────────────────────┐
│  Tab 4: Results                         │
│  - View all executions                  │
│  - Refresh status                       │
│  - Download results CSV                 │
└─────────────────────────────────────────┘
     │
     │ User clicks "Refresh Status"
     ▼
┌────────────┐      Check Status         ┌──────────────┐
│            │ ───────────────────────> │     AWS      │
│  Streamlit │                          │     Step     │
│     App    │ <──────────────────────  │  Functions   │
│            │   Status Update          │              │
└────────────┘   (RUNNING/SUCCEEDED)    └──────────────┘
     │
     │ Display updated status
     ▼
┌─────────────────────────────────────────┐
│  Execution Details:                     │
│  ✅ Batch 1: SUCCEEDED                  │
│  ⏳ Batch 2: RUNNING                    │
│  ✅ Batch 3: SUCCEEDED                  │
│  ❌ Batch 4: FAILED                     │
└─────────────────────────────────────────┘
```

## Database Schema (Relevant Tables)

```
┌─────────────────────────────────────────────────────────┐
│ standards                                                │
├──────────────────┬──────────────────────────────────────┤
│ id               │ Primary Key                          │
│ external_id      │ e.g., CCSS.MATH.CONTENT.6.NS.C.6.C+2│
│ name             │ Standard name                        │
└──────────────────┴──────────────────────────────────────┘
                    ▲
                    │ Foreign Key
                    │
┌─────────────────────────────────────────────────────────┐
│ content_gen_generated_content                           │
├──────────────────┬──────────────────────────────────────┤
│ id               │ Primary Key (Content ID)             │
│ standard_id      │ FK → standards.id                    │
│ content          │ JSON content data                    │
│ status           │ 'active', 'inactive', etc.          │
│ created_on       │ Timestamp                            │
│ config_id        │ FK → content_generator_configs       │
└──────────────────┴──────────────────────────────────────┘
                    ▲
                    │ Foreign Key
                    │
┌─────────────────────────────────────────────────────────┐
│ content_gen_generated_content_attributes                │
├──────────────────┬──────────────────────────────────────┤
│ generated_content_id │ FK → content_gen_generated_content│
│ attribute_name   │ 'difficulty', etc.                   │
│ attribute_value  │ 'easy', 'medium', 'hard'            │
└──────────────────┴──────────────────────────────────────┘
```

## SQL Queries Used

### Query 1: Main Content Listing
```sql
SELECT content, metadata, difficulty, standard_id, content_type
FROM content_gen_generated_content + joins
WHERE standard_id IN (SELECT id FROM standards WHERE external_id = ?)
ORDER BY content_type, difficulty, created_on
```
**Purpose**: Get all active content for a standard with metadata

### Query 2: Summary Statistics
```sql
SELECT content_type, 
       COUNT(easy) as Easy,
       COUNT(medium) as Medium,
       COUNT(hard) as Hard
FROM content + attributes + joins
WHERE standard_id IN (...)
GROUP BY content_type
```
**Purpose**: Show difficulty distribution by content type

### Query 3: Detailed Content
```sql
SELECT id, content, content_type, difficulty, metadata
FROM content_gen_generated_content + joins
WHERE id IN (?, ?, ?, ...)
ORDER BY content_type, created_on
```
**Purpose**: Get full content data for selected IDs

## AWS Step Functions Payload

```json
{
  "content_ids": [
    "content-id-1",
    "content-id-2",
    "content-id-3"
  ],
  "update_type": "fields_regeneration",
  "content_type_id": "537c4e51-2603-11f0-85fd-0eb28d3c3f3f",
  "dry_run": false,
  "generator_name": "Math - WorkedExamples - Generator",
  "batch_size": 5,
  "target_fields": [
    "worked_example"
  ]
}
```

## User Workflow

```
1. SETUP
   │
   ├─> Configure .streamlit/secrets.toml
   ├─> Install requirements
   └─> Run streamlit app

2. QUERY
   │
   ├─> Enter External ID
   ├─> Click "Query Database"
   └─> View results in Tab 1

3. FILTER & SELECT
   │
   ├─> Go to Tab 2
   ├─> Apply filters (content type, difficulty)
   ├─> Select content IDs
   └─> Confirm selection

4. CONFIGURE
   │
   ├─> Set Generator Name (sidebar)
   ├─> Choose Update Type
   ├─> Set Batch Size
   ├─> Enable Dry Run (for testing)
   └─> Specify Target Fields

5. EXECUTE
   │
   ├─> Go to Tab 3
   ├─> Review configuration
   ├─> Click "Execute All Batches"
   └─> Watch progress bar

6. MONITOR
   │
   ├─> Go to Tab 4
   ├─> View execution results
   ├─> Click "Refresh Status"
   ├─> Download results CSV
   └─> Check AWS Console for details
```

## File Organization

```
Lambda_Batch/
│
├── streamlit_batch_processor.py      # Main Streamlit app
├── requirements_streamlit.txt        # Python dependencies
│
├── Documentation/
│   ├── README_STREAMLIT.md          # Complete documentation
│   ├── QUICKSTART.md                # Quick start guide
│   ├── SUMMARY.md                   # Project summary
│   └── ARCHITECTURE.md              # This file
│
├── Configuration/
│   ├── .streamlit/secrets.toml      # Credentials (gitignored)
│   ├── .streamlit/secrets.toml.template  # Template
│   └── sample_configurations.json   # Example configs
│
├── Scripts/
│   ├── run_streamlit.sh             # Run script (Unix)
│   ├── run_streamlit.bat            # Run script (Windows)
│   └── test_db_connection.py        # Test DB connection
│
└── Original Scripts/
    ├── validate_questions.py        # Original validator
    ├── statemachine_content_updater copy.py  # Original updater
    └── SQL Queries.txt              # Original SQL queries
```

## Technologies Used

- **Frontend**: Streamlit (Python web framework)
- **Database**: MySQL (via mysql-connector-python)
- **Cloud**: AWS Step Functions (via boto3)
- **Data Processing**: Pandas
- **Configuration**: Environment variables / Streamlit secrets

## Security Considerations

1. **Credentials**:
   - Stored in `.streamlit/secrets.toml` (not committed to git)
   - Or use environment variables
   - Or use AWS IAM roles (recommended for production)

2. **Database**:
   - Read-only queries (no INSERT/UPDATE in Streamlit app)
   - Connection timeout configured
   - Parameterized queries to prevent SQL injection

3. **AWS**:
   - Uses boto3 with proper IAM permissions
   - Executions tracked with unique names
   - Dry run mode for testing

4. **Network**:
   - SSL/TLS for database connections
   - HTTPS for AWS API calls
   - Firewall rules required for database access

