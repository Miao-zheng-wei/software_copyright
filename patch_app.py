
import sys

with open(r'c:\Users\12532\Documents\git\software-copyright\static\js\app.js', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Fix 1: Add new progress handling in html_stream_chunk
for i in range(len(lines)):
    if "if (currentCodeGeneratingMessage.value && (currentCodeGeneratingMessage.value.selectedStep === 1 || currentCodeGeneratingMessage.value.selectedStep === 2)) {" in lines[i]:
        # Insert fe/be progress updates after codeGenProgress.value update
        if "chunkData.progress !== undefined" in lines[i+1]:
            lines.insert(i+2, "                                    if (chunkData.frontend_progress !== undefined) codeExtractionFrontendProgress.value = chunkData.frontend_progress;\n")
            lines.insert(i+3, "                                    if (chunkData.backend_progress !== undefined) codeExtractionBackendProgress.value = chunkData.backend_progress;\n")
            break

# Fix 2: Auto-jump to Step 2 if extracting
for i in range(len(lines)):
    if "if (phase === 'generation_done') {" in lines[i]:
        # Search for the end of this if block (approx i+6)
        # Search for phase === 'extracting' block logic integration
        insertion_point = i + 7 
        new_logic = [
            "\n",
            "                                 if (phase === 'extracting') {\n",
            "                                     if (currentCodeGeneratingMessage.value && currentCodeGeneratingMessage.value.selectedStep < 2) {\n",
            "                                         currentCodeGeneratingMessage.value.steps[1].status = 'completed';\n",
            "                                         currentCodeGeneratingMessage.value.steps[2].status = 'in-progress';\n",
            "                                         currentCodeGeneratingMessage.value.selectedStep = 2;\n",
            "                                     }\n",
            "                                 }\n"
        ]
        for j, line in enumerate(new_logic):
            lines.insert(insertion_point + j, line)
        break

# Fix 3: Handle CODE_MANUAL without requiring action === 'APPROVE'
for i in range(len(lines)):
    if "else if (action === 'APPROVE' && data.data.type === 'CODE_MANUAL') {" in lines[i]:
        lines[i] = lines[i].replace("action === 'APPROVE' && ", "(action === 'APPROVE' || true) && ")
        # Also fix the content string while we are at it
        for j in range(i, i+15):
             if "readme_content || '项目说明文档已生成'" in lines[j]:
                 lines[j] = lines[j].replace("项目说明文档已生成", "项目说明文档已整理完成")

with open(r'c:\Users\12532\Documents\git\software-copyright\static\js\app.js', 'w', encoding='utf-8') as f:
    f.writelines(lines)
print("Successfully patched app.js")
