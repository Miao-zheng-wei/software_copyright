
import sys
import re

with open(r'c:\Users\12532\Documents\git\software-copyright\app\backend\agent\code\nodes.py', 'r', encoding='utf-8') as f:
    text = f.read()

# Refactor code_manual_generate_node to be sequential
# We'll replace the entire try-except block in code_manual_generate_node (lines 482-588 approx)
# Search for start of loop logic

old_logic_pattern = re.compile(r'    try:.*?llm = get_llm\(configurable\.code_model, timeout=600\).*?return Command\(', re.DOTALL)

new_logic = r'''    try:
        # 1. 提取前端核心代码
        fe_context = state.get("code_content", {}).get("frontend_md", "")
        extracted_fe = ""
        if fe_context:
            fe_prompt = apply_prompt_template("code-extractor", {
                "side": "frontend",
                "side_label": "前端 (Frontend)",
                "code_context": fe_context
            }, configurable)
            
            fe_llm = get_llm(configurable.code_model, timeout=400)
            chunk_count = 0
            async for chunk in fe_llm.astream(fe_prompt):
                if chunk.content:
                    extracted_fe += chunk.content
                    chunk_count += 1
                    # 更新前端进度 (0-100) 和总进度 (0-45)
                    fe_p = min(chunk_count * 2, 99)
                    if chunk_count % 5 == 0:
                        writer({
                            "event": "html_stream_chunk",
                            "data": {
                                "phase": "extracting",
                                "phase_label": "正在提取前端核心业务逻辑...",
                                "progress": int(fe_p * 0.45),
                                "frontend_progress": fe_p,
                                "backend_progress": 0
                            }
                        })
        
        # 2. 提取后端核心代码
        be_context = state.get("code_content", {}).get("backend_md", "")
        extracted_be = ""
        if be_context:
            be_prompt = apply_prompt_template("code-extractor", {
                "side": "backend",
                "side_label": "后端 (Backend)",
                "code_context": be_context
            }, configurable)
            
            be_llm = get_llm(configurable.code_model, timeout=400)
            chunk_count = 0
            async for chunk in be_llm.astream(be_prompt):
                if chunk.content:
                    extracted_be += chunk.content
                    chunk_count += 1
                    # 更新后端进度 (0-100) 和总进度 (45-90)
                    be_p = min(chunk_count * 2, 99)
                    if chunk_count % 5 == 0:
                        writer({
                            "event": "html_stream_chunk",
                            "data": {
                                "phase": "extracting",
                                "phase_label": "正在提取后端核心算法逻辑...",
                                "progress": 45 + int(be_p * 0.45),
                                "frontend_progress": 100,
                                "backend_progress": be_p
                            }
                        })
        
        # 3. 汇总与说明文档 (README)
        # 此处可以复用之前的 logic 生成简单 README 或合并到一个 AI 调用
        readme_prompt = apply_prompt_template("code", {
            "frontend_code_context": extracted_fe[:3000], # 截取开头作为摘要参考
            "backend_code_context": extracted_be[:3000]
        }, configurable)
        
        # 为了速度也可以直接 mock 一个 README 或者用 LLM 快速生成
        # 我们这里用一个小模型快速生成对比表
        readme_llm = get_llm(configurable.code_model, timeout=120)
        readme_res = await readme_llm.ainvoke(readme_prompt)
        
        # 解析 README 逻辑 (兼容旧版 prompt 出 JSON 的情况)
        readme_content = "项目开发手册与核心代码已整理完成。"
        content_str = readme_res.content
        if "```json" in content_str:
            try:
                r_json = json.loads(content_str.split("```json")[1].split("```")[0].strip())
                readme_content = r_json.get("readme_content", readme_content)
            except: pass
        elif "{" in content_str[:10]:
            try:
                r_json = json.loads(content_str)
                readme_content = r_json.get("readme_content", readme_content)
            except: pass
        else:
            readme_content = content_str

        # 数据清洗
        def clean_extracted_code(text):
            if not text: return ""
            lines = text.split("\n")
            cleaned_lines = []
            for line in lines:
                l_strip = line.strip()
                if re.match(r'^(#|//|/\*)\s*[\w\/\.\\]+\.\w+\s*(\*/)?$', l_strip): continue
                if not l_strip: continue
                cleaned_lines.append(line)
            return "\n".join(cleaned_lines)

        frontend_code = clean_extracted_code(extracted_fe)
        backend_code = clean_extracted_code(extracted_be)
        
        def get_excerpt(text, line_limit=150):
            lines = text.split("\n")
            if len(lines) <= line_limit: return text
            return "\n".join(lines[:line_limit]) + "\n\n... (更多核心代码请下载完整开发材料查看) ..."

        code_manual_result = {
            "frontend_excerpt": get_excerpt(frontend_code),
            "backend_excerpt": get_excerpt(backend_code),
            "frontend_full": frontend_code,
            "backend_full": backend_code,
            "readme_content": readme_content,
            "total_lines": len(frontend_code.split("\n")) + len(backend_code.split("\n"))
        }

        extract_plan["completed_count"] = 3
        extract_plan["current_index"] = 2
        writer({"event": EventType.MSG_FORM, "data": {"msg_id": message_id, "content": extract_plan, "type": "CODE_GEN_PLAN"}})
        writer({"event": EventType.MSG_FORM, "data": {"msg_id": message_id, "content": code_manual_result, "type": "CODE_MANUAL"}})
        writer({"event": "html_stream_chunk", "data": {"phase": "manual_done", "phase_label": "核心代码提取与手册整理完成，请查阅内联预览。", "progress": 100}})

        message.content = "核心代码提取完成，已生成手册与精选预览。"
        return Command(
'''

text = old_logic_pattern.sub(new_logic, text)

with open(r'c:\Users\12532\Documents\git\software-copyright\app\backend\agent\code\nodes.py', 'w', encoding='utf-8') as f:
    f.write(text)
print("Successfully patched nodes.py for sequential extraction")
