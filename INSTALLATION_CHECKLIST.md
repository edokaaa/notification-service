# Installation Checklist - Option B (C++ Build Tools)

## ✅ Checklist

### Step 1: Download Build Tools
- [ ] Go to: https://visualstudio.microsoft.com/visual-cpp-build-tools/
- [ ] Click "Download Build Tools"
- [ ] Save `vs_BuildTools.exe` to your Downloads folder

### Step 2: Install Build Tools
- [ ] Run `vs_BuildTools.exe`
- [ ] Select "Desktop development with C++"
- [ ] Verify these are checked:
  - [ ] MSVC v143 - VS 2022 C++ x64/x86 build tools
  - [ ] Windows 10/11 SDK
  - [ ] C++ CMake tools for Windows
- [ ] Click "Install"
- [ ] Wait for installation (5-10 minutes, ~6-7 GB download)
- [ ] Installation complete message appears

### Step 3: Restart Terminal
- [ ] Close ALL terminal windows
- [ ] Open a NEW PowerShell or CMD window
- [ ] Navigate to project: `cd C:\Users\babso\OneDrive\Documents\VIBES\rmc-notifications`

### Step 4: Install asyncpg
- [ ] Run: `.\venv\Scripts\pip.exe install asyncpg`
- [ ] Wait for compilation (1-2 minutes)
- [ ] See "Successfully installed asyncpg-X.X.X" message
- [ ] No errors about "Microsoft Visual C++ 14.0"

### Step 5: Verify Installation
- [ ] Run: `.\venv\Scripts\pip.exe list | findstr asyncpg`
- [ ] Should see: `asyncpg    X.X.X`

### Step 6: Test Database Connection
- [ ] Run: `.\venv\Scripts\python.exe test_supabase_connection.py`
- [ ] Should see:
  ```
  ✅ Database connection: HEALTHY
  ✅ Found 3 tables
  ✅ Found 6 templates
  ✅ ALL TESTS PASSED
  ```

### Step 7: Start the API Server
- [ ] Run: `.\venv\Scripts\python.exe -m uvicorn app.main:app --reload`
- [ ] Wait for: "Application startup complete"
- [ ] No errors in output

### Step 8: Test the API
- [ ] Open browser: http://localhost:8000/health
- [ ] Should see: `{"status": "healthy", ...}`
- [ ] Open browser: http://localhost:8000/docs
- [ ] Swagger UI loads successfully

### Step 9: Generate JWT Token
- [ ] Open NEW terminal (keep API running)
- [ ] Navigate to project folder
- [ ] Run: `.\venv\Scripts\python.exe generate_test_jwt.py`
- [ ] Copy the JWT token

### Step 10: Test in Swagger UI
- [ ] Go to: http://localhost:8000/docs
- [ ] Click "Authorize" button (🔒)
- [ ] Enter: `Bearer YOUR_JWT_TOKEN`
- [ ] Click "Authorize" → "Close"
- [ ] Test `GET /health` endpoint - should return 200
- [ ] Test `POST /notify` endpoint with sample data
- [ ] Should receive notification_id in response

## 🎉 Success Criteria

You've successfully completed the installation when:

1. ✅ asyncpg installs without errors
2. ✅ Database connection test passes
3. ✅ API server starts without errors
4. ✅ Health endpoint returns "healthy"
5. ✅ Swagger UI loads and works
6. ✅ Can send test notifications

## 🐛 Troubleshooting

### Issue: "Microsoft Visual C++ 14.0 or greater is required"

**Solution:**
- Build Tools not installed correctly
- Make sure you selected "Desktop development with C++"
- Try repairing the installation from Visual Studio Installer
- Restart your computer and try again

### Issue: "error: command 'cl.exe' failed"

**Solution:**
- Close ALL terminals and open a new one
- The PATH environment variable needs to be refreshed
- If still failing, restart your computer

### Issue: asyncpg installs but connection test fails

**Solution:**
- Check .env file has correct DATABASE_URL
- Verify Supabase project is active
- Check password is correct: `@LetDBossin1` (URL-encoded as `%40LetDBossin1`)
- Try: `.\venv\Scripts\python.exe test_direct_connection.py`

### Issue: "Port 8000 already in use"

**Solution:**
```cmd
# Find what's using port 8000
netstat -ano | findstr :8000

# Kill the process (replace PID with actual number)
taskkill /PID <PID> /F
```

### Issue: Import errors when starting API

**Solution:**
```cmd
# Reinstall all dependencies
.\venv\Scripts\pip.exe install -r requirements.txt
```

## 📞 Need Help?

If you encounter issues:

1. Check the error message carefully
2. Review the WINDOWS_SETUP_GUIDE.md
3. Try the troubleshooting steps above
4. Check if Docker is a better option for you (QUICK_START_DOCKER.md)

## ⏱️ Estimated Time

- Download Build Tools: 2-5 minutes
- Install Build Tools: 10-15 minutes
- Install asyncpg: 2-3 minutes
- Test and verify: 5 minutes

**Total: ~20-30 minutes**

## 🚀 After Installation

Once everything is working:

1. Read: LIVE_TESTING_GUIDE.md for testing workflows
2. Read: API_DOCUMENTATION.md for API details
3. Read: POSTMAN_SWAGGER_GUIDE.md for Postman setup
4. Check: Supabase dashboard to see your data

## Next Steps

Start with Step 1 above and work through the checklist. Come back here if you encounter any issues!

Good luck! 🎉
