Import("env")
import subprocess
import sys
import os

print("="*50)
print("Running BMP to header conversion...")
print("="*50)

# Get project directory
project_dir = env.get("PROJECT_DIR")

result = subprocess.run(
    [
        sys.executable,
        os.path.join(project_dir, "tools", "bmp2h.py"),
        os.path.join(project_dir, "resources", "logo.bmp"),
        os.path.join(project_dir, "src", "logo.h"),
        "LOGO"
    ],
    capture_output=True,
    text=True,
    cwd=project_dir
)

if result.returncode == 0:
    print("✓ BMP conversion successful!")
    if result.stdout:
        print(result.stdout.strip())
else:
    print("✗ BMP conversion failed!")
    if result.stderr:
        print(result.stderr.strip())

print("="*50)
