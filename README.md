# Streamlit Content Batch Processor

A powerful web application for querying MySQL database content, creating batches, and executing AWS Step Functions workflows.

![Python](https://img.shields.io/badge/python-3.8+-blue.svg)
![Streamlit](https://img.shields.io/badge/streamlit-1.28+-red.svg)
![License](https://img.shields.io/badge/license-Internal-green.svg)

## 🚀 Quick Start

```bash
# 1. Install dependencies
pip install -r requirements_streamlit.txt

# 2. Configure credentials (copy and edit template)
mkdir .streamlit
copy .streamlit\secrets.toml.template .streamlit\secrets.toml

# 3. Test database connection
python test_db_connection.py

# 4. Run the application
streamlit run streamlit_batch_processor.py
```

**That's it!** The app opens at `http://localhost:8501`

## ✨ Features

- 🔍 **Query MySQL Database** - Search by external_id, standard name, OR direct content IDs
- 📊 **Visual Data Exploration** - Summary statistics and detailed tables  
- 🎯 **Smart Filtering** - Filter by content type and difficulty
- 📦 **Batch Creation** - Create batches with configurable size
- ⚡ **AWS Integration** - Execute Step Functions workflows
- 📈 **Results Tracking** - Monitor execution status and results
- 💾 **Export Options** - Download data and results as CSV
- 🎨 **Modern UI** - Clean, intuitive interface
- 🆕 **Direct Content IDs** - Process specific content IDs without querying by standard

## 📖 Documentation

**👉 New users: Start with [QUICKSTART.md](QUICKSTART.md)** (5-minute setup)

### Complete Documentation

| Document | Description |
|----------|-------------|
| **[INDEX.md](INDEX.md)** | 📚 Complete documentation index - find any document |
| **[QUICKSTART.md](QUICKSTART.md)** | ⭐ 5-minute quick start guide |
| **[README_STREAMLIT.md](README_STREAMLIT.md)** | 📘 Complete documentation and reference |
| **[SUMMARY.md](SUMMARY.md)** | 📄 Project summary and overview |
| **[ARCHITECTURE.md](ARCHITECTURE.md)** | 🏗️ Technical architecture and data flow |
| **[VISUAL_GUIDE.md](VISUAL_GUIDE.md)** | 🎨 UI walkthrough with diagrams |
| **[TROUBLESHOOTING.md](TROUBLESHOOTING.md)** | 🔧 Common issues and solutions |

**Not sure where to start? → [INDEX.md](INDEX.md) has a guide for every user type!**

## 🎯 What Does It Do?

```
1. Query Database (Two Methods!)
   ↓
   Method A: Enter External ID → Query MySQL → View Results & Statistics
   Method B: Enter Content IDs → Load Directly → Ready to Process
   
2. Create Batches
   ↓
   Filter Data → Select Content IDs → Configure Batch Size
   
3. Execute
   ↓
   Set Generator Name → Configure Settings → Execute AWS Step Functions
   
4. Monitor
   ↓
   View Status → Refresh Results → Download CSV Reports
```

## 🛠️ Tech Stack

- **Frontend**: Streamlit (Python web framework)
- **Database**: MySQL
- **Cloud**: AWS Step Functions (boto3)
- **Data**: Pandas

## 📋 Prerequisites

- Python 3.8 or higher
- MySQL database access
- AWS credentials (for Step Functions)
- Network access to database and AWS

## 🔐 Configuration

### Database Credentials

Create `.streamlit/secrets.toml`:

```toml
# Copy from .streamlit/secrets.toml.template and fill in YOUR credentials
[db]
host = "<your-db-host>"
port = 3306
user = "<your-username>"
password = "<your-password>"
name = "alphacoachbot"
```

### AWS Credentials

Either:
- Run `aws configure` (recommended)
- Set environment variables
- Use IAM role (for EC2/ECS)

See [QUICKSTART.md](QUICKSTART.md) for detailed setup instructions.

## 💡 Example Usage

### Regenerate Worked Examples

1. **Query**: Enter external_id like `CCSS.MATH.CONTENT.6.NS.C.6.C+2`
2. **Filter**: Select "MCQ" content type, "easy" difficulty
3. **Configure**: 
   - Generator Name: `Math - WorkedExamples - Generator`
   - Update Type: `fields_regeneration`
   - Target Fields: `worked_example`
   - Batch Size: `5`
   - Dry Run: ✅ (for testing)
4. **Execute**: Click "Execute All Batches"
5. **Monitor**: Check results in Tab 4

See [sample_configurations.json](sample_configurations.json) for more examples.

## 🔧 Testing

### Test Database Connection

```bash
python test_db_connection.py
```

This verifies:
- Database connectivity
- Credentials are correct
- Required tables exist
- Data is accessible

### Test AWS Connection

```bash
aws sts get-caller-identity
```

Should return your AWS account information.

## 🆘 Troubleshooting

**Having issues?** → Check [TROUBLESHOOTING.md](TROUBLESHOOTING.md)

Quick fixes:
- ✅ Restart the app
- ✅ Clear browser cache
- ✅ Check credentials in `.streamlit/secrets.toml`
- ✅ Run `python test_db_connection.py`
- ✅ Enable dry run mode for testing

## 📊 SQL Queries

The app uses three main queries from [SQL Queries.txt](SQL%20Queries.txt):

- **Query 1**: Main content listing with metadata
- **Query 2**: Summary statistics by difficulty
- **Query 3**: Detailed content for selected IDs

All queries are integrated seamlessly into the app.

## 🎨 Screenshots

### Main Interface
```
┌────────────────────────────────────────────┐
│  🚀 Content Batch Processor                │
│  ┌──────────┬─────────────────────────────┐│
│  │ Sidebar  │  📊 Data Query              ││
│  │  Config  │  📋 Batch Creation          ││
│  │          │  🚀 Execution               ││
│  │          │  📈 Results                 ││
│  └──────────┴─────────────────────────────┘│
└────────────────────────────────────────────┘
```

See [VISUAL_GUIDE.md](VISUAL_GUIDE.md) for detailed UI walkthrough.

## 📁 Project Structure

```
Lambda_Batch/
├── streamlit_batch_processor.py      # Main application ⭐
├── requirements_streamlit.txt        # Dependencies
├── test_db_connection.py            # Connection tester
├── run_streamlit.bat                # Windows launcher
├── run_streamlit.sh                 # Unix launcher
├── .streamlit/
│   └── secrets.toml.template        # Credentials template
├── Documentation/                    # All documentation files
│   ├── INDEX.md                     # Documentation index
│   ├── QUICKSTART.md               # Quick start guide
│   ├── README_STREAMLIT.md         # Main documentation
│   ├── SUMMARY.md                  # Project summary
│   ├── ARCHITECTURE.md             # Technical details
│   ├── VISUAL_GUIDE.md             # UI guide
│   └── TROUBLESHOOTING.md          # Problem solving
└── sample_configurations.json       # Example configs
```

## 🔒 Security

- ✅ Credentials stored in `.streamlit/secrets.toml` (gitignored)
- ✅ Parameterized SQL queries (no injection risk)
- ✅ AWS IAM for access control
- ✅ Dry run mode for safe testing
- ✅ Read-only database queries in app

See [README_STREAMLIT.md](README_STREAMLIT.md) for security best practices.

## 🚀 Running in Production

For production deployment:

1. Use environment variables (not secrets.toml)
2. Use IAM roles for AWS access
3. Enable HTTPS
4. Set up proper firewall rules
5. Use connection pooling for database
6. Monitor with CloudWatch
7. Set up logging and alerting

See [README_STREAMLIT.md](README_STREAMLIT.md) → Security Notes for details.

## 📈 Performance

- Handles 1000+ content IDs efficiently
- Batch processing prevents timeouts
- Configurable concurrency
- Database connection pooling
- Optimized SQL queries with indexes

Tips for better performance:
- Use filters to reduce dataset size
- Start with smaller batch sizes (5-10)
- Process during off-peak hours
- Monitor AWS costs and usage

## 🤝 Contributing

This is an internal project. For improvements:

1. Test changes thoroughly
2. Update relevant documentation
3. Add to TROUBLESHOOTING.md if new issues found
4. Update version in README_STREAMLIT.md

## 📝 License

Internal use only - Proprietary

## 🙏 Acknowledgments

Built using:
- [Streamlit](https://streamlit.io/) - Amazing Python web framework
- [Pandas](https://pandas.pydata.org/) - Data manipulation
- [Boto3](https://boto3.amazonaws.com/) - AWS SDK
- [MySQL Connector](https://dev.mysql.com/doc/connector-python/) - Database connectivity

## 📞 Support

**Need help?**

1. 📖 Check [TROUBLESHOOTING.md](TROUBLESHOOTING.md)
2. 📚 Review [INDEX.md](INDEX.md) for all documentation
3. 🔍 Search error message in documentation
4. 💬 Contact your team with error details

**Reporting Issues:**

Include:
- Error message (full text)
- Steps to reproduce
- Configuration used
- Environment (Python version, OS)
- Screenshots (if UI issue)

---

## 🎉 Quick Links

- **[Start Here: QUICKSTART.md](QUICKSTART.md)** ⭐
- **[All Documentation: INDEX.md](INDEX.md)** 📚
- **[Need Help: TROUBLESHOOTING.md](TROUBLESHOOTING.md)** 🆘
- **[See Examples: sample_configurations.json](sample_configurations.json)** 💡

---

**Ready to go?** Run `streamlit run streamlit_batch_processor.py` and visit `http://localhost:8501` 🚀

---

*Last Updated: December 6, 2024*
