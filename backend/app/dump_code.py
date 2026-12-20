import os

output_file = r"E:/SmartDMS\full_project_dump.md"
base_dirs = [r"E:/SmartDMS\backend\app", r"E:/SmartDMS\frontend\src"]
extensions = [".py", ".ts", ".tsx"]
ignore_dirs = {"node_modules", "__pycache__", ".venv", "dist", "build", ".git"}

print("Starting dump...")

with open(output_file, "w", encoding="utf-8") as out:
    out.write("# SmartDMS Full Project Dump\n\n")
    for base_dir in base_dirs:
        if not os.path.exists(base_dir):
            continue
        for root, dirs, files in os.walk(base_dir):
            # Ignore heavy folders
            dirs[:] = [d for d in dirs if d not in ignore_dirs]

            for file in files:
                if any(file.endswith(ext) for ext in extensions):
                    file_path = os.path.join(root, file)
                    try:
                        with open(file_path, "r", encoding="utf-8") as f:
                            content = f.read()
                        out.write(
                            f"---\n### FILE: {file_path}\n```text\n{content}\n```\n\n"
                        )
                    except Exception as e:
                        out.write(
                            f"---\n### FILE: {file_path} (Error reading: {e})\n\n"
                        )

print(f"âœ… Done! Saved to {output_file}")
