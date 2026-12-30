# 投递、授权、记录

## 渠道与材料

优先核验真实雇主官网和原帖联系人。招聘平台可用官方公开 JSON API 查询；网页登录态由用户授权使用。预检表单实际必填项、所在地与工作许可、申请入口；缺失的身份、薪资、条款或其他实填答案停下核对，不编造、不用占位值提交。薪资按公布区间、用户要求和地区决定，无依据且必填则询问。验证码和敏感法律/隐私条款遵实际授权及平台限制，不绕过。

邮件或私聊写清岗位/来源、相关真实经历和对口能力、邀请交流。保持自然，尊重招聘方的合理投递说明，必要差距如实交代。优先已有授权的邮件/消息连接器或 CLI，其次明确配置的 SMTP 或登录态浏览器。检查发件身份、附件名和上传是否完成；不得无声切换账号。只确认成功页、渠道回执或用户明确确认的手工发送算作已投；先问询还未交简历不算提交。

## 批次锁定与执行

使用私有工作目录，所有路径必须在 Skill 仓库外。每个批次 JSON 为行列表，每一行至少包含：
```json
[{
  "job_id": "employer-a:123",
  "company": "Example Employer",
  "role": "Example Engineer",
  "link": "https://example.com/jobs/123",
  "channel": "email",
  "account": "candidate@example.com",
  "recipient": "recruiting@example.com",
  "subject": "Application for Example Engineer",
  "body": "Actual draft reviewed by candidate.",
  "attachment": "resume.pdf",
  "score": 9,
  "hard_requirements_met": true,
  "kind": "application"
}]
```
网站提交用实际目标 URL 作 recipient、将拟提交表单字段作为 body 文本，仍必须核验提交时字段。相对附件路径以批次目录为基准。问询用 kind=inquiry 且无附件；真正申请用 kind=application 并提供实际 PDF。合并一封投多个岗位时使用不同 job_id 行、显示同一组收件内容；使用渠道前统一预检，实际只发送一次、据同一有效回执逐岗位记账。

```bash
python3 scripts/batch.py review /private/batch.json --out /private/review.json
python3 scripts/batch.py verify /private/review.json --approved HASH
python3 scripts/batch.py check /private/ledger.sqlite employer-a:123
python3 scripts/batch.py reserve /private/review.json --approved HASH --ledger /private/ledger.sqlite --row 1 --daily-limit 5
# 仅在真实渠道确认成功或失败以后记录，以下是命令示意：
python3 scripts/batch.py record /private/ledger.sqlite --job-id employer-a:123 --kind application --status sent --receipt VERIFIED_RECEIPT
```
review 输出完整可审核材料及整批 digest。展示正文、发件身份、收件对象、岗位、附件名与实际附件供用户审核，至少一次明确的整批授权；哈希锁不等同于授权。verify 校验完整内容及附件，reserve 原子去重和每日限量（按 UTC），防止多个 Agent 重复发送；reserved 表示已预留，不代表发送成功。每次实际发送前重新核对当前账号和锁定内容；成功后录入真实回执，失败记录实际失败原因，结果不确定记 uncertain。失败、reserved 或 uncertain 默认阻止自动重投，先人工核验并明确批准 `retry --job-id ID --kind application --receipt 核验及授权依据` 后才可再次 reserve；不重复发已成功事项。若没有批准的实际投递，不运行 reserve/record 伪造状态。Git 仓库不存台账，不能将这些材料推送到公共仓库。

## 定时自动模式

只有用户明确授权定时投递且渠道允许时才配置运行：确定候选人资料、允许的雇主/渠道/账号、搜索窗口、排除项、分数门槛、时间范围与结束条件。默认仅 8–10 分、硬门槛已确认、可核验的 HR 邮箱、有明确职位 ID/链接、此前未投、非排除项，每日不超过 5 封。使用同一持久私有台账跨运行去重。每次重取职位状态，重新审核事实和附件、固定新批次（reserve 使用 `--automatic`），再确认其符合持续授权范围；超范围、缺资料、无可靠发送方式或需要新的条款同意只准备草稿/待人工。不要把连接器限制当作可绕过的障碍。定期报告找到、准备、确认发送、未发和失败数量及原因；授权到期或撤回即停。

## 跟进

仅查询授权的收件箱/私聊。按岗位、ID 和当次消息更新状态（已问询、已投递、已回复、面试、拒绝、录用等）；使用 `batch.py followup /private/ledger.sqlite --job-id ID --kind application --status interview --receipt 实际回执依据` 追加已确认的进展。保留原始回执及证据位置。已投记录不能被草稿覆盖。未经相应授权不主动联系招聘者。
