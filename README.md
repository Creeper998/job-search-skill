# Job Search Skill

面向 AI 编程助手的通用求职工作流。不是只搜岗位：从 JD 匹配、简历定制、PDF 到批量投递、回执和进度管理，全流程接入。

**Capabilities:** job discovery, JD fit assessment, evidence-based resume tailoring, PDF export, batch review, authorized application delivery, duplicate protection and follow-up tracking.

## 能做什么

- 搜索并核验岗位，检查硬性条件与历史投递。
- 根据 JD 和已核实的个人经历定制简历，不覆盖母本，不编造经历。
- 批量准备岗位版本、导出 A4 PDF 并检查页数和可提取文字。
- 锁定待审核的批次、正文、账号和附件；授权后由 Agent 使用可用的邮件或网页渠道执行实际投递。
- 通过私有 SQLite 台账防重、控制每日次数，记录真实回执并追踪面试。
- 支持明确授权且有限范围的定时自动投递；默认不会自行发送。

## 安装

下载或克隆此仓库：

```bash
git clone https://github.com/Creeper998/job-search-skill.git
```

将 `skills/job-search/` 整个目录复制到你使用的 Agent 的 Skills 目录，例如 Codex：

```bash
mkdir -p ~/.codex/skills
cp -R job-search-skill/skills/job-search ~/.codex/skills/
```

其他支持 Agent Skills 的工具可按其本身的安装方式引入该目录，或直接让 Agent 读取 [SKILL.md](skills/job-search/SKILL.md)。保留 scripts、references、assets 等相对目录。

## 使用示例

- 「帮我搜最近七天深圳的 React 前端岗，对照我的简历筛选，按匹配度给我列表。」
- 「根据这份 JD 定制一份简历，母本不改、导出两页以内 PDF，给我审核。」
- 「这三个岗位准备投递材料，先给我一份完整审核单。」
- 「按我明确授权的范围每日筛岗，符合条件的准备/投递并记录，避免重复。」

开始前，把你自己的简历母本、已确认的经历、求职偏好、账号授权和私有输出目录提供给 Agent。**不要把个人资料、账号凭据或投递台账提交到此仓库。**

本 Skill 不提供招聘平台账号、邮箱账号或付费 API；实际联网、表单填写、发送和定时调度能力取决于使用者的 Agent 环境及授权。脚本不会自行发送任何邮件。PDF 导出需要 Python 3.10+、Chrome/Chromium，以及 pypdf 或 pdfinfo/pdftotext。

## 本地测试

```bash
python3 -m unittest discover -s skills/job-search/tests -v
```

测试使用合成数据，无需登录，不发送真实消息。
