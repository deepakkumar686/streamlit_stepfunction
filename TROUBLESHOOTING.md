# Troubleshooting Guide - Streamlit Content Batch Processor

## Common Issues and Solutions

### 1. Installation Issues

#### Issue: `pip install` fails
```
ERROR: Could not find a version that satisfies the requirement streamlit
```

**Solutions:**
1. **Update pip:**
   ```bash
   python -m pip install --upgrade pip
   ```

2. **Check Python version** (needs Python 3.8+):
   ```bash
   python --version
   ```

3. **Try installing individually:**
   ```bash
   pip install streamlit
   pip install pandas
   pip install mysql-connector-python
   pip install boto3
   ```

4. **Use virtual environment:**
   ```bash
   python -m venv venv
   # Windows:
   venv\Scripts\activate
   # Mac/Linux:
   source venv/bin/activate
   
   pip install -r requirements_streamlit.txt
   ```

---

### 2. Database Connection Issues

#### Issue: "Can't connect to MySQL server"
```
❌ Error 2003: Can't connect to MySQL server on 'host'
```

**Solutions:**
1. **Check network connectivity:**
   ```bash
   ping <your-db-host-from-secrets.toml>
   ```

2. **Test with standalone script:**
   ```bash
   python test_db_connection.py
   ```

3. **Verify credentials:**
   - Check `.streamlit/secrets.toml`
   - Or set environment variables:
     ```bash
     echo %DB_HOST%
     echo %DB_USER%
     # Windows PowerShell:
     $env:DB_HOST
     ```

4. **Firewall/VPN check:**
   - Are you on corporate VPN?
   - Is database port (3306) open?
   - Check firewall settings

5. **Test with MySQL Workbench:**
   - Connect using same credentials
   - If fails there, issue is not with Streamlit

#### Issue: "Access denied for user"
```
❌ Error 1045: Access denied for user 'username'@'host'
```

**Solutions:**
1. **Verify password:**
   - No extra spaces
   - Correct special characters
   - Case-sensitive

2. **Check user permissions:**
   ```sql
   SHOW GRANTS FOR 'username'@'host';
   ```

3. **Update credentials in secrets:**
   ```toml
   [database]
   host = "correct-host.com"
   user = "correct-username"
   password = "correct-password"
   database = "alphacoachbot"
   ```

#### Issue: "Unknown database"
```
❌ Error 1049: Unknown database 'alphacoachbot'
```

**Solutions:**
1. **Verify database name:**
   ```bash
   mysql -h host -u user -p -e "SHOW DATABASES;"
   ```

2. **Update in config:**
   ```toml
   [database]
   database = "correct_database_name"
   ```

---

### 3. AWS/Step Functions Issues

#### Issue: "Unable to locate credentials"
```
❌ Unable to locate credentials
```

**Solutions:**
1. **Configure AWS CLI:**
   ```bash
   aws configure
   ```
   Enter:
   - AWS Access Key ID
   - AWS Secret Access Key
   - Default region (us-east-1)

2. **Check credentials:**
   ```bash
   aws sts get-caller-identity
   ```

3. **Use environment variables:**
   ```bash
   set AWS_ACCESS_KEY_ID=your-key-id
   set AWS_SECRET_ACCESS_KEY=your-secret-key
   set AWS_DEFAULT_REGION=us-east-1
   ```

4. **Use IAM role** (if on EC2/ECS):
   - No credentials needed
   - Instance profile handles it

#### Issue: "State machine does not exist"
```
❌ StateMachine Does Not Exist
```

**Solutions:**
1. **Verify State Machine ARN:**
   ```bash
   aws stepfunctions list-state-machines --region us-east-1
   ```

2. **Check configuration in sidebar:**
   - AWS Account ID: `515451715086`
   - State Machine Name: `coach-bot-production-content-updater-state-machine`
   - Region: `us-east-1`

3. **Construct correct ARN:**
   ```
   arn:aws:states:us-east-1:ACCOUNT_ID:stateMachine:STATE_MACHINE_NAME
   ```

4. **Check IAM permissions:**
   ```json
   {
     "Effect": "Allow",
     "Action": [
       "states:StartExecution",
       "states:DescribeExecution"
     ],
     "Resource": "arn:aws:states:us-east-1:*:stateMachine:*"
   }
   ```

#### Issue: "Rate exceeded" or throttling
```
❌ ThrottlingException: Rate exceeded
```

**Solutions:**
1. **Reduce batch execution rate:**
   - Add delay between batches (already in code: 1-2 seconds)
   - Process fewer batches at once

2. **Check AWS Service Quotas:**
   ```bash
   aws service-quotas get-service-quota --service-code states --quota-code L-...
   ```

3. **Request quota increase:**
   - AWS Console → Service Quotas → Step Functions
   - Request increase for concurrent executions

---

### 4. Query/Data Issues

#### Issue: "No data returned"
```
ℹ️ Found 0 records
```

**Solutions:**
1. **Verify External ID exists:**
   ```sql
   SELECT * FROM standards 
   WHERE external_id = 'CCSS.MATH.CONTENT.6.NS.C.6.C+2';
   ```

2. **Check spelling and case:**
   - External IDs are case-sensitive
   - No extra spaces
   - Copy-paste from source

3. **Check content status:**
   - Query only returns `status='active'`
   - Verify content isn't archived/deleted

4. **Test query directly:**
   ```sql
   -- Run Query 1 directly in MySQL Workbench
   SELECT COUNT(*) FROM content_gen_generated_content
   WHERE status = 'active';
   ```

#### Issue: "Content IDs not found in Query 3"
```
Empty result when querying with specific IDs
```

**Solutions:**
1. **Verify IDs exist:**
   ```sql
   SELECT id FROM content_gen_generated_content
   WHERE id IN ('id1', 'id2', 'id3');
   ```

2. **Check ID format:**
   - UUIDs should be properly formatted
   - No extra quotes or spaces

---

### 5. Performance Issues

#### Issue: App is slow or freezing
```
Streamlit app not responding
```

**Solutions:**
1. **Reduce data volume:**
   - Use filters in Tab 2
   - Query smaller datasets
   - Limit "First N" selection

2. **Clear cache:**
   ```python
   # In Streamlit, press 'C' key, then 'Clear cache'
   ```
   Or restart the app:
   ```bash
   # Stop: Ctrl+C
   # Start: streamlit run streamlit_batch_processor.py
   ```

3. **Check system resources:**
   - Close other applications
   - Monitor Task Manager (Ctrl+Shift+Esc)
   - Ensure adequate RAM

4. **Optimize queries:**
   - Add indexes to database tables (if you have admin access)
   - Limit result sets

#### Issue: Database query timeout
```
❌ OperationalError: Lost connection to MySQL server during query
```

**Solutions:**
1. **Increase timeout in code** (modify `streamlit_batch_processor.py`):
   ```python
   db_config = {
       ...
       "connect_timeout": 60,  # Increase from 30
   }
   ```

2. **Optimize query:**
   - Add WHERE filters
   - Reduce JOIN complexity
   - Use indexes

3. **Check database performance:**
   - Contact DBA if database is slow
   - Check for locks or long-running queries

---

### 6. Streamlit-Specific Issues

#### Issue: "Address already in use"
```
OSError: [Errno 48] Address already in use
```

**Solutions:**
1. **Use different port:**
   ```bash
   streamlit run streamlit_batch_processor.py --server.port 8502
   ```

2. **Kill existing process:**
   ```bash
   # Windows:
   netstat -ano | findstr :8501
   taskkill /PID <PID> /F
   
   # Mac/Linux:
   lsof -ti:8501 | xargs kill -9
   ```

#### Issue: "Module not found"
```
ModuleNotFoundError: No module named 'streamlit'
```

**Solutions:**
1. **Ensure correct Python environment:**
   ```bash
   which python  # Mac/Linux
   where python  # Windows
   ```

2. **Reinstall in current environment:**
   ```bash
   pip install -r requirements_streamlit.txt
   ```

3. **Check virtual environment activation:**
   ```bash
   # Should see (venv) in prompt if activated
   ```

#### Issue: "Session state resets unexpectedly"
```
Selected data disappears when switching tabs
```

**Solutions:**
1. **Re-confirm selections:**
   - Click "✅ Confirm Selection" button in Tab 2
   - This saves to session state

2. **Don't refresh browser:**
   - Refreshing resets session state
   - Use tabs within app, not browser tabs

3. **Check for errors:**
   - Look at terminal for error messages
   - Errors can cause state resets

---

### 7. Execution Issues

#### Issue: "Dry run doesn't show results"
```
Executed with dry_run=true, but no output
```

**Solutions:**
1. **Dry run is working as intended:**
   - Dry run tests execution path
   - Doesn't actually modify content
   - Check AWS CloudWatch logs for confirmation

2. **Check execution status:**
   - Go to Tab 4
   - Click "🔄 Refresh Status"
   - Look for SUCCEEDED status

3. **Verify in AWS Console:**
   - Open Step Functions console
   - Find execution by ARN
   - Review execution output

#### Issue: "Batch execution failed"
```
❌ Batch X failed with error
```

**Solutions:**
1. **Check error message:**
   - Expand batch in Tab 4
   - Read error details
   - Common errors:
     - Invalid content_type_id
     - Invalid generator_name
     - Insufficient permissions

2. **Verify configuration:**
   - Generator name must exist in system
   - Content type ID must be valid UUID
   - Target fields must be valid for content type

3. **Check AWS CloudWatch Logs:**
   - Go to CloudWatch in AWS Console
   - Find Log Group for Step Functions
   - Search for execution ARN
   - Review detailed error logs

4. **Test with smaller batch:**
   - Try batch size of 1-2
   - Isolate problematic content ID

---

### 8. CSV Export Issues

#### Issue: "Cannot download CSV"
```
Download button doesn't work
```

**Solutions:**
1. **Check browser settings:**
   - Allow downloads from localhost
   - Check download folder permissions

2. **Try different browser:**
   - Chrome, Firefox, Edge
   - Disable browser extensions

3. **Check for popup blockers:**
   - Allow popups from localhost:8501

#### Issue: "CSV encoding issues (weird characters)"
```
CSV shows garbled text
```

**Solutions:**
1. **Open with UTF-8 encoding:**
   - Excel: Data → From Text/CSV → File Origin: UTF-8
   - Google Sheets: Import → UTF-8

2. **Use pandas to read:**
   ```python
   import pandas as pd
   df = pd.read_csv('file.csv', encoding='utf-8')
   ```

---

## Debug Mode

### Enable Debug Logging

1. **Add to top of `streamlit_batch_processor.py`:**
   ```python
   import logging
   logging.basicConfig(level=logging.DEBUG)
   ```

2. **Run with verbose output:**
   ```bash
   streamlit run streamlit_batch_processor.py --logger.level=debug
   ```

### Check Streamlit Logs

**Windows:**
```
%APPDATA%\streamlit\logs\
```

**Mac/Linux:**
```
~/.streamlit/logs/
```

---

## Getting Help

### Information to Provide

When asking for help, include:

1. **Error message** (full text)
2. **Steps to reproduce**
3. **Configuration used:**
   - External ID
   - Generator name
   - Batch size
   - Update type
4. **Environment:**
   - Python version (`python --version`)
   - OS version
   - Streamlit version (`streamlit --version`)
5. **Screenshots** (if UI issue)
6. **Execution ARN** (if AWS issue)

### Useful Commands

```bash
# Python version
python --version

# Package versions
pip list | grep streamlit
pip list | grep mysql
pip list | grep boto3

# Test database connection
python test_db_connection.py

# Test AWS credentials
aws sts get-caller-identity

# Check Streamlit config
streamlit config show

# List processes on port 8501
netstat -ano | findstr :8501  # Windows
lsof -ti:8501                 # Mac/Linux
```

---

## Quick Fixes Checklist

When something goes wrong, try these in order:

- [ ] Restart Streamlit app (Ctrl+C, then run again)
- [ ] Clear browser cache and refresh
- [ ] Check terminal for error messages
- [ ] Verify credentials in `.streamlit/secrets.toml`
- [ ] Test database connection: `python test_db_connection.py`
- [ ] Test AWS credentials: `aws sts get-caller-identity`
- [ ] Try with smaller dataset
- [ ] Enable dry run mode
- [ ] Check AWS Console for execution details
- [ ] Review CloudWatch logs
- [ ] Check GitHub issues for similar problems
- [ ] Ask for help with detailed error info

---

## Contact & Support

For issues specific to:
- **Database**: Contact DBA team
- **AWS**: Check AWS Support or internal DevOps
- **Streamlit**: [Streamlit Community Forum](https://discuss.streamlit.io/)
- **This App**: Check with development team

---

## Additional Resources

- [Streamlit Documentation](https://docs.streamlit.io/)
- [MySQL Connector Python Docs](https://dev.mysql.com/doc/connector-python/en/)
- [Boto3 Documentation](https://boto3.amazonaws.com/v1/documentation/api/latest/index.html)
- [AWS Step Functions Guide](https://docs.aws.amazon.com/step-functions/)

---

**Remember**: Most issues are configuration-related. Double-check credentials, permissions, and network access first!

