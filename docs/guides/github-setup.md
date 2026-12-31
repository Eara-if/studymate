# 发布到 GitHub

仓库名建议使用 `studymate`。课程资料和成员姓名随团队协作仓库流转，初始可见性设为 Private。确认 GitHub CLI 已登录正确账号或使用指定的组织。

## 新建并推送

在仓库根目录执行下面命令。若管理员已创建空仓库，跳过创建命令，把 `origin` 指向实际地址后推送。

```sh
gh auth status
gh repo create OWNER/studymate --private --source . --remote origin --push
```

也可在 [GitHub 新建仓库](https://github.com/new)页面创建一个空的 Private 仓库，然后运行页面 Quick setup 中的远端添加及推送命令。

## 初始化任务与邀请

```sh
python scripts/publish_issues.py --check
python scripts/publish_issues.py --repo OWNER/studymate
```

脚本为[开发任务](../project/tasks.md)创建 11 条 Issue，已有相同编号时跳过。创建后，在仓库 **Settings → Collaborators** 按 GitHub 用户名邀请四位成员，让成员接受邀请后认领对应 Issue。Issue 正文列出负责人、评审人及可勾选的实施步骤与验收清单。

团队可在 **Settings → Rules → Rulesets** 或 **Settings → Branches** 为 `main` 设置通过 PR 合并、1 人评审及 CI 检查。可用的规则取决于仓库所在账户或组织的 GitHub 套餐，团队约定见[协作指南](../../CONTRIBUTING.md)。
