
import sys

with open(r'c:\Users\12532\Documents\git\software-copyright\static\js\app.js', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Fix 1: Add archiveResult ref
for i in range(len(lines)):
    if "const codeManualResult = ref(null);" in lines[i]:
        lines.insert(i+1, "        const archiveResult = ref(null); // 存储最终归档结果\n")
        break

# Fix 2: Handle ARCHIVE_DONE MSG_FORM
for i in range(len(lines)):
    if "else if ((action === 'APPROVE' || true) && data.data.type === 'CODE_MANUAL') {" in lines[i]:
        # Search for the end of this CODE_MANUAL block (approx i+16)
        insertion_point = i + 17
        new_logic = [
            "                                } else if (data.data.type === 'ARCHIVE_DONE') {\n",
            "                                    archiveResult.value = data.data.content;\n",
            "                                    if (currentCodeGeneratingMessage.value) {\n",
            "                                        currentCodeGeneratingMessage.value.steps[3].status = 'completed';\n",
            "                                        currentCodeGeneratingMessage.value.selectedStep = 3;\n",
            "                                    }\n",
            "                                    isLoading.value = false;\n"
        ]
        for j, line in enumerate(new_logic):
            lines.insert(insertion_point + j, line)
        break

# Fix 3: Export archiveResult
for i in range(len(lines)):
    if "codeManualResult," in lines[i]:
        lines.insert(i+1, "            archiveResult,\n")
        break

with open(r'c:\Users\12532\Documents\git\software-copyright\static\js\app.js', 'w', encoding='utf-8') as f:
    f.writelines(lines)
print("Successfully patched app.js for Archive")
