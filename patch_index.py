
import sys

with open(r'c:\Users\12532\Documents\git\software-copyright\static\index.html', 'r', encoding='utf-8') as f:
    text = f.read()

# Fix 1: Update title logic
old_title_logic = """{{ currentCodeGeneratingMessage.selectedStep === 1 ? (codeGenProgress >= 100 ? '全套前后端代码已就绪' : '正在生成全套前后端核心源码...')
                                                : '正在为您提取核心连续代码 (软著专供)...' }}"""

new_title_logic = """{{ 
                                                currentCodeGeneratingMessage.selectedStep === 1 ? (codeGenProgress >= 100 ? '全套前后端代码已就绪' : '正在生成全套前后端核心源码...') :
                                                currentCodeGeneratingMessage.selectedStep === 2 ? '正在为您提取核心连续代码 (软著专供)...' :
                                                '三位一体申请材料已全量生成'
                                                }}"""

if old_title_logic in text:
    text = text.replace(old_title_logic, new_title_logic)

# Fix 2: Insert Step 4 view
# Find the end of Step 2 div
step2_end_marker = '<!-- 提取进度展示 (仅在提取阶段 Step 2 展示) -->'
# Looking at the code, Step 2 div ends around line 1542
# We can insert after the </div> that closes Step 2 div

# Let's find the container that holds Step 1 and Step 2
split_parts = text.split('<!-- 提取进度展示 (仅在提取阶段 Step 2 展示) -->')
if len(split_parts) > 1:
    # Part 1: before marker
    # Part 2: contains the Step 2 div
    # We find the next </div> after Part 2
    step2_div_parts = split_parts[1].split('</div>', 4) # usually nested, let's find the outer one
    # Actually, let's just use string replacement on a larger known unique block
    
    old_target = """                                            <div v-if="currentCodeGeneratingMessage?.selectedStep === 2" style="padding: 30px; background: white; display: flex; flex-direction: column; gap: 25px;">"""
    
    step4_html = """
                                            <!-- 归档材料进度与结果展示 (Step 4) -->
                                            <div v-if="currentCodeGeneratingMessage?.selectedStep === 3" 
                                                style="padding: 40px; background: white; border-radius: 24px; display: flex; flex-direction: column; align-items: center; text-align: center; gap: 30px;">
                                                <div style="width: 80px; height: 80px; background: #ecfdf5; border-radius: 50%; display: flex; align-items: center; justify-content: center; color: #10b981; font-size: 40px; box-shadow: 0 10px 20px rgba(16, 185, 129, 0.1);">
                                                    <i class="fas fa-check-circle"></i>
                                                </div>
                                                <div>
                                                    <h3 style="font-size: 1.5rem; font-weight: 800; color: #1e2937; margin-bottom: 10px;">三位一体申请材料已就绪</h3>
                                                    <p style="color: #64748b; font-size: 1rem; max-width: 500px; margin: 0 auto;">{{ archiveResult?.summary || '后端已成功生成申请表、精选代码手册与说明书，所有文档均已落盘。' }}</p>
                                                </div>
                                                
                                                <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 15px; width: 100%; max-width: 700px;">
                                                    <a v-if="archiveResult?.application_form_url" :href="archiveResult.application_form_url" target="_blank"
                                                        class="form-btn outline" style="text-decoration: none; display: flex; align-items: center; justify-content: center; gap: 10px; height: 60px; border-radius: 16px; border: 2px solid #e2e8f0; font-weight: 700; color: #475569;">
                                                        <i class="fas fa-file-word" style="color: #2b579a;"></i> 下载申请表
                                                    </a>
                                                    <a v-if="archiveResult?.code_manual_url" :href="archiveResult.code_manual_url" target="_blank"
                                                        class="form-btn outline" style="text-decoration: none; display: flex; align-items: center; justify-content: center; gap: 10px; height: 60px; border-radius: 16px; border: 2px solid #e2e8f0; font-weight: 700; color: #475569;">
                                                        <i class="fas fa-file-word" style="color: #2b579a;"></i> 下载代码手册
                                                    </a>
                                                    <a v-if="archiveResult?.use_manual_url" :href="archiveResult.use_manual_url" target="_blank"
                                                        class="form-btn outline" style="text-decoration: none; display: flex; align-items: center; justify-content: center; gap: 10px; height: 60px; border-radius: 16px; border: 2px solid #e2e8f0; font-weight: 700; color: #475569;">
                                                        <i class="fas fa-file-word" style="color: #2b579a;"></i> 下载说明书
                                                    </a>
                                                </div>
                                                
                                                <div v-if="!archiveResult" style="width: 100%; padding: 20px; background: #f8fafc; border-radius: 16px; display: flex; align-items: center; justify-content: center; gap: 15px; color: #64748b;">
                                                    <i class="fas fa-spinner fa-spin"></i>
                                                    <span>正在为您打包最终交付材料，请稍候...</span>
                                                </div>
                                            </div>
"""

    if old_target in text:
        # Find the closing tag of this div
        # Since it's nested, we'll find the sequence of </div> units
        # Actually, let's just append it after the div that starts with Step 2 v-if
        insertion_marker = '<!-- 提取进度展示 (仅在提取阶段 Step 2 展示) -->'
        # We find the matching end for Step 2 div.
        # It's better to find something after it. 
        # Manual content wrapper starts later.
        text = text.replace('<!-- 代码手册展示 (对应聊天气泡第4个步骤) -->', step4_html + '\n                            <!-- 代码手册展示 (对应聊天气泡第4个步骤) -->')

# Final check
with open(r'c:\Users\12532\Documents\git\software-copyright\static\index.html', 'w', encoding='utf-8') as f:
    f.write(text)
print("Successfully patched index.html")
