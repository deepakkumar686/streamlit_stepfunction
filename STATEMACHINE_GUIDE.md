# State Machine Content Updater - Quick Guide

## 📋 Overview
This tool connects to AWS Step Functions and executes the `coach-bot-production-content-updater-state-machine` to regenerate content fields in batches.

## 🚀 Quick Start

### 1. Add Content IDs
Edit `content_ids.txt` and add your content IDs (one per line):
```
a16ddadd-dc74-4beb-9d45-9257e0fa61ee
5d118d24-b2e2-4f5c-984f-c1f00914a1c8
6d8b3cdf-16a7-462e-bbf7-7fb0e2712ab9
```

### 2. Configure Settings
Edit `statemachine_config.json`:
```json
{
  "generator_name": "Math - WorkedExamples - Generator",
  "content_type_id": "537c4e51-2603-11f0-85fd-0eb28d3c3f3f",
  "update_type": "fields_regeneration",
  "dry_run": false,
  "max_workers": 2,
  "batch_size": 5,
  "target_fields": ["worked_example"]
}
```

### 3. Authenticate with AWS
```bash
# Default (1 hour expiration)
saml2aws login --idp-account trilogy

# Request longer session (up to 12 hours, if IAM role allows)
saml2aws login --idp-account trilogy --session-duration 43200
```

### 4. Run the Script
```bash
# PowerShell
$env:AWS_PROFILE="trilogy"
python statemachine_content_updater.py

# Linux/Mac
export AWS_PROFILE="trilogy"
python statemachine_content_updater.py
```

## 📁 Files Created

### `content_ids.txt`
- Add content IDs here (one per line)
- Lines starting with `#` are ignored (comments)
- Empty lines are skipped

### `statemachine_config.json`
- Contains all configuration for the state machine
- Modify generator name, content type, target fields, etc.

### `statemachine_content_updater.py`
- Main script that:
  - Reads IDs from `content_ids.txt`
  - Loads config from `statemachine_config.json`
  - Processes in batches (default: 5 per batch)
  - Executes state machine for each batch
  - Waits for completion and saves results

## 🎯 How It Works

1. **Loads Configuration**: Reads `statemachine_config.json`
2. **Connects to Database**: Verifies connection (credentials from environment)
3. **Loads Content IDs**: Reads from `content_ids.txt`
4. **Creates Batches**: Splits IDs into batches (default: 5)
5. **Executes State Machine**: For each batch:
   - Starts execution with payload
   - Monitors status every 10 seconds
   - Waits for completion (timeout: 30 minutes)
   - Saves results to CSV
6. **Generates Report**: Creates timestamped CSV with all results

## 📊 Output

Results saved to: `outputs/statemachine_results_[timestamp].csv`

Columns:
- `batch_index`: Batch number (0, 1, 2...)
- `execution_name`: Unique execution identifier
- `execution_arn`: AWS ARN of the execution
- `status`: SUCCEEDED, FAILED, TIMED_OUT, etc.
- `content_ids`: Comma-separated list of IDs in batch
- `content_count`: Number of IDs in batch
- `output`: Full JSON output from state machine
- `start_date`: When execution started
- `stop_date`: When execution completed
- `error`: Error message (if failed)

## ⚙️ Configuration Options

### Common Generators:
- `Math - WorkedExamples - Generator`
- `Math - Hints - Generator`
- `Math - Solutions - Generator`

### Common Target Fields:
- `worked_example`
- `hints`
- `solution`

### Update Types:
- `fields_regeneration`: Regenerate specific fields
- `full_regeneration`: Regenerate all content

### Dry Run:
- `true`: Preview changes without saving
- `false`: Apply changes to database

## 🔍 Example Workflow

### Example 1: Regenerate Worked Examples
1. Edit `content_ids.txt`:
   ```
   a16ddadd-dc74-4beb-9d45-9257e0fa61ee
   5d118d24-b2e2-4f5c-984f-c1f00914a1c8
   ```

2. Edit `statemachine_config.json`:
   ```json
   {
     "generator_name": "Math - WorkedExamples - Generator",
     "target_fields": ["worked_example"],
     "dry_run": false
   }
   ```

3. Run:
   ```bash
   saml2aws login --idp-account trilogy
   $env:AWS_PROFILE="trilogy"
   python statemachine_content_updater.py
   ```

### Example 2: Test with Dry Run
Set `"dry_run": true` in config to preview changes without saving.

## 🛠️ Troubleshooting

### "ExpiredTokenException"
- Re-authenticate: `saml2aws login --idp-account trilogy`
- Token expires after 1 hour (default)
- **To extend expiration**: See "Extending AWS Session Duration" section below

### "No content IDs found"
- Check `content_ids.txt` exists
- Ensure IDs are not commented out (#)
- Verify file has content

### "Configuration file not found"
- Script uses defaults if `statemachine_config.json` is missing
- Create the file to customize settings

### State Machine Timeout
- Default timeout: 30 minutes per batch
- Reduce batch size if timeouts occur
- Check AWS console for execution details

## 📈 Performance Tips

- **Batch Size**: 5 is optimal for most cases
  - Smaller (2-3): Slower but safer
  - Larger (10+): Faster but may timeout
  
- **Max Workers**: Controls parallel processing
  - Default: 2 workers
  - Increase for faster processing (if supported)

- **Processing Time**: ~2-3 minutes per batch of 5 items

## 🔐 Security

- Database credentials from environment variables
- AWS credentials via saml2aws
- Never commit credentials to git
- Tokens expire after 1 hour (default, can be extended)

## ⏱️ Extending AWS Session Duration

By default, AWS credentials obtained through SAML expire after **1 hour**. To extend this:

### Option 1: Request Longer Session During Login (Recommended)

Use the `--session-duration` flag when logging in:

```bash
# Request 8 hours (28800 seconds)
saml2aws login --idp-account trilogy --session-duration 28800

# Request 12 hours (43200 seconds) - maximum allowed
saml2aws login --idp-account trilogy --session-duration 43200
```

**Note**: The maximum duration depends on:
- IAM role's maximum session duration setting (default: 1 hour, max: 12 hours)
- Your organization's SAML provider settings

### Option 2: Configure Default Session Duration in saml2aws Config

1. Find your saml2aws config file (usually `~/.saml2aws` or `%USERPROFILE%\.saml2aws` on Windows)
2. Edit the config file and add/modify:
   ```ini
   [trilogy]
   session_duration = 28800  # 8 hours in seconds
   ```
3. Then login normally:
   ```bash
   saml2aws login --idp-account trilogy
   ```

### Option 3: Update IAM Role Maximum Session Duration (AWS Admin Required)

If you have IAM admin access, you can increase the role's maximum session duration:

```bash
# Check current maximum session duration
aws iam get-role --role-name RAM-AWS-RAPIDAPI-AcademicTeam --query 'Role.MaxSessionDuration'

# Update to 12 hours (43200 seconds) - requires IAM admin permissions
aws iam update-role --role-name RAM-AWS-RAPIDAPI-AcademicTeam --max-session-duration 43200
```

**Common Session Durations:**
- 1 hour (3600 seconds) - Default
- 4 hours (14400 seconds)
- 8 hours (28800 seconds)
- 12 hours (43200 seconds) - Maximum allowed by AWS

### Verify Your Session Duration

After logging in, check when your credentials expire:

```bash
# Check credential expiration
aws sts get-caller-identity --profile trilogy
aws configure list --profile trilogy

# Or check the expiration time in your AWS credentials file
# Windows: %USERPROFILE%\.aws\credentials
# Linux/Mac: ~/.aws/credentials
```

## 📝 Future Enhancements

- Add SQL query support to fetch IDs from database
- Support for multiple generators in one run
- Email notifications on completion
- Detailed progress dashboard

---

**Last Updated**: December 5, 2025
**Version**: 1.0

