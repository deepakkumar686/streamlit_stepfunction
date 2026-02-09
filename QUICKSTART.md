# Quick Start Guide - Streamlit Batch Processor

## 🚀 Get Started in 5 Minutes

### Step 1: Install Dependencies
```bash
pip install -r requirements_streamlit.txt
```

### Step 2: Configure Credentials

**Option A: Using Streamlit Secrets (Recommended)**
```bash
mkdir -p .streamlit
cp .streamlit/secrets.toml.template .streamlit/secrets.toml
```

Copy the template and fill in your credentials:
```bash
cp .streamlit/secrets.toml.template .streamlit/secrets.toml
```

Edit `.streamlit/secrets.toml`:
```toml
[db]
host = "<your-db-host>"
port = 3306
user = "<your-username>"
password = "<your-password>"
name = "alphacoachbot"
```

> **Note:** All scripts read credentials from this single file via `db_config.py`. No environment variables needed.

### Step 3: Run the Application
```bash
streamlit run streamlit_batch_processor.py
```

The app will open at: `http://localhost:8501`

### Step 4: Use the Application

1. **Enter External ID** (Sidebar)
   - Example: `CCSS.MATH.CONTENT.6.NS.C.6.C+2`

2. **Click "🔍 Query Database"**

3. **Go to "Batch Creation" Tab**
   - Filter data (optional)
   - Select content IDs
   - Click "✅ Confirm Selection"

4. **Go to "Execution" Tab**
   - Review configuration
   - Click "🚀 Execute All Batches"

5. **View Results in "Results" Tab**
   - Monitor execution status
   - Download results

## Example Configuration

### For Content Regeneration:
- **Generator Name**: `Math - WorkedExamples - Generator`
- **Update Type**: `fields_regeneration`
- **Target Fields**: `worked_example`
- **Batch Size**: `5`
- **Dry Run**: ✅ (for testing)

### For Validation:
- **Generator Name**: `DuplicatesValidator-Test Copy`
- **Update Type**: `validation`
- **Batch Size**: `10`
- **Dry Run**: ❌

## Common External IDs (Examples)
- `CCSS.MATH.CONTENT.6.NS.C.6.C+2`
- `CCSS.MATH.CONTENT.7.NS.A.1`
- `CCSS.MATH.CONTENT.8.EE.A.1`

## Troubleshooting

**Can't connect to database?**
- Check credentials in `.streamlit/secrets.toml` or environment variables
- Verify network access to database host

**AWS execution fails?**
- Ensure AWS credentials are configured (`aws configure`)
- Check IAM permissions for Step Functions
- Verify State Machine ARN in sidebar

**No data returned?**
- Verify External ID exists in database
- Check if content status is 'active'

## Tips

✅ **Always test with Dry Run enabled first**
✅ **Start with small batch sizes (5-10)**
✅ **Download results regularly**
✅ **Use filters to narrow down content**

## Need Help?

Check the full documentation in `README_STREAMLIT.md`

