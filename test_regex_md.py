import re

mask_pattern = r'[\{\[<\(]?(?:IMG|图|图片)_?\s?\d+[\}\]>\)]?|\[IMAGE_MASK(?::\s*[^\]]*)?\]'
text = """一、需求分析
软件背景：...
{IMG_1}
用户需求：..."""

image_ref = "\n\n![手册截图_1](/static/save/test.png)\n\n"
new_content, count = re.subn(mask_pattern, image_ref, text, count=1, flags=re.IGNORECASE)

print(f"Count: {count}")
if count > 0:
    print("Match found")
else:
    print("No match found")
