# Visual Guide - Streamlit Content Batch Processor

## Application Layout

### Main Interface
```
┌──────────────────────────────────────────────────────────────────────┐
│  🚀 Content Batch Processor                                    [×]   │
├──────────────────────────────────────────────────────────────────────┤
│                                                                      │
│  ┌────────────────┐  Query MySQL database, create batches, and run │
│  │  ⚙️ Config     │  AWS Step Functions                            │
│  │                │                                                  │
│  │  📊 Database   │  ┌─────┬─────┬─────┬─────┐                    │
│  │  Query         │  │ Tab1│Tab2 │Tab3 │Tab4 │                    │
│  │                │  └─────┴─────┴─────┴─────┘                    │
│  │  External ID   │                                                  │
│  │  [________]    │  ┌──────────────────────────────────────────┐  │
│  │                │  │                                          │  │
│  │  [Query DB]    │  │         MAIN CONTENT AREA               │  │
│  │                │  │                                          │  │
│  ├────────────────┤  │                                          │  │
│  │  🔧 Step Fn    │  │                                          │  │
│  │  Config        │  │                                          │  │
│  │                │  │                                          │  │
│  │  Generator     │  │                                          │  │
│  │  [________]    │  │                                          │  │
│  │                │  │                                          │  │
│  │  Type [▼]     │  │                                          │  │
│  │  Batch [5]     │  │                                          │  │
│  │  □ Dry Run     │  │                                          │  │
│  └────────────────┘  └──────────────────────────────────────────┘  │
└──────────────────────────────────────────────────────────────────────┘
```

## Tab 1: Data Query

### Before Query
```
┌──────────────────────────────────────────────────────────────┐
│  📊 Data Query                                              │
├──────────────────────────────────────────────────────────────┤
│                                                              │
│  ℹ️ Enter an External ID in the sidebar and click          │
│     'Query Database' to get started                         │
│                                                              │
└──────────────────────────────────────────────────────────────┘
```

### After Query
```
┌──────────────────────────────────────────────────────────────┐
│  📊 Summary by Content Type & Difficulty                    │
├──────────────────────────────────────────────────────────────┤
│  standard_id │ standards_external_id │ content_type │ Easy │
│  ────────────┼──────────────────────┼──────────────┼──────┤
│  12345       │ CCSS.MATH.CONT...    │ MCQ          │  25  │
│  12345       │ CCSS.MATH.CONT...    │ Multi Select │  15  │
└──────────────────────────────────────────────────────────────┘

┌──────────────────────────────────────────────────────────────┐
│  📋 Detailed Records                            ✅ 50 records│
├──────────────────────────────────────────────────────────────┤
│  generated_content_id │ content_type_name │ difficulty │    │
│  ─────────────────────┼───────────────────┼────────────┼────┤
│  abc-123-def          │ MCQ               │ easy       │    │
│  ghi-456-jkl          │ MCQ               │ medium     │    │
│  mno-789-pqr          │ Multi Select      │ hard       │    │
│  ...                  │ ...               │ ...        │    │
└──────────────────────────────────────────────────────────────┘

[📥 Download Data as CSV]
```

## Tab 2: Batch Creation

```
┌────────────────────────────────────┬─────────────────────────┐
│  Filter Content                    │  Selection              │
├────────────────────────────────────┼─────────────────────────┤
│                                    │                         │
│  Content Type: [All          ▼]   │  Select Method:         │
│  Difficulty:   [All          ▼]   │  ⦿ All Filtered        │
│                                    │  ○ First N             │
│  ℹ️ Filtered: 50 records          │  ○ Manual Selection    │
│                                    │                         │
│  ┌──────────────────────────────┐ │  ┌──────────────────┐  │
│  │ generated_content_id │ type  │ │  │ Selected Records │  │
│  ├──────────────────────┼───────┤ │  │                  │  │
│  │ abc-123-def          │ MCQ   │ │  │       50         │  │
│  │ ghi-456-jkl          │ MCQ   │ │  └──────────────────┘  │
│  │ ...                  │ ...   │ │                         │
│  └──────────────────────────────┘ │  [✅ Confirm Selection] │
│                                    │                         │
└────────────────────────────────────┴─────────────────────────┘
```

## Tab 3: Execution

### Configuration Preview
```
┌──────────────────────────────────────────────────────────────┐
│  Execute Batches                                            │
├──────────────────────────────────────────────────────────────┤
│                                                              │
│  ✅ Ready to process 50 content IDs                         │
│                                                              │
│  ℹ️ Will create 10 batches of up to 5 items each           │
│                                                              │
│  👀 Preview Batches                                   [▼]   │
│  ├─ Batch 1: 5 items                                        │
│  │   abc-123-def, ghi-456-jkl, mno-789-pqr, ...            │
│  ├─ Batch 2: 5 items                                        │
│  └─ ...                                                      │
│                                                              │
│  🔧 Execution Configuration                                 │
│  ┌────────────────────────────────────────────────────────┐ │
│  │ {                                                      │ │
│  │   "Generator Name": "Math - WorkedExamples - Gen",    │ │
│  │   "Content Type ID": "537c4e51-2603-...",            │ │
│  │   "Update Type": "fields_regeneration",               │ │
│  │   "Batch Size": 5,                                    │ │
│  │   "Dry Run": true,                                    │ │
│  │   "Target Fields": ["worked_example"],                │ │
│  │   "Total Batches": 10,                                │ │
│  │   "Total Items": 50                                   │ │
│  │ }                                                      │ │
│  └────────────────────────────────────────────────────────┘ │
│                                                              │
│  ──────────────────────────────────────────────────────────  │
│                                                              │
│               [🚀 Execute All Batches]                      │
│                                                              │
└──────────────────────────────────────────────────────────────┘
```

### During Execution
```
┌──────────────────────────────────────────────────────────────┐
│  Execute Batches                                            │
├──────────────────────────────────────────────────────────────┤
│                                                              │
│  📡 Using State Machine:                                    │
│  arn:aws:states:us-east-1:515451715086:stateMachine:...    │
│                                                              │
│  Processing batch 7/10...                                   │
│  ████████████████████░░░░░  70%                            │
│                                                              │
└──────────────────────────────────────────────────────────────┘
```

### After Execution
```
┌──────────────────────────────────────────────────────────────┐
│  Execute Batches                                            │
├──────────────────────────────────────────────────────────────┤
│                                                              │
│  ✅ All batches submitted!                                  │
│  ██████████████████████████  100%                          │
│                                                              │
│  ✅ Successfully submitted 10 batches!                      │
│                                                              │
└──────────────────────────────────────────────────────────────┘
```

## Tab 4: Results

### Results Overview
```
┌──────────────────────────────────────────────────────────────┐
│  📈 Execution Results                                       │
├──────────────────────────────────────────────────────────────┤
│                                                              │
│  📊 Showing results for 10 batches                          │
│                                                              │
│  ┌──────────────┬──────────────┬──────────────────────────┐ │
│  │ Total Batches│  Successful  │    Total Items           │ │
│  │     10       │     10 ▲10  │        50                │ │
│  └──────────────┴──────────────┴──────────────────────────┘ │
│                                                              │
│  ──────────────────────────────────────────────────────────  │
│                                                              │
│  [🔄 Refresh Status for All Executions]                     │
│                                                              │
│  📋 Detailed Execution Results                              │
│                                                              │
│  ▶ Batch 1 - Status: SUCCEEDED                       [▼]   │
│  ▶ Batch 2 - Status: RUNNING                         [▼]   │
│  ▼ Batch 3 - Status: SUCCEEDED                       [▲]   │
│    ├─ ✅ Execution submitted successfully                   │
│    ├─ Execution Name: streamlit_batch_20241206_143022_1    │
│    ├─ Execution ARN: arn:aws:states:us-east-1:...         │
│    ├─ Start Date: 2024-12-06T14:30:22.123Z                 │
│    ├─ Batch Size: 5                                        │
│    ├─ Current Status: SUCCEEDED                            │
│    └─ ▶ View Content IDs                             [▼]   │
│                                                              │
│  ──────────────────────────────────────────────────────────  │
│                                                              │
│  [📥 Download Results as CSV]                               │
│                                                              │
└──────────────────────────────────────────────────────────────┘
```

## Sidebar Configuration

```
┌────────────────────────────────────┐
│  ⚙️ Configuration                  │
├────────────────────────────────────┤
│                                    │
│  📊 Database Query                 │
│                                    │
│  External ID / Standard Name       │
│  ┌──────────────────────────────┐ │
│  │ CCSS.MATH.CONTENT.6.NS.C.6...│ │
│  └──────────────────────────────┘ │
│                                    │
│  [🔍 Query Database]               │
│                                    │
│  ──────────────────────────────    │
│                                    │
│  🔧 Step Functions Config          │
│                                    │
│  Generator Name                    │
│  ┌──────────────────────────────┐ │
│  │ Math - WorkedExamples - Gen  │ │
│  └──────────────────────────────┘ │
│                                    │
│  Content Type ID                   │
│  ┌──────────────────────────────┐ │
│  │ 537c4e51-2603-11f0-85fd-0... │ │
│  └──────────────────────────────┘ │
│                                    │
│  Update Type                       │
│  [fields_regeneration       ▼]    │
│                                    │
│  Batch Size                        │
│  [         5          ]            │
│                                    │
│  ☑ Dry Run                         │
│                                    │
│  Target Fields (comma-separated)   │
│  ┌──────────────────────────────┐ │
│  │ worked_example               │ │
│  └──────────────────────────────┘ │
│                                    │
│  ──────────────────────────────    │
│                                    │
│  ☁️ AWS Configuration              │
│                                    │
│  AWS Region                        │
│  [us-east-1              ]         │
│                                    │
│  State Machine Name                │
│  [coach-bot-production-...  ]      │
│                                    │
│  AWS Account ID                    │
│  [515451715086          ]          │
│                                    │
└────────────────────────────────────┘
```

## Status Indicators

### Success Messages
```
┌─────────────────────────────────────────────┐
│  ✅ Successfully connected to database     │
│  ✅ Found 50 records!                      │
│  ✅ Selected 25 content IDs                │
│  ✅ Successfully submitted 5 batches!      │
└─────────────────────────────────────────────┘
```

### Error Messages
```
┌─────────────────────────────────────────────┐
│  ❌ Connection failed!                     │
│  ❌ Query error: [error details]           │
│  ❌ Execution error: [error details]       │
└─────────────────────────────────────────────┘
```

### Info Messages
```
┌─────────────────────────────────────────────┐
│  ℹ️ Enter an External ID to get started    │
│  ℹ️ Filtered: 25 records                   │
│  ℹ️ Will create 5 batches                  │
└─────────────────────────────────────────────┘
```

### Warning Messages
```
┌─────────────────────────────────────────────┐
│  ⚠️ Please query data first in Tab 1       │
│  ⚠️ Please select content IDs in Tab 2     │
└─────────────────────────────────────────────┘
```

## Color Scheme

- **Success**: Green background (#d4edda), Green text (#155724)
- **Error**: Red background (#f8d7da), Red text (#721c24)
- **Info**: Blue background (#d1ecf1), Blue text (#0c5460)
- **Warning**: Yellow background (#fff3cd), Yellow text (#856404)
- **Primary**: Blue buttons for main actions
- **Secondary**: Gray buttons for secondary actions

## Typical User Flow (Visual)

```
Start
  │
  ├─> 1. ENTER EXTERNAL ID
  │   ┌───────────────────────────────────┐
  │   │ Sidebar:                          │
  │   │ External ID: [CCSS.MATH.CONT...] │
  │   │ [🔍 Query Database]              │
  │   └───────────────────────────────────┘
  │
  ├─> 2. VIEW DATA (Tab 1)
  │   ┌───────────────────────────────────┐
  │   │ ✅ Found 50 records!             │
  │   │ [Summary Table]                   │
  │   │ [Detailed Records Table]          │
  │   └───────────────────────────────────┘
  │
  ├─> 3. SELECT CONTENT (Tab 2)
  │   ┌───────────────────────────────────┐
  │   │ Content Type: [MCQ ▼]            │
  │   │ Difficulty: [easy ▼]             │
  │   │ ℹ️ Filtered: 25 records          │
  │   │ [✅ Confirm Selection]            │
  │   └───────────────────────────────────┘
  │
  ├─> 4. CONFIGURE (Sidebar)
  │   ┌───────────────────────────────────┐
  │   │ Generator Name: [Math - Worked...│
  │   │ Update Type: [fields_regen ▼]   │
  │   │ Batch Size: [5]                  │
  │   │ ☑ Dry Run                        │
  │   │ Target Fields: [worked_example]  │
  │   └───────────────────────────────────┘
  │
  ├─> 5. EXECUTE (Tab 3)
  │   ┌───────────────────────────────────┐
  │   │ ℹ️ Will create 5 batches         │
  │   │ [🚀 Execute All Batches]         │
  │   │ ████████░░  80%                  │
  │   └───────────────────────────────────┘
  │
  └─> 6. VIEW RESULTS (Tab 4)
      ┌───────────────────────────────────┐
      │ ✅ Successfully submitted!        │
      │ [🔄 Refresh Status]              │
      │ ▶ Batch 1 - Status: SUCCEEDED    │
      │ [📥 Download Results as CSV]     │
      └───────────────────────────────────┘
      │
     End
```

## Mobile/Responsive View

The app is responsive and works on different screen sizes:

```
Desktop (Wide):
┌─────────┬────────────────────────────────┐
│ Sidebar │     Main Content Area          │
│         │     (Full width tables)        │
└─────────┴────────────────────────────────┘

Tablet (Medium):
┌─────────┬──────────────────────────┐
│ Sidebar │   Main Content Area      │
│(narrow) │   (Adjusted tables)      │
└─────────┴──────────────────────────┘

Mobile (Narrow):
┌───────────────────────────────────┐
│ ☰ Sidebar (Collapsed)             │
├───────────────────────────────────┤
│                                   │
│   Main Content Area               │
│   (Stacked layout)                │
│                                   │
└───────────────────────────────────┘
```

## Tips for Best Experience

1. **Use Chrome or Firefox** for best compatibility
2. **Full screen mode** for better data visualization
3. **Collapse sidebar** (top-left arrow) for more table space
4. **Zoom in/out** (Ctrl +/-) to adjust text size
5. **Dark mode** available via Streamlit settings (⋮ menu)

