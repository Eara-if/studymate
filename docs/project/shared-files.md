# 公共文件分工与修改规范

目标：四人并行开发时尽量少冲突。冲突几乎都来自「同一个文件被两个人改」，而不是「谁先谁后合并」。所以规则的核心是：**各写各的文件夹，公共文件按下面分工维护。**

## 一句话给每位成员

> 你自己模块的代码放在 `frontend/src/features/<模块>/`、`backend/app/<模块>/`、`backend/tests/` 里，随便写。公共文件（外壳、样式、接口契约）**不要自己悄悄改**，按下表来。

## 一、公共文件分类与归属

### A. 前端壳与样式 —— 由王婧雯维护

| 文件 | 作用 | 别人怎么处理 |
| --- | --- | --- |
| `frontend/src/App.vue` | 应用外壳：顶栏、导航、页脚、页面切换 | **不要自己改**。要加入口/导航，找王婧雯（见「怎么加入口」） |
| `frontend/src/styles/theme.css` | 设计系统：颜色 `--color-*`、按钮类、`page-width` | 所有页面只用它的变量和类，不写死颜色；要新增通用样式先找王婧雯评审 |
| `frontend/src/main.ts` | 入口：挂载 App 并全局引入 theme.css | 基本不动 |

### B. 后端与依赖的「注册点」—— 各自只加自己的一行

| 文件 | 作用 | 怎么处理 |
| --- | --- | --- |
| `backend/app/main.py` | FastAPI 应用，所有模块在这里挂路由 | 每个模块作者**只加自己的一行** `app.include_router(...)`；先同步最新 main 再加 |
| `frontend/package.json`、`backend/requirements-dev.txt` | 依赖 | 只加自己需要的库；先同步最新 main 再加 |

### C. 接口契约与清单 —— 改前必须沟通

| 文件 | 作用 | 怎么处理 |
| --- | --- | --- |
| `docs/contracts/interfaces.md` | IF01–IF04 接口字段契约 | 改前在 Issue 写清旧字段 / 新字段 / 影响模块 / 兼容方案，两端负责人确认后同 PR 更新 |
| `docs/contracts/ai-interfaces.json` | AI 接口字段 | 同上 |
| `docs/testing/validation.md` | 联调清单（SM-08） | 只在真实接口通过后勾选，由 SM-08 协调人李佳桐汇总 |

### D. 基本不动

`frontend/vite.config.ts`、`frontend/tsconfig.json`、`.github/workflows/ci.yml`——除非确有必要，否则不碰。

## 二、自己的地盘（互不冲突）

- `frontend/src/features/<模块>/`
- `backend/app/<模块>/`
- `backend/tests/<模块>/test_<模块>.py`

## 三、要改公共文件时，怎么改

### 1. 前端要加新页面 / 新入口

1. 在 `frontend/src/features/<模块>/` 写好你的页面组件；
2. **不要自己改 `App.vue`**。在 Issue 或群里告诉王婧雯：「我要一个入口，位置 XX，标题 YY，进入我的 ZZ 组件」，由她挂到导航上；
3. 组件样式一律用 `theme.css` 的变量和类（`--color-*`、`.button-primary`、`.page-width` 等），**不写死颜色**。

### 2. 后端要加新模块

1. 在 `backend/app/<模块>/` 写代码，暴露一个 `router`；
2. 在 `backend/app/main.py` **只加一行** `app.include_router(<模块>.router)`；
3. 加之前先同步：`git fetch origin && git merge origin/main`，再提交。

### 3. 要改主题样式

先开 Issue 说明「要加什么、给哪个页面用」；王婧雯评审通过后，由她改 `theme.css`，或她同意后你自己改。

### 4. 要改接口字段

按 [协作指南](../../CONTRIBUTING.md)：先在 Issue 说明旧字段、新字段、影响模块、兼容方案；两端负责人确认后，在**同一个 PR** 里更新 `docs/contracts/interfaces.md` 和受影响的测试。

## 四、合并前的固定动作

无论改了什么，开 PR / 合并前都做一次：

```sh
git fetch origin
git merge origin/main   # 或 git rebase origin/main
```

把最新 main 并进来、在本地解决冲突，再 push 开 PR。冲突在自己手里解决，不要等到点合并时才发现。

## 五、加入口的申请模板

需要王婧雯挂入口时，直接复制填：

> 模块：SM-XX
> 组件路径：`frontend/src/features/<模块>/<组件>.vue`
> 入口位置：顶栏导航 / 课程工作区 / 其它
> 入口标题：如「计划」
> 备注：如「从个人课程进入」

## 六、常见冲突对照

| 情况 | 会不会冲突 | 为什么 |
| --- | --- | --- |
| 两个人各写自己的 `features/<模块>/` | 不会 | 不同文件 |
| 两个人都在 `App.vue` 加自己的入口 | 会 | 同一个文件 |
| 两个人各给 `main.py` 加一行 `include_router` | 可能（易解） | 同一文件相邻行，rebase 后通常能自动合并 |
| 两人都改 `interfaces.md` 同一个字段 | 会 | 契约必须协调后再改 |
