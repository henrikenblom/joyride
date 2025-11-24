Import("env")
import subprocess
import sys
import os
import re

print("=" * 50)
print("Running BMP to header conversion...")
print("=" * 50)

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

print("=" * 50)


def patch_pca9555_library():
    print("=" * 50)
    print("Patching PCA9555 library...")
    print("=" * 50)

    libdeps_dir = os.path.join(project_dir, ".pio", "libdeps", env.get("PIOENV"))
    pca9555_dir = os.path.join(libdeps_dir, "PCA9555")

    if not os.path.exists(pca9555_dir):
        print("PCA9555 library not found, skipping patch")
        print("=" * 50)
        return

    cpp_file = os.path.join(pca9555_dir, "clsPCA9555.cpp")

    if not os.path.exists(cpp_file):
        print(f"clsPCA9555.cpp not found at {cpp_file}")
        print("=" * 50)
        return

    with open(cpp_file, 'r') as f:
        content = f.read()

    original_content = content
    content = re.sub(r'\s*Wire\.begin\(\);\s*', '', content)

    if content != original_content:
        with open(cpp_file, 'w') as f:
            f.write(content)
        print("✓ Successfully removed Wire.begin() from PCA9555 library")
    else:
        print("No Wire.begin() calls found in PCA9555 library")

    print("=" * 50)


patch_pca9555_library()
