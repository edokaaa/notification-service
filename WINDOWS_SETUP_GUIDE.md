# Windows Setup Guide

## Issue: asyncpg Compilation on Windows

The `asyncpg` library requires C++ compilation on Windows, which needs Microsoft Visual C++ 14.0 or greater.

## Solution Options

### Option 1: Install Microsoft C++ Build Tools (Best for Native Development)

1. **Download Build Tools**:
   - Go to: https://visualstudio.microsoft.com/visual-cpp-build-tools/
   - Click "Download Build Tools"

2. **Install Build Tools**:
   - Run the installer
   - Select "Desktop development with C++"
   - Make sure these are checked:
     - MSVC v143 - VS 2022 C++ x64/x86 build tools
     - Windows 10/11 SDK
   - Click Install (this will take 5-10 minutes)

3. **Restart Your Terminal**

4. **Install asyncpg**:
   ```cmd
   .\venv\Scripts\pip.exe install asyncpg
   ```

5. **Update .env**:
   ```bash
   DATABASE_URL=postgresql+asyncpg://postgres:%40LetDBossin1@db.hmjllsiiqvsibsluvtgy.supabase.co:5432/postgres
   ```

6. **Test Connection**:
   ```cmd
   .\venv\Scripts\python.exe test_supabase_connection.py
   ```

### Option 2: Use Docker (Easiest - No Compilation Needed)

Docker avoids all Windows compilation issues by running in a Linux container.

1. **Make sure Docker Desktop is installed and running**

2. **Start services with Docker Compose**:
   ```cmd
   docker-compose up -d
   ```

3. **View logs**:
   ```cmd
   docker-compose logs -f api
   ```

4. **Access the API**:
   - Swagger UI: http://localhost:8000/docs
   - Health: http://localhost:8000/health

5. **Run tests inside container**:
   ```cmd
   docker-compose exec api python test_supabase_connection.py
   ```

### Option 3: Use WSL2 (Windows Subsystem for Linux)

Run the entire application in WSL2 for a native Linux experience on Windows.

1. **Install WSL2** (if not already installed):
   ```powershell
   wsl --install
   ```

2. **Open WSL2 terminal** (Ubuntu)

3. **Clone the repo in WSL2**:
   ```bash
   cd ~
   git clone <your-repo-url>
   cd rmc-notifications
   ```

4. **Follow Linux setup**:
   ```bash
   python3.11 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   ```

5. **asyncpg will install without issues in Linux**

## Current Workaround (Temporary)

We've temporarily configured the app to use synchronous PostgreSQL driver:

```bash
# In .env
DATABASE_URL=postgresql://postgres:%40LetDBossin1@db.hmjllsiiqvsibsluvtgy.supabase.co:5432/postgres
```

This works but doesn't support async operations, which limits performance.

## Recommended Approach

**For Development**: Use **Docker** (Option 2) - it's the easiest and most reliable.

**For Production**: The application will run on Linux servers where asyncpg compiles without issues.

## Quick Start with Docker

```cmd
# Start all services
docker-compose up -d

# Check if services are running
docker-compose ps

# View API logs
docker-compose logs -f api

# Generate JWT token
docker-compose exec api python generate_test_jwt.py

# Test the API
curl http://localhost:8000/health

# Open Swagger UI in browser
start http://localhost:8000/docs

# Stop services
docker-compose down
```

## Testing with Docker

Once Docker is running:

1. **Access Swagger UI**: http://localhost:8000/docs
2. **Generate JWT**: 
   ```cmd
   docker-compose exec api python generate_test_jwt.py
   ```
3. **Authorize in Swagger**: Click "Authorize" and paste the JWT token
4. **Test endpoints**: Try the `/health` and `/notify` endpoints

## Troubleshooting

### Docker Issues

**"Docker daemon is not running"**:
- Start Docker Desktop
- Wait for it to fully start (whale icon in system tray)

**"Port 8000 already in use"**:
```cmd
# Find process using port 8000
netstat -ano | findstr :8000

# Kill the process (replace PID with actual process ID)
taskkill /PID <PID> /F
```

### Build Tools Issues

**"Microsoft Visual C++ 14.0 or greater is required"**:
- Install Build Tools (Option 1 above)
- Make sure to select "Desktop development with C++"
- Restart terminal after installation

**"error: command 'cl.exe' failed"**:
- Build Tools not properly installed
- Try repairing the installation
- Make sure you selected the C++ components

## Summary

| Method | Pros | Cons | Best For |
|--------|------|------|----------|
| **Docker** | ✅ No compilation<br>✅ Consistent environment<br>✅ Easy setup | ❌ Requires Docker Desktop<br>❌ Uses more resources | Development & Testing |
| **Build Tools** | ✅ Native Windows<br>✅ Full async support<br>✅ Better performance | ❌ Large download<br>❌ Complex setup | Production-like dev |
| **WSL2** | ✅ True Linux environment<br>✅ No compilation issues<br>✅ Fast | ❌ Requires WSL2 setup<br>❌ Separate filesystem | Linux-first developers |
| **Sync Driver** | ✅ Works immediately<br>✅ No dependencies | ❌ No async support<br>❌ Lower performance | Quick testing only |

## Next Steps

Choose your preferred method and follow the instructions above. I recommend **Docker** for the smoothest experience on Windows.
