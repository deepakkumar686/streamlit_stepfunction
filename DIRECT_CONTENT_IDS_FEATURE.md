# 🆕 Direct Content IDs Feature

## New Feature Added: Query by Content IDs

You now have **two ways** to query content in the Streamlit app!

---

## 📊 Query Methods

### Method 1: By External ID (Original)
Query all content for a standard using external_id.

**Use when:**
- You want all content for a specific standard
- You need summary statistics by difficulty
- You want to explore what's available

**Example:**
```
External ID: CCSS.MATH.CONTENT.6.NS.C.6.C+2
```

### Method 2: Direct Content IDs (NEW!) ⭐
Directly load specific content IDs without querying by standard.

**Use when:**
- You already know which content IDs to process
- You want to process a specific subset of content
- You have a list of IDs from another source

**Example:**
```
abc-123-def-456
ghi-789-jkl-012
mno-345-pqr-678
```

---

## 🎯 How to Use Direct Content IDs

### Step 1: Select Query Method

In the sidebar, choose **"Direct Content IDs"**:

```
📊 Database Query
○ By External ID
● Direct Content IDs
```

### Step 2: Enter Content IDs

Enter your content IDs in the text area:

**Option A: One per line**
```
abc-123-def-456
ghi-789-jkl-012
mno-345-pqr-678
stu-901-vwx-234
```

**Option B: Comma-separated**
```
abc-123-def-456, ghi-789-jkl-012, mno-345-pqr-678
```

**Option C: Mix of both**
```
abc-123-def-456, ghi-789-jkl-012
mno-345-pqr-678
stu-901-vwx-234, yza-567-bcd-890
```

### Step 3: Load Content IDs

Click **"🔍 Load Content IDs"** button

### Step 4: View Results

The app will:
- ✅ Load all found content IDs
- ✅ Show how many were found vs requested
- ✅ Display detailed records table
- ⚠️ Warn if some IDs were not found

---

## 💡 Examples

### Example 1: Process Specific Questions

You have 10 specific questions that need worked examples regenerated:

```
Sidebar:
  Query Method: Direct Content IDs
  
Content IDs:
  550e8400-e29b-41d4-a716-446655440000
  6ba7b810-9dad-11d1-80b4-00c04fd430c8
  7c9e6679-7425-40de-944b-e07fc1f90ae7
  ...
  
Button: 🔍 Load Content IDs

Result:
  ✅ Found 10 out of 10 content IDs!
```

### Example 2: From CSV File

You exported content IDs from a previous query:

1. Open your CSV file
2. Copy the `generated_content_id` column
3. Paste into the text area
4. Click "🔍 Load Content IDs"

### Example 3: From Database Query Results

You ran a custom query and got specific IDs:

```sql
SELECT id FROM content_gen_generated_content
WHERE some_condition = true
```

Copy the IDs and paste them into the app!

---

## 🔄 Workflow Comparison

### Method 1: By External ID
```
Enter External ID
    ↓
Query Database
    ↓
Get ALL content for standard
    ↓
Filter in Batch Creation tab
    ↓
Select specific IDs
    ↓
Execute
```

### Method 2: Direct Content IDs
```
Enter Content IDs
    ↓
Load from Database
    ↓
IDs already selected!
    ↓
Go directly to Execution
    ↓
Execute
```

**Method 2 is faster when you know exactly what to process!**

---

## ✨ Features

### Smart Parsing
- ✅ Handles newlines
- ✅ Handles commas
- ✅ Handles mixed formats
- ✅ Trims whitespace
- ✅ Ignores empty lines

### Validation
- ✅ Shows how many IDs found
- ✅ Warns if some IDs not found
- ✅ Only loads active content
- ✅ Fetches full metadata

### Integration
- ✅ Works with all tabs
- ✅ Compatible with filters
- ✅ Supports batch creation
- ✅ Ready for execution

---

## 📋 Full Workflow Example

### Scenario: Regenerate 5 Specific Questions

1. **Sidebar Settings:**
   ```
   Query Method: Direct Content IDs
   Generator Name: Math - WorkedExamples - Generator
   Update Type: fields_regeneration
   Target Fields: worked_example
   Batch Size: 5
   ```

2. **Enter IDs:**
   ```
   550e8400-e29b-41d4-a716-446655440000
   6ba7b810-9dad-11d1-80b4-00c04fd430c8
   7c9e6679-7425-40de-944b-e07fc1f90ae7
   f47ac10b-58cc-4372-a567-0e02b2c3d479
   9b4e5f8a-2c1d-4e9f-b3a2-5d6e7f8a9b0c
   ```

3. **Click:** "🔍 Load Content IDs"

4. **Tab 1:** See all 5 records loaded

5. **Tab 2:** IDs already selected (or filter/select specific ones)

6. **Tab 3:** Review and click "🚀 Execute All Batches"

7. **Tab 4:** Monitor results

**Done!** ✅

---

## 🎯 Use Cases

### Use Case 1: Fixing Specific Issues
- Error report shows 20 content IDs with problems
- Copy those IDs
- Process them directly

### Use Case 2: Content from External Source
- Someone sends you a list of IDs
- Paste directly into app
- No need to query by standard

### Use Case 3: Targeted Updates
- You want to update only premium content
- Export premium IDs from database
- Load them directly

### Use Case 4: Testing
- Test with 2-3 specific IDs
- Verify results
- Then process larger batches

### Use Case 5: Partial Processing
- Processed 100 IDs yesterday
- Have 50 more to do today
- Load just those 50 IDs

---

## ⚠️ Important Notes

### What Gets Loaded
- Only **active** content (status='active')
- Full metadata including content_type, difficulty
- Associated standards information

### What Doesn't Show
- **No summary statistics** (since not querying by standard)
- Summary table only shows for "By External ID" method

### Validation
- IDs must exist in database
- IDs must have status='active'
- Invalid/inactive IDs are skipped with warning

---

## 🆚 When to Use Each Method

| Situation | Best Method |
|-----------|-------------|
| Explore all content for a standard | By External ID |
| Need summary by difficulty | By External ID |
| Have specific IDs to process | Direct Content IDs ⭐ |
| List from another query/tool | Direct Content IDs ⭐ |
| Testing with known IDs | Direct Content IDs ⭐ |
| Error report with IDs | Direct Content IDs ⭐ |
| Want to filter/explore first | By External ID |
| Processing entire standard | By External ID |

---

## 💡 Pro Tips

1. **Keep ID Lists:** Save lists of processed IDs for records

2. **Use CSV Export:** Export from Tab 1, use later as input

3. **Batch Testing:** Test with 2-3 IDs first, then full list

4. **Mix Methods:** Query by External ID once, export IDs, reuse later

5. **Validate First:** The app tells you if IDs are missing/inactive

6. **Format Flexibility:** Don't worry about format, app handles it!

---

## 🎉 Benefits

- ⚡ **Faster**: Skip filtering when you know what to process
- 🎯 **Precise**: Process exactly the content you want
- 🔄 **Reusable**: Save and reuse ID lists
- 📋 **Flexible**: Multiple input formats supported
- ✅ **Validated**: Automatically checks if IDs exist

---

## 🚀 Try It Now!

1. Run: `streamlit run streamlit_batch_processor.py`
2. Sidebar: Select "Direct Content IDs"
3. Enter a few test IDs
4. Click "🔍 Load Content IDs"
5. See your content loaded instantly!

---

**This feature makes targeted processing much faster and easier!** 🎉

---

*Feature added: December 7, 2024*
*Compatible with all existing functionality*

