# 🎯 Quick Guide: Two Ways to Query Content

## Method Selection

In the sidebar, you'll now see two query methods:

```
┌────────────────────────────────────┐
│  ⚙️ Configuration                  │
├────────────────────────────────────┤
│  📊 Database Query                 │
│                                    │
│  Query Method:                     │
│  ○ By External ID                  │
│  ● Direct Content IDs              │
│                                    │
└────────────────────────────────────┘
```

---

## Method 1: By External ID (Original)

### When to Use
- ✅ Query all content for a standard
- ✅ Get summary statistics
- ✅ Explore and filter

### Interface
```
┌────────────────────────────────────┐
│  Query Method:                     │
│  ● By External ID                  │
│                                    │
│  External ID / Standard Name       │
│  ┌──────────────────────────────┐ │
│  │ CCSS.MATH.CONTENT.6.NS.C.6...│ │
│  └──────────────────────────────┘ │
│                                    │
│  [🔍 Query Database]               │
└────────────────────────────────────┘
```

### Result
- Summary by difficulty table
- All content records
- Full filtering options

---

## Method 2: Direct Content IDs (NEW!)

### When to Use
- ✅ Process specific content IDs
- ✅ Have a list from another source
- ✅ Skip filtering/exploration
- ✅ Faster targeted processing

### Interface
```
┌────────────────────────────────────┐
│  Query Method:                     │
│  ● Direct Content IDs              │
│                                    │
│  Content IDs (one per line)        │
│  ┌──────────────────────────────┐ │
│  │ abc-123-def-456              │ │
│  │ ghi-789-jkl-012              │ │
│  │ mno-345-pqr-678              │ │
│  │                              │ │
│  └──────────────────────────────┘ │
│                                    │
│  [🔍 Load Content IDs]             │
└────────────────────────────────────┘
```

### Result
- Directly loaded content records
- No summary (since not querying by standard)
- Ready to process immediately

---

## Input Formats Supported

### One Per Line
```
abc-123-def-456
ghi-789-jkl-012
mno-345-pqr-678
```

### Comma-Separated
```
abc-123-def-456, ghi-789-jkl-012, mno-345-pqr-678
```

### Mixed
```
abc-123-def-456, ghi-789-jkl-012
mno-345-pqr-678
stu-901-vwx-234, yza-567-bcd-890
```

All formats work! The app automatically parses them.

---

## Complete Example: Process 3 Specific Questions

### Step-by-Step

1. **Select Method**
   ```
   Sidebar → Query Method: Direct Content IDs
   ```

2. **Enter IDs**
   ```
   550e8400-e29b-41d4-a716-446655440000
   6ba7b810-9dad-11d1-80b4-00c04fd430c8
   7c9e6679-7425-40de-944b-e07fc1f90ae7
   ```

3. **Click Button**
   ```
   🔍 Load Content IDs
   ```

4. **See Results**
   ```
   ✅ Found 3 out of 3 content IDs!
   
   📋 Detailed Records
   [Table showing all 3 records with metadata]
   ```

5. **Configure & Execute**
   ```
   Sidebar:
     Generator Name: Math - WorkedExamples - Generator
     Update Type: fields_regeneration
     Target Fields: worked_example
   
   Tab 3: Execute All Batches
   ```

**Done!** 🎉

---

## Comparison

| Feature | By External ID | Direct Content IDs |
|---------|----------------|-------------------|
| Input | Standard external_id | List of content IDs |
| Query | All content for standard | Specific IDs only |
| Summary Stats | ✅ Yes | ❌ No |
| Speed | Standard | ⚡ Faster |
| Use Case | Explore & filter | Targeted processing |
| Best For | Unknown content | Known IDs |

---

## Tips

💡 **Tip 1:** Export IDs from Tab 1, use later as direct input

💡 **Tip 2:** Use "Direct Content IDs" for error corrections

💡 **Tip 3:** Copy IDs from database queries directly

💡 **Tip 4:** Test with 2-3 IDs first before full list

💡 **Tip 5:** The app validates and shows how many IDs were found

---

## Error Handling

### If Some IDs Not Found
```
⚠️ Found 8 out of 10 content IDs!
⚠️ 2 content IDs were not found or are not active
```

The app:
- ✅ Processes found IDs
- ⚠️ Warns about missing IDs
- 📝 Shows exactly how many were found

### If No IDs Found
```
❌ No valid content IDs found in input
```

Check:
- IDs exist in database
- IDs have status='active'
- Correct format (not extra characters)

---

## Quick Reference

**Switch between methods anytime!**

Need to query by standard?
→ Select "By External ID"

Already have specific IDs?
→ Select "Direct Content IDs"

Both work with all features:
- ✅ Filtering (Tab 2)
- ✅ Batch creation (Tab 2)
- ✅ Execution (Tab 3)
- ✅ Results tracking (Tab 4)

---

**See [DIRECT_CONTENT_IDS_FEATURE.md](DIRECT_CONTENT_IDS_FEATURE.md) for complete documentation!**

