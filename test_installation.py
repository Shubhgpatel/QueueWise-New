#!/usr/bin/env python3
"""
QueueWise Pro Installation Test Script
This script tests if all required packages are installed correctly.
"""

import sys
import importlib

def test_import(module_name, package_name=None):
    """Test if a module can be imported"""
    try:
        importlib.import_module(module_name)
        print(f"✅ {package_name or module_name} - OK")
        return True
    except ImportError as e:
        print(f"❌ {package_name or module_name} - FAILED: {e}")
        return False

def main():
    """Run installation tests"""
    print("🧪 Testing QueueWise Pro Installation...")
    print("=" * 50)
    
    # Required packages
    packages = [
        ("streamlit", "Streamlit"),
        ("requests", "Requests"),
        ("dotenv", "Python-dotenv"),
        ("pandas", "Pandas"),
        ("sklearn", "Scikit-learn"),
        ("plotly", "Plotly"),
        ("fastapi", "FastAPI"),
        ("uvicorn", "Uvicorn"),
        ("jose", "Python-JOSE"),
        ("passlib", "Passlib"),
        ("multipart", "Python-multipart"),
        ("google.auth", "Google Auth"),
        ("google_auth_oauthlib", "Google Auth OAuthlib"),
        ("google_auth_httplib2", "Google Auth HTTPLib2")
    ]
    
    passed = 0
    total = len(packages)
    
    for module, name in packages:
        if test_import(module, name):
            passed += 1
    
    print("=" * 50)
    print(f"📊 Test Results: {passed}/{total} packages installed correctly")
    
    if passed == total:
        print("🎉 All packages installed successfully!")
        print("🚀 You can now run QueueWise Pro using:")
        print("   ./start.sh (Linux/Mac)")
        print("   start.bat (Windows)")
        return 0
    else:
        print("⚠️  Some packages are missing. Please install them using:")
        print("   pip install -r requirements.txt")
        return 1

if __name__ == "__main__":
    sys.exit(main())
