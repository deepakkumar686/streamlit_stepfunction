#!/usr/bin/env python3
"""
Test Database Connection
Tests connection to MySQL database before running Streamlit app
"""

import sys

try:
    import mysql.connector
except ImportError:
    print("❌ mysql-connector-python not installed")
    print("Run: pip install -r requirements_streamlit.txt")
    sys.exit(1)

from db_config import get_db_config  # single source of truth


def test_connection():
    """Test database connection"""
    print("=" * 60)
    print("Testing Database Connection")
    print("=" * 60)
    
    db_config = get_db_config()
    
    print(f"\n📊 Connection Details:")
    print(f"  Host: {db_config['host']}")
    print(f"  User: {db_config['user']}")
    print(f"  Database: {db_config['database']}")
    print(f"  Password: {'*' * len(db_config['password'])}")
    
    print(f"\n🔄 Attempting connection...")
    
    try:
        connection = mysql.connector.connect(**db_config)
        print("✅ Connection successful!")
        
        # Test a simple query
        cursor = connection.cursor()
        cursor.execute("SELECT VERSION()")
        version = cursor.fetchone()
        
        print(f"\n📋 Database Info:")
        print(f"  MySQL Version: {version[0]}")
        
        # Test standards table
        cursor.execute("SELECT COUNT(*) FROM standards")
        count = cursor.fetchone()
        print(f"  Standards count: {count[0]:,}")
        
        # Test content table
        cursor.execute("SELECT COUNT(*) FROM content_gen_generated_content WHERE status='active'")
        count = cursor.fetchone()
        print(f"  Active content count: {count[0]:,}")
        
        cursor.close()
        connection.close()
        
        print("\n" + "=" * 60)
        print("✅ All tests passed! Database is ready to use.")
        print("=" * 60)
        print("\n🚀 You can now run: streamlit run streamlit_batch_processor.py")
        
        return True
        
    except mysql.connector.Error as err:
        print(f"\n❌ Connection failed!")
        print(f"\nError Code: {err.errno}")
        print(f"Error Message: {err.msg}")
        
        print("\n💡 Troubleshooting:")
        print("  1. Check your credentials in .streamlit/secrets.toml or environment variables")
        print("  2. Verify network access to the database host")
        print("  3. Ensure the database user has appropriate permissions")
        print("  4. Check if the database service is running")
        
        if err.errno == 2003:
            print("\n  → Error 2003: Cannot connect to MySQL server")
            print("     - Check if host address is correct")
            print("     - Verify firewall settings")
            print("     - Ensure MySQL server is running")
        elif err.errno == 1045:
            print("\n  → Error 1045: Access denied")
            print("     - Check username and password")
            print("     - Verify user has permission to access the database")
        
        return False
    
    except Exception as e:
        print(f"\n❌ Unexpected error: {e}")
        return False


def main():
    """Main function"""
    success = test_connection()
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()

