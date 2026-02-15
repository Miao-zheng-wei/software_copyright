# {{ software_basic_info.get('software_name', '') }} 软件著作权申请文档

---

## 文档信息

| 项目 | 内容 |
|------|------|
| 软件名称 | {{ software_basic_info.get('software_name', '') }} |
| 版本号 | {{ software_basic_info.get('version', '') }} |
| 开发单位 | {{ software_basic_info.get('development_unit', '') }} |
| 开发者 | {{ software_basic_info.get('developer', '') }} |
| 完成日期 | {{ software_basic_info.get('completion_date', '') }} |

---

{{ document_content }}

---

## 附录

### 文档生成信息

- 生成时间：{{ "now" | strftime("%Y-%m-%d %H:%M:%S") }}
- 语言：{{ language }}

### 相关文档

- 用户手册：包含软件功能介绍、操作指南等内容
- 代码手册：包含代码结构、技术实现、创新点等内容
- 技术规格文档：包含系统架构、技术选型、接口设计等内容

---

**文档结束**
