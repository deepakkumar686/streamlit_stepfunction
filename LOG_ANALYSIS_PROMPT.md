# Log Analysis Prompt

> **Purpose**: Analyze CloudWatch logs for any standard to identify validation failures and recommend fixes.

---

## How to Use

### Step 1: Provide Your Inputs

Copy this template and fill in your details:

```
STANDARD ID: [e.g., TEKS.MATH.CONTENT.4.4.A+1]
TIME WINDOW: [e.g., 1 hour, 2 hours, 24 hours]
DATAMODEL FILE: [e.g., data/Data Model/4th Grade/Multi_Step_Word_Problems_with_Money.txt]
```

### Step 2: Run the Analysis

Say: "Analyze the logs for this standard using the Log Analysis Prompt"

---

## THE PROMPT

---

# LOG ANALYSIS FOR MATH QUESTION GENERATION

## INPUTS
- **Standard ID**: {{STANDARD_ID}}
- **Time Window**: {{TIME_WINDOW}}
- **DataModel File**: {{DATAMODEL_FILE}}

## TASK

Perform a complete log analysis following these steps:

### Step 1: Pull CloudWatch Logs

Run the log puller script:
```bash
python pull_cloudwatch_logs.py --standard "{{STANDARD_ID}}" --hours {{TIME_WINDOW_HOURS}} --limit 500
```

### Step 2: Analyze Failures

Run the failure analysis script:
```bash
python analyze_log_failures.py
```

### Step 3: Read the DataModel

Read the DataModel file to understand the current configuration:
- Assessment Boundary
- Difficulty Matrix
- Common Misconceptions
- Learning Objectives
- Question Requirements

### Step 4: Generate Analysis Report

Create a report in this format:

---

## LOG ANALYSIS REPORT

**Standard**: {{STANDARD_ID}}
**Time Window**: Last {{TIME_WINDOW}}
**Analysis Date**: [Current Date/Time]

### Summary Statistics

| Metric | Count |
|--------|-------|
| Total Logs | X |
| Total Failures | X |
| Failure Rate | X% |

### Top 3 Issues

#### Issue #1: [Validator Name]
**Failure Count**: X  
**Failure Message**: 
> [Exact failure message from logs]

**Root Cause Analysis**:
[Explain why this is happening based on DataModel and prompt understanding]

**Recommended Fix**:
- [ ] **Option A (Preferred)**: Fix in [Prompt/Validator Name]
  - Change: [Specific change needed]
  - Effort: Low/Medium/High
  
- [ ] **Option B**: Fix in DataModel
  - Change: [Specific change to DataModel]
  - Section: [Which section to modify]

---

#### Issue #2: [Validator Name]
[Same format as Issue #1]

---

#### Issue #3: [Validator Name]
[Same format as Issue #1]

---

### Action Plan

| Priority | Action | Where to Fix | Effort |
|----------|--------|--------------|--------|
| 1 | [Action] | [Prompt/Validator/DataModel] | [Low/Med/High] |
| 2 | [Action] | [Prompt/Validator/DataModel] | [Low/Med/High] |
| 3 | [Action] | [Prompt/Validator/DataModel] | [Low/Med/High] |

### Next Steps

1. [ ] Implement fix for Issue #1
2. [ ] Run pipeline again
3. [ ] Pull logs after [X] hours
4. [ ] Re-analyze to verify fix

---

## ANALYSIS PRINCIPLES

### Fix Priority Order
1. **Validator Changes** - If the rule is too strict or missing an exception
2. **Generator Prompt Changes** - If the generator needs clearer instructions
3. **DataModel Changes** - Last resort, only if specific to this standard

### Failure Categories

| Category | Validators | Typical Fix Location |
|----------|------------|---------------------|
| Correctness | MCQ_Correctness_Validator, MCQ_Simple_Correctness_Validator | DataModel (Assessment Boundary) or Validator |
| Alignment | MCQ_Alignment_Validator, MCQ_Simple_Alignment_Validator | DataModel (Learning Objectives) |
| Explanation Quality | MCQExplanationQualityArticleValidator | DataModel (Misconceptions) or Generator Prompt |
| Language/Style | Math_Language_Style_Linter | Generator Prompt or Assessment Boundary |
| Duplicates | similarity_validator, DuplicatesValidator | DataModel (Question Requirements - add variety) |
| Distractor Quality | MCQ_Distractor_Plausibility_Validator | DataModel (Misconceptions) |

### Quick Reference: Validator → Likely DataModel Section

| Validator | Check DataModel Section |
|-----------|------------------------|
| MCQ_Correctness_Validator | Assessment Boundary, Example Questions |
| MCQ_Alignment_Validator | Learning Objectives (Task), Difficulty Matrix |
| MCQExplanationQualityArticleValidator | Common Misconceptions |
| Math_Language_Style_Linter | Assessment Boundary, Question Requirements |
| similarity_validator | Question Requirements (add context variety) |
| MCQ_Distractor_Plausibility_Validator | Common Misconceptions, Distractor guidance |

---

## SAMPLE OUTPUT

Here's an example of what the analysis should look like:

---

## LOG ANALYSIS REPORT

**Standard**: TEKS.MATH.CONTENT.4.4.A+1  
**Time Window**: Last 1 hour  
**Analysis Date**: 2026-01-12 17:00:00

### Summary Statistics

| Metric | Count |
|--------|-------|
| Total Logs | 500 |
| Total Failures | 19 |
| Failure Rate | 3.8% |

### Top 3 Issues

#### Issue #1: similarity_validator
**Failure Count**: 4  
**Failure Message**: 
> "Word problem duplicates the gift-card purchase scenario"

**Root Cause Analysis**:
Questions are using the same context (gift cards, book fairs) repeatedly. The generator is not varying scenarios enough.

**Recommended Fix**:
- [X] **Option A (Preferred)**: Fix in DataModel
  - Change: Add CONTEXT VARIETY list to Question Requirements
  - Section: LO-3 Question Requirements
  - Example: "Use varied contexts: book fair, craft store, farmers market, bake sale..."

---

#### Issue #2: MCQ_Correctness_Validator
**Failure Count**: 2  
**Failure Message**: 
> "Stem uses number words ('two', 'one') instead of digits"

**Root Cause Analysis**:
Generator was producing "two $10 bills" but validator required digit form.

**Recommended Fix**:
- [X] **Option A (Preferred)**: Fix in Validator ✅ DONE
  - Change: Added exception for money denominations
  - Status: Deployed to Langfuse

---

### Action Plan

| Priority | Action | Where to Fix | Effort |
|----------|--------|--------------|--------|
| 1 | Add context variety | DataModel | Low |
| 2 | Monitor for number format | Validator (done) | Done |

---

## END OF PROMPT
